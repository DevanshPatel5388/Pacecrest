"""Finds synced lyrics for the current song and tells which line is being sung.

Off until the person turns it on. The title and artist then go to lrclib.net, a free and
open lyrics library. Lyrics stay in memory and are never written to disk.
"""
import json
import re
import threading
import time
from bisect import bisect_right
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QTimer, Signal

SEARCH = "https://lrclib.net/api/search?"
LARGEST = 2 * 1024**2
SHORTEST, LONGEST = 30, 900     # seconds: anything else is hardly a song
CLOSE = 4                       # seconds a version may differ in length and still be in time
KEPT = 60                       # songs remembered until Pacecrest closes
LEAD = 0.2                      # a line lights up just before it is sung
STAMP = re.compile(r"\[(\d+):(\d{1,2}(?:[.:]\d{1,3})?)\]")
EXTRA = re.compile(r"\s*[(\[][^)\]]*\b(official|video|audio|lyrics?|visuali[sz]er|remaster(ed)?|hd|4k|mv)\b[^)\]]*[)\]]", re.I)


@dataclass(frozen=True)
class Lyrics:
    """Lines as (second, text). Without times every second is 0 and synced is False."""
    lines: tuple
    synced: bool


def parse(text):
    """Read LRC text. @return (second, line) pairs in order."""
    found = []
    for row in text.splitlines():
        stamps = list(STAMP.finditer(row))
        if stamps:
            words = row[stamps[-1].end():].strip()
            for stamp in stamps:
                found.append((int(stamp[1]) * 60 + float(stamp[2].replace(":", ".")), words))
    return tuple(sorted(found, key=lambda line: line[0]))


def names(title, artist):
    """Undo what video sites add. @return (title, artist) as a music library knows them."""
    title = EXTRA.sub("", title).strip()
    artist = re.sub(r"(\s*-\s*Topic|VEVO)$", "", artist).strip()
    first, dash, rest = title.partition(" - ")
    if dash and first.replace(" ", "").casefold() == artist.replace(" ", "").casefold():
        title = rest.strip()
    return title, artist


def choose(rows, duration):
    """Prefer synced lyrics of a recording as long as this one, then plain lyrics.

    @return Lyrics, or None.
    """
    rows = [row for row in rows if isinstance(row, dict)]
    away = lambda row: abs(float(row.get("duration") or 0) - duration)
    for row in sorted(rows, key=away):
        lines = parse(row.get("syncedLyrics") or "")
        if lines and away(row) <= CLOSE:
            return Lyrics(lines, True)
    for row in sorted(rows, key=away):
        lines = [line.strip() for line in (row.get("plainLyrics") or "").splitlines()]
        if any(lines):
            return Lyrics(tuple((0.0, line) for line in lines), False)
    return None


def ask(title, artist, duration):
    """Look a song up. @return Lyrics, or None when the library does not have it."""
    title, artist = names(title, artist)
    url = SEARCH + urlencode({"track_name": title, "artist_name": artist})
    agent = "Pacecrest (https://github.com/DevanshPatel5388/Pacecrest)"
    with urlopen(Request(url, headers={"User-Agent": agent}), timeout=12) as reply:
        rows = json.loads(reply.read(LARGEST))
    return choose(rows if isinstance(rows, list) else [], duration)


class Lyricist(QObject):
    """Follows the player. It wakes only when the next line is due."""
    changed = Signal()              # another song, state or set of lines
    line = Signal(int)              # index of the line being sung, -1 before the first
    arrived = Signal(object, object, bool)  # key, lyrics, whether the library answered

    def __init__(self, parent=None, look_up=ask, now=time.monotonic):
        super().__init__(parent)
        self.look_up, self.now = look_up, now
        self.enabled = False
        self.track = self.key = self.lyrics = None
        self.state = "off"          # off, idle, searching, found, missing or offline
        self.index = -1
        self.shift = 0.0            # seconds the person moved the lyrics
        self.known = {}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.follow)
        self.arrived.connect(self.take)

    def set_enabled(self, on):
        self.enabled = on
        self.key = None
        self.show_track(self.track)

    def show_track(self, track):
        self.track = track
        song = bool(track and track.live and track.artist and SHORTEST <= track.duration <= LONGEST)
        key = (track.title, track.artist, int(track.duration)) if song and self.enabled else None
        state = "idle" if self.enabled else "off"
        if key is None:
            if self.key or self.state != state:
                self.key, self.lyrics, self.state, self.index = None, None, state, -1
                self.changed.emit()
        elif key != self.key:
            self.key, self.lyrics, self.index, self.shift = key, None, -1, 0.0
            if key in self.known:
                self.take(key, self.known[key], True)
            else:
                self.state = "searching"
                self.changed.emit()
                self.search(key)
        self.follow()

    def search(self, key):
        def run():
            try:
                found, answered = self.look_up(*key), True
            except Exception:       # The reply comes from outside, and the network may be gone.
                found, answered = None, False
            try:
                self.arrived.emit(key, found, answered)
            except RuntimeError:
                pass                # Pacecrest is closing.
        threading.Thread(target=run, daemon=True).start()

    def take(self, key, lyrics, answered):
        if answered:
            self.known[key] = lyrics
            while len(self.known) > KEPT:
                self.known.pop(next(iter(self.known)))
        if key != self.key:
            return                  # The next song is playing already.
        self.lyrics = lyrics
        self.state = "found" if lyrics else "missing" if answered else "offline"
        self.index = -1
        self.changed.emit()
        self.follow()

    def retry(self):
        self.key = None
        self.show_track(self.track)

    def position(self):
        """Seconds into the song, right now."""
        track = self.track
        if not track:
            return 0.0
        place = self.now() - track.started if track.playing and track.started else track.position
        return min(max(0.0, place), track.duration or place)

    def nudge(self, seconds):
        """Show the lines earlier (positive) or later (negative)."""
        self.shift = max(-10.0, min(10.0, self.shift + seconds))
        self.follow()

    def singing(self):
        """Tell if there is a line to follow at this moment."""
        return bool(self.lyrics and self.lyrics.synced and self.track and self.track.playing)

    def follow(self):
        """Find the current line, then sleep until the next one."""
        self.timer.stop()
        if not self.lyrics or not self.lyrics.synced:
            return
        place = self.position() + self.shift + LEAD
        starts = [start for start, _ in self.lyrics.lines]
        index = bisect_right(starts, place) - 1
        if index != self.index:
            self.index = index
            self.line.emit(index)
        if self.singing() and index + 1 < len(starts):
            self.timer.start(max(10, int((starts[index + 1] - place) * 1000) + 5))

    def text(self):
        """The line being sung, or a note where nobody sings."""
        if not self.lyrics or self.index < 0:
            return "\u266a"
        return self.lyrics.lines[self.index][1] or "\u266a"

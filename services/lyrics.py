"""Finds synced lyrics for the current song and tells which line is being sung.

Off until the person turns it on. The title and artist then go to lrclib.net, a free and
open lyrics library. Lyrics stay in memory and are never written to disk. Only the timing a
person corrected is kept, encrypted, under a fingerprint of the recording.
"""
import hashlib
import json
import re
import threading
import time
from bisect import bisect_right
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PySide6.QtCore import QIODevice, QObject, QSaveFile, Qt, QTimer, Signal

SEARCH = "https://lrclib.net/api/search?"
LARGEST = 2 * 1024**2
SHORTEST, LONGEST = 30, 900     # seconds: anything else is hardly a song
CLOSE = 2                       # seconds a version may differ in length and still be in time
KEPT = 60                       # songs remembered until Pacecrest closes
ROWS, WIDEST = 2000, 300        # most lines of one song, most characters of one line
FURTHEST = 10.0                 # seconds the person may move the lyrics
REMEMBERED = 500                # recordings whose timing is kept
STAMP = re.compile(r"\[(\d{1,4}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
OFFSET = re.compile(r"^\s*\[offset:\s*([+-]?\d{1,6})\s*\]", re.I | re.M)
WORD = re.compile(r"<\d{1,4}:\d{1,2}(?:[.:]\d{1,3})?>")   # times of single words, which are not shown
QUALIFIER = re.compile(r"[(\[]([^)\]]*)[)\]]|\s[-\u2013]\s(.*)$")
VERSION = re.compile(r"\b(live|remix|acoustic|instrumental|karaoke|extended|demo|sped up|slowed|nightcore|"
                     r"unplugged|radio edit)\b")
ON_STAGE = re.compile(r"\b(karaoke|unplugged|live(?= (?:at|in|from)\b))")
EXTRA = re.compile(r"\s*[(\[][^)\]]*\b(official|video|audio|lyrics?|visuali[sz]er|remaster(ed)?|hd|4k|mv)\b[^)\]]*[)\]]", re.I)


@dataclass(frozen=True)
class Lyrics:
    """Lines as (second, text). Without times every second is 0 and synced is False."""
    lines: tuple
    synced: bool


def parse(text):
    """Read LRC text. @return (second, line) pairs in order.

    A positive [offset:] in milliseconds shows every line sooner, as the format defines it.
    """
    text = text[:LARGEST]
    offset = OFFSET.search(text)
    sooner = int(offset[1]) / 1000 if offset else 0.0
    found = []
    for row in text.splitlines():
        stamps = list(STAMP.finditer(row))
        if stamps:
            words = WORD.sub("", row[stamps[-1].end():]).strip()[:WIDEST]
            for stamp in stamps:
                at = int(stamp[1]) * 60 + float(stamp[2].replace(":", ".")) - sooner
                found.append((round(max(0.0, at), 3), words))
        if len(found) >= ROWS:
            break
    return tuple(sorted(found[:ROWS], key=lambda line: line[0]))


def names(title, artist):
    """Undo what video sites add. @return (title, artist) as a music library knows them."""
    title = EXTRA.sub("", title).strip()
    artist = re.sub(r"(\s*-\s*Topic|VEVO)$", "", artist).strip()
    first, dash, rest = title.partition(" - ")
    if dash and first.replace(" ", "").casefold() == artist.replace(" ", "").casefold():
        title = rest.strip()
    return title, artist


def text_of(row, name):
    value = row.get(name)
    return value if isinstance(value, str) else ""


def core(title):
    """A title without what is in brackets or after a dash, for comparing."""
    return "".join(c for c in QUALIFIER.sub("", title).casefold() if c.isalnum())


def versions(title, album):
    """@return which kind of recording a title and album name: live, remix and the like."""
    found = set()
    for part in QUALIFIER.finditer(title.casefold()):
        found.update(VERSION.findall(part[1] or part[2] or ""))
    found.update(ON_STAGE.findall(album.casefold()))
    return found


def choose(rows, duration, title="", album=""):
    """Prefer synced lyrics of this very recording, then plain lyrics.

    Synced lyrics need the same song, the same kind of version and the same length.
    @return Lyrics, or None.
    """
    def away(row):
        length = row.get("duration")
        return abs(length - duration) if isinstance(length, (int, float)) and length == length else float("inf")

    def same_song(row):
        a, b = core(title), core(text_of(row, "trackName"))
        return not a or not b or a in b or b in a

    def other_version(row):
        named = text_of(row, "trackName")
        return bool(named) and versions(named, text_of(row, "albumName")) != versions(title, album)

    def other_album(row):
        return not album or text_of(row, "albumName").casefold() != album.casefold()

    rows = [row for row in rows if isinstance(row, dict) and same_song(row)]
    rows.sort(key=lambda row: (other_version(row), away(row) > CLOSE, other_album(row), away(row)))
    for row in rows:
        lines = parse(text_of(row, "syncedLyrics"))
        if lines and away(row) <= CLOSE and not other_version(row):
            return Lyrics(lines, True)
    for row in rows:
        lines = [line.strip()[:WIDEST] for line in text_of(row, "plainLyrics").splitlines()[:ROWS]]
        if any(lines):
            return Lyrics(tuple((0.0, line) for line in lines), False)
    return None


def ask(title, artist, duration, album=""):
    """Look a song up. Only the title and artist are sent.

    @return Lyrics, or None when the library does not have it.
    """
    title, artist = names(title, artist)
    url = SEARCH + urlencode({"track_name": title, "artist_name": artist})
    agent = "Pacecrest (https://github.com/DevanshPatel5388/Pacecrest)"
    with urlopen(Request(url, headers={"User-Agent": agent}), timeout=12) as reply:
        rows = json.loads(reply.read(LARGEST))
    return choose(rows if isinstance(rows, list) else [], duration, title, album)


class Timing:
    """The corrections a person made, by recording. No titles or lyrics are kept."""

    def __init__(self, path=None, protect=None):
        self.path, self.protect = path, protect
        self.shifts = {}
        if path and path.exists():
            try:
                data = json.loads(protect(path.read_bytes(), True))
                self.shifts = {str(k): max(-FURTHEST, min(FURTHEST, float(v))) for k, v in data.items()}
            except (OSError, ValueError, TypeError, AttributeError):
                pass                    # A correction is easy to make again.

    @staticmethod
    def mark(key):
        return hashlib.sha256("\n".join(map(str, key)).casefold().encode()).hexdigest()[:24]

    def get(self, key):
        return self.shifts.get(self.mark(key), 0.0)

    def put(self, key, shift):
        mark = self.mark(key)
        self.shifts.pop(mark, None)
        if shift:
            self.shifts[mark] = shift
        while len(self.shifts) > REMEMBERED:
            self.shifts.pop(next(iter(self.shifts)))
        self.save()

    def clear(self):
        self.shifts = {}
        self.save()

    def save(self):
        if not self.path:
            return
        try:
            if not self.shifts:
                self.path.unlink(missing_ok=True)
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(json.dumps(self.shifts).encode())
            out = QSaveFile(str(self.path))
            if out.open(QIODevice.WriteOnly) and out.write(raw) == len(raw):
                out.commit()
        except OSError:
            pass


class Lyricist(QObject):
    """Follows the player. It wakes only when the next line is due."""
    changed = Signal()              # another song, state or set of lines
    line = Signal(int)              # index of the line being sung, -1 before the first
    arrived = Signal(object, object, bool)  # key, lyrics, whether the library answered

    def __init__(self, parent=None, look_up=ask, now=time.monotonic, timing=None):
        super().__init__(parent)
        self.look_up, self.now = look_up, now
        self.timing = timing or Timing()
        self.album = ""
        self.timed = True
        self.enabled = False
        self.track = self.key = self.lyrics = None
        self.state = "off"          # off, idle, searching, found, missing or offline
        self.index = -1
        self.shift = 0.0            # seconds the person moved the lyrics
        self.known = {}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)    # The usual timer may be 5% late.
        self.timer.timeout.connect(self.follow)
        self.arrived.connect(self.take)

    def set_enabled(self, on):
        self.enabled = on
        self.key = None
        self.show_track(self.track)

    def show_track(self, track):
        self.track = track
        timed = not track or track.timed
        flipped, self.timed = timed != self.timed, timed
        song = bool(track and track.live and track.artist and SHORTEST <= track.duration <= LONGEST)
        key = (track.title, track.artist, int(track.duration)) if song and self.enabled else None
        state = "idle" if self.enabled else "off"
        if key is None:
            if self.key or self.state != state:
                self.key, self.lyrics, self.state, self.index = None, None, state, -1
                self.changed.emit()
        elif key != self.key:
            self.key, self.lyrics, self.index = key, None, -1
            self.shift, self.album = self.timing.get(key), track.album
            if key in self.known:
                self.take(key, self.known[key], True)
            else:
                self.state = "searching"
                self.changed.emit()
                self.search(key)
        elif flipped:
            self.index = -1
            self.changed.emit()
        self.follow()

    def search(self, key):
        album = [self.album] if self.album else []

        def run():
            try:
                found, answered = self.look_up(*key, *album), True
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
        if track.playing and track.started:
            place = (self.now() - track.started) * track.rate
        else:
            place = track.exact if track.exact >= 0 else track.position
        return min(max(0.0, place), track.duration + 1 if track.duration else place)

    def nudge(self, seconds):
        """Show the lines earlier (positive) or later (negative), and remember it for this recording."""
        self.set_shift(self.shift + seconds)

    def set_shift(self, seconds):
        self.shift = round(max(-FURTHEST, min(FURTHEST, seconds)), 1) + 0.0
        if self.key:
            self.timing.put(self.key, self.shift)
        self.follow()

    def forget_timing(self):
        self.timing.clear()
        self.shift = 0.0
        self.follow()

    def following(self):
        """Tell if there are timed lines and a position to follow them with."""
        return bool(self.lyrics and self.lyrics.synced and self.track and self.timed)

    def singing(self):
        """Tell if there is a line to follow at this moment."""
        return self.following() and self.track.playing

    def follow(self):
        """Find the current line, then sleep until the next one."""
        self.timer.stop()
        if not self.lyrics or not self.lyrics.synced:
            return
        place = self.position() + self.shift
        starts = [start for start, _ in self.lyrics.lines]
        # A millisecond of grace: a line due at this very moment is sung.
        index = bisect_right(starts, place + .001) - 1 if self.following() else -1
        if index != self.index:
            self.index = index
            self.line.emit(index)
        if self.singing() and index + 1 < len(starts):
            wait = (starts[index + 1] - place) / self.track.rate
            self.timer.start(max(10, int(wait * 1000) + 5))

    def text(self):
        """The line being sung, or a note where nobody sings."""
        if not self.lyrics or self.index < 0:
            return "\u266a"
        return self.lyrics.lines[self.index][1] or "\u266a"

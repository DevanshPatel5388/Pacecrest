"""Remember the last track so the notch can offer it again.

The file holds one track, encrypted for the current Windows user. Nothing is sent anywhere.
"""
import base64
import json
from dataclasses import replace
from urllib.parse import quote, quote_plus

from PySide6.QtCore import QIODevice, QSaveFile

from services.media import Track

SONG_LIMIT = 600   # seconds


class LastPlayed:
    """Loads, saves and forgets a single Track."""

    def __init__(self, path, protect):
        self.path = path
        self.protect = protect
        self.saved = None
        self.track = None

    def load(self):
        try:
            data = json.loads(self.protect(self.path.read_bytes(), True))
            data["art"] = base64.b64decode(data["art"], validate=True)
            self.track = Track(**data, playing=False, can_previous=False, can_next=False, live=False)
        except (OSError, ValueError, TypeError, KeyError):
            self.track = None
        return self.track

    def update(self, track):
        """Keep the newest track, writing only when something worth keeping changed."""
        if track:
            self.track = replace(track, playing=False, can_previous=False, can_next=False, live=False)
            # While a song runs, the position is written every tenth second.
            mark = (track.title, track.artist, track.site, track.playing, len(track.art), int(track.position) // 10)
            if mark == self.saved:
                return
            self.saved = mark
        self.save()

    def save(self):
        track = self.track
        if not track:
            return
        data = dict(app=track.app, title=track.title, artist=track.artist,
                    position=track.position, duration=track.duration, site=track.site,
                    art=base64.b64encode(track.art).decode("ascii"))
        try:
            payload = self.protect(json.dumps(data).encode())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            out = QSaveFile(str(self.path))
            if out.open(QIODevice.WriteOnly) and out.write(payload) == len(payload):
                out.commit()
        except OSError:
            pass  # Losing the remembered track must never interrupt playback.

    def forget(self):
        self.track = self.saved = None
        self.path.unlink(missing_ok=True)


def use_spotify(track, installed):
    """Resume in Spotify when the song came from it, or looks like a song and Spotify is there.

    A browser does not say which site played, so Spotify's web player looks like any other.
    Anything longer than a song is taken to be a video.
    """
    if track.site == "spotify" or "spotify" in track.app.lower():
        return True
    return installed and bool(track.artist) and 0 < track.duration <= SONG_LIMIT


def search_link(track):
    """Where to find a track again once its player has been closed."""
    words = f"{track.title} {track.artist}".strip()
    if "spotify" in track.app.lower():
        return "spotify:search:" + quote(words)
    if track.site == "spotify":
        return "https://open.spotify.com/"   # the web player keeps the last song ready
    return "https://www.youtube.com/results?search_query=" + quote_plus(words)

"""Read and control the media that browsers and players publish to Windows.

All WinRT work happens on a worker thread so the notch never blocks. Nothing is
recorded or sent over the network.
"""
import asyncio
import queue
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from PySide6.QtCore import QThread, Signal

import windows

PLAYING = 4
ART_LIMIT = 5 * 1024**2
ART_REFRESHES = 5
TIMEOUT = 3
PLAYER = "spotify"
RESUME_LIMIT = 30      # seconds to wait for a player that is starting
SETTLE = 5             # seconds a new window gets before it is sent the play key


@dataclass(frozen=True)
class Track:
    """What the notch needs to draw one media session."""
    app: str
    title: str
    artist: str
    playing: bool
    can_previous: bool
    can_next: bool
    art: bytes = b""
    position: float = 0.0
    duration: float = 0.0
    live: bool = True  # False when this is the remembered last track.
    site: str = ""        # "spotify" once a browser has shown it was Spotify's web player
    started: float = field(default=0.0, compare=False)  # when second 0 was, on the monotonic clock


def timeline(session, playing):
    """Return (position, duration) in seconds, or zeros when the player hides them."""
    try:
        line = session.get_timeline_properties()
        position, duration = line.position.total_seconds(), line.end_time.total_seconds()
        if duration <= 0:
            return 0.0, 0.0
        if playing:  # Windows updates the position only occasionally.
            age = (datetime.now(timezone.utc) - line.last_updated_time).total_seconds()
            if 0 < age < duration:
                position += age
        return max(0.0, min(position, duration)), float(int(duration))
    except (AttributeError, OSError, TypeError):
        return 0.0, 0.0


def from_spotify_web(title, window_titles):
    """Spotify's web player titles its tab "Song \u2022 Artist" while a song plays."""
    return any(name.startswith(f"{title} \u2022 ") for name in window_titles)


def pick(sessions, current, last):
    """Choose which session to show.

    @param sessions list of (app id, is playing) pairs.
    @param current app id Windows considers current, or None.
    @param last app id shown previously, so a paused player stays resumable.
    @return index into sessions, or None.
    """
    apps = [app for app, _ in sessions]
    playing = [app for app, active in sessions if active]
    for app in (last, current):
        if app in playing:
            return apps.index(app)
    if playing:
        return apps.index(playing[0])
    for app in (last, current):
        if app in apps:
            return apps.index(app)
    return 0 if apps else None


async def wait(operation):
    """Await a WinRT operation without hanging the worker."""
    return await asyncio.wait_for(operation, TIMEOUT)


async def read_art(reference):
    """Return the cover image bytes for a WinRT stream reference."""
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    if reference is None:
        return b""
    stream = await wait(reference.open_read_async())
    try:
        size = stream.size
        if not 0 < size <= ART_LIMIT:
            return b""
        result = await wait(stream.read_async(Buffer(size), size, InputStreamOptions.READ_AHEAD))
        return bytes(memoryview(result)[:result.length])
    finally:
        stream.close()


class Reader:
    """Turns a session manager into Track values and remembers the chosen session."""

    def __init__(self, manager, art=read_art):
        self.manager = manager
        self.art_reader = art
        self.session = None
        self.last = None
        self.key = None
        self.art = b""
        self.reads = 0

    async def snapshot(self):
        sessions = list(self.manager.get_sessions())
        current = self.manager.get_current_session()
        infos = [s.get_playback_info() for s in sessions]
        states = [(s.source_app_user_model_id, int(i.playback_status) == PLAYING)
                  for s, i in zip(sessions, infos)]
        index = pick(states, current.source_app_user_model_id if current else None, self.last)
        if index is None:
            self.session = self.last = None
            return None
        self.session, info = sessions[index], infos[index]
        self.last, playing = states[index]
        props = await wait(self.session.try_get_media_properties_async())
        if props is None or not props.title:
            return None
        key = (self.last, props.title, props.artist)
        if key != self.key:
            self.key, self.art, self.reads = key, b"", 0
        # Browsers often publish the cover a moment after the title.
        if self.reads < ART_REFRESHES:
            self.reads += 1
            try:
                self.art = await self.art_reader(props.thumbnail) or self.art
            except (OSError, asyncio.TimeoutError):
                pass
        controls = info.controls
        position, duration = timeline(self.session, playing)
        # Whole seconds, so a track counts as changed once a second. Lyrics use the exact start.
        return Track(self.last, props.title, props.artist, playing,
                     bool(controls.is_previous_enabled), bool(controls.is_next_enabled), self.art,
                     float(int(position)), duration, started=time.monotonic() - position)

    async def resume(self, waited, press):
        """Start playback in a player that has just been opened.

        @param waited seconds since it was opened. @param press sends the play key to it.
        @return True when there is nothing left to do.
        """
        for session in self.manager.get_sessions():
            app = session.source_app_user_model_id
            if PLAYER in app.lower():
                self.last = app
                if int(session.get_playback_info().playback_status) != PLAYING:
                    if not await wait(session.try_play_async()):
                        return False
                return True
        # Before its first song a player may publish no session, so ask its window.
        return waited >= SETTLE and press()

    async def command(self, name, value=0.0):
        """Run previous, toggle, next, or seek to a second."""
        if self.session is None:
            return
        if name == "seek":
            await wait(self.session.try_change_playback_position_async(int(value * 10_000_000)))
            return
        call = {"previous": self.session.try_skip_previous_async,
                "toggle": self.session.try_toggle_play_pause_async,
                "next": self.session.try_skip_next_async}[name]
        await wait(call())


class MediaWorker(QThread):
    """Polls once a second and runs button commands as soon as they arrive."""
    changed = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.commands = queue.Queue()

    def send(self, name, value=0.0):
        self.commands.put((name, value))

    def stop(self):
        self.commands.put(None)

    def run(self):
        try:
            from winrt.runtime import ApartmentType, init_apartment
            init_apartment(ApartmentType.MULTI_THREADED)
            asyncio.run(self.watch())
        except Exception as error:  # A missing package or blocked API must not end Pacecrest.
            self.changed.emit(None)
            self.failed.emit(f"Media controls unavailable: {error}")

    async def watch(self):
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as Manager)
        reader = Reader(await wait(Manager.request_async()))
        shown = None
        web_song = None   # the song last seen in Spotify's web player
        opened = None   # when a player was opened for resuming
        while True:
            if opened is not None:
                waited = time.monotonic() - opened
                try:
                    done = await reader.resume(waited, lambda: windows.press_play(PLAYER + ".exe"))
                except (OSError, asyncio.TimeoutError):
                    done = False
                if done or waited > RESUME_LIMIT:
                    opened = None
            try:
                track = await reader.snapshot()
            except (OSError, asyncio.TimeoutError):
                track = None  # The player closed while it was being read.
            if track and track.playing and PLAYER not in track.app.lower():
                if from_spotify_web(track.title, windows.window_titles()):
                    web_song = (track.title, track.artist)
            if track and (track.title, track.artist) == web_song:
                track = replace(track, site=PLAYER)
            if track != shown:
                shown = track
                self.changed.emit(track)
            try:
                request = self.commands.get(timeout=1)
            except queue.Empty:
                continue
            if request is None:
                return
            if request[0] == "resume":
                opened = time.monotonic()
                continue
            try:
                await reader.command(*request)
                await asyncio.sleep(0.15)
            except (OSError, asyncio.TimeoutError):
                pass

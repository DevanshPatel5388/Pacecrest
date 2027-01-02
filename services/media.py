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
ART_REFRESHES = 10
TIMEOUT = 3
PLAYER = "spotify"
RESUME_LIMIT = 30      # seconds to wait for a player that is starting
SETTLE = 5             # seconds a new window gets before it is sent the play key
POLL = 0.5             # seconds between looks at the player
GAP = 15               # seconds without a look which mean the PC slept, longer than any slow read
LATE = 2               # seconds past the end which show that the timeline is stale
NEVER = 86400          # a time stamp older than this was never set
EARLY = 2              # seconds a new song's numbers may arrive before its title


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
    rate: float = 1.0     # playback speed
    timed: bool = True    # False when the player's position cannot be trusted
    album: str = ""
    exact: float = field(default=-1.0, compare=False)  # the position with its fraction, or -1


def reading(session):
    """What the player last said about its timeline.

    @return (position, duration, when it said so, start of its timeline), or None when it hides them.
    """
    try:
        line = session.get_timeline_properties()
        first = getattr(line, "start_time", None)
        start = first.total_seconds() if first else 0.0
        position = line.position.total_seconds() - start
        duration = line.end_time.total_seconds() - start
        if not 0 < duration < 1e6:
            return None
        return position, duration, getattr(line, "last_updated_time", None), start
    except (AttributeError, OSError, TypeError, ValueError, OverflowError):
        return None


class Clock:
    """Works out where a song is between the player's rare reports.

    Each new report is a fresh anchor, so errors never add up. Between reports only the
    monotonic clock counts, and it stands still while the player is paused.
    """

    def __init__(self):
        self.song = self.seen = self.looked = self.paused = None
        self.spot = self.at = self.since = 0.0
        self.rate = 1.0
        self.playing = self.trusted = False

    def estimate(self, now):
        return self.spot + (now - self.at) * self.rate if self.playing else self.spot

    def anchor(self, report, playing, rate, now, today):
        position, updated = report
        try:
            age = (today - updated).total_seconds()
        except (TypeError, OverflowError):
            age = None
        stamped = age is not None and age < NEVER
        # A position that moves under an unchanged stamp is current already.
        current = self.seen is not None and updated == self.seen[1] and position != self.seen[0]
        added = 0.0
        if playing and stamped and not current:
            added = max(0.0, age)
            if self.paused is not None:     # Time before the last pause we saw does not count.
                added = min(added, now - self.paused)
        self.spot, self.at = position + added * rate, now
        self.trusted = stamped or position > 0
        self.seen, self.since = report, now

    def read(self, song, position, duration, updated, playing, rate, now, today):
        """@return the position in seconds now, or None when it cannot be known."""
        report = (position, updated)
        if song != self.song:
            # The numbers of the song before, still standing under the new title.
            stale = self.song is not None and report == self.seen and now - self.since > EARLY
            self.song, self.looked, self.paused = song, None, None
            if stale:
                self.spot, self.at, self.trusted = 0.0, now, False
            else:
                self.seen = None
                self.anchor(report, playing, rate, now, today)
        elif report != self.seen:
            self.anchor(report, playing, rate, now, today)
        elif self.looked is not None:
            if now - self.looked > GAP:             # The PC slept: that time did not play.
                self.spot, self.at = self.estimate(self.looked), now
            elif playing != self.playing or rate != self.rate:
                middle = (self.looked + now) / 2    # It changed somewhere between two looks.
                self.spot, self.at = self.estimate(middle), middle
        self.playing, self.rate, self.looked = playing, rate, now
        if not playing:
            self.paused = now
        place = self.estimate(now)
        if not self.trusted or place > duration + LATE:
            return None
        return max(0.0, min(place, duration))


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
        self.clock = Clock()
        self.start = 0.0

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
        rate = getattr(info, "playback_rate", None)
        rate = float(rate) if rate and 0.1 <= rate <= 4 else 1.0
        position, duration, timed, self.start = 0.0, 0.0, True, 0.0
        said = reading(self.session)
        if said:
            place, length, updated, self.start = said
            now = time.monotonic()
            found = self.clock.read(key, place, length, updated, playing, rate, now, datetime.now(timezone.utc))
            position, duration, timed = found or 0.0, float(int(length)), found is not None
        else:
            now = time.monotonic()
        # Whole seconds, so a track counts as changed once a second. Lyrics use the exact start.
        return Track(self.last, props.title, props.artist, playing,
                     bool(controls.is_previous_enabled), bool(controls.is_next_enabled), self.art,
                     float(int(position)), duration, started=now - position / rate if timed else 0.0,
                     rate=rate, timed=timed, album=getattr(props, "album_title", "") or "",
                     exact=position)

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
            await wait(self.session.try_change_playback_position_async(
                int((value + self.start) * 10_000_000)))
            return
        call = {"previous": self.session.try_skip_previous_async,
                "toggle": self.session.try_toggle_play_pause_async,
                "next": self.session.try_skip_next_async}[name]
        await wait(call())


def moved(track, shown):
    """Tell if the time in a track shifted by more than reading jitter, such as by a short seek."""
    return bool(track and shown) and (abs(track.started - shown.started) > .15 or abs(track.exact - shown.exact) > .15)


class MediaWorker(QThread):
    """Polls twice a second and runs button commands as soon as they arrive."""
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
            if track and track.playing and PLAYER not in track.app.lower() and (track.title, track.artist) != web_song:
                if from_spotify_web(track.title, windows.window_titles()):
                    web_song = (track.title, track.artist)
            if track and (track.title, track.artist) == web_song:
                track = replace(track, site=PLAYER)
            if track != shown or moved(track, shown):
                shown = track
                self.changed.emit(track)
            try:
                request = self.commands.get(timeout=POLL)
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

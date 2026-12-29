import asyncio
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as Fake

from services.lastplayed import LastPlayed, search_link, use_spotify
from services.media import PLAYING, SETTLE, Reader, Track, from_spotify_web, pick

PAUSED = 5


async def done(value):
    return value


def session(app, title, status=PLAYING):
    info = Fake(playback_status=status, controls=Fake(is_previous_enabled=False, is_next_enabled=True))
    props = Fake(title=title, artist="Artist", thumbnail=title)
    calls = []
    return Fake(source_app_user_model_id=app, get_playback_info=lambda: info, calls=calls,
                try_get_media_properties_async=lambda: done(props),
                try_play_async=lambda: calls.append("play") or done(True),
                try_toggle_play_pause_async=lambda: calls.append("toggle") or done(True),
                try_skip_next_async=lambda: done(True),
                try_skip_previous_async=lambda: done(True))


class MediaTest(unittest.TestCase):
    def test_pick_prefers_playing_then_remembers_paused(self):
        self.assertEqual(pick([("a", False), ("b", True)], "a", "a"), 1)
        self.assertEqual(pick([("a", False), ("b", False)], "a", "b"), 1)
        self.assertIsNone(pick([], None, "a"))

    def test_snapshot_and_command_use_the_same_session(self):
        chosen = session("browser", "Song")
        manager = Fake(get_sessions=lambda: [session("player", "Other", 5), chosen],
                       get_current_session=lambda: chosen)
        reader = Reader(manager, art=lambda ref: done(ref.encode()))

        async def run():
            track = await reader.snapshot()
            await reader.command("toggle")
            return track

        track = asyncio.run(run())
        self.assertEqual((track.title, track.art, track.playing), ("Song", b"Song", True))
        self.assertEqual((track.can_previous, track.can_next), (False, True))
        self.assertEqual(chosen.calls, ["toggle"])

    def test_last_track_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "last.dat"
            scramble = lambda raw, decrypt=False: raw[::-1]
            LastPlayed(path, scramble).update(Track(
                "Spotify.exe", "Stay", "Justin Bieber", True, True, True, b"art", 72.0, 141.0))
            track = LastPlayed(path, scramble).load()
            self.assertEqual((track.title, track.position, track.art), ("Stay", 72.0, b"art"))
            self.assertEqual((track.playing, track.live), (False, False))
            self.assertEqual(search_link(track), "spotify:search:Stay%20Justin%20Bieber")
            LastPlayed(path, scramble).forget()
            self.assertIsNone(LastPlayed(path, scramble).load())

    def test_spotify_is_chosen_for_songs(self):
        song = Track("chrome", "Stay", "Justin Bieber", False, False, False, b"", 1.0, 141.0, False)
        self.assertTrue(use_spotify(song, True))
        self.assertFalse(use_spotify(song, False))
        self.assertFalse(use_spotify(replace(song, duration=3600.0), True))
        self.assertTrue(use_spotify(replace(song, app="Spotify.exe"), False))

    def test_spotify_web_player_is_recognised(self):
        self.assertTrue(from_spotify_web("Stay", ["Stay \u2022 Justin Bieber - Google Chrome"]))
        self.assertFalse(from_spotify_web("Stay", ["Stay - YouTube - Google Chrome"]))
        song = Track("chrome", "Stay", "Justin Bieber", False, False, False, b"", 1.0, 141.0, False, "spotify")
        self.assertEqual(search_link(song), "https://open.spotify.com/")

    def test_resume_starts_spotify_only(self):
        spotify, other = session("Spotify.exe", "A", PAUSED), session("chrome", "B", PAUSED)
        reader = Reader(Fake(get_sessions=lambda: [other, spotify]))
        self.assertTrue(asyncio.run(reader.resume(0, lambda: False)))
        self.assertEqual((spotify.calls, other.calls), (["play"], []))
        reader = Reader(Fake(get_sessions=lambda: [other]))
        self.assertFalse(asyncio.run(reader.resume(0, lambda: True)))
        self.assertTrue(asyncio.run(reader.resume(SETTLE, lambda: True)))

    @unittest.skipUnless(sys.platform == "win32", "Windows packages")
    def test_windows_packages_import(self):
        from winrt.runtime import ApartmentType, init_apartment  # noqa: F401
        from winrt.windows.media.control import (  # noqa: F401
            GlobalSystemMediaTransportControlsSessionManager)
        from winrt.windows.storage.streams import Buffer
        self.assertEqual(len(memoryview(Buffer(8))[:0]), 0)

    def test_notch_grows_into_a_player_and_opens(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication
        from ui.physics import clock
        from pacecrest import Pacecrest
        app = QApplication.instance() or QApplication([])
        if app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        pacecrest = Pacecrest()
        notch, sent = pacecrest.notch, []
        notch.send = lambda name, value=0.0: sent.append((name, value))
        clock.settle()
        idle = notch.w.value
        track = Track("browser", "A very long song title " * 4, "Artist", True, False, True, b"", 30.0, 120.0)
        notch.show_track(track)
        clock.settle()
        small = notch.compact
        self.assertGreater(notch.w.value, idle)
        self.assertTrue(small.isVisible())
        self.assertTrue(small.title.text().endswith("\u2026"))
        self.assertFalse(small.buttons["previous"].isEnabled())
        small.buttons["toggle"].click()
        small.buttons["next"].click()
        self.assertEqual(sent, [("toggle", 0.0), ("next", 0.0)])
        self.assertFalse(pacecrest.is_open)
        QTest.mouseClick(small, Qt.LeftButton, pos=QPoint(20, 20))
        self.assertTrue(pacecrest.is_open)  # Clicking the cover opens Pacecrest.
        clock.settle()
        self.assertTrue(pacecrest.isVisible())
        self.assertFalse(small.isVisible())
        pacecrest.home.player.seek.moved.emit(.5)
        self.assertEqual(sent[-1], ("seek", 60.0))
        notch.collapse()
        notch.show_track(None)  # The player closed: the track stays, ready to resume.
        clock.settle()
        self.assertFalse(notch.track.live)
        reopened = []
        notch.reopen = reopened.append
        small.buttons["toggle"].click()
        self.assertEqual(reopened[0].title, track.title)
        self.assertEqual(len(sent), 3)
        notch.forget()
        clock.settle()
        self.assertEqual(notch.w.value, idle)
        notch.close()


if __name__ == "__main__":
    unittest.main()

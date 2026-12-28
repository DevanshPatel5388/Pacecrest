import asyncio
import sys
import unittest
from types import SimpleNamespace as Fake

from media import PLAYING, Reader, pick


async def done(value):
    return value


def session(app, title, status=PLAYING):
    info = Fake(playback_status=status, controls=Fake(is_previous_enabled=False, is_next_enabled=True))
    props = Fake(title=title, artist="Artist", thumbnail=title)
    calls = []
    return Fake(source_app_user_model_id=app, get_playback_info=lambda: info, calls=calls,
                try_get_media_properties_async=lambda: done(props),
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

    @unittest.skipUnless(sys.platform == "win32", "Windows packages")
    def test_windows_packages_import(self):
        from winrt.runtime import ApartmentType, init_apartment  # noqa: F401
        from winrt.windows.media.control import (  # noqa: F401
            GlobalSystemMediaTransportControlsSessionManager)
        from winrt.windows.storage.streams import Buffer
        self.assertEqual(len(memoryview(Buffer(8))[:0]), 0)


if __name__ == "__main__":
    unittest.main()

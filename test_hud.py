"""The System HUD: which message shows first, what Windows tells, and what the closed notch does with it."""
import ctypes as c
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from services import hud, soundwatch, system
from services.media import Track
from ui.physics import clock

APP = QApplication.instance() or QApplication([])


class HudTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.hud = hud.Hud(clock=lambda: self.now)
        self.shown = []
        self.hud.show.connect(lambda note: self.shown.append(note.text if note else None))

    def tearDown(self):
        self.hud.timer.stop()

    def test_what_matters_more_goes_first(self):
        self.hud.post(hud.Note("message", "Copied"))
        self.hud.post(hud.volume(.4, False))                    # a key being pressed beats news
        self.hud.post(hud.Note("message", "Document ready"))    # which waits
        self.hud.post(hud.Note("power", "Battery low", "low", rank=hud.URGENT))
        self.hud.post(hud.volume(.5, False))                    # and so does the volume behind a warning
        self.assertEqual(self.shown, ["Copied", "Volume 40%", "Battery low"])
        self.assertEqual(self.hud.timer.interval(), hud.LONG)
        self.hud.expire()
        self.hud.expire()
        self.hud.expire()
        self.assertEqual(self.shown[3:], ["Volume 50%", "Document ready", None])

    def test_rapid_presses_move_one_bar(self):
        for step in range(1, 30):
            self.hud.post(hud.volume(step / 100, False))
        self.assertEqual(len(self.shown), 29)                  # never a gap between them
        self.assertNotIn(None, self.shown)
        self.assertTrue(self.hud.timer.isActive())
        self.assertEqual(self.hud.waiting, {})

    def test_news_that_waited_too_long_is_dropped(self):
        self.hud.post(hud.volume(.4, False))
        self.hud.post(hud.Note("message", "Copied"))
        self.now = hud.STALE + 1
        self.hud.expire()
        self.assertEqual(self.shown, ["Volume 40%", None])

    def test_progress_shows_when_nothing_else_does(self):
        work = hud.running("Converting 1 of 2", .5)
        self.hud.progress(work)
        self.hud.post(hud.lock("Caps Lock", True))
        self.hud.progress(hud.running("Converting 2 of 2", .75))
        self.hud.expire()
        self.hud.progress(None)
        self.assertEqual(self.shown, ["Converting 1 of 2 50%", "Caps Lock on", "Converting 2 of 2 75%", None])

    def test_settings(self):
        self.hud.configure(True, ["sound"], 4000)
        self.assertFalse(self.hud.post(hud.lock("Num Lock", True)))
        self.assertTrue(self.hud.post(hud.volume(1, False)))
        self.assertEqual(self.hud.timer.interval(), 4000)
        self.hud.configure(False, hud.KINDS, 2000)             # off: only Pacecrest's own words stay
        self.assertEqual(self.shown[-1], None)
        self.assertFalse(self.hud.post(hud.volume(.2, False)))
        self.hud.progress(hud.running("Converting"))
        self.assertTrue(self.hud.post(hud.Note("message", "Copied")))
        self.assertEqual(self.shown[-1], "Copied")

    def test_words(self):
        self.assertEqual((hud.volume(0, False).mark, hud.volume(.3, True).text), ("quieter", "Muted"))
        self.assertEqual(hud.microphone(True).text, "Microphone muted")
        self.assertEqual(hud.brightness(70).level, .7)
        self.assertEqual(hud.saver(True, None).text, "Battery saver on")


class SoundTest(unittest.TestCase):
    def test_windows_can_call_the_listener(self):
        heard = []
        listener = soundwatch.Listener(soundwatch.I_VOLUME_CALLBACK, [((c.c_void_p,), heard.append)])
        query = soundwatch.function_type(c.c_void_p, c.c_void_p)(listener.table[0])
        this, out = listener.address, c.c_void_p()
        wanted = soundwatch.guid(soundwatch.I_VOLUME_CALLBACK)
        self.assertEqual(query(this, c.addressof(wanted), c.addressof(out)), 0)
        self.assertEqual(out.value, this.value)
        other = soundwatch.guid("11111111-2222-3333-4444-555555555555")
        self.assertNotEqual(query(this, c.addressof(other), c.addressof(out)), 0)
        data = soundwatch.Volume(muted=1, level=.25)
        notify = soundwatch.function_type(c.c_void_p)(listener.table[3])
        self.assertEqual(notify(this, c.addressof(data)), 0)
        self.assertEqual(heard, [c.addressof(data)])

    def test_an_error_never_reaches_windows(self):
        listener = soundwatch.Listener(soundwatch.I_VOLUME_CALLBACK, [((), lambda: 1 / 0)])
        self.assertEqual(soundwatch.function_type()(listener.table[3])(listener.address), 0)

    def test_only_real_changes_are_told(self):
        watch = soundwatch.SoundWatch()
        volume, microphone = [], []
        watch.volume.connect(lambda level, muted: volume.append((round(level, 2), muted)))
        watch.microphone.connect(microphone.append)
        watch.seen = {soundwatch.RENDER: (40, False), soundwatch.CAPTURE: (80, False)}
        watch.take(soundwatch.RENDER, .40, False)       # Windows says so for each channel
        watch.take(soundwatch.RENDER, .42, False)
        watch.take(soundwatch.RENDER, .42, True)
        watch.take(soundwatch.CAPTURE, .5, False)       # a program setting the microphone level
        watch.take(soundwatch.CAPTURE, .5, True)
        self.assertEqual(volume, [(.42, False), (.42, True)])
        self.assertEqual(microphone, [True])

    def test_away_from_windows(self):
        if os.name != "nt":
            self.assertFalse(soundwatch.SoundWatch().start())


class SystemTest(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.keys = (False, True, False)
        self.watch = system.SystemWatch(locks=lambda: self.keys, clock=lambda: self.now)
        self.heard = []
        self.watch.brightness.connect(lambda value: self.heard.append(("brightness", value)))
        self.watch.saver.connect(lambda on: self.heard.append(("saver", on)))
        self.watch.lock.connect(lambda name, on: self.heard.append((name, on)))

    def tearDown(self):
        self.watch.timer.stop()

    def message(self, setting, value):
        """One power message as Windows sends it."""
        data = system.Setting((c.c_ubyte * 16)(*system.Guid.of(setting).bytes), 4,
                              (c.c_ubyte * 4)(*value.to_bytes(4, "little")))
        self.watch.take(system.SETTING, c.addressof(data))

    def test_brightness_and_saver(self):
        self.message(system.BRIGHTNESS, 60)             # where things stand, not a change
        self.message(system.SAVER, 0)
        self.message(system.SOURCE, 0)
        self.assertEqual(self.heard, [])
        self.message(system.BRIGHTNESS, 70)
        self.message(system.SOURCE, 1)                  # the charger is pulled: Windows dims by itself
        self.message(system.BRIGHTNESS, 40)
        self.now += system.SETTLE + 1
        self.message(system.BRIGHTNESS, 50)
        self.message(system.SAVER, 1)
        self.message(system.BRIGHTNESS, 20)             # and so does battery saver
        self.assertEqual(self.heard, [("brightness", 70), ("brightness", 50), ("saver", True)])

    def test_lock_keys(self):
        self.watch.watch_locks(True)
        self.keys = (True, True, False)
        self.watch.look()
        self.watch.take(system.RESUMED, 0)
        self.keys = (False, False, False)
        self.watch.look()                               # after sleep, only take stock
        self.assertEqual(self.heard, [("Caps Lock", True)])
        self.watch.watch_locks(False)
        self.assertFalse(self.watch.timer.isActive())


class NotchTest(unittest.TestCase):
    def setUp(self):
        if APP.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        from pacecrest import Pacecrest
        self.v = Pacecrest()
        self.notch = self.v.notch
        self.notch.show_track(None)
        clock.settle()

    def tearDown(self):
        APP.clipboard().clear()
        self.v.notch.close()
        self.v.deleteLater()

    def test_alone(self):
        notch = self.notch
        rest = notch.h.value
        notch.hud.post(hud.volume(.4, False))
        clock.settle()
        self.assertEqual(notch.face.shape(), notch.face.VOLUME)
        self.assertTrue(notch.face.pop.isVisibleTo(notch.face))
        self.assertFalse(notch.isActiveWindow())
        notch.hud.expire()
        clock.settle()
        self.assertEqual(notch.h.value, rest)

    def test_music_keeps_its_place(self):
        notch, face = self.notch, self.notch.face
        notch.show_track(Track("p", "Song", "Singer", True, True, True, b"", 1.0, 60.0))
        clock.settle()
        player, before = face.player.geometry(), face.shape()
        notch.hud.post(hud.volume(.6, False))
        clock.settle()
        self.assertEqual(face.shape()[:2], (before[0], before[1] + face.UNDER))
        self.assertEqual(face.player.geometry(), player)       # the buttons have not moved
        self.assertTrue(face.beside.isVisibleTo(face))
        self.assertEqual(face.player.artist.text(), "Singer")
        notch.hud.expire()
        clock.settle()
        self.assertEqual(face.shape(), before)
        self.assertFalse(face.beside.isVisibleTo(face))

    def test_a_timer_keeps_running(self):
        face = self.notch.face
        face.show_timer("Walk", 600, .5)
        self.notch.hud.post(hud.brightness(30))
        self.assertTrue(face.timer.isVisibleTo(face) and face.beside.isVisibleTo(face))
        self.notch.hud.expire()
        self.assertEqual(face.shape(), face.TIMER)

    def test_full_screen_and_the_open_notch(self):
        notch = self.notch
        notch.hud.full = lambda: True
        notch.hud.post(hud.volume(.4, False))
        self.assertIsNone(notch.face.shape())
        notch.say("Copied")                                    # Pacecrest's own words still show
        self.assertEqual(notch.face.shape(), notch.face.NOTE)
        notch.hud.full = lambda: False
        notch.expand(focus=False)
        notch.hud.post(hud.volume(.5, False))
        self.assertIsNone(notch.face.shape())
        notch.collapse()
        self.assertEqual(notch.face.shape(), notch.face.VOLUME)

    def test_settings_and_work_that_runs(self):
        v, page = self.v, self.v.options
        self.assertEqual(set(page.hud_kinds), set(hud.KINDS))
        page.hud_kinds["sound"].setChecked(False)
        self.assertFalse(v.notch.hud.post(hud.volume(.4, False)))
        page.hud_hold.setCurrentIndex(2)
        self.assertEqual(v.notch.hud.hold, 4000)
        v.follow_transfer("film.mp4", "Receiving", 25)
        self.assertEqual(v.notch.face.shape(), v.notch.face.RUNNING)
        self.assertEqual(v.notch.face.pop.text, "Receiving 25%")
        v.download("model", "AI model", 50)
        self.assertEqual(v.notch.face.pop.label, "AI model")
        v.download("model", "AI model", 100)
        self.assertEqual(v.notch.face.pop.label, "Receiving")
        v.follow_transfer("film.mp4", "Receiving", -1)
        self.assertIsNone(v.notch.face.shape())
        page.hud.setChecked(False)
        v.tell("Battery low", "low", 1)
        self.assertIsNone(v.notch.face.shape())


if __name__ == "__main__":
    unittest.main()

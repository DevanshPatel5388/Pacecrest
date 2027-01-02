import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from services.lyrics import Lyricist, Lyrics, Timing, choose, names, parse, versions
from services.maths import answer
from services.media import Clock, Track, moved, reading
from services.places import Places, find, forecast, sky

WORDS = "[ti:Made up]\n[00:10.00]Blue kettle on the sill\n[00:15.50][00:30.00]Hum a little louder\n[00:20.00]"


def song(at=0.0, playing=True, title="Kettle", started=None):
    return Track("player", title, "Nobody", playing, True, True, b"", at, 60.0, started=100.0 - at if started is None else started)


class LyricsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_lrc_is_read_in_order(self):
        self.assertEqual(parse(WORDS), ((10.0, "Blue kettle on the sill"), (15.5, "Hum a little louder"),
                                        (20.0, ""), (30.0, "Hum a little louder")))

    def test_video_titles_are_cleaned(self):
        self.assertEqual(names("Nobody - Kettle (Official Video)", "NobodyVEVO"), ("Kettle", "Nobody"))
        self.assertEqual(names("Kettle (Live)", "Nobody - Topic"), ("Kettle (Live)", "Nobody"))

    def test_the_right_recording_is_chosen(self):
        rows = [{"duration": 200, "syncedLyrics": "[00:01.00]Long"}, {"duration": 61, "syncedLyrics": "[00:01.00]Right"}]
        self.assertEqual(choose(rows, 60).lines, ((1.0, "Right"),))
        rows = [{"duration": 200, "syncedLyrics": "[00:01.00]Long", "plainLyrics": "One\nTwo"}]
        self.assertEqual(choose(rows, 60), Lyrics(((0.0, "One"), (0.0, "Two")), False))
        self.assertIsNone(choose([], 60))

    def test_nothing_is_asked_until_turned_on(self):
        asked, clock = [], [100.0]
        lyricist = Lyricist(look_up=lambda *key: asked.append(key), now=lambda: clock[0])
        lyricist.search = lambda key: asked.append(key)
        lyricist.show_track(song())
        self.assertEqual((asked, lyricist.state), ([], "off"))
        lyricist.set_enabled(True)
        self.assertEqual((asked, lyricist.state), ([("Kettle", "Nobody", 60)], "searching"))

    def test_lines_follow_the_song(self):
        clock, said = [100.0], []
        lyricist = Lyricist(now=lambda: clock[0])
        lyricist.search = lambda key: None
        lyricist.line.connect(said.append)
        lyricist.set_enabled(True)
        lyricist.show_track(song())
        lyricist.take(("Another", "Nobody", 60), None, True)
        self.assertEqual(lyricist.state, "searching")    # An answer for the previous song.
        lyricist.take(lyricist.key, Lyrics(parse(WORDS), True), True)
        self.assertEqual((lyricist.index, lyricist.text()), (-1, "\u266a"))
        clock[0] = 111.0
        lyricist.follow()
        self.assertEqual(lyricist.text(), "Blue kettle on the sill")
        lyricist.nudge(5)
        self.assertEqual(lyricist.text(), "Hum a little louder")
        lyricist.nudge(-5)
        lyricist.show_track(song(16.0, False))           # Paused: it stays on its line.
        clock[0] = 150.0
        lyricist.follow()
        self.assertEqual((lyricist.index, lyricist.singing(), lyricist.timer.isActive()), (1, False, False))
        self.assertEqual(said, [0, 1, 0, 1])

    def test_closed_notch_shows_the_line_and_pages_slide(self):
        from pacecrest import Pacecrest
        from ui.physics import clock
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        pacecrest = Pacecrest()
        notch, lyricist = pacecrest.notch, pacecrest.lyricist
        lyricist.search = lambda key: None
        pacecrest.find_lyrics.setChecked(True)
        now = lyricist.now()
        notch.show_track(song(12.0, started=now - 12))
        clock.settle()
        small = notch.h.value
        lyricist.take(lyricist.key, Lyrics(parse(WORDS), True), True)
        clock.settle()
        self.assertEqual(notch.face.strip.text, "Blue kettle on the sill")
        self.assertEqual(notch.h.value, small + notch.face.strip.TALL)
        notch.show_track(song(12.0, False))
        clock.settle()
        self.assertEqual(notch.h.value, small)
        self.assertEqual([pacecrest.tabs.way_to(name) for name in ("Lyrics", "Settings")], [1, 1])
        pacecrest.places.keep("clock", dict(name="Paris", lat=1.0, lon=1.0, zone="Europe/Paris"))
        pacecrest.places.homes = [dict(name="Paris", lat=1.0, lon=1.0, zone="Europe/Paris")]
        pacecrest.places.take(pacecrest.places.homes, [dict(now=3, code=61, days=[(date(2026, 12, 29), 3, 5, -1)] * 6)])
        from services.todo import Task
        todo = pacecrest.tasks.todo
        todo.put(Task("French", 120))
        todo.put(Task("Walk", 30))
        todo.check(todo.rows()[0][0], True)
        notch.expand()
        clock.settle()
        pacecrest.open_page("Today")     # Drawn while it slides in.
        clock.settle()
        self.assertFalse(pacecrest.today.grab().isNull())
        pacecrest.open_page("Projects")
        self.assertEqual(pacecrest.tabs.way_to("Home"), -1)
        pacecrest.tabs.step(1)
        self.assertEqual(pacecrest.tabs.name, "Settings")
        notch.close()

    def test_resting_pointer_opens_but_not_on_buttons_or_windows(self):
        from PySide6.QtCore import QPoint
        from pacecrest import Pacecrest
        from ui.notch import REST
        from ui.physics import clock
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt")
        pacecrest = Pacecrest()
        notch = pacecrest.notch
        notch.show_track(song())
        clock.settle()
        at = [notch.mapToGlobal(notch.shape_rect().center().toPoint())]
        class Cursor:
            pos = staticmethod(lambda: at[0])
        notch.cursor = lambda: Cursor
        notch.tuck.holding = lambda: False
        ticks = REST // notch.resting.interval() + 2
        button = notch.compact.buttons["toggle"]
        text, at[0] = at[0], button.mapToGlobal(QPoint(8, 8))
        for _ in range(ticks):
            notch.rest_on()
        self.assertFalse(notch.is_open)
        at[0], notch.tuck.covering = text, True
        for _ in range(ticks):
            notch.rest_on()
        self.assertFalse(notch.is_open)
        notch.tuck.covering = False
        for _ in range(ticks):
            notch.rest_on()
        self.assertTrue(notch.is_open)
        notch.collapse()
        self.assertFalse(notch.armed)    # Closed under the pointer: it must leave first.
        notch.close()


DAY = datetime(2027, 1, 1, tzinfo=timezone.utc)
scramble = lambda raw, decrypt=False: raw[::-1]


class Player:
    """A made-up player and one clock for both kinds of time, so nothing here waits."""

    def __init__(self, length=200.0):
        self.clock, self.time, self.length = Clock(), 0.0, length
        self.position, self.stamp = 0.0, DAY

    def report(self, position):
        self.position, self.stamp = position, DAY + timedelta(seconds=self.time)

    def read(self, after=0.5, playing=True, rate=1.0, song="a"):
        self.time += after
        return self.clock.read(song, self.position, self.length, self.stamp, playing, rate,
                               self.time, DAY + timedelta(seconds=self.time))

    def run(self, seconds, playing=True, rate=1.0):
        for _ in range(int(seconds * 2)):
            place = self.read(playing=playing, rate=rate)
        return place


class ClockTest(unittest.TestCase):
    def test_an_old_report_counts_the_time_since(self):
        player = Player()
        player.report(10.0)
        self.assertAlmostEqual(player.read(after=4), 14.0)
        self.assertAlmostEqual(player.run(20), 34.0)

    def test_a_resume_does_not_count_the_pause(self):
        player = Player()
        player.report(10.0)
        player.run(5)
        player.run(30, playing=False)     # The player never reports again.
        self.assertAlmostEqual(player.run(10), 25.0, delta=.5)

    def test_a_fresh_report_with_an_old_stamp_after_a_pause(self):
        player = Player()
        player.report(10.0)
        player.run(2)
        player.run(60, playing=False)
        player.position = 12.0            # The same stamp as before the pause, then a new place.
        player.stamp = DAY + timedelta(seconds=1)
        self.assertAlmostEqual(player.read(), 12.0, delta=.5)

    def test_seeks_both_ways_and_a_restart(self):
        player = Player()
        player.report(0.0)
        player.run(10)
        for target in (90.0, 15.0, 0.0):
            player.report(target)
            self.assertAlmostEqual(player.run(2), target + 2)

    def test_speed(self):
        player = Player()
        player.report(0.0)
        self.assertAlmostEqual(player.run(10, rate=1.5), 15.0, delta=.5)
        self.assertAlmostEqual(player.run(10), 25.0, delta=.5)

    def test_no_drift_over_a_long_play(self):
        player = Player(7200.0)
        player.report(0.0)
        self.assertAlmostEqual(player.run(3600), 3600.0, places=6)

    def test_sleep_is_not_playing_time(self):
        player = Player()
        player.report(20.0)
        player.run(5)
        self.assertAlmostEqual(player.read(after=3600), 25.0, delta=.5)

    def test_numbers_of_the_song_before_are_not_believed(self):
        player = Player()
        player.report(0.0)
        player.run(60)
        self.assertIsNone(player.read(song="b"))      # New title, old timeline.
        self.assertIsNone(player.read(song="b"))
        player.report(0.0)
        self.assertAlmostEqual(player.read(song="b"), 0.5)

    def test_a_timeline_that_arrives_just_before_its_title_is_kept(self):
        player = Player()
        player.report(0.0)
        player.run(30)
        player.report(0.0)
        player.read()                                 # Still the old title.
        self.assertAlmostEqual(player.read(song="b"), 1.0)   # A second since its stamp.

    def test_unknown_positions_are_not_guessed(self):
        player = Player(30.0)
        player.stamp = datetime(1601, 1, 1, tzinfo=timezone.utc)   # Never set.
        self.assertIsNone(player.read())
        player = Player(30.0)
        player.report(5.0)
        self.assertIsNone(player.read(after=100))                  # Far past the end.

    def test_the_timeline_may_start_above_zero(self):
        line = SimpleNamespace(position=timedelta(seconds=70), start_time=timedelta(seconds=60),
                               end_time=timedelta(seconds=260), last_updated_time=DAY)
        session = SimpleNamespace(get_timeline_properties=lambda: line)
        self.assertEqual(reading(session), (10.0, 200.0, DAY, 60.0))
        self.assertIsNone(reading(SimpleNamespace()))

    def test_a_short_seek_is_passed_on(self):
        track = song(10.0)
        self.assertTrue(moved(song(10.4), track))
        self.assertFalse(moved(song(10.05), track))
        self.assertFalse(moved(None, track))


def lyricist_at(clock, text=WORDS, track=None, **options):
    lyricist = Lyricist(now=lambda: clock[0], **options)
    lyricist.search = lambda key: None
    lyricist.set_enabled(True)
    lyricist.show_track(track or song())
    lyricist.take(lyricist.key, Lyrics(parse(text), True), True)
    return lyricist


class SyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_a_line_lights_when_it_is_sung_and_not_before(self):
        clock = [100.0]
        lyricist = lyricist_at(clock)
        for at, index in ((9.99, -1), (10.0, 0), (15.49, 0), (15.5, 1), (19.9, 1), (20.0, 2), (59.0, 3)):
            clock[0] = 100.0 + at
            lyricist.follow()
            self.assertEqual(lyricist.index, index, at)

    def test_offsets(self):
        line = "[00:10.00]One"
        self.assertEqual(parse("[offset:+500]\n" + line), ((9.5, "One"),))
        self.assertEqual(parse("[offset:-500]\n" + line), ((10.5, "One"),))
        self.assertEqual(parse("[offset: 20000]\n" + line), ((0.0, "One"),))
        self.assertEqual(parse("[offset:soon]\n" + line), ((10.0, "One"),))

    def test_odd_text_is_kept_small(self):
        self.assertEqual(parse("[00:01.00]A<00:01.20> B"), ((1.0, "A B"),))
        self.assertEqual(parse("[00:01.00]A\n[00:01.00]B"), ((1.0, "A"), (1.0, "B")))
        huge = parse("[00:01.00]" * 5000 + "x" * 1000)
        self.assertEqual((len(huge), len(huge[0][1])), (2000, 300))
        junk = [{"duration": "sixty", "syncedLyrics": 5, "plainLyrics": ["a"]}, {"duration": None}, 7, None]
        self.assertIsNone(choose(junk, 60, "Kettle"))

    def test_other_recordings_are_not_synced(self):
        row = lambda **more: dict({"trackName": "Kettle", "duration": 60, "syncedLyrics": "[00:01.00]A",
                                   "plainLyrics": "A"}, **more)
        self.assertTrue(choose([row()], 60, "Kettle").synced)
        for other in (row(duration=64), row(trackName="Kettle (Live)"), row(trackName="Kettle - Remix"),
                      row(albumName="Live at the Hall")):
            self.assertFalse(choose([other], 60, "Kettle").synced, other)
        self.assertIsNone(choose([row(trackName="Teapot")], 60, "Kettle"))
        self.assertTrue(choose([row(trackName="Kettle (Live)")], 60, "Kettle (Live)").synced)
        self.assertEqual(versions("Live and Let Die", ""), set())
        twins = [row(albumName="Hits", syncedLyrics="[00:01.00]Hits"), row(albumName="First", syncedLyrics="[00:01.00]First")]
        self.assertEqual(choose(twins, 60, "Kettle", "First").lines[0][1], "First")

    def test_the_position_is_not_guessed(self):
        clock = [130.0]
        lyricist = lyricist_at(clock, track=Track("player", "Kettle", "Nobody", True, True, True, b"", 0.0, 60.0,
                                                  timed=False, exact=0.0))
        self.assertEqual((lyricist.index, lyricist.singing(), lyricist.timer.isActive()), (-1, False, False))
        lyricist.show_track(song(16.0))
        clock[0] = 100.0
        lyricist.follow()
        self.assertEqual(lyricist.index, 1)

    def test_speed_and_fractions(self):
        clock = [110.0]
        fast = Track("player", "Kettle", "Nobody", True, True, True, b"", 0.0, 60.0, started=100.0, rate=2.0)
        lyricist = lyricist_at(clock, track=fast)
        self.assertEqual((lyricist.position(), lyricist.index), (20.0, 2))
        self.assertAlmostEqual(lyricist.timer.interval(), 5005, delta=2)
        lyricist.show_track(Track("player", "Kettle", "Nobody", False, True, True, b"", 15.0, 60.0, exact=15.5))
        self.assertEqual(lyricist.index, 1)

    def test_corrections_are_remembered_for_the_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "timing.dat"
            clock = [111.0]
            lyricist = lyricist_at(clock, timing=Timing(path, scramble))
            for _ in range(3):
                lyricist.nudge(.1)
            self.assertEqual(lyricist.shift, .3)
            saved = scramble(path.read_bytes())
            self.assertNotIn(b"Kettle", saved)
            self.assertNotIn(b"Blue", saved)
            again = lyricist_at(clock, timing=Timing(path, scramble))
            self.assertEqual(again.shift, .3)
            again.show_track(song(title="Teapot"))
            self.assertEqual(again.shift, 0.0)
            again.show_track(song())
            again.set_shift(0)
            self.assertFalse(path.exists())
            again.nudge(50)
            self.assertEqual(again.shift, 10.0)
            again.forget_timing()
            self.assertEqual((again.shift, path.exists()), (0.0, False))
            path.write_bytes(b"not a file of ours")
            self.assertEqual(Timing(path, scramble).shifts, {})

    def test_a_late_answer_for_another_song_is_dropped(self):
        clock = [100.0]
        lyricist = lyricist_at(clock)
        first = lyricist.key
        lyricist.show_track(song(title="Teapot"))
        lyricist.take(first, Lyrics(parse(WORDS), True), True)
        self.assertEqual((lyricist.state, lyricist.lyrics), ("searching", None))

    def test_the_page_and_the_closed_notch_agree(self):
        from ui.lyrics import LyricsPage
        clock = [100.0]
        lyricist = Lyricist(now=lambda: clock[0])
        lyricist.search = lambda key: None
        page = LyricsPage(lyricist)
        page.resize(760, 260)
        lyricist.set_enabled(True)
        lyricist.show_track(song())
        lyricist.take(lyricist.key, Lyrics(parse(WORDS), True), True)
        clock[0] = 116.0
        lyricist.follow()
        self.assertEqual((page.view.now, page.view.lines()[page.view.now][1]), (1, lyricist.text()))
        page.controls[0].click()
        self.assertEqual(page.value.text(), "0.1 s earlier")
        page.controls[1].click()
        page.controls[1].click()
        self.assertEqual(page.value.text(), "0.1 s later")
        page.reset.click()
        self.assertEqual((page.value.text(), page.reset.isEnabled()), ("0.0 s", False))
        lyricist.show_track(Track("player", "Kettle", "Nobody", True, True, True, b"", 0.0, 60.0, timed=False))
        self.assertEqual((page.view.synced(), page.view.now), (False, -1))
        self.assertTrue(page.controls[0].isHidden())
        self.assertIn("does not say", page.label.text())


class SumsTest(unittest.TestCase):
    def test_sums(self):
        for text, result in (("2+2", "4"), ("15% of 80", "12"), ("0.1+0.2", "0.3"), ("1,200 x 3", "3600"),
                             ("(4+6)\u00f74", "2.5"), ("2^10 =", "1024"), ("7 % 4", "3"), ("-3*2", "-6")):
            self.assertEqual(answer(text), result, text)
        for text in ("", "snip", "42", "1/0", "9^9^9", "__import__('os')", "2+", "max 2", "3x"):
            self.assertEqual(answer(text), "", text)


class PlacesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_city_and_forecast(self):
        asked = []
        row = {"name": "Toronto", "latitude": 43.7, "longitude": -79.4, "timezone": "America/Toronto"}
        broken = dict(row, timezone="Nowhere/Land")
        rows = find("toronto", lambda url: asked.append(url) or {"results": [broken, dict(row, admin1="Ontario", country="Canada")]})
        self.assertEqual([(city.name, city.where) for city in rows], [("Toronto", "Ontario, Canada")])
        city = rows[0].saved()
        self.assertEqual(city["zone"], "America/Toronto")
        self.assertEqual(find("nowhere", lambda url: {}), [])
        reply = {"current": {"temperature_2m": -2.6, "weather_code": 71},
                 "daily": {"time": ["2026-12-29"], "weather_code": [3], "temperature_2m_max": [0.4],
                           "temperature_2m_min": [-6.2]}}
        report = forecast([city], lambda url: asked.append(url) or reply)[0]
        self.assertEqual((report["now"], report["days"]), (-2.6, [(date(2026, 12, 29), 3, .4, -6.2)]))
        self.assertEqual(len(forecast([city, city], lambda url: asked.append(url) or [reply, reply])), 2)
        self.assertIn("latitude=43.7%2C43.7", asked[-1])
        with self.assertRaises(ValueError):
            forecast([city, city], lambda url: reply)
        self.assertIn("celsius", asked[-1])
        self.assertEqual(sky(71)[1], "Snow")

    def test_clocks(self):
        places, said = Places(), []
        places.failed.connect(said.append)
        city = dict(name="Paris", lat=1.0, lon=1.0, zone="Europe/Paris")
        places.keep("clock", city)
        places.keep("clock", dict(city))
        self.assertEqual((len(places.clocks), said), (1, ["Paris is already here"]))
        places.remove(city)
        self.assertEqual(places.clocks, [])


if __name__ == "__main__":
    unittest.main()

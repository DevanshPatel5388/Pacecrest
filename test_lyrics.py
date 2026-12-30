import os
import unittest
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from services.lyrics import Lyricist, Lyrics, choose, names, parse
from services.maths import answer
from services.media import Track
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

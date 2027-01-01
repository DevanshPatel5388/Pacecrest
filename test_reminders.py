"""Quick timers, calendar reminders, and messages over windows."""
import os
import unittest
from datetime import date, datetime, timedelta
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QPushButton

from services.agenda import Event, parse
from services.countdown import Countdown, asked, spell
from services.reminders import Reminders
from ui.physics import clock

MEETING = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//EN
BEGIN:VEVENT
UID:1
SUMMARY:Online
DTSTART:20261228T150000Z
DTEND:20261228T160000Z
DESCRIPTION:Join here: https://us02web.zoom.us/j/123?pwd=a.\\nSee https://example.com
END:VEVENT
BEGIN:VEVENT
UID:2
SUMMARY:Trick
DTSTART:20261228T170000Z
DTEND:20261228T180000Z
LOCATION:https://zoom.us.example.com/j/1 https://notzoom.us/j/1 http://zoom.us/j/1
END:VEVENT
END:VCALENDAR
"""


class RemindersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_words_for_a_timer(self):
        for text, want in (("10 min", (600, "")), ("timer 5", (300, "")), ("1h 30m pasta", (5400, "Pasta")),
                           ("tea 4 minutes", (240, "Tea")), ("set a timer for 90 seconds", (90, "")),
                           ("1.5 hours", (5400, ""))):
            self.assertEqual(asked(text), want, text)
        for text in ("", "timer", "10", "call mum", "the 10 min walk home", "timer 0", "30 hours", "5 miles", "15% of 80"):
            self.assertEqual(asked(text), None, text)
        self.assertEqual(spell(5430), "1 h 30 min 30 s")

    def test_countdown_follows_the_clock(self):
        now, ended = [100.0], []
        timer = Countdown(now=lambda: now[0])
        timer.finished.connect(lambda name, whole: ended.append((name, whole)))
        timer.start(60, "Tea")
        now[0] += 30
        timer.tick()
        self.assertEqual((timer.left(), timer.share(), ended), (30, .5, []))
        now[0] += 5000          # The PC was asleep.
        timer.tick()
        self.assertEqual((ended, timer.running, timer.timer.isActive()), ([("Tea", 60)], False, False))

    def test_meeting_links(self):
        links = [event.link for event in parse(MEETING.replace(b"\n", b"\r\n"), date(2026, 12, 28))]
        self.assertEqual(links, ["https://us02web.zoom.us/j/123?pwd=a", ""])

    def test_events_are_told_once(self):
        now, told = [datetime(2026, 12, 29, 9, 0)], []
        event = Event(datetime(2026, 12, 29, 9, 10), datetime(2026, 12, 29, 10), "Review")
        whole = Event(datetime(2026, 12, 29, 9, 4), datetime(2026, 12, 30), "Holiday", True)
        old = Event(datetime(2026, 12, 29, 8, 50), datetime(2026, 12, 29, 10), "Earlier")
        reminders = Reminders(SimpleNamespace(events=[event, whole, old]), now=lambda: now[0])
        reminders.due.connect(lambda found: told.append(found.title))
        for minute in (0, 4, 5, 6):
            now[0] = datetime(2026, 12, 29, 9, minute)
            reminders.look()
        self.assertEqual(told, ["Review"])
        reminders.at_start(event)
        now[0] = datetime(2026, 12, 29, 9, 9)
        reminders.look()
        self.assertEqual(told, ["Review"])
        now[0] = datetime(2026, 12, 29, 9, 10)
        reminders.look()
        reminders.look()
        self.assertEqual(told, ["Review", "Review"])

    def test_in_pacecrest(self):
        from pacecrest import Pacecrest
        pacecrest = Pacecrest()
        self.addCleanup(pacecrest.shut_down)
        notch, tasks, tuck = pacecrest.notch, pacecrest.tasks, pacecrest.notch.tuck
        row = pacecrest.look_up("tea 4 min")[0]
        self.assertEqual((row.head, row.name), ("Timer", "4 min \u2022 Tea"))
        row.act()
        self.assertEqual((notch.face.task, tasks.quick.running), ("Tea", True))
        pacecrest.look_up("stop timer")[0].act()
        self.assertEqual((notch.face.task, tasks.quick.running), ("", False))
        tasks.quick_is_up("Tea", 240)
        self.assertIn("Tea", tasks.bell.title.text())

        sites = []
        pacecrest.browse = lambda url: sites.append(url.toString()) or True
        start = datetime.now() + timedelta(minutes=4, seconds=50)
        tasks.event_soon(Event(start, start, "Review", link="https://meet.google.com/abc"))
        self.assertIn("in 5 min", tasks.bell.text.text())
        join = next(b for b in tasks.bell.findChildren(QPushButton) if b.text() == "Join the meeting")
        join.click()
        self.assertEqual((sites, tasks.bell.isVisible()), (["https://meet.google.com/abc"], False))

        # A window is under the notch. Only messages that matter bring it out, and only for a moment.
        tuck.covered, tuck.pointer, tuck.holding = lambda: True, lambda: QPoint(0, 400), lambda: False
        tuck.tick(10)
        self.assertTrue(notch.tucked)
        notch.say("Copied")
        self.assertTrue(notch.tucked)
        pacecrest.tell("Battery low", "low", 1)
        self.assertEqual((notch.tucked, notch.ghost, notch.face.popped), (False, True, True))
        tuck.tick(11)
        self.assertFalse(notch.tucked)
        tuck.tick(13)
        self.assertFalse(notch.tucked)      # A warning stays longer than ordinary news.
        tuck.tick(15)
        self.assertEqual((notch.tucked, notch.ghost), (True, False))
        pacecrest.options.over.setChecked(False)
        pacecrest.tell("Battery low", "low", 1)
        self.assertTrue(notch.tucked)
        pacecrest.options.over.setChecked(True)
        pacecrest.tell("Battery low", "low", 1)
        tuck.covered = lambda: False
        tuck.tick(16)           # The window went away while the message was there.
        self.assertEqual((notch.tucked, notch.ghost), (False, False))
        clock.settle()
        notch.close()


if __name__ == "__main__":
    unittest.main()

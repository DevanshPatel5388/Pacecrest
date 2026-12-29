import csv
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services.todo import LATE, MISSED, ON_TIME, PARTIAL, Task, Todo, spell, spell_time
from ui.physics import clock

scramble = lambda raw, decrypt=False: raw[::-1]


class Time:
    """A clock that moves only when told."""

    def __init__(self):
        self.at = datetime(2026, 12, 28, 17, 0)
        self.run = 1000.0
        self.locked = False

    def go(self, seconds):
        self.at += timedelta(seconds=seconds)
        self.run += seconds

    def make(self, path=None):
        return Todo(path, scramble, None, lambda: self.at, lambda: self.run, lambda: self.locked)

    def work(self, todo, seconds, step=10):
        for _ in range(int(seconds // step)):
            self.go(step)
            todo.tick()


class TodoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.time = Time()

    def test_timer_counts_and_checks_off(self):
        t, todo, ended = self.time, self.time.make(), []
        todo.finished.connect(ended.append)
        french, net = Task("French", 120, deadline="20:00"), Task("Networking", 60, auto=False)
        todo.put(french)
        todo.put(net)
        todo.start(french.id)
        t.work(todo, 600)
        self.assertEqual(todo.entry(french.id).spent, 600)
        todo.start(net.id)  # Only one timer runs at a time.
        t.work(todo, 3600)
        self.assertEqual(todo.entry(french.id).spent, 600)
        self.assertEqual((ended, todo.entry(net.id).done), ([net.id], ""))
        todo.start(french.id)
        t.work(todo, 6600)
        self.assertEqual(ended, [net.id, french.id])
        self.assertFalse(todo.running)
        self.assertEqual(todo.entry(french.id).status(t.at.date(), t.at.date()), ON_TIME)
        todo.more(french.id)  # Extra time never spoils a task that was done on time.
        t.work(todo, 900)
        entry = todo.entry(french.id)
        self.assertEqual((entry.spent, entry.goal), (8100, 7200))
        self.assertEqual(entry.status(t.at.date(), t.at.date()), ON_TIME)

    def test_time_away_does_not_count(self):
        t, todo, back = self.time, self.time.make(), []
        todo.away.connect(back.append)
        task = Task("AI", 60)
        todo.put(task)
        todo.start(task.id)
        t.work(todo, 60)
        t.go(3000)  # asleep
        todo.tick()
        self.assertEqual((todo.entry(task.id).spent, todo.running), (60, False))
        todo.tick()
        self.assertEqual(back, [task.id])
        todo.start(task.id)
        t.locked = True
        t.work(todo, 300)
        self.assertEqual((todo.entry(task.id).spent, len(back)), (70, 1))
        t.locked = False
        todo.tick()
        self.assertEqual(len(back), 2)

    def test_days_are_recorded_even_when_pacecrest_was_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sub" / "todo.dat"
            t = self.time  # A Monday.
            todo = t.make(path)
            daily, weekday, once = Task("French", 60), Task("Gym", 30, days=[0]), Task("Parcel", 10, [], once="2026-12-28")
            for task in (daily, weekday, once):
                todo.put(task)
            todo.check(daily.id)
            todo.start(weekday.id)
            t.work(todo, 300)
            todo.stop()
            t.go(3 * 86400)
            todo = t.make(path)
            self.assertEqual([e.name for _, e in todo.rows()], ["French"])
            data = todo.report(date(2026, 12, 28), date(2027, 1, 3))
            self.assertEqual((data["counts"][ON_TIME], data["counts"][PARTIAL], data["counts"][MISSED]), (1, 1, 3))
            self.assertEqual([state for _, _, state in data["days"]],
                             [MISSED, MISSED, MISSED, "open", "", "", ""])
            changed = Task("Le fran\u00e7ais", 90, id=daily.id)
            todo.put(changed)  # The past keeps the old name and goal.
            self.assertEqual(todo.days["2026-12-29"][daily.id].name, "French")
            self.assertEqual(todo.rows()[0][1].goal, 5400)
            todo.remove(daily.id)
            self.assertEqual(todo.rows(), [])
            self.assertIn(daily.id, todo.days["2026-12-29"])
            out = Path(folder) / "out.csv"
            todo.days["2026-12-29"][daily.id].name = "=1+1"
            todo.export(out, date(2026, 12, 28), date(2026, 12, 31))
            with out.open(encoding="utf-8-sig") as file:
                rows = list(csv.reader(file))
            self.assertEqual((len(rows), rows[4][1], rows[1][6]), (6, "'=1+1", ON_TIME))
            path.write_bytes(b"broken")
            self.assertEqual(t.make(path).tasks, [])
            self.assertEqual(len(list(path.parent.glob("*.unreadable-*"))), 1)

    def test_deadline_midnight_and_streak(self):
        t, todo = self.time, self.time.make()
        task = Task("Read", 30, deadline="18:00")
        todo.put(task)
        for ahead in (0, 86400, 86400):
            t.go(ahead)
            todo.roll()
            todo.check(task.id)
        self.assertEqual(todo.streak(task.id), 3)
        t.go(86400 + 7200)
        todo.roll()
        self.assertEqual(todo.streak(task.id), 3)  # Today is still open.
        todo.check(task.id)
        self.assertEqual(todo.entry(task.id).status(todo.day, todo.day), LATE)
        t.go(86400 - 7200 + 6 * 3600 + 3500)  # 23:58
        todo.roll()
        day = todo.day
        todo.start(task.id)
        t.work(todo, 300)
        todo.roll()
        self.assertEqual(todo.day, day)  # A running timer stays on its day.
        todo.pause()
        todo.roll()
        self.assertEqual(todo.day, day + timedelta(1))
        self.assertEqual(todo.entry(task.id).spent, 0)
        self.assertEqual((spell(4800), spell(7200), spell_time("20:00"), spell_time("00:30")),
                         ("1 h 20 min", "2 h", "8:00 PM", "12:30 AM"))

    def test_widget_editor_reports_and_notch(self):
        from pacecrest import Pacecrest
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        pacecrest = Pacecrest()
        tasks, notch = pacecrest.tasks, pacecrest.notch
        todo, widget = tasks.todo, tasks.widget
        idle = notch.w.value
        tasks.set_shown(True)
        tasks.add()
        tasks.editor.save()
        self.assertTrue(tasks.editor.isVisible())  # A task needs a name.
        QTest.keyClicks(tasks.editor.name, "French")
        tasks.editor.lengths.button(0).click()
        QTest.keyClicks(tasks.editor.custom, "45")
        tasks.editor.save()
        self.assertFalse(tasks.editor.isVisible())
        key, entry = todo.rows()[0]
        self.assertEqual((entry.name, entry.goal), ("French", 2700))
        clock.settle()
        low = widget.h.value
        widget.large.rows[key].play.click()
        clock.settle()
        self.assertGreater(widget.h.value, low)  # The running task shows a large clock.
        self.assertGreater(notch.w.value, idle)
        self.assertEqual(notch.face.timer.time.text(), "45:00")
        widget.set_size("small")
        clock.settle()
        self.assertEqual((widget.w.value, widget.small.isVisible()), (212, True))
        todo.entry(key).spent = 2699.99
        todo.last -= 5
        todo.tick()
        self.assertTrue(todo.entry(key).done and tasks.alert.isVisible())
        clock.settle()
        notch.say("")          # The short "Task done" message.
        clock.settle()
        self.assertEqual(notch.w.value, idle)
        tasks.reports.open()
        clock.settle()
        self.assertFalse(tasks.reports.grab().isNull())
        tasks.edit(key)
        tasks.editor.delete.click()
        self.assertTrue(todo.tasks)
        tasks.editor.delete.click()
        self.assertFalse(todo.tasks)
        tasks.stop()
        notch.close()

    def test_notch_tucks_and_returns(self):
        from pacecrest import Pacecrest
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        pacecrest = Pacecrest()
        notch, tuck = pacecrest.notch, pacecrest.notch.tuck
        under, spot = [True], [QPoint(0, 400)]
        tuck.covered, tuck.pointer, tuck.holding = lambda: under[0], lambda: spot[0], lambda: False
        now = [10.0]

        def run(seconds):
            for _ in range(round(seconds / .05)):
                now[0] += .05
                tuck.tick(now[0])
            clock.settle()

        run(.1)
        self.assertTrue(notch.tucked)
        self.assertEqual(notch.h.value, 5)
        line = QPoint(notch.home.x(), notch.home.y() + 2)
        spot[0] = line
        run(.2)
        self.assertTrue(notch.tucked)  # A quick pass is not enough.
        run(.5)
        self.assertFalse(notch.tucked)
        run(2)
        self.assertFalse(notch.tucked)  # It stays while the pointer is on it.
        spot[0] = QPoint(0, 400)
        run(.8)
        self.assertTrue(notch.tucked)
        notch.expand()
        clock.settle()
        self.assertTrue(pacecrest.is_open and not notch.tucked)
        notch.collapse()
        run(1)
        self.assertTrue(notch.tucked)
        under[0] = False
        run(.5)
        self.assertFalse(notch.tucked)
        under[0] = True
        run(.5)
        pacecrest.tuck.setChecked(False)
        run(.5)
        self.assertFalse(notch.tucked)
        QTest.mouseClick(notch, Qt.LeftButton, pos=QPoint(notch.width() // 2, 10))
        self.assertTrue(pacecrest.is_open)
        pacecrest.tasks.stop()
        notch.close()


if __name__ == "__main__":
    unittest.main()

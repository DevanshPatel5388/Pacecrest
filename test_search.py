import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QListWidget

from history import Clip
from services.finder import Row, find
from services.media import Track
from services.todo import Task
from ui.physics import clock


def row(head, name, words=""):
    return Row(head, name, "", "", "", None, words)


class FinderTest(unittest.TestCase):
    def test_best_kind_first_and_kinds_together(self):
        rows = [row("Clips", "a round trip"), row("Clips", "strip"), row("Sites", "Trip planner"), row("Sites", "Mail", "trip.example")]
        self.assertEqual([r.name for r in find(rows, "TRIP")], ["Trip planner", "Mail", "a round trip", "strip"])
        self.assertEqual([r.name for r in find(rows, "planner tr")], ["Trip planner"])
        self.assertEqual(find(rows, "zebra"), [])
        self.assertEqual(len(find([row("Clips", f"trip {i}") for i in range(9)], "trip")), 3)


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("Needs offscreen Qt to leave the real clipboard alone")

    def setUp(self):
        from pacecrest import Pacecrest
        self.v = Pacecrest()
        self.v.notch.show_track(None)

    def tearDown(self):
        self.app.clipboard().clear()        # Offscreen Qt cannot free copied data after Python has ended.
        self.v.notch.close()
        self.v.deleteLater()
        self.app.processEvents()

    def names(self):
        return [r.name for r in self.v.finder.results.rows]

    def test_search_opens_narrow_and_closes_again(self):
        v = self.v
        v.open_search()
        clock.settle()
        self.assertEqual((v.tabs.name, v.notch.w.value, v.head.isVisible()), ("Search", min(640, v.notch.limits.width() - 24), False))
        v.setFocus()
        v.notch.settle(v)       # The end of the opening animation must leave the cursor in the box.
        if v.notch.isActiveWindow():
            self.assertTrue(v.finder.box.hasFocus())
        QTest.keyClick(v.finder.box, Qt.Key_Tab)
        clock.settle()
        self.assertEqual((v.tabs.name, v.head.isVisible()), ("Home", True))
        v.open_search()
        v.open_search()
        clock.settle()
        self.assertFalse(v.is_open)
        v.notch.expand()
        self.assertEqual(v.tabs.name, "Home")   # A click never opens on the search.

    def test_search_finds_and_does(self):
        v = self.v
        v.history.add(Clip("Bring the trip tickets", "Bring the trip tickets", 22))
        v.tabs.page("Snippets").findChild(QListWidget).addItem("Office address")
        v.projects.create("Trip planning", [])
        v.tasks.todo.put(Task("Practise", 30))
        v.open_search()
        box = v.finder.box
        box.setText("trip")
        self.assertEqual(self.names(), ["Trip planning", "Bring the trip tickets", "trip"])
        QTest.keyClick(box, Qt.Key_Down)
        QTest.keyClick(box, Qt.Key_Return)
        self.assertEqual(v.cb.text(), "Bring the trip tickets")
        self.assertFalse(v.is_open)
        v.open_search()
        self.assertEqual(box.text(), "")
        box.setText("15% of 80")
        self.assertEqual(self.names()[0], "12")
        QTest.keyClick(box, Qt.Key_Return)
        self.assertEqual(v.cb.text(), "12")
        v.open_search()
        box.setText("practise")
        QTest.keyClick(box, Qt.Key_Return)
        self.assertTrue(v.tasks.todo.running)
        v.tasks.todo.pause()
        v.open_search()
        box.setText("snippets")
        QTest.keyClick(box, Qt.Key_Return)
        self.assertEqual(v.tabs.name, "Snippets")
        self.assertTrue(v.bar.tabs["More"].isChecked())

    def test_pins_order_and_memory(self):
        v, kept = self.v, []
        v.notch.expand()
        v.open_page("Projects")
        clock.settle()
        v.keep_tabs = kept.append
        v.set_pin("Projects", True)
        clock.settle()
        self.assertEqual(kept[-1], ["Home", "Today", "Ask", "Clipboard", "Shelf", "Projects"])
        self.assertTrue(v.bar.tabs["Projects"].isChecked())
        tab = v.bar.tabs["Projects"]
        QTest.mousePress(tab, Qt.LeftButton, pos=QPoint(10, 10))
        QTest.mouseMove(tab, QPoint(-30, 10))
        v.bar.drag(tab, 0)
        QTest.mouseRelease(tab, Qt.LeftButton, pos=QPoint(10, 10))
        clock.settle()
        self.assertEqual(kept[-1][0], "Projects")
        self.assertEqual(v.tabs.order[:2], ["Projects", "Home"])
        v.restore_tabs('["Shelf", "Nonsense", "Tools", "Shelf", 3]')
        self.assertEqual(v.bar.names, ["Shelf", "Tools", "Home", "Today", "Ask", "Clipboard", "More"])
        v.restore_tabs("broken")
        for name in ("Snippets", "Projects", "Reports"):
            v.set_pin(name, True)
            self.assertLessEqual(v.bar.width() + v.door.width() + 46, 812)  # Every tab still fits.
        v.set_pin("Reports", False)
        self.assertEqual({t.text() for t in v.bar.findChildren(type(tab)) if t.isVisibleTo(v.bar)}, set(v.bar.names))

    def test_tabs_fit_with_wide_letters(self):
        from unittest.mock import patch
        import ui.tabs
        from ui.elements import font
        for scale in (1.12, 1.6, 2.5):
            with patch.object(ui.tabs, "font", lambda size, weight=400: font(round(size * scale), weight)):
                self.v.set_tabs(["Snippets", "Projects", "Tools", "Reports"])
                self.assertFalse(self.v.bar.grab().isNull())
            self.assertLessEqual(self.v.bar.width() + self.v.door.width() + 46, 812, scale)

    def test_short_messages(self):
        v = self.v
        notch = v.notch
        clock.settle()
        rest = notch.h.value
        notch.say("Copied")
        clock.settle()
        self.assertTrue(notch.face.pop.isVisible())
        self.assertGreater(notch.h.value, rest)
        notch.say("")
        clock.settle()
        self.assertEqual(notch.h.value, rest)
        notch.show_track(Track("p", "Song", "Singer", True, True, True, b"", 1.0, 60.0))
        clock.settle()
        shape = notch.face.shape()
        notch.say("Volume 40%", .4)     # The buttons must stay under the pointer.
        self.assertEqual(notch.face.shape(), shape)
        self.assertEqual(notch.compact.artist.text(), "Volume 40%")
        self.assertTrue(notch.compact.bars.isVisibleTo(notch.compact))
        notch.say("")
        self.assertEqual(notch.compact.artist.text(), "Singer")
        said = []
        notch.say = said.append
        v.tasks.todo.put(Task("Walk", 30))
        v.tasks.todo.check(v.tasks.todo.rows()[0][0], True)
        self.assertEqual(said, ["Task done"])


if __name__ == "__main__":
    unittest.main()

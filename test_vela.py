import os
import unittest
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from history import History, Clip
from ui.physics import clock
from vela import Vela, STYLE


class Tests(unittest.TestCase):
    def test_limits(self):
        h = History(2, 8)
        h.add(Clip("a", "a", 4))
        h.toggle(h.items[0])
        h.enqueue()
        self.assertFalse(h.add(Clip("huge", "", 9)))
        h.add(Clip("b", "b", 6))
        self.assertFalse(h.queue)
        self.assertEqual(len(h.items), 1)

    @unittest.skipIf(os.name == "nt", "Avoid changing real Windows clipboard")
    def test_ui(self):
        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(STYLE)
        v = Vela()
        clock.reduced = True
        self.addCleanup(setattr, clock, "reduced", False)
        v.notch.click()
        v.open_page("Clipboard")
        app.processEvents()
        self.assertTrue(v.isVisible())
        v.cb.setText("ignored")
        self.assertFalse(v.history.items)
        v.capture.click()
        for color in ["red", "blue", "green"]:
            im = QImage(240, 150, QImage.Format_RGB32)
            im.fill(QColor(color))
            v.cb.setImage(im)
        app.processEvents()
        self.assertEqual(v.cards.count(), 3)
        for i in [1, 0, 2]:
            pos = v.cards.visualItemRect(v.cards.item(i)).center()
            QTest.mouseClick(v.cards.viewport(), Qt.LeftButton, Qt.ControlModifier, pos=pos)
        self.assertEqual(len(v.history.selected), 3)
        v.enqueue.click()
        v.cb.setText("new copy")
        for color in ["blue", "green", "red"]:
            v.notch.click()
            self.assertTrue(v.is_open)
            v.next.click()
            self.assertFalse(v.is_open)
            self.assertEqual(v.cb.image().pixelColor(0, 0), QColor(color))
        self.assertEqual(len(v.history.items), 4)
        v.search.setText("new")
        self.assertEqual(v.cards.count(), 1)
        v.clear()
        self.assertFalse(v.history.items)
        v.cb.clear()
        v.notch.close()
        v.close()


if __name__ == "__main__":
    unittest.main()

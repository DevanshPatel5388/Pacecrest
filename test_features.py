import os
import unittest
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QMimeData, QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from ui.physics import clock
from pacecrest import Pacecrest, style


class Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(style())

    def setUp(self):
        self.v = Pacecrest()
        self.v.notch.click()
        clock.settle()

    def tearDown(self):
        self.v.notch.close()
        self.v.deleteLater()
        self.app.processEvents()

    def test_glass(self):
        v = self.v
        top = QApplication.primaryScreen().availableGeometry().top()
        self.assertEqual(v.notch.y(), top)
        for name in list(v.tabs.items):
            v.open_page(name)
            clock.settle()
            self.assertAlmostEqual(v.notch.h.value, v.open_height(), delta=1)
            self.assertTrue(v.tabs.page(name).isVisible())
            self.assertFalse(v.notch.grab().isNull())
        v.set_alpha(180)
        v.set_theme(2)
        self.assertEqual(v.glass.alpha, 180)
        QTest.keyClick(v.notch, Qt.Key_Escape)
        clock.settle()
        self.assertFalse(v.is_open)
        self.assertFalse(v.isVisible())
        self.assertLess(v.notch.width(), 260)  # At rest the window covers only the notch.

    def test_shelf(self):
        shelf = self.v.shelf
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile('/demo.png'), QUrl('https://example.org')])
        shelf.collect(data)
        shelf.collect(data)
        self.assertEqual(shelf.count(), 1)
        shelf.selectAll()
        self.assertEqual(shelf.payload().urls(), data.urls()[:1])

    def test_pins(self):
        from history import Clip
        v = self.v
        v.options.hello.setChecked(False)          # On Windows it is asked first, and answers later.
        item = Clip("demo", "demo", 4)
        v.history.add(item)
        v.history.toggle(item)
        v.pin()
        v.kind.setCurrentText("Pinned")
        self.assertEqual(v.cards.count(), 1)
        v.clear()
        self.assertEqual(v.history.items, [item])   # Clearing keeps what is pinned.
        v.history.toggle(item)
        v.pin()
        v.clear()
        self.assertFalse(v.pins or v.history.items)
        v.undo_clear()
        self.assertEqual(v.history.items, [item])

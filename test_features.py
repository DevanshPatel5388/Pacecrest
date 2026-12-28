import os
import unittest
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QMimeData, QUrl, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from vela import Vela, STYLE
from utilities import Shelf


class Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        self.v = Vela()
        self.v.star.click()

    def tearDown(self):
        self.v.hide()
        self.v.star.close()
        self.v.deleteLater()
        self.app.processEvents()

    def test_glass(self):
        v = self.v
        QTest.qWait(250)
        self.assertEqual(v.y(), QApplication.primaryScreen().availableGeometry().top()+38)
        for i in range(5):
            v.tabs.setCurrentIndex(i)
            QTest.qWait(180)
            self.assertFalse(v.grab().isNull())
        v.set_alpha(180)
        v.set_theme(2)
        self.assertEqual(v.glass.alpha, 180)
        QTest.keyClick(v, Qt.Key_Escape)
        QTest.qWait(180)
        self.assertFalse(v.isVisible())

    def test_shelf(self):
        shelf = self.v.findChild(Shelf)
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
        item = Clip("demo", "demo", 4)
        v.history.add(item)
        v.history.toggle(item)
        v.pin()
        v.kind.setCurrentText("Pinned")
        self.assertEqual(v.cards.count(), 1)
        v.clear()
        self.assertFalse(v.pins)

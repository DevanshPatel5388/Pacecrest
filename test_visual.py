import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from PySide6.QtCore import Qt, QPoint, QRect
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from glass import acrylic, reveal
from capture import Region


class Visual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_annotation(self):
        panel = QWidget()
        panel.star = QWidget()
        saved = []
        panel.save_capture = saved.append
        from unittest.mock import patch
        with patch("capture.QTimer"):
            r = Region(panel)
        r.resize(800, 500)
        r.source = QPixmap(1600, 1000)
        r.source.fill(Qt.white)
        r.crop = QRect(100,100,300,200)
        for key in (Qt.Key_1, Qt.Key_3, Qt.Key_2, Qt.Key_4):
            QTest.keyClick(r,key)
            QTest.mousePress(r, Qt.LeftButton, pos=QPoint(120,120))
            QTest.mouseRelease(r, Qt.LeftButton, pos=QPoint(180,180))
        self.assertEqual([m[0] for m in r.marks], ["Redact","Highlight","Arrow","Box"])
        QTest.keyClick(r, Qt.Key_Z, Qt.ControlModifier)
        self.assertEqual(len(r.marks), 3)
        r.copy()
        self.assertEqual(saved[0].width(), 600)
        self.assertEqual(saved[0].pixelColor(100,100).name(), "#000000")
        self.assertEqual(saved[0].pixelColor(300,200).name(), "#ffffff")
        panel.star.close()

    def test_spring(self):
        w = QWidget()
        self.assertFalse(acrylic(w, True))
        reveal(w, QPoint(), QPoint(0,100), 230)
        self.assertGreater(w.motion.animationAt(0).easingCurve().valueForProgress(.3), 1)
        reveal(w, w.pos(), QPoint(0,25), 0)
        self.assertEqual(w.y(), 25)

import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from PySide6.QtCore import Qt, QPoint, QRect, QRectF
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtTest import QTest
from capture import Region
from ui.elements import QUIET
from ui.material import LENS, Glass, notch_path
from ui.physics import PRESS, SHAPE, Spring, Value, clock, friction, rubber


class Visual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_annotation(self):
        panel = QWidget()
        panel.notch = QWidget()
        panel.notch.collapse = lambda give_back: None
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
        panel.notch.close()

    def test_spring_is_the_same_at_any_frame_rate(self):
        for spring in (SHAPE, Spring.of(.3), Spring(100, 40)):
            slow = spring.step(-1.0, 0.0, 1.0, .2)
            offset, speed = -1.0, 0.0
            for _ in range(48):
                offset, speed = spring.step(offset, speed, 1.0, .2 / 48)
            self.assertAlmostEqual(slow[0], offset, places=6)
            self.assertAlmostEqual(slow[1], speed, places=5)

    def test_spring_overshoots_keeps_speed_and_feels_mass(self):
        class Owner(QWidget):
            def on_frame(self):
                pass
        owner = Owner()
        light, heavy = Value(owner, 0, PRESS), Value(owner, 0, PRESS, mass=4)
        light.to(1)
        heavy.to(1)
        peak = 0
        clock.advance(.05)
        self.assertGreater(light.value, heavy.value)
        speed = light.speed
        light.to(0)
        self.assertEqual(light.speed, speed)
        light.to(1)
        for _ in range(200):
            clock.advance(1 / 120)
            peak = max(peak, light.value)
        self.assertGreater(peak, 1)
        self.assertEqual(light.value, 1)

    def test_friction_and_rubber(self):
        far, left = friction(1000, .1)
        self.assertLess(left, 1000)
        self.assertGreater(far, 0)
        self.assertLess(rubber(50, 60), 50)
        self.assertLess(rubber(1e6, 60), 60)
        self.assertLess(rubber(-50, 60), 0)

    def test_glass_bends_light_and_stays_readable(self):
        self.assertGreater(LENS[0][1], LENS[-1][1])  # Snell: the rim bends most.
        self.assertGreater(LENS[0][2], LENS[-1][2])  # Fresnel: the rim reflects most.
        glass = Glass()
        white = QImage(900, 500, QImage.Format_RGB32)
        white.fill(Qt.white)
        glass.alpha = 175
        glass.see(white, QRect(0, 0, 900, 500))
        out = QImage(900, 500, QImage.Format_ARGB32_Premultiplied)
        out.fill(Qt.transparent)
        p = QPainter(out)
        glass.paint(p, QRectF(20, 0, 860, 400), 32, 10, 1.0, QPoint())
        p.end()
        for y in (80, 200, 340):
            level = out.pixelColor(450, y).lightnessF()
            linear = ((level + .055) / 1.055) ** 2.4
            quiet = QColor(QUIET).lightnessF()
            quiet = ((quiet + .055) / 1.055) ** 2.4
            self.assertGreater((quiet + .05) / (linear + .05), 4.5)
        self.assertEqual(out.pixelColor(450, 480).alpha(), 0)
        self.assertTrue(notch_path(QRectF(0, 0, 200, 40), 14, 10).contains(QRectF(20, 2, 150, 20)))

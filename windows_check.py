"""Run Vela on a real Windows desktop, walk through it and save screen pictures.

For the build server only: it changes the clipboard. Exits with an error if a step fails.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

import windows
from services import volume
from services.media import Track
from ui.style import STYLE
from vela import Vela

OUT = Path("pictures")


class Wall(QWidget):
    """A colourful window to see through the glass, with a box to paste into."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint)
        self.box = QLineEdit(self)
        self.box.setGeometry(40, 640, 400, 34)

    def paintEvent(self, event):
        p = QPainter(self)
        sky = QLinearGradient(0, 0, 0, self.height())
        for at, color in ((0, "#4aa3df"), (.5, "#f2c6a0"), (.7, "#d9825b"), (1, "#6b2f1f")):
            sky.setColorAt(at, QColor(color))
        p.fillRect(self.rect(), sky)
        for i, color in enumerate(("#e8453c", "#2f7fd0", "#f5b70a", "#22a565", "#b13c9c")):
            p.fillRect(QRect(120 + i * 190, 90 + 60 * (i % 3), 130, 150), QColor(color))


def main():
    OUT.mkdir(exist_ok=True)
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    screen = app.primaryScreen()
    print("screen", screen.size().toTuple(), "scale", screen.devicePixelRatio(), "platform", app.platformName())
    wall = Wall()
    wall.setGeometry(screen.geometry())
    wall.show()
    wall.activateWindow()
    wall.box.setFocus()
    QTest.qWait(500)
    vela = Vela()
    notch = vela.notch
    failed = []

    def check(name, good):
        print("ok  " if good else "FAIL", name)
        if not good:
            failed.append(name)

    def shoot(name):
        app.processEvents()
        QTest.qWait(80)
        screen.grabWindow(0).save(str(OUT / f"{name}.png"))

    QTest.qWait(400)
    shoot("1-resting")

    def pixel(x, y):
        """Screen colour at a point measured from the top centre."""
        area = screen.geometry()
        return screen.grabWindow(0, area.center().x() + x, y, 1, 1).toImage().pixelColor(0, 0)

    def owner(x, y):
        """Whether a click at that point would reach the notch."""
        point = windows.w.POINT(screen.geometry().center().x() + x, y)
        windows.user.WindowFromPoint.restype = windows.w.HWND
        return windows.user.WindowFromPoint(point) == int(notch.winId())

    check("resting notch is solid black", pixel(0, 4).lightness() < 8)
    check("desktop shows beside it", pixel(110, 24).lightness() > 60)
    check("clicks beside it pass through", owner(0, 10) and not owner(106, 28))
    print("status:", vela.status.text())
    corner = notch.mapToGlobal(QPoint(2, notch.height() - 2))
    check("resting window covers little", notch.width() < 260)
    cover = QImage(300, 300, QImage.Format_RGB32)
    cover.fill(QColor("#7b2ff7"))
    from PySide6.QtCore import QBuffer, QIODevice
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    cover.save(data, "PNG")
    vela.set_player(False)
    notch.show_track(Track("Spotify", "Sample song", "Sample artist", True, True, True, bytes(data.data()), 72, 141))
    QTest.qWait(900)
    shoot("2-playing")
    art = pixel(-215 + 14 + 17, 25)
    check("cover art shows on the closed notch", art.blue() > 150 and art.red() > 70)

    before = windows.foreground()
    began = time.perf_counter()
    frames = []
    original = notch.on_frame
    notch.on_frame = lambda: (frames.append(time.perf_counter()), original())
    notch.expand()
    print("open call ms", round((time.perf_counter() - began) * 1000))
    for i in range(3):
        QTest.qWait(60)
        screen.grabWindow(0).save(str(OUT / f"3-opening-{i}.png"))
    QTest.qWait(1000)
    notch.on_frame = original
    gaps = sorted(b - a for a, b in zip(frames, frames[1:]))
    if gaps:
        print("frame gap ms, middle", round(gaps[len(gaps) // 2] * 1000, 1), "frames", len(frames))
    check("glass saw the desktop", vela.glass.backdrop is not None and vela.glass.light > .1)
    check("content is live", vela.isVisible())
    check("notch has the keyboard", notch.isActiveWindow())
    shoot("4-home")
    low = pixel(0, 224)
    print("glass colour", low.name(), "desktop there was", wall.grab().toImage().pixelColor(512, 224).name())
    check("glass is see-through, not solid", 12 < low.lightness() < 120)
    check("shadow falls below", pixel(0, 240).lightness() < wall.grab().toImage().pixelColor(512, 240).lightness())
    check("top edge is black", pixel(0, 0).lightness() < 12)
    print("volume", volume.level())
    vela.capture.setChecked(True)
    for text in ("First sample note", "https://example.com/a-page", "Second sample note"):
        app.clipboard().setText(text)
        QTest.qWait(120)
    app.clipboard().setImage(cover)
    QTest.qWait(200)
    check("clipboard capture", len(vela.history.items) == 4)
    for name in list(vela.tabs.items)[1:]:
        vela.open_page(name)
        QTest.qWait(800)
        shoot(f"5-{name.lower()}")
        check(f"{name} page", vela.tabs.page(name).isVisible())
    vela.capture.setChecked(False)

    vela.write("pasted text")
    QTest.qWait(900)
    check("copying closes the notch", not vela.is_open)
    check("keyboard returns to the last window", windows.foreground() == before)
    shoot("6-closed")

    notch.expand()
    QTest.qWait(700)
    notch.set_live(True)
    QTest.qWait(900)
    picture = screen.grabWindow(0, 0, 0, 900, 200).toImage()
    print("live glass running:", notch.scenery.isActive(), "corner", corner.toTuple(), picture.size().toTuple())
    shoot("7-live-glass-hidden")
    notch.set_live(False)
    wall.activateWindow()
    QTest.qWait(900)
    check("clicking elsewhere closes", not vela.is_open)

    from datetime import date
    from services.agenda import parse
    from test_agenda import ICS
    check("calendar on Windows", len(parse(ICS.replace(b"\n", b"\r\n"), date(2026, 12, 28))) > 3)
    check("mirror without a camera does not crash", vela.camera.start() in (True, False))
    vela.camera.stop()
    notch.hide()

    program = Path("dist/Vela/Vela.exe")
    if program.exists():
        run = subprocess.Popen([str(program)])
        QTest.qWait(9000)
        check("packaged app keeps running", run.poll() is None)
        shoot("8-packaged")
        run.kill()
    print("failed:", failed or "none")
    app.quit()
    sys.stdout.flush()
    os._exit(1 if failed else 0)


if __name__ == "__main__":
    main()

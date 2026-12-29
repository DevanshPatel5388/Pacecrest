"""Decides when the closed notch gets out of the way, and when it comes back."""
import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication

import windows

LOOK = 0.30        # seconds between looks for windows underneath
REST = 0.45        # how long the pointer rests on the line before the notch returns
REST_HELD = 0.90   # the same while dragging something, such as a file
LEAVE = 0.50       # how long the notch stays after the pointer has left


class Tuck(QObject):
    """Watches the windows below the notch and the pointer.

    A tucked notch lets clicks through, so it gets no mouse events. The pointer is
    therefore read from the system.
    """

    def __init__(self, notch):
        super().__init__(notch)
        self.notch = notch
        self.enabled = True
        self.covering = False      # a window reaches under the notch
        self.peeking = False       # shown for a moment although a window is there
        self.since = None          # when the pointer came to the line, or left the notch
        self.looked = 0.0
        self.now = time.monotonic()
        self.until = 0.0           # a message is shown until then although a window is there
        self.spot = None
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.tick)

    # What the system says. Tests replace these.

    def covered(self):
        width, height, _ = self.notch.face.shape() or (190, 32, 14)
        ratio = self.notch.devicePixelRatioF()
        return windows.window_under(int(self.notch.winId()), round(width * ratio), round(height * ratio))

    def pointer(self):
        return QCursor.pos()

    def holding(self):
        """@return None while a window is being moved, else whether a button is down."""
        if windows.moving_window():
            return None
        if windows.WINDOWS:
            return bool(windows.user.GetAsyncKeyState(1) & 0x8000)
        return QGuiApplication.mouseButtons() != Qt.NoButton

    def start(self):
        if QGuiApplication.platformName() == "windows":
            self.timer.start()

    def call(self, seconds):
        """Bring a tucked notch back for a message. Clicks still go to the window below."""
        self.until = self.now + seconds
        self.notch.set_tucked(False, through=True)

    def set_enabled(self, on):
        self.enabled = on
        self.looked = 0.0
        if not on:
            self.covering = self.peeking = False
            self.notch.set_tucked(False)

    def tick(self, now=None):
        now = self.now = time.monotonic() if now is None else now
        notch = self.notch
        if not self.enabled or not notch.isVisible():
            return
        if notch.is_open:
            self.peeking = True    # After closing, stay until the pointer has left.
            self.since = None
            return
        if now - self.looked >= LOOK:
            self.looked = now
            self.covering = self.covered()
        if not self.covering:
            self.peeking, self.since = False, None
            notch.set_tucked(False)
            return
        if now < self.until:
            return
        spot = self.pointer()
        shape = notch.shape_rect().translated(notch.pos().toPointF())
        inside = shape.adjusted(0, -2, 0, 1).contains(spot.toPointF())
        if notch.tucked:
            self.wait_on_line(inside, spot, now)
        elif not self.peeking:
            notch.set_tucked(True)
            self.since = None
        elif inside or notch.grip is not None:
            self.since = None
        elif self.since is None:
            self.since = now
        elif now - self.since >= LEAVE:
            self.peeking, self.since = False, None
            notch.set_tucked(True)

    def wait_on_line(self, inside, spot, now):
        """Come back once the pointer has been still on the line for a moment."""
        held = self.holding() if inside else False
        still = self.spot is not None and (spot - self.spot).manhattanLength() <= 3
        self.spot = spot
        if not inside or held is None or not still or self.since is None:
            self.since = now if inside and held is not None else None
        elif now - self.since >= (REST_HELD if held else REST):
            self.peeking, self.since = True, None
            self.notch.set_tucked(False)

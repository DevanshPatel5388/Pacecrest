"""Free-standing glass windows. The to-do widget, its editor, alerts and reports share this parent."""
from PySide6.QtCore import QPoint, QRect, QRectF, QTimer, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from ui.material import CardGlass
from ui.physics import SHAPE, Value

MARGIN = 34     # room around the card for its shadow


class GlassWindow(QWidget):
    """A glass card on the screen. Children go into body, which fills the card."""
    radius = 30
    flags = Qt.Window | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint

    def __init__(self, like):
        """@param like the notch's Glass, whose palette and strength this one follows."""
        super().__init__(None, self.flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.like = like
        self.glass = CardGlass()
        self.still = None
        self.grip = None
        self.rise = Value(self, 0, SHAPE)      # 0 is below and clear, 1 is in place
        self.home = QPoint()
        self.body = QWidget(self)

    def card(self):
        """The card in window coordinates."""
        return QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)

    def set_card(self, box):
        """Place the card. @param box rectangle in screen coordinates."""
        self.setGeometry(box.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN))
        self.home = self.pos()
        self.body.setGeometry(self.card().toRect())

    # Backdrop

    def see(self):
        """Take a picture of what is behind the card."""
        self.glass.follow(self.like)
        self.still = None
        if not self.glass.enabled or QApplication.platformName() == "offscreen":
            return
        area = self.geometry()
        screen = QApplication.screenAt(area.center()) or QApplication.primaryScreen()
        area &= screen.geometry()
        origin = screen.geometry().topLeft()
        self.glass.see(screen.grabWindow(0, area.x() - origin.x(), area.y() - origin.y(),
                                         area.width(), area.height()).toImage(), area)

    def appear(self, focus=True):
        """Spring into place."""
        if self.isVisible():
            self.raise_()
        else:
            self.see()
            self.rise.jump(0)
            self.on_frame()
            self.show()
            self.rise.to(1)
        if focus:
            self.raise_()
            self.activateWindow()

    def on_frame(self):
        self.move(self.home + QPoint(0, round((1 - self.rise.value) * 26)))
        self.setWindowOpacity(min(1.0, max(0.0, self.rise.value)))

    def paintEvent(self, event):
        self.paint_card(QPainter(self), self.card(), self.pos())

    def paint_card(self, p, r, origin):
        """Draw the glass once and reuse it until its shape or look changes."""
        ratio = self.devicePixelRatioF()
        key = (r.getRect(), self.size(), self.glass.look(), ratio)
        if not self.still or self.still[0] != key:
            shot = QPixmap(self.size() * ratio)
            shot.setDevicePixelRatio(ratio)
            shot.fill(Qt.transparent)
            layer = QPainter(shot)
            self.glass.paint(layer, r, self.radius, 0, 1.0, origin)
            layer.end()
            self.still = (key, shot)
        p.drawPixmap(0, 0, self.still[1])

    # Input

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.grip = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.grip is not None:
            self.home = event.globalPosition().toPoint() - self.grip
            self.move(self.home)

    def mouseReleaseEvent(self, event):
        if self.grip is not None:
            self.grip = None
            QTimer.singleShot(0, self.dropped)

    def dropped(self):
        """The person finished dragging the window."""


def centred(width, height, screen=None):
    """A card in the middle of the screen, never larger than it."""
    area = (screen or QApplication.primaryScreen()).availableGeometry()
    box = QRect(0, 0, min(width, area.width() - 20), min(height, area.height() - 20))
    box.moveCenter(area.center())
    return box

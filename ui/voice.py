"""The microphone button. It glows with the voice while it listens."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QPushButton

from ui.elements import Element
from ui.icons import icon
from ui.ink import PAPER, WHITE, veil
from ui.material import tile
from ui.physics import SLIDE, Value, clock

LIVE = "#e5484d"


class MicButton(Element, QPushButton):
    """A click starts to listen, the next one writes down what was said."""

    def __init__(self, voice, who, tip, patient=False):
        """@param who the name that comes back with the words. @param patient waits through every silence."""
        super().__init__()
        self.voice, self.who, self.tip, self.patient = voice, who, tip, patient
        self.loud = Value(self, 0, SLIDE)
        self.setFixedSize(38, 32)
        self.setFocusPolicy(Qt.TabFocus)        # The box beside it keeps the keyboard.
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: voice.toggle(who, patient))
        voice.changed.connect(self.follow)
        voice.level.connect(self.glow)
        self.follow()

    @property
    def mine(self):
        return self.voice.asked_by == self.who

    def follow(self):
        self.live = self.voice.listening and self.mine
        self.busy = self.voice.writing and self.mine
        words = "Stop and write it down" if self.live else "Writing it down" if self.busy else self.tip
        self.setToolTip(words)
        self.setAccessibleName(words)
        if not self.live:
            self.loud.to(0)
        self.update()

    def glow(self, level):
        if self.live:
            self.loud.jump(level) if clock.reduced else self.loud.to(level)

    def paintEvent(self, event):
        p = self.begin()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.live:
            power = min(1.0, max(0.0, self.loud.value))
            tile(p, box, 11, self.lift.value, LIVE)
            p.setPen(QPen(QColor(255, 255, 255, int(60 + 195 * power)), 1 + 2 * power))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(1.5, 1.5, -1.5, -1.5), 10, 10)
        else:
            tile(p, box, 11, self.lift.value)
        if self.hasFocus():
            p.setPen(veil(150))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 10, 10)
        if self.busy:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(WHITE))
            for x in (-7, 0, 7):
                p.drawEllipse(QPointF(self.width() / 2 + x, self.height() / 2), 2, 2)
        else:
            p.drawPixmap(QPointF(self.width() / 2 - 8.5, self.height() / 2 - 8.5),
                         icon("mic", 17, PAPER if self.live else WHITE, 3.0))

"""The line at the bottom: messages that step back by themselves."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel

from ui.elements import QUIET, font
from ui.physics import FADE, Value

STAY = 6000         # ms a message can be read


class StatusLine(QLabel):
    """Shows a message for a few seconds, then what the page wants to say, if anything."""

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setObjectName("hint")
        self.rest = ""
        self.power = Value(self, 1, FADE, rest=.01)
        self.away = QTimer(self)
        self.away.setSingleShot(True)
        self.away.setInterval(STAY)
        self.away.timeout.connect(lambda: self.power.to(0))

    def setText(self, text):
        """Show a message now."""
        super().setText(text)
        self.power.to(1)
        self.away.start() if text else self.settle()

    def set_rest(self, text):
        """@param text shown while there is no message. A page change ends any message."""
        self.rest = text
        self.settle()

    def settle(self):
        self.away.stop()
        super().setText(self.rest)
        self.power.to(1)

    def on_frame(self):
        if self.power.target == 0 and self.power.value <= .02:
            self.settle()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setOpacity(min(1.0, max(0.0, self.power.value)))
        p.setPen(QColor(QUIET))
        p.setFont(font(12))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width()))

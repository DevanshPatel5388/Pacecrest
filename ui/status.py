"""The line at the bottom: messages that step back by themselves."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QLabel, QWidget

from ui.elements import GREEN, ORANGE, QUIET, RED, font
from ui.icons import icon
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


class Gauges(QWidget):
    """The charge of this PC and of connected headphones, at the end of the bottom line."""
    NAME = 130          # the widest a device name gets

    def __init__(self, power):
        super().__init__()
        self.power = power
        self.parts = []
        self.setFixedHeight(24)
        power.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        device, battery = self.power.main_device(), self.power.battery
        measure = QFontMetrics(font(12, QFont.DemiBold))
        self.parts = []
        if device:
            text = measure.elidedText(device.name, Qt.ElideRight, self.NAME)
            if device.percent is not None:
                text += f"  {device.percent}%"
            self.parts.append((device, text, 21 + measure.horizontalAdvance(text)))
        if battery:
            text = f"{battery.percent}%"
            self.parts.append((battery, text, 32 + measure.horizontalAdvance(text)))
        self.setFixedWidth(max(1, sum(part[2] for part in self.parts) + 16 * max(0, len(self.parts) - 1) + 2))
        words = [f"{device.name}" + (f", {device.percent}% charged" if device.percent is not None else "")] if device else []
        if battery:
            words.append(f"Battery {battery.percent}%" + (", charging" if battery.plugged else ""))
        self.setToolTip("\n".join(words))
        self.setAccessibleName(". ".join(words))
        self.setVisible(bool(self.parts))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(12, QFont.DemiBold))
        x = 0
        for thing, text, wide in self.parts:
            if hasattr(thing, "plugged"):
                self.draw_battery(p, x, thing)
                at = x + 32
            else:
                p.drawPixmap(QPointF(x, 5), icon("headphones" if thing.audio else "bluetooth", 14, QUIET, 3.0))
                at = x + 21
            p.setPen(QColor(QUIET))
            p.drawText(QRectF(at, 0, wide, self.height()), Qt.AlignVCenter | Qt.AlignLeft, text)
            x += wide + 16

    def draw_battery(self, p, x, battery):
        color = GREEN if battery.plugged else RED if battery.percent <= 10 else ORANGE if battery.percent <= 20 else QUIET
        p.setPen(QPen(QColor(QUIET), 1.3))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(x + 1, 6.500, 21, 11), 3.500, 3.500)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(QUIET))
        p.drawRoundedRect(QRectF(x + 23.500, 10, 2, 4), 1, 1)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(x + 3, 8.500, max(2.0, 17 * battery.percent / 100), 7), 1.800, 1.800)

"""The Home page: music, the next days, three quick tools, and the sites below them."""
from datetime import date, datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from services.agenda import on_day
from ui.elements import BLUE, GREEN, QUIET, WHITE, Element, font
from ui.icons import icon
from ui.material import tile
from ui.physics import SHAPE, SLIDE, Value
from ui.player import HomePlayer


class DateStrip(Element, QWidget):
    """Days on a sprung ribbon. Click a day or scroll to move."""
    squeeze = 0.0
    picked = Signal(object)
    STEP = 37

    def __init__(self):
        super().__init__()
        self.setFixedSize(186, 74)
        self.today = date.today()
        self.offset = Value(self, 0, SLIDE)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Calendar days")

    @property
    def day(self):
        return self.today + timedelta(days=int(self.offset.target))

    def go(self, offset):
        self.offset.to(min(30, max(-14, offset)))
        self.picked.emit(self.day)
        self.update()

    def refresh_today(self):
        if self.today != date.today():
            self.today = date.today()
            self.go(0)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.go(round(self.offset.target + (event.position().x() - self.width() / 2) / self.STEP))

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.angleDelta().x()
        self.go(self.offset.target + (-1 if delta > 0 else 1))
        event.accept()

    def paintEvent(self, event):
        p = self.begin()
        p.setPen(QColor(WHITE))
        p.setFont(font(18, QFont.Bold))
        p.drawText(QRectF(0, 0, self.width(), 24), Qt.AlignLeft | Qt.AlignVCenter, self.day.strftime("%B"))
        middle = self.width() / 2
        first = int(self.offset.value) - 4
        for step in range(first, first + 9):
            x = middle + (step - self.offset.value) * self.STEP
            near = max(0.0, 1 - abs(x - middle) / (middle + 12))
            if near <= 0:
                continue
            day = self.today + timedelta(days=step)
            p.setOpacity(min(1.0, near * 1.7))
            p.setPen(QColor(QUIET))
            p.setFont(font(9, QFont.DemiBold))
            p.drawText(QRectF(x - 20, 27, 40, 14), Qt.AlignCenter, day.strftime("%a").upper())
            spot = QRectF(x - 14, 43, 28, 28)
            if step == int(self.offset.target):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(BLUE) if step == 0 else QColor(255, 255, 255, 60))
                p.drawEllipse(spot)
            p.setPen(QColor(WHITE if step == int(self.offset.target) else "#5ab0ff" if step == 0 else "#d5d8e2"))
            p.setFont(font(14, QFont.DemiBold))
            p.drawText(spot, Qt.AlignCenter, str(day.day))


class EventRow(Element, QWidget):
    """The next event on the chosen day, or an invitation to add a calendar."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(186, 40)
        self.head = self.note = ""
        self.color = GREEN
        self.setCursor(Qt.PointingHandCursor)

    def show_text(self, head, note, color):
        self.head, self.note, self.color = head, note, color
        self.setAccessibleName(f"{head}. {note}")
        self.setToolTip(f"{head}\n{note}")
        self.update()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, event):
        p = self.begin()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, int(24 * self.lift.value)))
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(4, 5, 3, 30), 1.5, 1.5)
        for text, y, size, shade, weight in ((self.head, 4, 12, WHITE, QFont.DemiBold),
                                             (self.note, 20, 11, QUIET, QFont.Normal)):
            p.setFont(font(size, weight))
            p.setPen(QColor(shade))
            line = p.fontMetrics().elidedText(text, Qt.ElideRight, self.width() - 20)
            p.drawText(QRectF(14, y, self.width() - 18, 16), Qt.AlignLeft | Qt.AlignVCenter, line)


class QuickTool(Element, QWidget):
    """A disc with a caption."""
    clicked = Signal()

    def __init__(self, name, caption, tip):
        super().__init__()
        self.setFixedSize(62, 84)
        self.name, self.caption = name, caption
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, event):
        p = self.begin()
        disc = QRectF(4, 2, 54, 54)
        tile(p, disc, 27, self.lift.value)
        if self.hasFocus():
            p.setPen(QPen(QColor(255, 255, 255, 170), 1.5))
            p.drawEllipse(disc.adjusted(1, 1, -1, -1))
        p.drawPixmap(QPointF(disc.center().x() - 11, disc.center().y() - 11), icon(self.name, 22, WHITE, 3.0))
        p.setPen(QColor(QUIET))
        p.setFont(font(11))
        p.drawText(QRectF(0, 62, self.width(), 18), Qt.AlignCenter, self.caption)


class Mirror(Element, QWidget):
    """The camera picture, flipped like a mirror. It springs open over the quick tools."""
    closed = Signal()
    squeeze = 0.03

    def __init__(self, parent):
        super().__init__(parent)
        self.image = None
        self.grow = Value(self, 0, SHAPE)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to close the mirror")
        self.hide()

    def open(self):
        self.image = None
        self.show()
        self.raise_()
        self.grow.to(1)

    def shut(self):
        self.image = None
        self.grow.jump(0)
        self.hide()

    def show_frame(self, image):
        self.image = image
        self.update()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.closed.emit()

    def paintEvent(self, event):
        p = self.begin()
        size = max(0.0, self.grow.value)
        whole = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        box = QRectF(0, 0, whole.width() * size, whole.height() * size)
        box.moveCenter(whole.center())
        path = QPainterPath()
        path.addRoundedRect(box, 22, 22)
        if self.image:
            scale = max(box.width() / self.image.width(), box.height() / self.image.height())
            fill = QBrush(self.image)
            place = QTransform.fromTranslate(box.center().x(), box.center().y())
            place.scale(-scale, scale)
            place.translate(-self.image.width() / 2, -self.image.height() / 2)
            fill.setTransform(place)
            p.fillPath(path, fill)
        else:
            p.fillPath(path, QColor(18, 20, 28))
            p.setPen(QColor(QUIET))
            p.setFont(font(12))
            p.drawText(box, Qt.AlignCenter, "Starting camera\u2026")
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawPath(path)


class Divider(QWidget):
    """A hairline that fades out at both ends."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(1)

    def paintEvent(self, event):
        line = QLinearGradient(0, 0, 0, self.height())
        for at, alpha in ((0, 0), (.25, 40), (.75, 40), (1, 0)):
            line.setColorAt(at, QColor(255, 255, 255, alpha))
        QPainter(self).fillRect(self.rect(), line)


class HomePage(QWidget):
    """Puts the modules side by side."""
    add_calendar = Signal()

    def __init__(self, agenda, camera):
        super().__init__()
        self.agenda, self.camera = agenda, camera
        self.player = HomePlayer()
        self.dates = DateStrip()
        self.next_up = EventRow()
        self.read_text = QuickTool("text", "Read text", "Select part of the screen and copy its text")
        self.snip = QuickTool("snip", "Snip", "Capture and mark up part of the screen")
        self.look = QuickTool("mirror", "Mirror", "Check yourself in the camera")
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(8)
        self.upper = QWidget()
        self.upper.setFixedHeight(156)
        whole.addWidget(self.upper)
        whole.addStretch()
        row = QHBoxLayout(self.upper)
        row.setContentsMargins(6, 4, 6, 2)
        row.setSpacing(18)
        row.addWidget(self.player)
        row.addWidget(Divider())
        days = QVBoxLayout()
        days.setSpacing(4)
        days.addStretch()
        days.addWidget(self.dates)
        days.addWidget(self.next_up)
        days.addStretch()
        row.addLayout(days)
        row.addWidget(Divider())
        self.tray = QWidget()
        tools = QHBoxLayout(self.tray)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(2)
        for tool in (self.read_text, self.snip, self.look):
            tools.addWidget(tool)
        row.addWidget(self.tray)
        self.mirror = Mirror(self)
        self.look.clicked.connect(self.open_mirror)
        self.mirror.closed.connect(self.close_mirror)
        camera.frame.connect(self.mirror.show_frame)
        camera.failed.connect(lambda _: self.close_mirror())
        self.dates.picked.connect(self.show_day)
        self.next_up.clicked.connect(self.next_event)
        agenda.changed.connect(self.show_day)
        self.turn = 0
        self.show_day()

    def add_below(self, widget):
        """Put a module under the others, across the whole page."""
        self.layout().insertWidget(1, widget)

    def wake(self):
        """Refresh what may have changed while the notch was closed."""
        self.dates.refresh_today()
        self.player.read_volume()
        self.show_day()

    def rest(self):
        self.close_mirror()

    def open_mirror(self):
        if self.camera.start():
            self.mirror.setGeometry(self.tray.x() - 4, 0, self.tray.width() + 8, self.upper.height())
            self.mirror.open()

    def close_mirror(self):
        self.camera.stop()
        self.mirror.shut()

    def show_day(self, *_):
        """Show the next event of the chosen day."""
        if not self.agenda.source:
            self.next_up.show_text("Add your calendar", "Show events here", BLUE)
            return
        rows = on_day(self.agenda.events, self.dates.day)
        if self.dates.day == date.today():
            rows = [e for e in rows if e.all_day or e.end > datetime.now()] or rows[-1:]
        if not rows:
            self.next_up.show_text("No events", self.dates.day.strftime("%A"), "#8e93a6")
            return
        event = rows[self.turn % len(rows)]
        more = f" \u2022 {self.turn % len(rows) + 1} of {len(rows)}" if len(rows) > 1 else ""
        self.next_up.show_text(event.title, event.when() + more, GREEN)

    def next_event(self):
        if not self.agenda.source:
            self.add_calendar.emit()
        else:
            self.turn += 1
            self.show_day()

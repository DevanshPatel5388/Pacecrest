"""The Home page: music, the next days, three quick tools, and the sites below them."""
from datetime import date, datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from services.agenda import on_day
from services.todo import spell
from ui.elements import BLUE, GREEN, QUIET, WHITE, Button, Element, IconButton, font
from ui.icons import icon
from ui.material import tile
from ui.physics import SHAPE, SLIDE, Value
from ui.player import HomePlayer
from ui.ink import LINK, PAPER, veil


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
                p.setBrush(QColor(BLUE) if step == 0 else veil(60))
                p.drawEllipse(spot)
            p.setPen(QColor((PAPER if step == 0 else WHITE) if step == int(self.offset.target) else LINK if step == 0 else QUIET))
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
        p.setBrush(veil(int(24 * self.lift.value)))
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
            p.setPen(QPen(veil(170), 1.5))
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
        p.setPen(QPen(veil(60), 1))
        p.drawPath(path)


class Divider(QWidget):
    """A hairline that fades out at both ends."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(1)

    def paintEvent(self, event):
        line = QLinearGradient(0, 0, 0, self.height())
        for at, alpha in ((0, 0), (.25, 40), (.75, 40), (1, 0)):
            line.setColorAt(at, veil(alpha))
        QPainter(self).fillRect(self.rect(), line)


class Glance(Element, QWidget):
    """One line about something, with a picture on the left. A click opens it."""
    clicked = Signal()
    squeeze = 0.02

    def __init__(self, mark, color):
        super().__init__()
        self.mark, self.color = mark, color
        self.head = self.note = ""
        self.setFixedHeight(60)
        self.setMinimumWidth(180)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.button = IconButton("play", "", 32, 14, disc=True, parent=self)
        self.button.hide()

    def show_text(self, head, note):
        if (head, note) != (self.head, self.note):
            self.head, self.note = head, note
            self.setAccessibleName(f"{head}. {note}")
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.button.move(self.width() - 46, 14)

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
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        tile(p, box, 16, self.lift.value * .6)
        if self.hasFocus():
            p.setPen(veil(150))
            p.drawRoundedRect(box, 16, 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(12, 12, 36, 36), 11, 11)
        p.drawPixmap(QPointF(21, 21), icon(self.mark, 18, PAPER, 3.0))
        room = self.width() - 60 - (54 if not self.button.isHidden() else 14)
        for text, y, size, shade, weight in ((self.head, 12, 13, WHITE, QFont.DemiBold), (self.note, 31, 12, QUIET, QFont.Normal)):
            p.setFont(font(size, weight))
            p.setPen(QColor(shade))
            p.drawText(QRectF(59, y, room, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.ElideRight, room))


class HomePage(QWidget):
    """Puts the modules side by side."""
    add_calendar = Signal()
    add_task, open_today = Signal(), Signal()
    open_note = Signal(str)     # its id, or empty for a new one
    resized = Signal()
    resume = Signal(str)        # the id of a workspace
    STRIP = 40                  # height of "Resume your work"
    LOW, HIGH = 304, 372        # height of the notch with the sites beside the cards, and below them
    BESIDE = 2                  # so many sites still fit beside the cards

    def __init__(self, agenda, camera):
        super().__init__()
        self.agenda, self.camera = agenda, camera
        self.recent = None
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

    def add_below(self, sites, todo, notes):
        """Put the next task, the latest note and the sites under the other modules."""
        self.sites, self.todo, self.notes = sites, todo, notes
        self.task, self.paper = Glance("timer", "#a85a18"), Glance("pencil", "#8a6a10")
        self.cards = QHBoxLayout()
        self.cards.setContentsMargins(6, 0, 6, 0)
        self.cards.setSpacing(10)
        self.cards.addWidget(self.task, 1)
        self.cards.addWidget(self.paper, 1)
        self.layout().insertLayout(1, self.cards)
        self.task.clicked.connect(lambda: self.open_today.emit() if todo.rows() else self.add_task.emit())
        self.task.button.clicked.connect(lambda: todo.toggle(self.ahead()))
        self.paper.clicked.connect(lambda: self.open_note.emit(notes.rows[0].id if notes.rows else ""))
        for signal in (todo.changed, todo.ticked):
            signal.connect(self.show_task)
        notes.changed.connect(self.show_note)
        sites.launch.changed.connect(self.arrange)
        self.show_task()
        self.show_note()
        self.arrange()

    def tall(self):
        base = self.LOW if len(self.sites.launch.sites) <= self.BESIDE else self.HIGH
        return base + (self.STRIP if self.recent and self.recent.isVisibleTo(self) else 0)

    def add_workspaces(self, store):
        """A short row of pinned and recent workspaces. It is not there while there are none."""
        self.store, self.wanted = store, True
        self.recent = QWidget()
        self.recent.setFixedHeight(32)
        line = QHBoxLayout(self.recent)
        line.setContentsMargins(6, 0, 6, 0)
        line.setSpacing(8)
        words = QLabel("Resume your work")
        words.setObjectName("hint")
        line.addWidget(words)
        self.chips = []
        for _ in range(3):
            chip = Button("")
            chip.clicked.connect(lambda checked=False, c=chip: self.resume.emit(c.key))
            chip.hide()
            self.chips.append(chip)
            line.addWidget(chip)
        line.addStretch()
        self.layout().insertWidget(2, self.recent)
        store.changed.connect(self.show_workspaces)
        self.show_workspaces()

    def show_recent(self, wanted):
        self.wanted = wanted
        self.show_workspaces()

    def show_workspaces(self):
        found = self.store.ordered()[:3] if self.wanted else []
        for at, chip in enumerate(self.chips):
            space = found[at] if at < len(found) else None
            if space:
                count = "protected" if space.protected else f"{space.count()} item" + ("" if space.count() == 1 else "s")
                name = space.name if len(space.name) <= 22 else space.name[:21] + "\u2026"
                chip.key = space.id
                chip.setText(f"{name}  \u00b7  {count}")
                chip.setToolTip(f"Resume {space.name}")
                chip.setAccessibleName(f"Resume {space.name}")
                chip.updateGeometry()
            chip.setVisible(bool(space))
        self.recent.setVisible(bool(found))
        self.resized.emit()

    def arrange(self):
        """A few sites stand beside the cards. More of them get a row of their own."""
        beside = self.tall() == self.LOW
        self.cards.removeWidget(self.sites)
        self.layout().removeWidget(self.sites)
        if beside:
            self.sites.setFixedWidth(86 * (len(self.sites.launch.sites) + 1))
            self.cards.addWidget(self.sites)
        else:
            self.sites.setMinimumWidth(0)
            self.sites.setMaximumWidth(16777215)
            self.layout().insertWidget(2, self.sites)
        self.resized.emit()

    def ahead(self):
        """@return the task that runs or waits, or the next open one."""
        now = self.todo.entry(self.todo.current) if self.todo.current else None
        return self.todo.current if now and not now.done else self.todo.next_open()

    def show_task(self):
        """Show the task that comes next, with a button for its timer."""
        key = self.ahead()
        entry, on = self.todo.entry(key) if key else None, self.todo.running
        if entry:
            left = max(1, round(entry.left() / 60)) * 60
            self.task.show_text(entry.name, f"{spell(left)} left" if on or entry.spent else f"Next task \u2022 {spell(entry.goal)}")
        else:
            rows = self.todo.rows()
            self.task.show_text("All done for today" if rows else "Plan your day", "See your day" if rows else "Add your first task")
        self.task.button.setVisible(bool(entry))
        self.task.button.show_icon("pause" if on else "play")
        self.task.button.setToolTip("Pause the timer" if on else "Start the timer")

    def show_note(self):
        note = self.notes.rows[0] if self.notes.rows else None
        self.paper.show_text(note.title if note else "Write a note", f"Latest note \u2022 {note.when()}" if note
                             else "It is saved as you type")

    def wake(self):
        """Refresh what may have changed while the notch was closed."""
        self.dates.refresh_today()
        self.show_task()
        self.show_note()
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
            self.next_up.show_text("No events", self.dates.day.strftime("%A"), QUIET)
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

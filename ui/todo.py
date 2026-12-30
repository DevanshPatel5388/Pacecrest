"""The to-do widget on the desktop, its rows, and the card that tells when time is up."""
import math

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

import windows
from services.moments import spell_time
from services.todo import spell
from ui.elements import (GREEN, ORANGE, QUIET, WHITE, Button, Crossfade, Element, Glide, IconButton, font)
from ui.material import tile, wall_picture
from ui.pages import picture
from ui.physics import PRESS, SHAPE, SLIDE, Value, clock
from ui.player import clock as digits
from ui.player import words
from ui.window import MARGIN, GlassWindow
from ui.ink import PAPER, dress, veil

LARGE, SMALL = "large", "small"
WIDTH, SIDE = 372, 212          # large width, small width and height
PAD, GAP = 20, 9
EDGE = 9                        # how close to an edge a press grabs it
HEAD, FOOT = 78, 46


class Check(Element, QPushButton):
    """A round check box. The fill springs in."""
    squeeze = 0.14

    def __init__(self, color):
        super().__init__()
        self.color = color
        self.on = False
        self.full = Value(self, 0, PRESS)
        self.setFixedSize(40, 40)
        self.setFocusPolicy(Qt.NoFocus)

    def set_on(self, on, name):
        tip = f"Open {name} again" if on else f"Complete {name}"
        self.setAccessibleName(tip)
        self.setToolTip(tip)
        if on != self.on:
            self.on = on
            self.full.to(1 if on else 0)
        self.update()

    def paintEvent(self, event):
        p = self.begin()
        middle, full = QPointF(20, 20), max(0.0, self.full.value)
        ring = QColor(self.color)
        p.setBrush(QColor(ring.red(), ring.green(), ring.blue(), int(60 * self.lift.value)))
        p.setPen(QPen(ring, 2))
        if full < .98:
            p.drawEllipse(middle, 11, 11)
        if full > .02:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(GREEN))
            p.drawEllipse(middle, 12.5 * full, 12.5 * full)
            p.setPen(QPen(QColor(PAPER), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setOpacity(min(1.0, full))
            p.drawPolyline([QPointF(14.5, 20.5), QPointF(18.5, 24.5), QPointF(26, 16)])


class TaskRow(Element, QWidget):
    """One task. Rows slide to their place, and share their buttons and clicks."""
    squeeze = 0.02
    TALL = 60
    clicked = Signal(str)

    def __init__(self, key, todo, parent):
        super().__init__(parent)
        self.key, self.todo = key, todo
        self.entry = todo.entry(key)
        self.y_ = Value(self, 0, SLIDE, rest=.05)
        self.play = IconButton("play", "Start", 36, 14, disc=True, parent=self)
        self.play.clicked.connect(lambda: todo.toggle(key))
        self.setToolTip("Click to edit")
        self.build()

    def build(self):
        raise NotImplementedError

    def follow(self):
        """Show the current state of the entry."""
        self.entry = self.todo.entry(self.key) or self.entry
        going = self.todo.running and self.todo.current == self.key
        self.play.show_icon("pause" if going else "play")
        tip = f"{'Pause' if going else 'Start'} the {self.entry.name} timer"
        self.play.setToolTip(tip)
        self.play.setAccessibleName(tip)
        self.setAccessibleName(f"{self.entry.name}, {self.note()}")
        self.update()

    def note(self):
        e = self.entry
        if e.done:
            day = self.todo.day
            late = e.status(day, day) != "on time"
            return f"{spell(e.spent)} spent, done {'late' if late else 'on time'}" if e.spent >= 60 else \
                "Done late" if late else "Done on time"
        parts = [f"{spell(e.spent)} of {spell(e.goal)}" if e.spent >= 60 else spell(e.goal)]
        if e.deadline:
            parts.append(f"by {spell_time(e.deadline)}")
        return ", ".join(parts)

    def place(self, y, jump):
        self.y_.jump(y) if jump else self.y_.to(y)
        self.move(0, round(self.y_.value))

    def on_frame(self):
        self.move(0, round(self.y_.value))
        self.update()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.key)


class PlainRow(TaskRow):
    """A task that waits, or is done."""

    def build(self):
        self.check = Check(self.entry.color)
        self.check.setParent(self)
        self.check.clicked.connect(lambda: self.todo.check(self.key))

    def follow(self):
        super().follow()
        self.check.set_on(bool(self.entry.done), self.entry.name)
        self.play.setVisible(not self.entry.done)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.check.move(6, 10)
        self.play.move(self.width() - 46, 12)

    def paintEvent(self, event):
        p = self.begin()
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, self.lift.value * .6)
        done = bool(self.entry.done)
        room = self.width() - 54 - (16 if done else 56)
        title = font(15, QFont.DemiBold)
        title.setStrikeOut(done)
        p.setFont(title)
        p.setPen(QColor(QUIET if done else WHITE))
        p.drawText(QRectF(54, 10, room, 22), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.entry.name, Qt.ElideRight, room))
        p.setFont(font(12))
        p.setPen(QColor(QUIET))
        p.drawText(QRectF(54, 31, room, 18), Qt.AlignVCenter, self.note())


class ActiveRow(TaskRow):
    """The task on the clock, with a large countdown."""
    TALL = 148

    def focused(self):
        task = self.todo.task(self.key)
        return bool(task and task.focus and self.todo.running)

    def build(self):
        self.check = None
        self.done = Button("Complete")
        self.done.setParent(self)
        self.done.setFixedHeight(30)
        self.done.setFocusPolicy(Qt.NoFocus)
        self.done.clicked.connect(lambda: self.todo.check(self.key, True))

    def follow(self):
        super().follow()
        self.done.setVisible(not self.entry.done)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.play.move(self.width() - 50, 14)
        self.done.move(self.width() - self.done.sizeHint().width() - 14, 66)
        self.done.resize(self.done.sizeHint())

    def paintEvent(self, event):
        e = self.entry
        p = self.begin()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(r, 22, 22)
        glow = QColor(e.color)
        p.fillPath(shape, QColor(glow.red(), glow.green(), glow.blue(), int(44 + 14 * self.lift.value)))
        p.setPen(QPen(QColor(glow.red(), glow.green(), glow.blue(), 120), 1))
        p.drawPath(shape)
        room = self.width() - 80
        p.setPen(QColor(WHITE))
        p.setFont(font(17, QFont.DemiBold))
        p.drawText(QRectF(16, 12, room, 24), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(e.name, Qt.ElideRight, room))
        p.setFont(font(12))
        p.setPen(QColor(WHITE))
        goal = f"{spell(e.goal)} goal" + (f" + {spell(e.extra)}" if e.extra else "")
        p.drawText(QRectF(16, 35, room, 18), Qt.AlignVCenter,
                   ("Focus on, " if self.focused() else "") + goal + (f", finish by {spell_time(e.deadline)}" if e.deadline else ""))
        p.setPen(QColor(WHITE))
        p.setFont(font(42, QFont.Light))
        p.drawText(QRectF(14, 55, self.width() - 120, 52), Qt.AlignVCenter, digits(math.ceil(e.left())))
        bar = QRectF(16, 113, self.width() - 32, 7)
        full, part = QPainterPath(), QPainterPath()
        full.addRoundedRect(bar, 3.5, 3.5)
        part.addRect(QRectF(bar.x(), bar.y(), bar.width() * e.share(), bar.height()))
        p.fillPath(full, veil(46))
        p.fillPath(full & part, QColor(e.color))
        p.setFont(font(12))
        p.setPen(QColor(WHITE))
        state = "" if self.todo.running else "Paused, "
        p.drawText(QRectF(16, 122, self.width() - 32, 20), Qt.AlignVCenter,
                   f"{state}{spell(e.spent)} done".capitalize())


class Ring(QWidget):
    """How much of today's planned time is done."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(58, 58)
        self.share = Value(self, 0, SLIDE)

    def on_frame(self):
        self.update()

    def show_share(self, share):
        self.share.to(share)
        self.setAccessibleName(f"{round(share * 100)} percent of today done")
        self.setToolTip(self.accessibleName())
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(5, 5, 48, 48)
        p.setPen(QPen(veil(44), 7))
        p.drawEllipse(r)
        share = min(1.0, max(0.0, self.share.value))
        if share > .005:
            p.setPen(QPen(QColor(GREEN), 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, 90 * 16, -round(share * 360 * 16))
        p.setPen(QColor(WHITE))
        p.setFont(font(12, QFont.Bold))
        p.drawText(self.rect(), Qt.AlignCenter, f"{round(share * 100)}%")


class LargeFace(QWidget):
    """The full list."""
    edit = Signal(str)

    def __init__(self, todo):
        super().__init__()
        self.todo = todo
        self.rows = {}
        self.date = words(12, ORANGE, 220, QFont.DemiBold)
        self.title = words(26, WHITE, 220, QFont.Bold)
        self.ring = Ring()
        self.empty = QLabel("Add what you want to do every day.\nGive it a time, and start its timer from here.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("hint")
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.area = QScrollArea()
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list = QWidget()
        self.area.setWidget(self.list)
        self.glide = Glide(self.area)
        self.add = Button("Add task")
        self.reports = Button("Reports")
        self.shrink = IconButton("size", "Small widget", 32, 15)
        for button in (self.add, self.reports):
            button.setFocusPolicy(Qt.NoFocus)
        for part in (self.date, self.title, self.ring, self.empty, self.area, self.add, self.reports, self.shrink):
            part.setParent(self)
        self.setFixedWidth(WIDTH)
        self.follow()

    def tall(self, room=2000):
        """Height that shows every row, or as much as fits in room."""
        return min(HEAD + max(76, self.length()) + GAP + FOOT + 12, room)

    def length(self):
        return sum(row.TALL + GAP for row in self.rows.values()) - (GAP if self.rows else 0)

    def follow(self):
        """Match rows to today's list. A row is only rebuilt when it changes kind."""
        todo = self.todo
        self.date.setText(f"{todo.day:%A, %B} {todo.day.day}".upper())
        self.title.setText("Today" if todo.day == todo.today() else "Still on yesterday")
        old, self.rows = self.rows, {}
        y = 0
        for key, entry in todo.rows():
            kind = ActiveRow if key == todo.current else PlainRow
            row = old.pop(key, None)
            fresh = row is None
            if type(row) is not kind:
                before = row
                row = kind(key, todo, self.list)
                row.clicked.connect(self.edit)
                if before:
                    row.y_.jump(before.y_.value)
                    before.hide()
                    before.deleteLater()
            row.setFixedSize(WIDTH - 2 * PAD, row.TALL)
            row.follow()
            row.place(y, fresh or not self.isVisible())
            row.show()
            self.rows[key] = row
            y += row.TALL + GAP
        for row in old.values():
            row.hide()
            row.deleteLater()
        self.list.setFixedSize(WIDTH - 2 * PAD, max(1, y - GAP))
        self.empty.setVisible(not self.rows)
        self.area.setVisible(bool(self.rows))
        self.tick()

    def tick(self):
        counted, planned = self.todo.progress()
        self.ring.show_share(counted / planned if planned else 0)
        row = self.rows.get(self.todo.current)
        if row:
            row.update()

    def resizeEvent(self, event):
        self.date.move(PAD, 16)
        self.title.move(PAD, 32)
        self.ring.move(WIDTH - PAD - 58, 12)
        middle = QRect(PAD, HEAD, WIDTH - 2 * PAD, self.height() - HEAD - FOOT - 12)
        self.area.setGeometry(middle)
        self.empty.setGeometry(middle)
        y = self.height() - FOOT
        self.add.setGeometry(PAD, y, self.add.sizeHint().width(), 32)
        self.reports.setGeometry(self.add.geometry().right() + 9, y, self.reports.sizeHint().width(), 32)
        self.shrink.move(WIDTH - PAD - 32, y)


class SmallFace(QWidget):
    """One task and its clock."""

    def __init__(self, todo):
        super().__init__()
        self.todo = todo
        self.key = ""
        self.setFixedSize(SIDE, SIDE)
        self.play = IconButton("play", "Start", 36, 14, disc=True, parent=self)
        self.play.move(SIDE - 52, SIDE - 52)
        self.play.clicked.connect(lambda: todo.toggle(self.key))
        self.follow()

    def follow(self):
        todo = self.todo
        self.key = todo.current or todo.next_open()
        going = todo.running and self.key == todo.current
        self.play.setVisible(bool(self.key))
        self.play.show_icon("pause" if going else "play")
        self.play.setToolTip("Pause" if going else "Start")
        self.tick()

    def tick(self):
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rows = self.todo.rows()
        entry = self.todo.entry(self.key)
        color = QColor(entry.color if entry else GREEN)
        room = SIDE - 36
        p.setFont(font(13, QFont.Bold))
        p.setPen(color.lighter(125))
        name = entry.name if entry else "All done today" if rows else "To-do"
        p.drawText(QRectF(18, 18, room, 20), Qt.AlignVCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, room))
        p.setPen(QColor(WHITE))
        p.setFont(font(40, QFont.Light))
        text = digits(math.ceil(entry.left())) if entry else "\u2713" if rows else "+"
        p.drawText(QRectF(16, 56, room, 50), Qt.AlignVCenter, text)
        bar = QRectF(18, 122, room, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(veil(50))
        p.drawRoundedRect(bar, 3.5, 3.5)
        share = entry.share() if entry else float(bool(rows))
        if share > 0:
            p.setBrush(color)
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(7.0, bar.width() * share), 7), 3.5, 3.5)
        p.setFont(font(12))
        p.setPen(QColor(QUIET))
        done = sum(bool(e.done) for _, e in rows)
        p.drawText(QRectF(18, SIDE - 46, room - 40, 24), Qt.AlignVCenter,
                   f"{done} of {len(rows)} done" if rows else "Double-click to add")


class TodoWidget(GlassWindow):
    """Sits on the desktop, behind other windows. Drag it anywhere, drag an edge to change size."""
    flags = Qt.Tool | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus
    radius = 32
    moved = Signal()

    def __init__(self, todo, like):
        super().__init__(like)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_AlwaysShowToolTips)
        self.setMouseTracking(True)
        self.setAccessibleName("To-do list")
        self.todo = todo
        self.size_name = LARGE
        self.corner = QPoint(80, 80)    # the top corner nearest to a screen side
        self.right = False              # whether that is the right corner
        self.pull = None                # an edge being dragged: (start, direction)
        self.seen = None
        self.w, self.h = Value(self, WIDTH, SHAPE, 1.2, .05), Value(self, 300, SHAPE, 1.2, .05)
        self.large, self.small = LargeFace(todo), SmallFace(todo)
        for face in (self.large, self.small):
            face.setParent(self.body)
            face.setAttribute(Qt.WA_NoMousePropagation, False)
        self.small.hide()
        self.veil = Crossfade(self.body)
        self.large.shrink.clicked.connect(lambda: self.set_size(SMALL))
        todo.changed.connect(self.follow)
        todo.ticked.connect(self.tick)
        self.keeper = QTimer(self)
        self.keeper.setInterval(400)
        self.keeper.timeout.connect(self.keep)
        self.looks = 0
        self.reshape(True)

    def face(self):
        return self.large if self.size_name == LARGE else self.small

    # Shape and place

    def wanted(self):
        if self.size_name == SMALL:
            return SIDE, SIDE
        return WIDTH, self.large.tall(self.area().height() - 24)

    def area(self):
        screen = QApplication.screenAt(self.corner + QPoint(-20 if self.right else 20, 20))
        return (screen or QApplication.primaryScreen()).availableGeometry()

    def reshape(self, jump=False):
        width, height = self.wanted()
        self.large.setFixedHeight(int(self.large.tall(self.area().height() - 24)))
        self.keep_inside(width, height)
        for value, target in ((self.w, width), (self.h, height)):
            value.jump(target) if jump else value.to(target)
        self.on_frame()
        if self.isVisible():
            self.look()

    def keep_inside(self, width, height):
        """Keep the whole card on its screen."""
        area = self.area().adjusted(8, 8, -8, -8)
        x, y = self.corner.x(), self.corner.y()
        low, high = (area.left() + width, area.right()) if self.right else (area.left(), area.right() - width)
        self.corner = QPoint(max(low, min(x, high)), max(area.top(), min(y, area.bottom() - height)))

    def put(self, x, y, right):
        """@param x, y the top corner in screen coordinates. @param right which corner it is."""
        self.corner, self.right = QPoint(x, y), right
        self.reshape(True)

    def card(self):
        """The card moves inside a window that is as large as the motion needs."""
        x = self.width() - MARGIN - self.w.value if self.right else MARGIN
        return QRectF(x, MARGIN, self.w.value, self.h.value)

    def on_frame(self):
        width = math.ceil(max(self.w.value, self.w.target))
        height = math.ceil(max(self.h.value, self.h.target))
        left = self.corner.x() - (width if self.right else 0)
        box = QRect(left - MARGIN, self.corner.y() - MARGIN, width + 2 * MARGIN, height + 2 * MARGIN)
        if box != self.geometry():
            self.setGeometry(box)
        self.home = self.pos()
        self.setWindowOpacity(1.0)
        r = self.card().toRect()
        self.body.setGeometry(r)
        for face in (self.large, self.small):
            face.move(r.width() - face.width() if self.right else 0, 0)
        self.veil.setGeometry(self.body.rect())
        self.veil.corner = self.radius
        self.update()

    def set_size(self, name):
        """Switch between the list and the small card."""
        if name == self.size_name:
            return
        blend = self.isVisible() and not clock.reduced
        old = picture(self.face()) if blend else None
        self.face().hide()
        self.size_name = name
        self.reshape(not blend)
        new = picture(self.face()) if blend else None
        self.veil.run(old, new, self.face().show)
        self.see()
        self.moved.emit()

    # Content

    def follow(self):
        self.large.follow()
        self.small.follow()
        if self.wanted() != (self.w.target, self.h.target) or self.large.height() != self.large.tall():
            self.reshape(not self.isVisible())

    def tick(self):
        self.face().tick()

    # Backdrop: always the wallpaper, because nothing else is ever behind the widget

    def see(self):
        self.glass.follow(self.like)
        self.still = None
        self.seen = None
        self.look()

    def look(self):
        """Read the wallpaper again if it is another one, or the widget has moved."""
        if QApplication.platformName() != "windows" or not self.glass.enabled:
            self.update()
            return
        wall = windows.wallpaper()
        screen = (QApplication.screenAt(self.corner + QPoint(-20 if self.right else 20, 20))
                  or QApplication.primaryScreen())
        area = self.geometry() & screen.geometry()
        key = wall, area.getRect(), screen.geometry().getRect()
        if key == self.seen or area.isEmpty():
            return
        self.seen = key
        self.glass.see(wall_picture(wall, screen.geometry(), area), area)
        self.update()

    def appear(self, focus=False):
        self.see()
        self.show()
        if QApplication.platformName() == "windows":
            windows.accept_focus(int(self.winId()), False)
            windows.send_to_back(int(self.winId()))
            self.keeper.start()

    def hideEvent(self, event):
        self.keeper.stop()
        super().hideEvent(event)

    def keep(self):
        """Stay on the desktop, also after Show desktop, and follow a new wallpaper."""
        windows.rest_on_desktop(int(self.winId()))
        self.looks += 1
        if self.looks % 25 == 0 and self.grip is None:
            self.look()

    # Input

    def edge(self, spot):
        """@return the direction that means larger for an edge under the pointer, or None."""
        r = self.card()
        if not r.contains(spot):
            return None
        for near, way in ((spot.x() - r.left() < EDGE, QPoint(-1, 0)), (r.right() - spot.x() < EDGE, QPoint(1, 0)),
                          (r.bottom() - spot.y() < EDGE, QPoint(0, 1))):
            if near:
                return way
        return None

    def mousePressEvent(self, event):
        way = self.edge(event.position())
        if way and event.button() == Qt.LeftButton:
            self.pull = event.globalPosition().toPoint(), way
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        spot = event.globalPosition().toPoint()
        if self.pull:
            start, way = self.pull
            far = QPoint.dotProduct(spot - start, way)
            if abs(far) > 50:
                self.pull = None
                self.set_size(LARGE if far > 0 else SMALL)
        elif self.grip is not None:
            corner = spot - self.grip + QPoint(MARGIN, MARGIN)
            self.corner = corner + QPoint(math.ceil(self.w.target) if self.right else 0, 0)
            self.on_frame()
        else:
            way = self.edge(event.position())
            self.setCursor(QCursor(Qt.SizeVerCursor if way.y() else Qt.SizeHorCursor) if way else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        self.pull = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.size_name == SMALL:
            self.set_size(LARGE)

    def dropped(self):
        """Settle after a drag: hold on to the nearer side of the screen."""
        area, card = self.area(), self.card().toRect().translated(self.pos())
        self.right = card.center().x() > area.center().x()
        self.corner = QPoint(card.x() + card.width() if self.right else card.x(), card.y())
        self.reshape()
        self.see()
        self.moved.emit()


class Badge(QWidget):
    """A large sign on an alert: a check mark, a pause sign, or a clock."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(76, 76)
        self.done = True
        self.grown = Value(self, 1, SHAPE)

    def run(self, done):
        """@param done True for a check mark, False for a pause sign, None for a clock."""
        self.done = done
        self.grown.jump(0)
        self.grown.to(1)

    def on_frame(self):
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(38, 38)
        p.scale(self.grown.value, self.grown.value)
        p.setPen(QPen(QColor(GREEN if self.done else ORANGE), 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawEllipse(QPointF(0, 0), 31, 31)
        if self.done:
            p.drawPolyline([QPointF(-13, 1), QPointF(-4, 10), QPointF(14, -10)])
        elif self.done is None:
            p.drawPolyline([QPointF(0, -15), QPointF(0, 1), QPointF(11, 8)])
        else:
            p.drawLine(QPointF(-7, -10), QPointF(-7, 10))
            p.drawLine(QPointF(7, -10), QPointF(7, 10))


class Alert(GlassWindow):
    """A card above other windows that never takes the keyboard."""
    flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint
             | Qt.WindowDoesNotAcceptFocus)

    def __init__(self, like):
        super().__init__(like)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        column = QVBoxLayout(self.body)
        column.setContentsMargins(22, 22, 22, 18)
        column.setSpacing(8)
        self.badge = Badge()
        self.title, self.text = QLabel(), QLabel()
        self.title.setStyleSheet("font-size:18px;font-weight:700;")
        dress(self.text, "color:{quiet};font-size:13px;")
        column.addWidget(self.badge, 0, Qt.AlignHCenter)
        for label in (self.title, self.text):
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignCenter)
            label.setWordWrap(True)
            column.addWidget(label)
        column.addSpacing(4)
        self.actions = QVBoxLayout()
        self.actions.setSpacing(7)
        column.addLayout(self.actions)

    def tell(self, title, text, done, actions, area):
        """@param actions pairs of (label, function). The first one is the main choice."""
        self.title.setText(title)
        self.text.setText(text)
        while self.actions.count():
            self.actions.takeAt(0).widget().deleteLater()
        for i, (label, act) in enumerate(actions):
            button = Button(self.fontMetrics().elidedText(label, Qt.ElideRight, 230))
            button.setFixedHeight(36)
            button.setFocusPolicy(Qt.NoFocus)
            if not i:
                button.setObjectName("primary")
            button.clicked.connect(lambda checked=False, run=act: (self.close(), run()))
            self.actions.addWidget(button)
        self.hide()
        size = QSize(300, self.body.layout().heightForWidth(300))
        self.set_card(QRect(area.right() - size.width() - 18, area.bottom() - size.height() - 18,
                            size.width(), size.height()))
        self.appear(focus=False)
        self.badge.run(done)


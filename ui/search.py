"""One box for everything: type to find, run, work out or ask."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QLineEdit, QWidget

from services.finder import MOST
from ui.elements import QUIET, WHITE, Element, font
from ui.icons import SHAPES, icon
from ui.material import tile
from ui.physics import SLIDE, Value
from ui.ink import PAPER

FIELD, ROW, HEAD, TOP = 48, 40, 24, 10


class Field(QLineEdit):
    """Keeps the pointer keys for the list below."""
    step = Signal(int)
    leave = Signal()

    def __init__(self, parent=None, tab=True):
        """@param tab whether the Tab key leaves the page instead of going to the next control."""
        super().__init__(parent)
        self.tab = tab

    def event(self, event):
        if self.tab and event.type() == event.Type.KeyPress and event.key() == Qt.Key_Tab:
            self.leave.emit()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Down, Qt.Key_Up):
            self.step.emit(1 if event.key() == Qt.Key_Down else -1)
        else:
            super().keyPressEvent(event)


class Results(Element, QWidget):
    """The rows, with one highlight that slides to the chosen one."""
    squeeze = 0.0
    picked = Signal(int)

    def __init__(self):
        super().__init__()
        self.rows, self.spots = [], []
        self.at = 0
        self.y_ = Value(self, 0, SLIDE)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def show_rows(self, rows):
        self.rows, self.spots, y, last = rows, [], 0, ""
        for row in rows:
            if row.head != last:
                y += HEAD
            last = row.head
            self.spots.append(y)
            y += ROW
        self.setFixedHeight(max(1, y))
        self.at = 0
        self.y_.jump(self.spots[0] if rows else 0)
        self.tell()
        self.update()

    def choose(self, at):
        if self.rows:
            self.at = at % len(self.rows)
            self.y_.to(self.spots[self.at])
            self.tell()

    def tell(self):
        """Let a screen reader say the chosen row."""
        row = self.rows[self.at] if self.rows else None
        self.setAccessibleName(f"{row.head}: {row.name}. {row.does}" if row else "No results")

    def row_at(self, y):
        return next((i for i, top in enumerate(self.spots) if top <= y < top + ROW), -1)

    def mouseMoveEvent(self, event):
        at = self.row_at(event.position().y())
        if at >= 0 and at != self.at:
            self.choose(at)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        at = self.row_at(event.position().y())
        if at >= 0 and event.button() == Qt.LeftButton:
            self.picked.emit(at)

    def paintEvent(self, event):
        p = self.begin()
        if self.rows:
            tile(p, QRectF(1, self.y_.value + 1, self.width() - 2, ROW - 2), 12, .8)
        last = ""
        for row, y in zip(self.rows, self.spots):
            if row.head != last:
                p.setFont(font(11, QFont.DemiBold))
                p.setPen(QColor(QUIET))
                p.drawText(QRectF(12, y - HEAD, 300, HEAD), Qt.AlignVCenter | Qt.AlignLeft, row.head)
            last = row.head
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(row.color))
            p.drawRoundedRect(QRectF(10, y + 6, 28, 28), 9, 9)
            if row.mark in SHAPES:
                p.drawPixmap(QPointF(17, y + 13), icon(row.mark, 14, PAPER, 3.0))
            else:
                p.setPen(QColor(PAPER))
                p.setFont(font(14, QFont.Bold))
                p.drawText(QRectF(10, y + 6, 28, 28), Qt.AlignCenter, row.mark)
            p.setFont(font(12))
            p.setPen(QColor(QUIET))
            wide = p.fontMetrics().horizontalAdvance(row.does)
            p.drawText(QRectF(self.width() - wide - 14, y, wide + 2, ROW), Qt.AlignVCenter, row.does)
            p.setFont(font(17 if row.head == "Sum" else 13, QFont.DemiBold))
            p.setPen(QColor(WHITE))
            room = self.width() - wide - 80
            text = " ".join(row.name[:300].split())
            p.drawText(QRectF(50, y, room, ROW), Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, room))


class SearchPage(QWidget):
    """The box and its results. The page is as tall as they need."""
    resized = Signal()
    leave = Signal()

    def __init__(self, look):
        """@param look returns the rows for what was typed."""
        super().__init__()
        self.look = look
        self.box = Field(self)
        self.box.setPlaceholderText("Find a clip, site or action, type a sum, or ask")
        self.box.setAccessibleName("Search or ask")
        self.box.setMaxLength(2000)
        self.box.setStyleSheet("QLineEdit{font-size:17px;font-weight:500;border-radius:16px;padding:0 16px 0 44px;}")
        Magnifier(self.box)
        self.results = Results()
        self.results.setParent(self)
        self.box.textChanged.connect(self.refresh)
        self.box.step.connect(lambda way: self.results.choose(self.results.at + way))
        self.box.returnPressed.connect(lambda: self.run(self.results.at))
        self.box.leave.connect(self.leave)
        self.results.picked.connect(self.run)

    def refresh(self):
        before = self.tall()
        self.results.show_rows(self.look(self.box.text().strip())[:MOST + 1])
        if self.tall() != before:
            self.resized.emit()

    def start(self):
        """Empty the box and wait for words."""
        self.box.clear()
        self.refresh()
        self.box.setFocus()

    def run(self, at):
        if 0 <= at < len(self.results.rows):
            self.results.rows[at].act()

    def tall(self):
        """Height the page needs."""
        return TOP + FIELD + 6 + self.results.height()

    def showEvent(self, event):
        super().showEvent(event)
        if self.window().isActiveWindow():
            self.box.setFocus()

    def resizeEvent(self, event):
        self.box.setGeometry(0, TOP, self.width(), FIELD)
        self.results.setGeometry(0, TOP + FIELD + 4, self.width(), self.results.height())


class Magnifier(QWidget):
    """The magnifier inside the box."""

    def __init__(self, box):
        super().__init__(box)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(15, 15, 18, 18)

    def paintEvent(self, event):
        QPainter(self).drawPixmap(QPointF(0, 0), icon("search", 18, WHITE, 3.0))

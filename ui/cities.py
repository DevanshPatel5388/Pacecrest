"""The box that finds a city, with a list of matches that opens above it."""
from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget

from services.cities import Cities, City
from services.moments import clock_text
from ui.elements import BLUE, QUIET, WHITE, Element, font
from ui.icons import icon
from ui.ink import PAPER, look, veil
from ui.material import tile
from ui.physics import SLIDE, Value
from ui.search import Field

ROW, PAD = 38, 6
USES = {"weather": "Weather", "clock": "Clock"}


class CityField(Field):
    """Keeps the pointer keys, Enter and Esc for the list."""
    shut = Signal()
    used = Signal(bool)         # whether the keyboard is here

    def __init__(self):
        super().__init__(tab=False)
        self.open = False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.open:
            self.shut.emit()    # The first Esc closes the list, the next one the notch.
            event.accept()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.used.emit(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.used.emit(False)


class CityList(Element, QWidget):
    """Matches, and a last row that looks further on the internet. It never takes the keyboard."""
    squeeze = 0.0
    chosen = Signal(object, str)    # City, and "weather", "clock" or "" for the one that suits
    further = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []              # City, or a text for a row that is not a city
        self.more = False           # whether the last row looks on the internet
        self.at = 0
        self.y_ = Value(self, PAD, SLIDE)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.hide()

    def show_rows(self, rows, more=False):
        self.rows, self.more, self.at = rows, more, 0
        self.y_.jump(PAD)
        self.setFixedHeight(2 * PAD + ROW * len(rows))
        self.setVisible(bool(rows))
        self.tell()
        self.update()

    def tell(self):
        row = self.rows[self.at] if self.rows else ""
        self.setAccessibleName(f"{row.name}, {row.where}" if isinstance(row, City) else row or "No cities")

    def choose(self, at):
        if self.rows:
            self.at = at % len(self.rows)
            self.y_.to(PAD + self.at * ROW)
            self.tell()
            self.update()

    @property
    def city(self):
        """The marked city, or None."""
        row = self.rows[self.at] if self.rows and self.isVisible() else None
        return row if isinstance(row, City) else None

    def pills(self, at):
        """@return {use: where its button is} in a row."""
        y = PAD + at * ROW + 6
        return {"weather": QRectF(self.width() - 162, y, 78, 26), "clock": QRectF(self.width() - 80, y, 68, 26)}

    def mouseMoveEvent(self, event):
        at = int((event.position().y() - PAD) // ROW)
        if 0 <= at < len(self.rows) and at != self.at:
            self.choose(at)
        self.update()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        at = int((event.position().y() - PAD) // ROW)
        if not self.rect().contains(event.position().toPoint()) or not 0 <= at < len(self.rows):
            return
        self.choose(at)
        if self.city:
            use = next((name for name, box in self.pills(at).items() if box.contains(event.position())), "")
            self.chosen.emit(self.city, use)
        elif self.more:
            self.further.emit()

    def paintEvent(self, event):
        p = self.begin()
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(veil(60))
        p.setBrush(QColor(246, 247, 251) if look.light else QColor(24, 26, 36))     # Solid, because cards lie below.
        p.drawRoundedRect(box, 14, 14)
        p.setPen(Qt.NoPen)
        p.setBrush(veil(24))
        p.drawRoundedRect(QRectF(PAD, self.y_.value, self.width() - 2 * PAD, ROW), 10, 10)
        now = datetime.now().astimezone()
        for at, row in enumerate(self.rows):
            y = PAD + at * ROW
            if not isinstance(row, City):
                p.drawPixmap(QPointF(18, y + 12), icon("globe" if self.more else "search", 14, QUIET, 3.0))
                self.words(p, QRectF(42, y, self.width() - 60, ROW), row, 13, WHITE if self.more else QUIET)
                continue
            marked = at == self.at
            room = self.width() - (182 if marked else 110)
            wide = self.words(p, QRectF(18, y, room, ROW), row.name, 13, WHITE, QFont.DemiBold)
            self.words(p, QRectF(18 + wide + 8, y, room - wide - 8, ROW), row.where, 12, QUIET)
            if marked:
                for use, spot in self.pills(at).items():
                    over = spot.contains(QPointF(self.mapFromGlobal(self.cursor().pos())))
                    tile(p, spot, 10, float(over), BLUE if over else None)
                    self.words(p, spot, USES[use], 12, PAPER if over else WHITE, QFont.DemiBold, Qt.AlignHCenter)
            else:
                time = clock_text(now.astimezone(ZoneInfo(row.zone)))
                self.words(p, QRectF(self.width() - 100, y, 84, ROW), time, 12, QUIET, align=Qt.AlignRight)

    @staticmethod
    def words(p: QPainter, box, text, size, color, weight=QFont.Normal, align=Qt.AlignLeft):
        """@return the width of what was written."""
        p.setFont(font(size, weight))
        p.setPen(QColor(color))
        text = p.fontMetrics().elidedText(text, Qt.ElideRight, max(0, int(box.width())))
        p.drawText(box, align | Qt.AlignVCenter, text)
        return p.fontMetrics().horizontalAdvance(text)


class CityFinder(QWidget):
    """Joins the box, the list and the search. Lay out the box; the list places itself."""
    picked = Signal(object, str)    # City, use
    online = Signal(str)            # look for this on the internet
    KEEP = 120_000                  # ms after which an unused list of cities leaves the memory

    def __init__(self, page):
        super().__init__(page)
        self.hide()                 # Only holds the parts together.
        self.cities = Cities()
        self.box, self.list = CityField(), CityList(page)
        self.box.setPlaceholderText("Search a city \u2022 wrong spelling is fine")
        self.box.setAccessibleName("Search a city")
        self.box.setMaxLength(80)
        self.box.setClearButtonEnabled(True)
        self.waiting = ""           # what was sent to the internet
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(70)
        self.soon.timeout.connect(self.look)
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(self.KEEP)
        self.rest.timeout.connect(self.cities.forget)
        self.box.textChanged.connect(self.typed)
        self.box.step.connect(self.step)
        self.box.shut.connect(self.close_list)
        self.box.used.connect(self.focus_moved)
        self.box.returnPressed.connect(lambda: self.use(""))
        self.list.chosen.connect(self.pick)
        self.list.further.connect(self.go_online)

    def focus_moved(self, here):
        if here:
            self.rest.stop()
            self.cities.warm_up()
            if self.box.text().strip():
                self.soon.start()
        else:
            self.close_list()
            self.rest.start()

    def typed(self, text):
        self.waiting = ""
        if len(text.strip()) < 2:
            self.soon.stop()
            self.close_list()
        else:
            self.soon.start()

    def look(self):
        """Show the matches for what is typed now."""
        if not self.cities.rows:
            self.cities.warm_up()
            self.soon.start()
            return
        text = self.box.text().strip()
        if len(text) >= 2 and self.box.hasFocus():
            self.show_rows([*self.cities.search(text), f"Search \u201c{text}\u201d online"], True)

    def show_rows(self, rows, more=False):
        self.list.show_rows(rows, more)
        self.box.open = bool(rows)
        self.place()
        self.list.raise_()

    def place(self):
        """The list opens above the box, because the box is at the bottom."""
        self.list.setFixedWidth(max(500, self.box.width()))
        self.list.move(self.box.x(), max(0, self.box.y() - self.list.height() - 6))

    def close_list(self):
        self.show_rows([])

    def step(self, way):
        if self.box.open:
            self.list.choose(self.list.at + way)
        elif len(self.box.text().strip()) >= 2:
            self.look()

    def use(self, use):
        """Take the marked city. @param use "weather", "clock", or "" for the one that suits."""
        if not self.box.text().strip():
            self.box.setFocus()
            return
        if not self.box.open:
            self.box.setFocus()
            self.cities.load()
            self.look()
        if self.list.city:
            self.pick(self.list.city, use)
        elif self.list.more:
            self.go_online()

    def pick(self, city, use):
        self.box.clear()
        self.close_list()
        self.picked.emit(city, use)

    def go_online(self):
        text = self.box.text().strip()
        self.waiting = text
        self.show_rows([f"Looking for \u201c{text}\u201d\u2026"])
        self.online.emit(text)

    def came(self, text, rows):
        """Show what the internet found. @param rows cities, or None when it did not answer."""
        if text != self.waiting:
            return                  # Something else was typed meanwhile.
        self.waiting = ""
        self.show_rows(rows or ["No city with that name was found" if rows is not None
                                else "No answer. Check your internet connection."])

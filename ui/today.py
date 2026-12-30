"""The Today page: the weather, the time in other cities, and how the to-do list is going."""
from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from services.moments import clock_text
from services.places import sky
from services.todo import spell
from ui.cities import CityFinder
from ui.elements import BLUE, GREEN, QUIET, WHITE, Button, Element, IconButton, font
from ui.icons import icon
from ui.material import tile
from ui.physics import SLIDE, Value
from ui.ink import GOLD, veil


class Card(Element, QWidget):
    """A glass tile with a small heading."""
    squeeze = 0.0

    def __init__(self, heading):
        super().__init__()
        self.heading = heading
        self.setAccessibleName(heading)

    def start(self):
        p = self.begin()
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, self.lift.value * .4)
        self.words(p, QRectF(16, 11, self.width() - 32, 16), self.heading, 12, QUIET, QFont.DemiBold)
        return p

    @staticmethod
    def words(p, box, text, size, color=WHITE, weight=QFont.Normal, align=Qt.AlignLeft):
        p.setFont(font(size, weight))
        p.setPen(QColor(color))
        p.drawText(box, align | Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, int(box.width())))


class WeatherCard(Card):
    """Now on top, the next five days below."""

    def __init__(self, places):
        super().__init__("Weather")
        self.places = places
        self.off = IconButton("close", "Remove the weather", 24, 11, parent=self)
        self.off.clicked.connect(places.stop_weather)
        places.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.heading = self.places.home["name"] if self.places.home else "Weather"
        self.off.setVisible(bool(self.places.home))
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.off.move(self.width() - 34, 7)

    def paintEvent(self, event):
        home, report = self.places.home, self.places.report
        p = self.start()
        if not report:
            text = "Asking for the weather\u2026" if home else "Search a city below"
            self.words(p, QRectF(16, 40, self.width() - 32, 100), text, 13, QUIET)
            return
        shape, name = sky(report["code"])
        high, low = report["days"][0][2:]
        p.drawPixmap(QPointF(16, 37), icon(shape, 40, GOLD if shape in ("sun", "partly") else WHITE, 3.0))
        self.words(p, QRectF(68, 32, 90, 50), f"{report['now']}\u00b0", 38, WHITE, QFont.DemiBold)
        self.words(p, QRectF(160, 38, self.width() - 174, 18), name, 13, WHITE, QFont.DemiBold)
        self.words(p, QRectF(160, 57, self.width() - 174, 18), f"High {high}\u00b0  Low {low}\u00b0", 12, QUIET)
        rows = report["days"][1:6]
        step = (self.width() - 20) / max(1, len(rows))
        for i, (day, code, high, low) in enumerate(rows):
            x = 10 + i * step
            shape = sky(code)[0]
            self.words(p, QRectF(x, 98, step, 14), day.strftime("%a"), 11, QUIET, QFont.DemiBold, Qt.AlignHCenter)
            p.drawPixmap(QPointF(x + step / 2 - 11, 116), icon(shape, 22, GOLD if shape in ("sun", "partly") else WHITE, 3.0))
            self.words(p, QRectF(x, 143, step, 16), f"{high}\u00b0", 13, WHITE, QFont.DemiBold, Qt.AlignHCenter)
            self.words(p, QRectF(x, 159, step, 15), f"{low}\u00b0", 11, QUIET, align=Qt.AlignHCenter)


class ClockCard(Card):
    """The time in up to four cities."""
    ROW, TOP = 36, 34

    def __init__(self, places):
        super().__init__("World clock")
        self.places = places
        self.drops = []
        places.changed.connect(self.refill)
        self.refill()

    def refill(self):
        for drop in self.drops:
            drop.hide()
            drop.deleteLater()
        self.drops = []
        for city in self.places.clocks:
            drop = IconButton("close", f"Remove {city['name']}", 22, 10, parent=self)
            drop.clicked.connect(lambda checked=False, c=city: self.places.remove(c))
            drop.show()
            self.drops.append(drop)
        self.put()
        self.update()

    def put(self):
        for i, drop in enumerate(self.drops):
            drop.move(self.width() - 32, self.TOP + i * self.ROW + 6)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.put()

    def paintEvent(self, event):
        p = self.start()
        if not self.places.clocks:
            self.words(p, QRectF(16, 40, self.width() - 32, 100), "Search a city below", 13, QUIET)
        here = datetime.now().astimezone()
        for i, city in enumerate(self.places.clocks):
            there = here.astimezone(ZoneInfo(city["zone"]))
            days = (there.date() - here.date()).days
            when = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}[days]
            y = self.TOP + i * self.ROW
            time = clock_text(there)
            self.words(p, QRectF(16, y, self.width() - 126, 18), city["name"], 13, WHITE, QFont.DemiBold)
            self.words(p, QRectF(16, y + 17, self.width() - 126, 14), when, 11, QUIET)
            self.words(p, QRectF(self.width() - 114, y, 78, 34), time, 15, WHITE, QFont.DemiBold, Qt.AlignRight)


class TaskCard(Card):
    """A ring for today's plan and the task that comes next."""

    def __init__(self, todo):
        super().__init__("To-do today")
        self.todo = todo
        self.share = Value(self, 0, SLIDE)
        self.add = Button("Add a task")
        self.add.setParent(self)
        for signal in (todo.changed, todo.ticked):
            signal.connect(self.follow)
        self.follow()

    def follow(self):
        done, plan = self.todo.progress()
        self.share.to(done / plan if plan else 0)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.add.setGeometry(14, self.height() - 44, self.width() - 28, 32)

    def paintEvent(self, event):
        p = self.start()
        rows = [entry for _, entry in self.todo.rows()]
        ring = QRectF(18, 40, 62, 62)
        share = min(1.0, max(0.0, self.share.value))
        p.setPen(QPen(veil(44), 7))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor(GREEN if share > .999 else BLUE), 7, Qt.SolidLine, Qt.RoundCap))
        if share > .004:
            p.drawArc(ring, 90 * 16, -int(share * 360 * 16))
        self.words(p, ring, f"{int(share * 100)}%", 13, WHITE, QFont.DemiBold, Qt.AlignHCenter)
        done, plan = self.todo.progress()
        count = f"{sum(bool(e.done) for e in rows)} of {len(rows)} done" if rows else "Nothing planned"
        wide = self.width() - 108
        self.words(p, QRectF(94, 46, wide, 18), count, 14, WHITE, QFont.DemiBold)
        if rows:
            self.words(p, QRectF(94, 67, wide, 16), f"{spell(max(0, plan - done))} left" if done < plan else "All done", 12, QUIET)
            ahead = self.todo.current if self.todo.running else self.todo.next_open()
            entry = self.todo.entry(ahead) if ahead else None
            if entry and not entry.done:
                self.words(p, QRectF(18, 112, self.width() - 36, 16),
                           ("Now: " if self.todo.running else "Next: ") + entry.name, 12, WHITE)


class TodayPage(QWidget):
    """Three cards above one field for adding cities."""
    said = Signal(str)

    def __init__(self, places, todo):
        super().__init__()
        self.places = places
        self.weather, self.clocks, self.tasks = WeatherCard(places), ClockCard(places), TaskCard(todo)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 2, 0, 0)
        column.setSpacing(10)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        for card, share in ((self.weather, 34), (self.clocks, 28), (self.tasks, 27)):
            cards.addWidget(card, share)
        column.addLayout(cards, 1)
        line = QHBoxLayout()
        line.setSpacing(7)
        self.finder = CityFinder(self)
        self.city = self.finder.box
        line.addWidget(self.city, 1)
        for name, use in (("Weather", "weather"), ("World clock", "clock")):
            button = Button(name)
            button.setToolTip("Show the marked city here")
            button.setFocusPolicy(Qt.NoFocus)       # The list stays open while this is clicked.
            button.clicked.connect(lambda checked=False, u=use: self.finder.use(u))
            line.addWidget(button)
        credit = QLabel("Weather data by Open-Meteo.com")
        credit.setObjectName("hint")
        line.addWidget(credit)
        column.addLayout(line)
        self.finder.picked.connect(self.add_city)
        self.finder.online.connect(places.look_online)
        places.found.connect(self.finder.came)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.clocks.update)

    def add_city(self, city, use):
        """@param use "weather", "clock", or "" for the card that is still empty, else a clock."""
        use = use or ("clock" if self.places.home else "weather")
        before = len(self.places.clocks)
        self.places.keep(use, city.saved())
        if use == "weather" or len(self.places.clocks) > before:
            self.said.emit(f"{city.name} added to {'Weather' if use == 'weather' else 'World clock'}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.finder.close_list()

    def showEvent(self, event):
        super().showEvent(event)
        self.places.refresh()
        self.beat.start(5000)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.beat.stop()

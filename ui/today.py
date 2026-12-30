"""The Today page: the weather, the time in other cities, and how the to-do list is going."""
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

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


class DegreeSwitch(Element, QPushButton):
    """Celsius or Fahrenheit. A click changes to the other."""
    squeeze = .05

    def __init__(self, places, parent):
        super().__init__(parent)
        self.places = places
        self.side = Value(self, float(places.warm), SLIDE)
        self.setFixedSize(62, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.clicked.connect(lambda: places.set_warm(not places.warm))
        places.changed.connect(self.follow)
        self.follow()

    def follow(self):
        self.side.to(float(self.places.warm))
        now, other = ("Fahrenheit", "Celsius") if self.places.warm else ("Celsius", "Fahrenheit")
        self.setToolTip(f"Change to {other}")
        self.setAccessibleName(f"{now}. Change to {other}")

    def paintEvent(self, event):
        p = self.begin()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(veil(150) if self.hasFocus() else Qt.NoPen)
        p.setBrush(veil(22 + int(14 * self.lift.value)))
        p.drawRoundedRect(box, 11, 11)
        half = box.width() / 2
        tile(p, QRectF(box.x() + half * self.side.value, box.y(), half, box.height()), 11, .8)
        for at, name in enumerate(("\u00b0C", "\u00b0F")):
            on = self.places.warm == bool(at)
            p.setPen(QColor(WHITE if on else QUIET))
            p.setFont(font(11, QFont.DemiBold))
            p.drawText(QRectF(box.x() + half * at, box.y(), half, box.height()), Qt.AlignCenter, name)


class WeatherCard(Card):
    """Now on top, the next five days below. Swipe, scroll or click a dot to go to the next city."""
    DOT = 13

    def __init__(self, places):
        super().__init__("Weather")
        self.places = places
        self.place = Value(self, float(places.at), SLIDE)     # which city is in view, also halfway between two
        self.held = None            # (where the pointer took hold, the place at that moment)
        self.flick = [0.0, 0.0]     # last pointer place and its speed
        self.rolled, self.rolled_at = 0, 0.0
        self.unit = DegreeSwitch(places, self)
        self.off = IconButton("close", "Remove this city", 24, 11, parent=self)
        self.off.clicked.connect(places.stop_weather)
        self.setFocusPolicy(Qt.TabFocus)
        places.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        homes = self.places.homes
        for part in (self.off, self.unit):
            part.setVisible(bool(homes))
        self.setCursor(Qt.OpenHandCursor if len(homes) > 1 else Qt.ArrowCursor)
        self.heading = "" if homes else "Weather"
        self.setAccessibleName(f"Weather in {self.places.home['name']}, {self.places.at + 1} of {len(homes)}" if homes else "Weather")
        if self.held is None:
            self.place.to(float(self.places.at)) if self.isVisible() else self.place.jump(float(self.places.at))
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.off.move(self.width() - 32, 7)
        self.unit.move(self.width() - 96, 7)

    # Moving between cities

    def turn(self, way):
        self.places.show(self.places.at + way)

    def dots(self):
        """@return where each dot is."""
        count = len(self.places.homes)
        left = (self.width() - count * self.DOT) / 2
        return [QRectF(left + i * self.DOT, self.height() - 17, self.DOT, 14) for i in range(count)] if count > 1 else []

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton and len(self.places.homes) > 1:
            self.held = event.position().x(), self.place.value
            self.flick = [event.position().x(), 0.0]
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.held is None:
            return
        x, last = event.position().x(), len(self.places.homes) - 1
        self.flick = [x, .6 * self.flick[1] + .4 * (x - self.flick[0])]
        place = self.held[1] - (x - self.held[0]) / self.width()
        beyond = min(0.0, place) + max(0.0, place - last)
        self.place.jump(place - beyond * .7)        # The ends give a little, like rubber.
        self.update()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.held is None:
            return
        x, (start, begun) = event.position().x(), self.held
        self.held = None
        self.setCursor(Qt.OpenHandCursor)
        moved = x - start
        to = self.places.at
        if abs(moved) < 5:
            to = next((i for i, box in enumerate(self.dots()) if box.contains(event.position())), to)
        elif abs(moved) > self.width() * .28 or abs(self.flick[1]) > 5 and moved * self.flick[1] > 0:
            to = round(begun) + (1 if moved < 0 else -1)
        self.places.show(to)
        self.place.to(float(self.places.at))

    def wheelEvent(self, event):
        """One swipe or one notch of the wheel moves one city."""
        if len(self.places.homes) < 2:
            event.ignore()
            return
        event.accept()
        across, down = event.angleDelta().x(), event.angleDelta().y()
        now = time.monotonic()
        if now - self.rolled_at < .32:
            return
        self.rolled += across if abs(across) > abs(down) else down
        if abs(self.rolled) >= 60:
            self.turn(-1 if self.rolled > 0 else 1)
            self.rolled, self.rolled_at = 0, now

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right) and len(self.places.homes) > 1:
            self.turn(1 if event.key() == Qt.Key_Right else -1)
        else:
            super().keyPressEvent(event)

    # Painting

    def paintEvent(self, event):
        p = self.start()
        if self.hasFocus():
            p.setPen(veil(120))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), 17, 17)
        homes = self.places.homes
        if not homes:
            self.words(p, QRectF(16, 40, self.width() - 32, 100), "Search a city below", 13, QUIET)
            return
        p.save()
        inside = QPainterPath()
        inside.addRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 17, 17)
        p.setClipPath(inside)
        for i, city in enumerate(homes):
            away = (i - self.place.value) * self.width()
            if abs(away) < self.width():
                p.save()
                p.translate(away, 0)
                p.setOpacity(max(0.0, 1 - .7 * abs(away) / self.width()))
                self.city(p, city)
                p.restore()
        p.setClipRect(QRectF(2, 2, self.width() - 102, 34), Qt.IntersectClip)       # Names end before the buttons.
        for i, city in enumerate(homes):
            away = i - self.place.value
            if abs(away) < 1:
                p.setOpacity(max(0.0, 1 - 1.6 * abs(away)))
                self.words(p, QRectF(16 + away * self.width(), 10, self.width() - 122, 18), city["name"], 13, WHITE, QFont.DemiBold)
        p.restore()
        for i, box in enumerate(self.dots()):
            near = max(0.0, 1 - abs(i - self.place.value))
            p.setPen(Qt.NoPen)
            p.setBrush(veil(int(70 + 185 * near)))
            p.drawEllipse(box.center(), 2.6 + .6 * near, 2.6 + .6 * near)

    def city(self, p, city):
        """The weather of one city, as wide as the card."""
        report, degrees = self.places.report(city), self.places.degrees
        if not report:
            self.words(p, QRectF(16, 40, self.width() - 32, 100), "Asking for the weather\u2026", 13, QUIET)
            return
        shape, name = sky(report["code"])
        high, low = report["days"][0][2:]
        p.drawPixmap(QPointF(16, 41), icon(shape, 40, GOLD if shape in ("sun", "partly") else WHITE, 3.0))
        self.words(p, QRectF(66, 36, 94, 50), degrees(report["now"]), 36, WHITE, QFont.DemiBold)
        self.words(p, QRectF(160, 42, self.width() - 174, 18), name, 13, WHITE, QFont.DemiBold)
        self.words(p, QRectF(160, 61, self.width() - 174, 18), f"High {degrees(high)}  Low {degrees(low)}", 12, QUIET)
        rows = report["days"][1:6]
        step = (self.width() - 20) / max(1, len(rows))
        for i, (day, code, high, low) in enumerate(rows):
            x = 10 + i * step
            shape = sky(code)[0]
            self.words(p, QRectF(x, 101, step, 14), day.strftime("%a"), 11, QUIET, QFont.DemiBold, Qt.AlignHCenter)
            p.drawPixmap(QPointF(x + step / 2 - 11, 119), icon(shape, 22, GOLD if shape in ("sun", "partly") else WHITE, 3.0))
            self.words(p, QRectF(x, 146, step, 16), degrees(high), 13, WHITE, QFont.DemiBold, Qt.AlignHCenter)
            self.words(p, QRectF(x, 162, step, 15), degrees(low), 11, QUIET, align=Qt.AlignHCenter)


class ClockRows(QWidget):
    """All cities below each other. The card shows a part of them."""
    ROW = 37

    def __init__(self, places):
        super().__init__()
        self.places = places
        self.drops = []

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
        self.setFixedHeight(max(1, len(self.drops) * self.ROW))
        self.put()
        self.update()

    def put(self):
        for i, drop in enumerate(self.drops):
            drop.move(self.width() - 32, i * self.ROW + 6)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.put()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        here = datetime.now().astimezone()
        for i, city in enumerate(self.places.clocks):
            y = i * self.ROW
            if not event.rect().intersects(QRect(0, y, self.width(), self.ROW)):
                continue
            there = here.astimezone(ZoneInfo(city["zone"]))
            when = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}[(there.date() - here.date()).days]
            Card.words(p, QRectF(16, y, self.width() - 126, 18), city["name"], 13, WHITE, QFont.DemiBold)
            Card.words(p, QRectF(16, y + 17, self.width() - 126, 14), when, 11, QUIET)
            Card.words(p, QRectF(self.width() - 114, y, 78, 34), clock_text(there), 15, WHITE, QFont.DemiBold, Qt.AlignRight)


class ClockCard(Card):
    """The time in other cities. A longer list scrolls."""

    def __init__(self, places):
        super().__init__("World clock")
        self.places = places
        self.rows = ClockRows(places)
        self.area = QScrollArea(self)
        self.area.setWidget(self.rows)
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setFocusPolicy(Qt.TabFocus)
        self.area.setAccessibleName("Cities of the world clock")
        self.count = len(places.clocks)
        places.changed.connect(self.refill)
        self.refill()

    def refill(self):
        self.rows.refill()
        self.area.setVisible(bool(self.places.clocks))
        self.heading = "World clock" + (f" \u2022 {len(self.places.clocks)}" if len(self.places.clocks) > 4 else "")
        if len(self.places.clocks) > self.count:        # Show the one that was just added.
            QTimer.singleShot(0, self, lambda: self.area.verticalScrollBar().setValue(self.area.verticalScrollBar().maximum()))
        self.count = len(self.places.clocks)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.area.setGeometry(1, 34, self.width() - 4, self.height() - 42)

    def tick(self):
        self.rows.update()

    def paintEvent(self, event):
        p = self.start()
        if not self.places.clocks:
            self.words(p, QRectF(16, 40, self.width() - 32, 100), "Search a city below", 13, QUIET)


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
        line.setSpacing(12)
        self.finder = CityFinder(self)
        self.city = self.finder.box
        line.addWidget(self.city, 1)
        credit = QLabel("Weather data by Open-Meteo.com")
        credit.setObjectName("hint")
        line.addWidget(credit)
        column.addLayout(line)
        self.finder.picked.connect(self.add_city)
        self.finder.online.connect(places.look_online)
        places.found.connect(self.finder.came)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.clocks.tick)

    def add_city(self, city, use):
        """@param use "weather" or "clock"."""
        if self.places.keep(use, city.saved()):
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

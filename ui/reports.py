"""The reports window: a week or a month of tasks, planned against done."""
import calendar
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QStandardPaths, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

from services.todo import LATE, MISSED, ON_TIME, OPEN, PARTIAL, spell
from ui.elements import BLUE, GREEN, ORANGE, QUIET, RED, WHITE, Button, Glide, IconButton, font
from ui.material import tile
from ui.physics import SLIDE, Value
from ui.window import GlassWindow, centred

DAY_COLORS = {ON_TIME: "#1f7a3a", LATE: "#8a5a0a", PARTIAL: "#8a5a0a", MISSED: "#8c2f2a", OPEN: "#4a4e60"}


def period(kind, day):
    """@return (first, last) day of the week, Monday first, or of the month around a day."""
    if kind == "month":
        return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])
    first = day - timedelta(day.weekday())
    return first, first + timedelta(6)


class Panel(QWidget):
    """A tile with a heading that paints one part of the report."""

    def __init__(self, heading, tall):
        super().__init__()
        self.heading = heading
        self.setMinimumHeight(tall)
        self.data = None
        self.grown = Value(self, 1, SLIDE)

    def on_frame(self):
        self.update()

    def show_data(self, data):
        self.data = data
        self.setAccessibleName(f"{self.heading}: {self.describe()}")
        self.grown.jump(0)
        self.grown.to(1)
        self.update()

    def describe(self):
        return ""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 18)
        if self.heading:
            p.setFont(font(14, QFont.DemiBold))
            p.setPen(QColor(WHITE))
            p.drawText(QPointF(18, 28), self.heading)
        if self.data is not None:
            self.draw(p)

    def draw(self, p):
        raise NotImplementedError


class Figure(Panel):
    """One number with a caption."""

    def __init__(self, caption, color=WHITE):
        super().__init__("", 84)
        self.caption, self.color = caption, color

    def describe(self):
        return f"{self.caption} {self.data[0]} {self.data[1]}"

    def draw(self, p):
        value, note = self.data
        for text, y, size, weight, color in ((self.caption, 10, 12, QFont.DemiBold, QUIET),
                                             (value, 27, 25, QFont.Bold, self.color),
                                             (note, 58, 12, QFont.Normal, QUIET)):
            p.setFont(font(size, weight))
            p.setPen(QColor(color))
            p.drawText(QRectF(16, y, self.width() - 24, size + 9), Qt.AlignVCenter, text)


class Bars(Panel):
    """Hours spent on each day."""

    def describe(self):
        return ", ".join(f"{d:%A %d} {spell(s)}" for d, s, _ in self.data if s)

    def draw(self, p):
        most = max([s for _, s, _ in self.data] + [3600])
        room = QRectF(18, 62, self.width() - 36, self.height() - 92)
        step = room.width() / len(self.data)
        dense = len(self.data) > 7
        wide = min(46.0, step * .66)
        for i, (day, spent, _) in enumerate(self.data):
            x = room.x() + step * (i + .5)
            tall = room.height() * spent / most * self.grown.value
            if spent:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(BLUE))
                round_ = min(wide / 3, tall / 2, 8)
                p.drawRoundedRect(QRectF(x - wide / 2, room.bottom() - tall, wide, tall), round_, round_)
            p.setFont(font(12))
            p.setPen(QColor(QUIET))
            if not dense and spent:
                p.drawText(QRectF(x - step / 2, room.bottom() - tall - 20, step, 18), Qt.AlignCenter,
                           f"{spent / 3600:.1f} h")
            if not dense or day.day % 5 == 0 or day.day == 1:
                p.drawText(QRectF(x - 24, room.bottom() + 5, 48, 18), Qt.AlignCenter,
                           str(day.day) if dense else f"{day:%a}")
        if dense:
            p.drawText(QRectF(18, 32, room.width(), 18), Qt.AlignRight, f"Tallest day {most / 3600:.1f} h"
                       if any(s for _, s, _ in self.data) else "")
        if not any(s for _, s, _ in self.data):
            p.drawText(room, Qt.AlignCenter, "No time recorded yet")


class MonthGrid(Panel):
    """One coloured square per day. The colour is always explained in words too."""

    def describe(self):
        return ", ".join(f"{d.day} {state}" for d, _, state in self.data if state)

    def draw(self, p):
        first = self.data[0][0]
        left, top = 18.0, 58.0
        step = (self.width() - 36) / 7
        tall = min(25.0, (self.height() - top - 34) / 6)
        p.setFont(font(11))
        p.setPen(QColor(QUIET))
        for i, letter in enumerate("MTWTFSS"):
            p.drawText(QRectF(left + i * step, 38, step, 16), Qt.AlignCenter, letter)
        for day, _, state in self.data:
            at = first.weekday() + day.day - 1
            box = QRectF(left + at % 7 * step + 2, top + at // 7 * tall + 1.5, step - 4, tall - 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(DAY_COLORS[state]) if state else QColor(255, 255, 255, 14))
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor(WHITE if state else QUIET))
            p.drawText(box, Qt.AlignCenter, str(day.day))
        x, y = left, self.height() - 17.0
        for color, text in ((DAY_COLORS[ON_TIME], "All on time"), (DAY_COLORS[LATE], "Late or partial"),
                            (DAY_COLORS[MISSED], "Missed")):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color).lighter(130))
            p.drawEllipse(QPointF(x + 4, y), 4, 4)
            p.setPen(QColor(QUIET))
            p.drawText(QRectF(x + 12, y - 9, 110, 18), Qt.AlignVCenter, text)
            x += p.fontMetrics().horizontalAdvance(text) + 26


class Table(Panel):
    """One line per task."""
    ROW, TOP = 30, 38

    def show_data(self, data):
        self.setFixedHeight(self.TOP + self.ROW * max(1, len(data)) + 8)
        super().show_data(data)

    def describe(self):
        return ", ".join(f"{t['name']} {spell(t['spent'])} of {spell(t['planned'])}" for t in self.data)

    def draw(self, p):
        width = self.width() - 36
        places = [18 + width * share for share in (0, .40, .56, .72, .87)]
        room = [places[i + 1] - places[i] - 10 for i in range(4)] + [width * .13]

        def line(y, cells, color, weight):
            p.setFont(font(12 if y < 20 else 13, weight))
            p.setPen(QColor(color))
            for x, wide, text in zip(places, room, cells):
                p.drawText(QRectF(x, y, wide, 22), Qt.AlignVCenter,
                           p.fontMetrics().elidedText(text, Qt.ElideRight, int(wide)))

        line(11, ("Task", "Planned", "Spent", "On time", "Streak"), QUIET, QFont.DemiBold)
        for i, t in enumerate(self.data):
            y = self.TOP + i * self.ROW
            p.setPen(QColor(255, 255, 255, 26))
            p.drawLine(QPointF(18, y - 1), QPointF(18 + width, y - 1))
            streak = f"{t['streak']} day{'' if t['streak'] == 1 else 's'}"
            line(y + 3, (t["name"], spell(t["planned"]), spell(t["spent"]),
                         f"{t['on_time']} of {t['count']}", streak), WHITE, QFont.Normal)
        if not self.data:
            line(self.TOP + 3, ("No tasks in this period",), QUIET, QFont.Normal)


class Reports(GlassWindow):
    """Shows a week or a month, and saves it as a table file."""

    def __init__(self, todo, like):
        super().__init__(like)
        self.setWindowTitle("Pacecrest reports")
        self.glass.least = 0.8
        self.todo = todo
        self.kind, self.day = "week", date.today()
        column = QVBoxLayout(self.body)
        column.setContentsMargins(24, 18, 24, 20)
        column.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(6)
        title = QLabel("Reports")
        title.setStyleSheet("font-size:24px;font-weight:700;")
        self.back, self.ahead = IconButton("left", "Earlier", 32), IconButton("right", "Later", 32)
        self.span = QLabel()
        self.span.setMinimumWidth(150)
        self.span.setAlignment(Qt.AlignCenter)
        self.back.clicked.connect(lambda: self.turn(-1))
        self.ahead.clicked.connect(lambda: self.turn(1))
        top.addWidget(title)
        top.addSpacing(14)
        for part in (self.back, self.span, self.ahead):
            top.addWidget(part)
        top.addStretch()
        self.kinds = QButtonGroup(self)
        for text in ("Week", "Month"):
            button = Button(text)
            button.setCheckable(True)
            button.setChecked(text == "Week")
            button.clicked.connect(lambda checked=False, k=text.lower(): self.choose(k))
            self.kinds.addButton(button)
            top.addWidget(button)
        export = Button("Export CSV")
        export.clicked.connect(self.export)
        close = IconButton("close", "Close", 32, 14)
        close.clicked.connect(self.close)
        top.addWidget(export)
        top.addWidget(close)
        column.addLayout(top)

        self.figures = [Figure("Time spent"), Figure("Done on time", GREEN), Figure("Late or partial", ORANGE),
                        Figure("Missed", RED)]
        line = QHBoxLayout()
        line.setSpacing(12)
        for figure in self.figures:
            line.addWidget(figure, 1)
        column.addLayout(line)
        line = QHBoxLayout()
        line.setSpacing(12)
        self.bars, self.month = Bars("Hours per day", 236), MonthGrid("Month at a glance", 236)
        line.addWidget(self.bars, 14)
        line.addWidget(self.month, 10)
        column.addLayout(line)
        self.table = Table("", 80)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        holder = QWidget()
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(self.table)
        inner.addStretch()
        self.area.setWidget(holder)
        self.glide = Glide(self.area)
        column.addWidget(self.area, 1)
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.note.hide()
        column.addWidget(self.note)
        todo.changed.connect(lambda: self.isVisible() and self.refresh())

    def open(self):
        self.day = self.todo.today()
        self.note.hide()
        self.refresh()
        if not self.isVisible():
            self.set_card(centred(940, 660))
        self.appear()

    def choose(self, kind):
        self.kind = kind
        self.refresh()

    def turn(self, way):
        first, last = period(self.kind, self.day)
        self.day = last + timedelta(1) if way > 0 else first - timedelta(1)
        self.refresh()

    def refresh(self):
        first, last = period(self.kind, self.day)
        self.ahead.setEnabled(last < self.todo.today())
        self.span.setText(f"{first:%B %Y}" if self.kind == "month"
                          else f"{first:%b} {first.day} \u2013 {last:%b} {last.day}")
        data = self.todo.report(first, last)
        counts = data["counts"]
        waiting = f", {counts[OPEN]} still open" if counts[OPEN] else ""
        for figure, value in zip(self.figures, (
                (spell(data["spent"]), f"of {spell(data['planned'])} planned"),
                (str(counts[ON_TIME]), f"of {data['total']} tasks{waiting}"),
                (str(counts[LATE] + counts[PARTIAL]), f"{counts[LATE]} late, {counts[PARTIAL]} partial"),
                (str(counts[MISSED]), "not started"))):
            figure.show_data(value)
        self.bars.show_data(data["days"])
        whole = data if self.kind == "month" else self.todo.report(*period("month", self.day))
        self.month.show_data(whole["days"])
        self.table.show_data(data["tasks"])

    def export(self):
        first, last = period(self.kind, self.day)
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        path, _ = QFileDialog.getSaveFileName(self, "Save report", str(Path(folder) / f"Pacecrest {first} to {last}.csv"),
                                              "CSV table (*.csv)")
        if not path:
            return
        try:
            self.todo.export(path, first, last)
            self.note.setText(f"Saved {Path(path).name}")
        except OSError as error:
            self.note.setText(f"Could not save: {error.strerror or error}")
        self.note.show()

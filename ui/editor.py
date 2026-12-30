"""The window for adding or changing one task."""
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout

from services.moments import spell_time
from services.todo import COLORS, Task
from ui.elements import RED, Button, Choice, Switch
from ui.focus import AllowedList
from ui.window import GlassWindow, centred

LENGTHS = ((30, "30 min"), (60, "1 h"), (120, "2 h"), (0, "Custom"))
DAYS = (("M", "Monday"), ("T", "Tuesday"), ("W", "Wednesday"), ("T", "Thursday"), ("F", "Friday"),
        ("S", "Saturday"), ("S", "Sunday"))
LONGEST = 12 * 60


class DayButton(Button):
    """A round switch for one weekday."""
    corner = 18

    def __init__(self, letter, name):
        super().__init__(letter)
        self.setCheckable(True)
        self.setFixedSize(38, 38)
        self.setAccessibleName(name)
        self.setToolTip(name)


class TaskEditor(GlassWindow):
    """Emits saved with a Task, or removed with an id."""
    saved = Signal(object)
    removed = Signal(str)

    def __init__(self, like):
        super().__init__(like)
        self.setWindowTitle("Pacecrest task")
        self.task = None
        halves = QHBoxLayout(self.body)
        halves.setContentsMargins(24, 20, 24, 20)
        halves.setSpacing(26)
        column = QVBoxLayout()
        column.setSpacing(9)
        halves.addLayout(column, 1)
        self.allowed = AllowedList()
        halves.addWidget(self.allowed, 1)
        self.head = QLabel()
        self.head.setStyleSheet("font-size:20px;font-weight:700;")
        column.addWidget(self.head)
        self.name = QLineEdit()
        self.name.setMaxLength(80)
        self.name.setPlaceholderText("What do you want to do?")
        self.name.setAccessibleName("Task name")
        self.name.returnPressed.connect(self.save)
        column.addWidget(self.name)

        self.label(column, "How long")
        line = QHBoxLayout()
        line.setSpacing(7)
        self.lengths = QButtonGroup(self)
        for minutes, text in LENGTHS:
            button = Button(text)
            button.setCheckable(True)
            self.lengths.addButton(button, minutes)
            line.addWidget(button, 1)
        self.custom = QLineEdit()
        self.custom.setValidator(QIntValidator(1, LONGEST, self))
        self.custom.setPlaceholderText("Minutes")
        self.custom.setAccessibleName("Minutes")
        self.custom.setFixedWidth(84)
        line.addWidget(self.custom)
        self.lengths.idToggled.connect(lambda i, on: self.custom.setVisible(self.lengths.checkedId() == 0))
        column.addLayout(line)

        self.label(column, "Repeat")
        line = QHBoxLayout()
        self.days = [DayButton(*day) for day in DAYS]
        for button in self.days:
            line.addWidget(button)
            button.toggled.connect(self.explain)
        column.addLayout(line)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        column.addWidget(self.hint)

        line = QHBoxLayout()
        line.addWidget(QLabel("Finish by"), 1)
        self.deadline = Choice()
        self.deadline.setAccessibleName("Finish by")
        self.deadline.addItem("Any time that day", "")
        for half in range(1, 48):
            value = f"{half // 2:02}:{half % 2 * 30:02}"
            self.deadline.addItem(spell_time(value), value)
        line.addWidget(self.deadline)
        column.addLayout(line)
        self.auto = Switch("Check off when the timer ends")
        column.addWidget(self.auto)
        self.focus = Switch("Focus mode while the timer runs")
        self.focus.setToolTip("Pacecrest covers every program and site that is not on the list, and asks you first")
        self.focus.toggled.connect(self.fit)
        column.addWidget(self.focus)
        column.addSpacing(4)
        line = QHBoxLayout()
        self.delete = Button("Delete")
        self.delete.clicked.connect(self.remove)
        cancel = Button("Cancel")
        cancel.clicked.connect(self.close)
        keep = Button("Save task")
        keep.setObjectName("primary")
        keep.clicked.connect(self.save)
        line.addWidget(self.delete)
        line.addStretch()
        line.addWidget(cancel)
        line.addWidget(keep)
        column.addLayout(line)

    @staticmethod
    def label(column, text):
        label = QLabel(text)
        label.setObjectName("group")
        column.addWidget(label)

    def open(self, task=None, count=0, today=None):
        """@param task the task to change, or None for a new one. @param count tasks that exist."""
        self.task, self.today = task, today
        shown = task or Task("", color=COLORS[count % len(COLORS)])
        self.fresh = shown
        self.head.setText("Edit task" if task else "New task")
        self.delete.setVisible(bool(task))
        self.arm(False)
        self.name.setText(shown.name)
        known = shown.minutes in dict(LENGTHS) and shown.minutes
        self.custom.setText("" if known else str(shown.minutes))
        self.lengths.button(shown.minutes if known else 0).setChecked(True)
        self.custom.setVisible(not known)
        for i, button in enumerate(self.days):
            button.setChecked(not shown.once and i in shown.days)
        self.deadline.setCurrentIndex(max(0, self.deadline.findData(shown.deadline)))
        self.auto.setChecked(shown.auto)
        self.allowed.fill(shown.apps, shown.sites)
        self.focus.setChecked(shown.focus)
        self.explain()
        self.mark(False)
        self.hide()
        self.fit()
        self.appear()
        self.name.setFocus()

    def fit(self, *_):
        """Make room for the list while focus mode is on."""
        wide = self.focus.isChecked()
        self.allowed.setVisible(wide)
        self.set_card(centred(760 if wide else 400, max(430, self.body.layout().sizeHint().height())))
        if self.isVisible():
            self.still = None
            self.update()

    def explain(self, *_):
        count = sum(b.isChecked() for b in self.days)
        self.hint.setText("Every day" if count == 7 else "Only today" if not count
                          else "Every week on the chosen days")

    def mark(self, wrong):
        """Point out the field that stops a save."""
        for box, bad in ((self.name, wrong == "name"), (self.custom, wrong == "custom")):
            box.setStyleSheet(f"border:1px solid {RED.name()};" if bad else "")
            if bad:
                box.setFocus()

    def save(self):
        if self.allowed.site.hasFocus() and self.allowed.site.text().strip():
            return self.allowed.add_site()  # Enter in the site box adds the site.
        name = self.name.text().strip()
        minutes = self.lengths.checkedId() or int(self.custom.text() or 0)
        if not name:
            return self.mark("name")
        if not 1 <= minutes <= LONGEST:
            return self.mark("custom")
        days = [i for i, b in enumerate(self.days) if b.isChecked()]
        once = "" if days else self.fresh.once or self.today.isoformat()
        self.close()
        self.saved.emit(replace(self.fresh, name=name, minutes=minutes, days=days, once=once,
                                deadline=self.deadline.currentData(), auto=self.auto.isChecked(),
                                focus=self.focus.isChecked(), apps=self.allowed.apps(),
                                sites=self.allowed.sites()))

    def arm(self, on):
        """The first press on Delete asks, the second one deletes."""
        self.sure = on
        self.delete.setText("Delete for good?" if on else "Delete")
        self.delete.setToolTip("Past days keep this task in the reports")
        self.delete.updateGeometry()

    def remove(self):
        if not self.sure:
            self.arm(True)
            return
        self.close()
        self.removed.emit(self.task.id)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and isinstance(self.focusWidget(), Button):
            self.focusWidget().click()
        else:
            super().keyPressEvent(event)

"""Connects the to-do record with its widget, editor, reports, alerts and the notch."""
from datetime import datetime

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

import windows
from services.moments import clock_text
from services.countdown import Countdown
from services.countdown import spell as length
from services.focus import Focus
from services.todo import Todo, spell
from ui.editor import TaskEditor
from ui.focus import Cover
from ui.reports import Reports
from ui.todo import LARGE, SMALL, Alert, TodoWidget


class Tasks(QObject):
    """Everything about daily tasks that the rest of Pacecrest needs to know."""
    join = Signal(str)          # the page of an online meeting
    later = Signal(object)      # an event to tell of again when it starts

    def __init__(self, path, protect, notch, status):
        """@param status shows a line of text to the person."""
        super().__init__(notch)
        self.todo = Todo(path, protect, self, locked=windows.locked)
        self.notch = notch
        glass = notch.glass
        self.widget = TodoWidget(self.todo, glass)
        self.editor = TaskEditor(glass)
        self.reports = Reports(self.todo, glass)
        self.alert = Alert(glass)
        self.quick, self.bell = Countdown(self), Alert(glass)       # The bell serves quick timers and events.
        self.quick.changed.connect(self.show_on_notch)
        self.quick.finished.connect(self.quick_is_up)
        self.focus = Focus(self.todo, self)
        self.cover = Cover(glass)
        self.focus.asked.connect(self.ask)
        self.focus.cleared.connect(self.cover.leave)
        self.cover.chosen.connect(self.answer)
        large = self.widget.large
        large.add.clicked.connect(self.add)
        large.reports.clicked.connect(self.reports.open)
        large.edit.connect(self.edit)
        self.editor.saved.connect(self.todo.put)
        self.editor.removed.connect(self.todo.remove)
        for signal in (self.todo.changed, self.todo.ticked):
            signal.connect(self.show_on_notch)
        self.done = None        # tasks checked off so far, to notice the next one
        self.todo.changed.connect(self.cheer)
        self.todo.finished.connect(self.time_is_up)
        self.todo.away.connect(self.welcome_back)
        self.todo.failed.connect(status)
        self.cheer()
        screen = QApplication.primaryScreen().availableGeometry()
        self.widget.put(screen.right() - 32, screen.top() + 80, True)

    def restore(self, settings):
        """Use the saved place and size, and keep them up to date."""
        widget = self.widget
        if settings.contains("todo/x"):
            widget.size_name = SMALL if settings.value("todo/size") == SMALL else LARGE
            widget.large.setVisible(widget.size_name == LARGE)
            widget.small.setVisible(widget.size_name == SMALL)
            widget.put(settings.value("todo/x", type=int), settings.value("todo/y", type=int),
                       settings.value("todo/right", type=bool))

        def keep():
            for key, value in (("x", widget.corner.x()), ("y", widget.corner.y()), ("right", widget.right),
                               ("size", widget.size_name)):
                settings.setValue("todo/" + key, value)
        widget.moved.connect(keep)

    def set_shown(self, on):
        self.widget.appear() if on else self.widget.hide()

    def place(self, *_):
        """Screens changed: keep the widget on one of them."""
        self.widget.reshape(True)

    def look_again(self):
        """The palette or strength of the glass changed."""
        self.widget.see()

    def add(self):
        self.editor.open(None, len(self.todo.tasks), self.todo.day)

    def edit(self, key):
        task = self.todo.task(key)
        if task:
            self.editor.open(task, today=self.todo.day)

    def show_on_notch(self):
        if self.quick.running:          # It ends sooner than most tasks, and only one fits.
            self.notch.show_timer(self.quick.name, self.quick.left(), self.quick.share())
            return
        entry = self.todo.entry(self.todo.current) if self.todo.running else None
        if entry:
            self.notch.show_timer(entry.name, entry.left(), entry.share())
        else:
            self.notch.show_timer("", 0, 0)

    def cheer(self):
        """Say so on the notch when one more task is done."""
        done = (self.todo.day, sum(bool(entry.done) for _, entry in self.todo.rows()))
        if self.done and self.done[0] == done[0] and done[1] > self.done[1]:
            self.notch.say("Task done")
        self.done = done

    # Alerts

    def corner(self):
        """The part of the screen where alerts belong."""
        area = self.notch.limits
        return area if area.width() > 300 else QApplication.primaryScreen().availableGeometry()

    def time_is_up(self, key):
        todo, day = self.todo, self.todo.day
        entry = todo.entry(key)
        actions = []
        following = todo.next_open(key)
        if following:
            other = todo.entry(following)
            actions.append((f"Start {other.name} ({spell(other.left())})", self.on(day, todo.start, following)))
        actions.append(("Add 15 more minutes", self.on(day, todo.more, key)))
        if entry.done:
            actions.append(("Undo check-off", self.on(day, todo.check, key, False)))
        else:
            actions.insert(0, ("Mark complete", self.on(day, todo.check, key, True)))
        actions.append(("Close", lambda: None))
        QApplication.beep()
        self.alert.tell(f"{entry.name}: time is up", f"{spell(entry.spent)} done."
                        + (" Checked off for you." if entry.done else ""), True, actions, self.corner())

    def quick_is_up(self, name, seconds):
        QApplication.beep()
        self.bell.tell("Time is up" if name == "Timer" else f"{name}: time is up", f"{length(seconds)} are over.", True,
                       [("Close", lambda: None), ("5 more minutes", lambda: self.quick.start(300, name)),
                        ("Start again", lambda: self.quick.start(seconds, name))], self.corner())

    def event_soon(self, event):
        """A calendar event starts in a few minutes, or right now."""
        minutes = round((event.start - datetime.now()).total_seconds() / 60)
        actions = [("Join the meeting", lambda: self.join.emit(event.link))] if event.link else []
        if minutes > 0:
            actions.append(("Remind me when it starts", lambda: self.later.emit(event)))
        QApplication.beep()
        self.bell.tell(event.title[:80] or "Calendar event", f"Starts in {minutes} min, at {clock_text(event.start)}."
                       if minutes > 0 else "Starts now.", None, [*actions, ("Close", lambda: None)], self.corner())

    def welcome_back(self, key):
        todo, day = self.todo, self.todo.day
        entry = todo.entry(key)
        if entry:
            self.alert.tell(f"{entry.name} is paused", "The timer stopped while the computer was locked or asleep. "
                            f"{spell(entry.left())} left.", False,
                            [("Resume", self.on(day, todo.start, key)), ("Stay paused", lambda: None)], self.corner())

    # Focus mode

    def ask(self, kind, key, name, front):
        """Cover what is not on the list and offer to add it."""
        self.cover.ask(kind, key, name, self.focus.task().name, front)

    def answer(self, choice):
        kind, key, name, front = self.cover.about
        if choice == "add":
            self.focus.allow(kind, key, name)
        elif choice == "pass":
            self.focus.let_through(kind, key)
        elif choice == "minimize":
            windows.minimize(front.hwnd)
            self.cover.leave()
        elif choice == "end":
            self.focus.skip()

    def on(self, day, act, *values):
        """Do something only while the list still shows the day the alert was about."""
        return lambda: act(*values) if self.todo.day == day else None

    def stop(self):
        self.focus.stop(wait=True)
        self.todo.stop()
        self.quick.timer.stop()
        for window in (self.cover, self.bell, self.alert, self.editor, self.reports, self.widget):
            window.close()

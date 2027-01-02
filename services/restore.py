"""Resumes a workspace step by step from a timer, so the notch never waits.

It runs only after a click, stops when Windows locks, and never closes anything.
"""
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from services.window_layout import Desk, target_box
from services.workspaces import check, file_problem, link_problem, program_problem

WAIT = 20.0         # seconds a program gets to show its window
TICK = 250          # milliseconds

# states of one step
WAITING, OPENING, READY, SKIPPED, FAILED = "Waiting", "Opening", "Ready", "Skipped", "Failed"


class Step:
    def __init__(self, kind, name, what):
        self.kind, self.name, self.what = kind, name, what
        self.state, self.note = WAITING, ""

    def set(self, state, note=""):
        self.state, self.note = state, note


class Restore(QObject):
    changed = Signal()
    finished = Signal(str)          # one sentence about the outcome

    def __init__(self, desk=None, browse=None, private=lambda: (), parent=None, clock=time.monotonic):
        """@param browse opens a link and returns True on success."""
        super().__init__(parent)
        self.desk, self.browse, self.private, self.clock = desk or Desk(), browse, private, clock
        self.timer = QTimer(self)
        self.timer.setInterval(TICK)
        self.timer.timeout.connect(self.tick)
        self.space, self.steps, self.groups = None, [], {}

    @property
    def running(self):
        return self.timer.isActive()

    def start(self, space):
        """@return "" when resuming has begun, else why not."""
        if self.running:
            return "Another workspace is still opening"
        if self.desk.locked():
            return "Windows is locked"
        try:
            check(space)
        except ValueError as error:
            return str(error)
        self.space = space
        self.steps = [Step("app", app.name, app) for app in space.apps]
        self.steps += [Step("file", Path(path).name, path) for path in space.files]
        self.steps += [Step("link", url, url) for url in space.links]
        self.groups = {}
        for step in self.steps:
            if step.kind == "app":
                self.groups.setdefault(step.what.exe, []).append(step)
        open_now = self.desk.windows(self.private())
        private = {name.casefold() for name in self.private()}
        self.before = {window.hwnd for window in open_now}
        self.waiting = {}
        for exe, steps in self.groups.items():
            have = [window for window in open_now if window.exe == exe]
            if exe in private:
                self.mark(steps, SKIPPED, "On your list of private apps")
            elif have:
                self.settle(steps, have, True)
            else:
                app = steps[0].what
                try:
                    if problem := program_problem(app.target):
                        raise OSError(problem)
                    self.desk.launch(app)
                except FileNotFoundError:
                    self.mark(steps, FAILED, "Not installed any more")
                except OSError as error:
                    needs = getattr(error, "winerror", 0) == 740
                    self.mark(steps, FAILED, "Needs administrator rights. Open it yourself." if needs
                              else "Could not be started")
                else:
                    self.mark(steps, OPENING)
                    self.waiting[exe] = self.clock() + WAIT
        self.timer.start()
        self.changed.emit()
        return ""

    def mark(self, steps, state, note=""):
        for step in steps:
            step.set(state, note)

    def settle(self, steps, have, running):
        """Place what can be told apart. Windows that cannot are left where they are."""
        if self.space.layout == "Leave where they open":
            self.mark(steps, READY)
        elif len(steps) == 1 and len(have) == 1:
            app = steps[0].what
            screens = self.desk.monitors()
            good = bool(screens) and self.desk.place(have[0].hwnd, target_box(app, screens), app.state)
            steps[0].set(READY, "" if good else "Open, but it could not be positioned")
        else:
            self.mark(steps, READY, "Several windows, left as they are" if len(have) > 1 or running and len(steps) > 1
                      else "Open. Arrange its other windows yourself")

    def tick(self):
        if self.desk.locked():
            self.cancel("Stopped because Windows was locked")
            return
        if self.waiting:
            now = self.desk.windows(self.private())
            for exe, until in list(self.waiting.items()):
                fresh = [window for window in now if window.exe == exe and window.hwnd not in self.before]
                if fresh:
                    self.settle(self.groups[exe], fresh, False)
                    del self.waiting[exe]
                elif self.clock() > until:
                    self.mark(self.groups[exe], FAILED, "No window appeared in time")
                    del self.waiting[exe]
            self.changed.emit()
            return
        self.open_rest()
        self.end()

    def open_rest(self):
        """Files and links come after the programs."""
        for step in self.steps:
            if step.state != WAITING:
                continue
            if step.kind == "file":
                if not Path(step.what).exists():
                    step.set(FAILED, "Not found")
                elif problem := file_problem(step.what):
                    step.set(SKIPPED, problem)
                else:
                    try:
                        self.desk.open_file(step.what)
                        step.set(READY)
                    except OSError:
                        step.set(FAILED, "Could not be opened")
            elif step.kind == "link":
                good = not link_problem(step.what) and self.browse and self.browse(step.what)
                step.set(READY if good else FAILED, "" if good else "Could not be opened")

    def end(self):
        self.timer.stop()
        self.changed.emit()
        self.finished.emit(self.summary())

    def summary(self):
        bad = [s for s in self.steps if s.state in (FAILED, SKIPPED)]
        odd = [s for s in self.steps if s.state == READY and s.note]
        if not bad and not odd:
            return f"{self.space.name} is ready"
        if not bad:
            return f"{self.space.name} is open. Check the window positions."
        missing = sum(s.kind == "file" and s.note == "Not found" for s in bad)
        if missing == len(bad):
            return "Workspace resumed. " + ("One document could not be found." if missing == 1
                                            else f"{missing} documents could not be found.")
        return f"Resumed with problems: {len(bad)} of {len(self.steps)} did not open"

    def cancel(self, why="Stopped. What is already open stays open."):
        if not self.running:
            return
        self.timer.stop()
        for step in self.steps:
            if step.state in (WAITING, OPENING):
                step.set(SKIPPED, "Not waited for")
        self.waiting = {}
        self.changed.emit()
        self.finished.emit(why)

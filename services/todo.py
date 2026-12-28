"""Daily tasks: the routine, one honest timer, and a record of every day.

The record keeps its own copy of each task's name and goal, so editing a task later never
rewrites the past. Everything stays in one file on this computer.
"""
import csv
import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QTimer, Signal

EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]
COLORS = ["#ffb340", "#64d2ff", "#bf5af2", "#30d158", "#ff6482", "#5e9bff"]
MORE = 15 * 60          # seconds added by "15 more minutes"
ASLEEP = 30             # a longer gap between ticks means the computer slept
SAVE_EVERY = 30         # seconds of running time between saves
LONGEST_GAP = 400       # days filled in after a long break

ON_TIME, LATE, PARTIAL, MISSED, OPEN = "on time", "late", "partial", "missed", "open"


@dataclass
class Task:
    """Something to do. Without days it happens once, on the day in once."""
    name: str
    minutes: int = 60
    days: list = field(default_factory=lambda: EVERY_DAY[:])
    deadline: str = ""      # "HH:MM", or empty for any time that day
    auto: bool = True       # check off when the timer ends
    once: str = ""
    color: str = COLORS[0]
    focus: bool = False     # keep other programs and sites covered while the timer runs
    apps: list = field(default_factory=list)    # allowed programs as [file name, name]
    sites: list = field(default_factory=list)   # allowed sites, such as "example.com"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def due(self, day):
        return day.isoformat() == self.once if self.once else day.weekday() in self.days


@dataclass
class Entry:
    """One task on one day."""
    name: str
    goal: int               # planned seconds
    deadline: str = ""
    color: str = COLORS[0]
    auto: bool = True
    spent: float = 0.0
    extra: int = 0          # seconds added on the day, kept apart from the plan
    done: str = ""          # local time of the check-off

    def left(self):
        return max(0.0, self.goal + self.extra - self.spent)

    def share(self):
        return min(1.0, self.spent / max(1, self.goal + self.extra))

    def status(self, day, today):
        """@param day the day this entry belongs to. @return one of the five states."""
        if self.done:
            when = datetime.fromisoformat(self.done)
            in_time = when.date() == day and (not self.deadline or when.strftime("%H:%M") <= self.deadline)
            return ON_TIME if in_time else LATE
        if day >= today:
            return OPEN
        return PARTIAL if self.spent >= 60 else MISSED


class Todo(QObject):
    """Holds the tasks and the record, and runs at most one timer."""
    changed = Signal()          # tasks, checks or the running task are different
    ticked = Signal()           # one more second
    finished = Signal(str)      # a timer reached its goal
    away = Signal(str)          # back at a timer that was paused by sleep or lock
    failed = Signal(str)

    def __init__(self, path=None, protect=None, parent=None, now=datetime.now, seconds=time.monotonic,
                 locked=lambda: False):
        """@param protect encrypts and decrypts bytes. @param locked tells if the screen is locked."""
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.now, self.seconds, self.locked = now, seconds, locked
        self.tasks = []
        self.days = {}          # iso date -> {task id: Entry}
        self.current = ""       # task shown with the large clock
        self.running = False
        self.interrupted = False
        self.day = self.today()
        self.last = self.saved = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.load()
        self.roll()
        self.midnight = QTimer(self)
        self.midnight.timeout.connect(self.roll)
        self.midnight.start(20000)

    def today(self):
        return self.now().date()

    # Storage

    def load(self):
        if not self.path or not Path(self.path).exists():
            return
        try:
            data = json.loads(self.protect(Path(self.path).read_bytes(), True))
            self.tasks = [Task(**row) for row in data["tasks"]]
            self.days = {day: {key: Entry(**row) for key, row in rows.items()}
                         for day, rows in data["days"].items()}
        except (OSError, ValueError, TypeError, KeyError):
            self.tasks, self.days = [], {}
            try:  # Keep the unreadable file, so a new save cannot destroy the record.
                Path(self.path).replace(Path(self.path).with_suffix(f".unreadable-{int(time.time())}"))
            except OSError:
                self.path = None

    def save(self):
        self.saved = self.seconds()
        if not self.path:
            return
        data = json.dumps({"tasks": [asdict(t) for t in self.tasks],
                           "days": {day: {key: asdict(e) for key, e in rows.items()}
                                    for day, rows in self.days.items()}})
        try:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(data.encode())
            out = QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.failed.emit(f"To-do list not saved: {error}")

    # Days

    def roll(self):
        """Open every day up to today. A running timer stays on the day it started."""
        today = self.today()
        known = max(self.days, default="")
        day = max(date.fromisoformat(known) + timedelta(1), today - timedelta(LONGEST_GAP)) if known else today
        new = False
        while day <= today:
            self.days[day.isoformat()] = {t.id: self.entry_for(t) for t in self.tasks if t.due(day)}
            day += timedelta(1)
            new = True
        if not self.running and self.day != today:
            self.day, self.current, new = today, "", True
        if new:
            self.save()
            self.changed.emit()

    @staticmethod
    def entry_for(task):
        return Entry(task.name, task.minutes * 60, task.deadline, task.color, task.auto)

    def rows(self):
        """Today's entries in the order of the task list."""
        rows = self.days.get(self.day.isoformat(), {})
        order = {t.id: i for i, t in enumerate(self.tasks)}
        return sorted(rows.items(), key=lambda row: order.get(row[0], len(order)))

    def entry(self, key):
        return self.days.get(self.day.isoformat(), {}).get(key)

    def task(self, key):
        return next((t for t in self.tasks if t.id == key), None)

    # Editing

    def put(self, task):
        """Add a task, or replace the one with the same id. Only today and later change."""
        for i, old in enumerate(self.tasks):
            if old.id == task.id:
                self.tasks[i] = task
                break
        else:
            self.tasks.append(task)
        rows = self.days.setdefault(self.day.isoformat(), {})
        old = rows.get(task.id)
        if task.due(self.day):
            new = self.entry_for(task)
            if old:
                new.spent, new.extra, new.done = old.spent, old.extra, old.done
            rows[task.id] = new
        elif old and not old.spent and not old.done:
            self.drop(task.id)
        self.commit()

    def remove(self, key):
        """Stop a task. Days that are already recorded keep it."""
        self.tasks = [t for t in self.tasks if t.id != key]
        old = self.entry(key)
        if old and not old.spent and not old.done:
            self.drop(key)
        elif key == self.current:
            self.pause()
            self.current = ""
        self.commit()

    def drop(self, key):
        if key == self.current:
            self.halt()
            self.current = ""
        self.days[self.day.isoformat()].pop(key, None)

    def commit(self):
        self.save()
        self.changed.emit()

    # Timer

    def start(self, key):
        """Run one task. Any other timer pauses first."""
        self.credit()
        entry = self.entry(key)
        if not entry:
            return
        if entry.left() <= 0:
            entry.extra = int(entry.spent - entry.goal) + MORE
        self.current, self.running, self.interrupted = key, True, False
        self.last = self.seconds()
        self.timer.start(1000)
        self.commit()

    def pause(self):
        self.credit()
        self.halt()
        self.commit()

    def toggle(self, key):
        self.pause() if self.running and self.current == key else self.start(key)

    def halt(self):
        self.running = self.interrupted = False
        self.timer.stop()

    def credit(self):
        """Count the time since the last look, unless the computer slept through it."""
        if not self.running:
            return True
        now = self.seconds()
        passed, self.last = now - self.last, now
        if passed > ASLEEP:
            return False
        entry = self.entry(self.current)
        entry.spent += min(passed, entry.left())
        return True

    def tick(self):
        if self.interrupted:
            if not self.locked():
                self.halt()
                self.away.emit(self.current)
            return
        awake = self.credit()
        if not awake or self.locked():
            self.running, self.interrupted = False, True  # Keep ticking to notice the return.
            self.commit()
            return
        entry = self.entry(self.current)
        if entry.left() <= 0:
            key = self.current
            self.halt()
            if entry.auto and not entry.done:
                entry.done = self.stamp()
            self.commit()
            self.finished.emit(key)
            return
        if self.seconds() - self.saved > SAVE_EVERY:
            self.save()
        self.ticked.emit()

    def stamp(self):
        return self.now().replace(microsecond=0, tzinfo=None).isoformat()

    def check(self, key, on=None):
        """Mark a task complete, or open it again."""
        entry = self.entry(key)
        if not entry:
            return
        on = not entry.done if on is None else on
        if on and key == self.current:
            self.credit()
            self.halt()
        entry.done = self.stamp() if on else ""
        if on and key == self.current:
            self.current = ""
        self.commit()

    def more(self, key):
        """Keep going for 15 minutes. A task that was checked off stays checked off."""
        entry = self.entry(key)
        if entry:
            entry.extra = int(max(entry.spent, entry.goal) - entry.goal) + MORE
            self.start(key)

    def next_open(self, key=""):
        """The next task that is not done, after the given one."""
        rows = self.rows()
        at = next((i for i, row in enumerate(rows) if row[0] == key), -1)
        return next((k for k, e in rows[at + 1:] + rows[:at + 1] if not e.done and k != key), "")

    def progress(self):
        """@return (seconds counted towards today's plan, seconds planned)."""
        rows = [e for _, e in self.rows()]
        return sum(e.goal if e.done else min(e.spent, e.goal) for e in rows), sum(e.goal for e in rows)

    def stop(self):
        """Count the last seconds and save. Call when the app closes."""
        self.credit()
        self.halt()
        self.save()

    # Reports

    def report(self, first, last):
        """Add up the days from first to last, both included.

        @return dict with planned and spent seconds, a count per status, one row per task
        and one (day, seconds, state) per day.
        """
        today = self.today()
        counts = dict.fromkeys((ON_TIME, LATE, PARTIAL, MISSED, OPEN), 0)
        tasks, days, planned, spent = {}, [], 0, 0.0
        day = first
        while day <= last:
            entries = self.days.get(day.isoformat(), {})
            states = []
            for key, e in entries.items():
                state = e.status(day, today)
                states.append(state)
                counts[state] += 1
                planned += e.goal
                spent += e.spent
                row = tasks.setdefault(key, {"name": e.name, "color": e.color, "planned": 0, "spent": 0.0,
                                             "on_time": 0, "count": 0, "streak": self.streak(key)})
                row.update(name=e.name, color=e.color, planned=row["planned"] + e.goal,
                           spent=row["spent"] + e.spent, on_time=row["on_time"] + (state == ON_TIME),
                           count=row["count"] + 1)
            days.append((day, sum(e.spent for e in entries.values()), self.day_state(states)))
            day += timedelta(1)
        return {"planned": planned, "spent": spent, "counts": counts, "tasks": list(tasks.values()),
                "days": days, "total": sum(counts.values())}

    @staticmethod
    def day_state(states):
        """The worst state decides the colour of a day."""
        return next((s for s in (MISSED, OPEN, PARTIAL, LATE, ON_TIME) if s in states), "")

    def streak(self, key):
        """Planned days in a row that ended done. Today counts once it is done."""
        run = 0
        today = self.today()
        for iso in sorted(self.days, reverse=True):
            entry = self.days[iso].get(key)
            if not entry:
                continue
            state = entry.status(date.fromisoformat(iso), today)
            if state in (ON_TIME, LATE):
                run += 1
            elif state != OPEN:
                break
        return run

    def export(self, path, first, last):
        """Write one line per task and day."""
        today = self.today()
        with open(path, "w", newline="", encoding="utf-8-sig") as out:
            sheet = csv.writer(out)
            sheet.writerow(["Date", "Task", "Planned minutes", "Spent minutes", "Deadline", "Completed at", "Result"])
            for iso in sorted(self.days):
                day = date.fromisoformat(iso)
                if first <= day <= last:
                    for e in self.days[iso].values():
                        name = "'" + e.name if e.name[:1] in "=+-@" else e.name  # Never run as a formula.
                        sheet.writerow([iso, name, round(e.goal / 60), round(e.spent / 60, 1), e.deadline,
                                        e.done.replace("T", " "), e.status(day, today)])


def spell(seconds):
    """Format a length of time for reading: 45 min, 2 h, 1 h 20 min."""
    minutes = int(seconds // 60)
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return f"{hours} h {minutes} min"
    return f"{hours} h" if hours else f"{minutes} min"


def spell_time(value):
    """Format "20:00" as 8:00 PM."""
    hour, minute = (int(part) for part in value.split(":"))
    return f"{hour % 12 or 12}:{minute:02} {'PM' if hour >= 12 else 'AM'}"

"""Decides which message the notch shows: what matters most first, without opening and closing again and again."""
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

ROUTINE, ADJUST, URGENT = 0, 1, 2      # news, something the person is changing now, something that cannot wait
KINDS = ("sound", "screen", "power", "bluetooth", "keys", "progress")      # what Settings can turn off
HOLDS = {"Short (1.5 seconds)": 1500, "Normal (2 seconds)": 2000, "Long (4 seconds)": 4000}
LONG = 4000             # ms at least for what cannot wait
STALE = 6.0             # seconds after which a message that had to wait is old news


@dataclass(frozen=True)
class Note:
    """One thing to show. level draws a bar from 0 to 1. kind "message" is Pacecrest's own and is never off.

    loud brings a tucked notch out for it. label stands before the bar of something that runs.
    """
    kind: str
    text: str
    mark: str = "check"
    level: float | None = None
    rank: int = ROUTINE
    color: str = ""
    loud: bool = False
    label: str = ""


def volume(level, muted):
    percent = round(level * 100)
    if muted:
        return Note("sound", "Muted", "muted", rank=ADJUST, loud=True)
    return Note("sound", f"Volume {percent}%", "louder" if percent else "quieter", level, ADJUST, loud=True)


def microphone(muted):
    return Note("sound", "Microphone muted" if muted else "Microphone on", "mic_off" if muted else "mic",
                rank=ADJUST, loud=True)


def output(name, headphones):
    return Note("sound", name, "headphones" if headphones else "louder", loud=True)


def brightness(percent):
    return Note("screen", f"Brightness {percent}%", "sun", percent / 100, ADJUST, loud=True)


def saver(on, battery):
    charge = f" \u2022 {battery.percent}%" if battery else ""
    return Note("power", f"Battery saver {'on' if on else 'off'}{charge}", "saver", loud=True)


def lock(name, on):
    return Note("keys", f"{name} {'on' if on else 'off'}", "caps", rank=ADJUST, loud=True)


def running(label, share=None, mark="transfer"):
    """Something with a start and an end. share is 0 to 1, or None when Pacecrest cannot know it."""
    if share is None:
        return Note("progress", label, mark)
    return Note("progress", f"{label} {round(share * 100)}%", mark, share, label=label)


class Hud(QObject):
    """Takes notes from everywhere and says one at a time. show carries a Note, or None to end."""
    show = Signal(object)

    def __init__(self, parent=None, clock=time.monotonic):
        super().__init__(parent)
        self.clock = clock
        self.kinds = set(KINDS)
        self.on = True
        self.hold = 2000
        self.current = None
        self.full = lambda: False   # whether a program fills the screen, so that Windows keeps it to itself
        self.ongoing = None     # progress of something that runs; shown whenever nothing else is
        self.waiting = {}       # kind: (note, since when). Only the newest of a kind waits.
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.expire)

    def wants(self, kind):
        return kind == "message" or self.on and kind in self.kinds

    def duration(self, note):
        return max(self.hold, LONG) if note.rank == URGENT else self.hold

    def post(self, note):
        """@return False when it is not to be shown: turned off in Settings, or over a full screen."""
        if not self.wants(note.kind) or note.kind != "message" and self.full():
            return False
        if self.current and note.kind != self.current.kind and note.rank < self.current.rank:
            self.waiting[note.kind] = note, self.clock()
            return True
        self.waiting.pop(note.kind, None)
        self.current = note
        self.timer.start(self.duration(note))
        self.show.emit(note)
        return True

    def progress(self, note):
        """@param note what is running now, or None when it ended. It waits behind every message."""
        if note and not self.wants(note.kind):
            note = None
        changed, self.ongoing = note != self.ongoing, note
        if changed and not self.current:
            self.show.emit(note)

    def expire(self):
        """The message had its time. Show what waited, else what still runs, else nothing."""
        self.timer.stop()
        self.current = None
        now = self.clock()
        self.waiting = {kind: row for kind, row in self.waiting.items() if now - row[1] < STALE and self.wants(kind)}
        if self.waiting:
            kind = max(self.waiting, key=lambda k: (self.waiting[k][0].rank, self.waiting[k][1]))
            self.post(self.waiting.pop(kind)[0])
        else:
            self.show.emit(self.ongoing)

    def clear(self):
        """Drop every message, for example when the notch opens."""
        self.timer.stop()
        self.current = None
        self.waiting.clear()

    def configure(self, on, kinds, hold):
        self.on, self.kinds, self.hold = on, set(kinds), hold
        if self.ongoing and not self.wants(self.ongoing.kind):
            self.ongoing = None
            if not self.current:
                self.show.emit(None)
        if self.current and not self.wants(self.current.kind):
            self.expire()

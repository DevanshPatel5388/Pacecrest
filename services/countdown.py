"""One quick timer that needs no task, such as for tea or a break."""
import re
import time

from PySide6.QtCore import QObject, QTimer, Signal

LONGEST = 24 * 60 * 60
PART = r"(\d{1,4}(?:[.,]\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b"
UNITS = {"h": 3600, "m": 60, "s": 1}


def spell(seconds):
    """@return for example 1 h 30 min."""
    parts = ((seconds // 3600, "h"), (seconds % 3600 // 60, "min"), (seconds % 60, "s"))
    return " ".join(f"{count} {unit}" for count, unit in parts if count)


def asked(text):
    """Understand "10 min", "timer 5", "1h 30m pasta" and "tea 4 minutes".

    @return (seconds, name), or None when this is not about a timer.
    """
    text = " ".join(text.split())
    said = re.search(r"\btimer\b", text, re.I)
    rest = re.sub(r"\b(?:set|start|a|an|timer|for)\b", " ", text, flags=re.I) if said else text
    found = list(re.finditer(PART, rest, re.I))
    if found:
        if not said and (found[0].start() > 0 and found[-1].end() < len(rest.rstrip())):
            return None         # Words on both sides: a sentence, not a timer.
        seconds = sum(float(part[1].replace(",", ".")) * UNITS[part[2][0].lower()] for part in found)
        name = re.sub(PART, " ", rest, flags=re.I)
    elif said:
        alone = re.search(r"\b(\d{1,4})\b", rest)
        if not alone:
            return None
        seconds, name = int(alone[1]) * 60, rest.replace(alone[1], " ", 1)
    else:
        return None
    seconds, name = round(seconds), " ".join(name.split()).strip(" ,.-")
    if not 1 <= seconds <= LONGEST or len(name) > 40:
        return None
    return seconds, name[:1].upper() + name[1:]


class Countdown(QObject):
    """Counts down by the clock on the wall, so sleep does not stretch it."""
    changed = Signal()
    finished = Signal(str, int)     # name, seconds it was set to

    def __init__(self, parent=None, now=time.time):
        super().__init__(parent)
        self.now = now
        self.name, self.whole, self.end = "", 0, 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.tick)

    @property
    def running(self):
        return self.whole > 0

    def start(self, seconds, name=""):
        self.name, self.whole, self.end = name or "Timer", seconds, self.now() + seconds
        self.timer.start()
        self.changed.emit()

    def stop(self):
        self.whole = 0
        self.timer.stop()
        self.changed.emit()

    def left(self):
        return max(0.0, self.end - self.now())

    def share(self):
        return 1 - self.left() / self.whole if self.whole else 0.0

    def tick(self):
        if self.running and self.left() <= 0:
            name, whole = self.name, self.whole
            self.stop()
            self.finished.emit(name, whole)
        else:
            self.changed.emit()

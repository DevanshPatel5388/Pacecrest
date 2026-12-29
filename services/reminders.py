"""Reminds of the next calendar event a few minutes before it starts."""
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

BEFORE = timedelta(minutes=5)
LATE = timedelta(minutes=1)     # An event that began longer ago is not news any more.


class Reminders(QObject):
    """Looks at the events every few seconds and tells of each one once."""
    due = Signal(object)

    def __init__(self, agenda, parent=None, now=datetime.now):
        super().__init__(parent)
        self.agenda, self.now = agenda, now
        self.enabled = True
        self.told = set()
        self.again = {}         # events to tell of once more when they start
        self.timer = QTimer(self)
        self.timer.setInterval(5000)
        self.timer.timeout.connect(self.look)

    @staticmethod
    def key(event):
        return event.start, event.title

    def look(self):
        now = self.now()
        self.told = {key for key in self.told if key[0] > now - timedelta(days=1)}
        if not self.enabled:
            return
        for event in self.agenda.events:
            if event.all_day or not now - LATE <= event.start <= now + BEFORE:
                continue
            key = self.key(event)
            if key not in self.told:
                self.told.add(key)
                self.due.emit(event)
                return          # One at a time. Another one follows with the next look.
            if key in self.again and event.start <= now:
                del self.again[key]
                self.due.emit(event)
                return

    def at_start(self, event):
        """Tell of this event once more when it begins."""
        self.again[self.key(event)] = event

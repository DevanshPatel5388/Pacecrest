"""Calendar events from a file or a private link the person adds.

The link is read over HTTPS every
15 minutes while a link is set, and is stored encrypted because it opens the calendar.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QThread, QTimer, Signal

LIMIT = 10 * 1024**2
MEETINGS = ("zoom.us", "meet.google.com", "teams.microsoft.com", "teams.live.com", "webex.com", "whereby.com",
            "meet.jit.si", "gotomeeting.com", "goto.com")


@dataclass(frozen=True, order=True)
class Event:
    """One event, in local time."""
    start: datetime
    end: datetime
    title: str
    all_day: bool = False
    link: str = field(default="", compare=False)    # page of the online meeting

    def when(self):
        if self.all_day:
            return "All day"
        return f"{clock_text(self.start)} \u2013 {clock_text(self.end)}"


def meeting_link(row):
    """Find the address of an online meeting in an event. Only known meeting services count."""
    for name in ("X-GOOGLE-CONFERENCE", "X-MICROSOFT-SKYPETEAMSMEETINGURL", "URL", "LOCATION", "DESCRIPTION"):
        for link in re.findall(r"https://[^\s<>\"'\\]+", str(row.get(name, ""))[:20000]):
            link = link.rstrip(".,;)]>")
            try:
                host = (urlsplit(link).hostname or "").lower()
            except ValueError:
                continue
            if any(host == place or host.endswith("." + place) for place in MEETINGS):
                return link
    return ""


def clock_text(moment):
    return moment.strftime("%I:%M %p").lstrip("0")


def local(value):
    """Turn a calendar date or time into a local time without a zone."""
    if not isinstance(value, datetime):
        return datetime(value.year, value.month, value.day)
    return value.astimezone().replace(tzinfo=None) if value.tzinfo else value


def fetch(source):
    """Read calendar text from a local file or an https link."""
    source = source.strip()
    if source.lower().startswith("webcal://"):
        source = "https://" + source[9:]
    if source.lower().startswith("https://"):
        with urlopen(Request(source, headers={"User-Agent": "Pacecrest"}), timeout=15) as reply:
            if not reply.url.lower().startswith("https://"):
                raise ValueError("Insecure redirect")
            data = reply.read(LIMIT + 1)
    elif "://" in source:
        raise ValueError("Use an https link")
    else:
        with Path(source).open("rb") as file:
            data = file.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Calendar too large")
    return data


def parse(data, today):
    """Expand repeating events around today. @return sorted events."""
    import icalendar
    import recurring_ical_events
    found = []
    rows = recurring_ical_events.of(icalendar.Calendar.from_ical(data)).between(
        today - timedelta(days=15), today + timedelta(days=45))
    for row in rows:
        if str(row.get("STATUS", "")).upper() == "CANCELLED":
            continue
        first = row["DTSTART"].dt
        last = row["DTEND"].dt if "DTEND" in row else first + row["DURATION"].dt if "DURATION" in row else first
        found.append(Event(local(first), local(last), str(row.get("SUMMARY", "Busy")),
                           not isinstance(first, datetime), meeting_link(row)))
    return sorted(found)


def on_day(events, day):
    """Events touching one day, all-day ones first."""
    begin = datetime(day.year, day.month, day.day)
    end = begin + timedelta(days=1)
    rows = [e for e in events if e.start < end and (e.end > begin or e.start >= begin)]
    return sorted(rows, key=lambda e: (not e.all_day, e.start))


class Loader(QThread):
    """Reads one calendar off the interface thread."""
    done = Signal(object, str)

    def __init__(self, source, parent):
        super().__init__(parent)
        self.source = source

    def run(self):
        try:
            self.done.emit(parse(fetch(self.source), date.today()), "")
        except Exception as error:  # Calendars come from outside; a bad one must not end Pacecrest.
            self.done.emit([], str(error)[:80] or type(error).__name__)


class Agenda(QObject):
    """Keeps the current events and refreshes them."""
    changed = Signal()
    failed = Signal(str)

    def __init__(self, path=None, protect=None, parent=None):
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.source = ""
        self.events = []
        self.loader = None
        self.timer = QTimer(self)
        self.timer.setInterval(15 * 60 * 1000)
        self.timer.timeout.connect(self.refresh)

    def restore(self):
        try:
            self.source = self.protect(self.path.read_bytes(), True).decode()
        except (OSError, ValueError, TypeError, AttributeError):
            self.source = ""
        if self.source:
            self.timer.start()
            self.refresh()

    def set_source(self, source):
        """Use another calendar. An empty source removes the saved one."""
        self.source = source.strip()
        self.events = []
        self.changed.emit()
        if self.path:
            try:
                if self.source:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    self.path.write_bytes(self.protect(self.source.encode()))
                else:
                    self.path.unlink(missing_ok=True)
            except OSError as error:
                self.failed.emit(f"Could not save the calendar \u2022 {error}")
        if self.source:
            self.timer.start()
            self.refresh()
        else:
            self.timer.stop()

    def refresh(self):
        if self.loader and self.loader.isRunning():
            return
        self.loader = Loader(self.source, self)
        self.loader.done.connect(self.receive)
        self.loader.start()

    def receive(self, events, error):
        if self.sender() and self.sender().source != self.source:
            self.refresh() if self.source else None
            return
        if error:
            self.failed.emit(f"Calendar not read \u2022 {error}")
            return
        self.events = events
        self.changed.emit()

    def stop(self):
        self.timer.stop()
        if self.loader:
            self.loader.wait(16000)

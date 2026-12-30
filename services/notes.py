"""Quick notes, saved while they are written. The file is encrypted for this Windows user."""
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QTimer, Signal

from services.moments import clock_text

SOON = 500              # ms after the last key until a note is saved


@dataclass
class Note:
    id: str
    text: str
    at: str             # ISO time of the last change

    @property
    def title(self):
        return next((line.strip() for line in self.text.splitlines() if line.strip()), "")

    def when(self, now=None):
        """The time in words that suit its age."""
        at, now = datetime.fromisoformat(self.at), now or datetime.now()
        days = (now.date() - at.date()).days
        if days <= 0:
            return f"Today {clock_text(at)}"
        if days == 1:
            return f"Yesterday {clock_text(at)}"
        return f"{at.day} {at:%B}" + ("" if at.year == now.year else f" {at.year}")


class Notes(QObject):
    """All notes, the newest first."""
    changed = Signal()
    failed = Signal(str)
    kind = Note

    def __init__(self, path, protect, parent=None):
        """@param path file to keep them in, or None to keep them in memory only."""
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.rows = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(SOON)
        self.timer.timeout.connect(self.save)
        self.load()

    def load(self):
        if not self.path or not self.path.exists():
            return
        try:
            rows = [Note(**row) for row in json.loads(self.protect(self.path.read_bytes(), True))]
            for row in rows:
                row.when()
                row.title
            self.rows = rows
        except (OSError, ValueError, TypeError, AttributeError):
            try:                # Keep the unreadable file instead of writing over it.
                self.path.replace(self.path.with_suffix(".unreadable"))
            except OSError:
                self.path = None

    def save(self):
        self.timer.stop()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw, out = self.protect(json.dumps([asdict(row) for row in self.rows]).encode()), QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.failed.emit(f"Notes not saved: {error}")

    def stop(self):
        if self.timer.isActive():
            self.save()

    def get(self, key):
        return next((row for row in self.rows if row.id == key), None)

    def put(self, key, text):
        """Write a note. An empty key starts a new one; an empty text removes it. @return its key."""
        row = self.get(key)
        if not text.strip():
            if row:
                self.remove(key)
            return ""
        now = datetime.now().isoformat(timespec="seconds")
        if row is None:
            row = self.kind(uuid.uuid4().hex, text, now)
            self.rows.insert(0, row)
        elif row.text != text:
            row.text, row.at = text, now
        else:
            return key
        self.timer.start()
        self.changed.emit()
        return row.id

    def remove(self, key):
        """@return a function that brings the note back."""
        row = self.get(key)
        if not row:
            return lambda: None
        at = self.rows.index(row)
        self.rows.remove(row)

        def restore():
            self.rows.insert(min(at, len(self.rows)), row)
            self.timer.start()
            self.changed.emit()
        self.timer.start()
        self.changed.emit()
        return restore

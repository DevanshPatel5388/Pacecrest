"""The files on the Shelf and the snippets. Both live in one file, encrypted for this Windows user."""
import json
import uuid

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QTimer, Signal

from services.notes import Note, Notes

INBOX = "Inbox"
SOON = 250              # ms after a change until it is saved


class Library(QObject):
    """Shelf collections by name, and the texts of the snippets."""
    failed = Signal(str)

    def __init__(self, path, protect, parent=None):
        """@param path file to keep them in, or None to keep them in memory only."""
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.folders, self.texts = {INBOX: []}, []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(SOON)
        self.timer.timeout.connect(self.save)
        self.broken = not self.load()

    def load(self):
        """@return False when there is a file that cannot be read. It is left as it is."""
        if not self.path or not self.path.exists():
            return True
        try:
            folders, texts = json.loads(self.protect(self.path.read_bytes(), True))
            if not isinstance(folders, dict) or any(
                    not isinstance(rows, list) or not all(isinstance(row, str) for row in rows)
                    for rows in (texts, *folders.values())):
                raise ValueError("Invalid library")
        except (OSError, ValueError, TypeError):
            self.path = None
            return False
        self.folders.update(folders)
        self.texts = texts
        return True

    def touch(self):
        """Something changed. Save it soon."""
        self.timer.start()

    def save(self):
        self.timer.stop()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw, out = self.protect(json.dumps([self.folders, self.texts]).encode()), QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError as error:
            self.failed.emit(f"Shelf and snippets not saved: {error}")

    def stop(self):
        if self.timer.isActive():
            self.save()


class Snippet(Note):
    """A text that is typed often. It has no time, so its second line tells what follows."""

    def when(self, now=None):
        lines = [line.strip() for line in self.text.splitlines() if line.strip()]
        count = len(self.text.split())
        return lines[1] if len(lines) > 1 else f"{count} {'word' if count == 1 else 'words'}"


class Snippets(Notes):
    """The snippets, kept like notes, but saved in the library."""
    kind = Snippet

    def __init__(self, library, parent=None):
        self.library = library
        super().__init__(None, None, parent)

    def load(self):
        self.rows = [Snippet(uuid.uuid4().hex, text, "") for text in self.library.texts if text.strip()]

    def save(self):
        self.timer.stop()
        self.library.texts = [row.text for row in self.rows]
        self.library.touch()

    def stop(self):
        super().stop()
        self.library.stop()

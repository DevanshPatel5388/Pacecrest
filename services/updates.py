"""Asks GitHub once a day whether there is a newer Pacecrest.

GitHub sees the internet address of this PC, as with any page that is opened, and nothing
else. Pacecrest never downloads or installs anything by itself: the person gets a link.
"""
import json
import re
import threading
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QTimer, Signal

from services.store import packaged
from version import VERSION

ASK = "https://api.github.com/repos/DevanshPatel5388/Pacecrest/releases/latest"
PAGE = "https://github.com/DevanshPatel5388/Pacecrest/releases/latest"
SOON, DAY = 20_000, 24 * 60 * 60 * 1000


def parts(text):
    """@return the numbers of a version such as v0.15.0, or None."""
    match = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?", text.strip())
    return tuple(int(part or 0) for part in match.groups()) if match else None


def newer(tag, now=VERSION):
    """@return the version without its v when it is newer than this one, else ""."""
    there, here = parts(tag), parts(now)
    return tag.strip().removeprefix("v") if there and here and there > here else ""


def ask():
    """@return the tag of the latest release."""
    request = Request(ASK, headers={"Accept": "application/vnd.github+json", "User-Agent": "Pacecrest"})
    with urlopen(request, timeout=15) as reply:
        return str(json.loads(reply.read(500_000))["tag_name"])


class Updates(QObject):
    """Tells about a newer version. It stays silent when it cannot ask."""
    found = Signal(str)
    answer = Signal(str)

    def __init__(self, parent=None, ask=ask):
        super().__init__(parent)
        self.ask = ask
        self.enabled = False
        self.version = ""
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.look)
        self.answer.connect(self.take)

    def set_enabled(self, on):
        on = on and not packaged()      # The Store updates its own apps.
        self.enabled = on
        self.timer.start(SOON) if on else self.timer.stop()
        if not on and self.version:
            self.version = ""
            self.found.emit("")

    def look(self):
        self.timer.start(DAY)

        def run():
            try:
                tag = self.ask()
            except Exception:       # Offline, or GitHub is busy. Tomorrow is soon enough.
                return
            try:
                self.answer.emit(tag)
            except RuntimeError:
                pass                # Pacecrest is closing.
        threading.Thread(target=run, daemon=True).start()

    def take(self, tag):
        version = newer(tag) if self.enabled else ""
        if version and version != self.version:
            self.version = version
            self.found.emit(version)

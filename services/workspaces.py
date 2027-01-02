"""Workspaces: what to open and where. Checked on the way in and encrypted on disk.

A workspace never holds a command, an argument, a window title or the content of a file.
"""
import json
import re
import tempfile
import time
import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path, PureWindowsPath
from urllib.parse import parse_qsl, urlsplit

from PySide6.QtCore import QIODevice, QObject, QSaveFile, Signal

from services.launch import clean
from services.sensitive import ORDINARY, classify

VERSION = 1
MOST, APPS, FILES, LINKS = 50, 20, 30, 30
LARGEST = 2 * 1024 ** 2
ICONS = ("folder", "pencil", "globe", "timer", "lines", "bolt", "file", "note")
LAYOUTS = ("As saved", "Side by side", "Grid", "Leave where they open")
STATES = ("normal", "max", "min")

# Programs that run whatever they are told. They are never started by a workspace.
SHELLS = {"cmd.exe", "powershell.exe", "pwsh.exe", "powershell_ise.exe", "wscript.exe", "cscript.exe", "mshta.exe",
          "rundll32.exe", "regsvr32.exe", "regedit.exe", "reg.exe", "msiexec.exe", "wmic.exe", "bash.exe", "wsl.exe",
          "conhost.exe", "wt.exe", "mmc.exe", "schtasks.exe", "python.exe", "pythonw.exe", "windowsterminal.exe"}
# A short list of what may be opened is safer than a list of what may not.
DOCUMENTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".txt", ".md",
             ".rtf", ".csv", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".mp3", ".mp4", ".m4a", ".wav",
             ".mkv", ".mov", ".epub", ".one", ".pacecrest"}
SECRET_KEYS = re.compile(r"token|secret|passw|pwd|api[_-]?key|^key$|^auth|^sig|signature|session|^sid$|^code$|jwt|^otp$|credential",
                         re.I)
AUMID = re.compile(r"[A-Za-z0-9.\-]{1,80}_[a-z0-9]{13}![A-Za-z0-9.\-]{1,80}")


def local_path(text):
    """@return True for a full path on a drive of this PC. Network paths are refused."""
    path = PureWindowsPath(text)
    return (bool(path.drive) and path.drive[-1] == ":" and path.is_absolute() and ".." not in path.parts
            and "\0" not in text) or (Path(text).is_absolute() and not text.startswith(("\\\\", "//"))
                                       and ".." not in Path(text).parts)


def program_problem(target):
    """@return why this program may not be started, or "". A Store app is named "app:<id>"."""
    if target.startswith("app:"):
        return "" if AUMID.fullmatch(target[4:]) else "This Store app id is not valid"
    if not local_path(target) or not target.casefold().endswith(".exe"):
        return "Choose a program on this PC"
    if PureWindowsPath(target).name.casefold() in SHELLS:
        return "Command windows and script programs are not allowed"
    temporary = PureWindowsPath(tempfile.gettempdir())
    if PureWindowsPath(target).is_relative_to(temporary) and "AppData" in temporary.parts:
        return "Programs in temporary folders are not allowed"
    return ""


def file_problem(target):
    """@return why this file or folder may not be opened, or "". It need not exist."""
    if not local_path(target):
        return "Choose a file or folder on this PC"
    suffix = Path(target).suffix.casefold()
    if suffix not in DOCUMENTS and not Path(target).is_dir():
        return "This kind of file cannot be part of a workspace"
    return ""


def link_problem(text):
    """@return why this link may not be kept, or "". The link is never rewritten."""
    url = clean(text)
    if not url or len(url) > 2000:
        return "Type a web address such as example.com"
    parts = urlsplit(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True) + parse_qsl(parts.fragment)
    if parts.password or parts.username or any(SECRET_KEYS.search(key) for key, _ in pairs) or any(
            classify(value) != ORDINARY for _, value in pairs if value):
        return "This link seems to hold a sign-in or a key, so it is not saved"
    return ""


@dataclass
class App:
    """A program and where its window goes, as parts of a display's work area."""
    target: str
    name: str
    box: list = field(default_factory=lambda: [0.1, 0.1, 0.8, 0.8])
    state: str = "normal"
    monitor: str = ""
    index: int = 0              # the display's place in the list, when its name has changed

    @property
    def exe(self):
        return self.target.casefold() if self.target.startswith("app:") else PureWindowsPath(self.target).name.casefold()


@dataclass
class Workspace:
    name: str
    icon: str = "folder"
    apps: list = field(default_factory=list)
    files: list = field(default_factory=list)
    links: list = field(default_factory=list)
    layout: str = "As saved"
    screens: list = field(default_factory=list)     # [x, y, w, h] of each display when saved, for the drawing
    project: str = ""           # a .pacecrest file
    note: str = ""
    snippets: list = field(default_factory=list)
    task: str = ""
    timer: bool = False
    ask: bool = False
    pinned: bool = False
    protected: bool = False
    made: float = field(default_factory=time.time)
    changed: float = field(default_factory=time.time)
    used: float = 0.0
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def count(self):
        return len(self.apps) + len(self.files) + len(self.links)

    def copy(self, name):
        twin = deepcopy(self)
        twin.name, twin.id, twin.pinned, twin.used = name[:60], uuid.uuid4().hex, False, 0.0
        twin.made = twin.changed = time.time()
        return twin


def text(value, most=2000):
    if not isinstance(value, str) or len(value) > most or "\0" in value:
        raise ValueError("Invalid text")
    return value


def rows(value, most):
    if not isinstance(value, list) or len(value) > most:
        raise ValueError("Invalid list")
    return value


def numbers(value):
    if len(rows(value, 4)) != 4 or not all(type(n) in (int, float) and -100000 <= n <= 100000 for n in value):
        raise ValueError("Invalid box")
    return [float(n) for n in value]


def check(space):
    """Raise ValueError unless every part of a workspace is what it claims to be."""
    if not text(space.name, 60).strip():
        raise ValueError("Give the workspace a name")
    if space.icon not in ICONS or space.layout not in LAYOUTS:
        raise ValueError("Unknown choice")
    for app in rows(space.apps, APPS):
        text(app.name, 80), text(app.monitor, 80)
        app.box = numbers(app.box)
        if app.state not in STATES or type(app.index) is not int:
            raise ValueError("Invalid window")
        if problem := program_problem(text(app.target)):
            raise ValueError(problem)
    for path in rows(space.files, FILES):
        if not local_path(text(path)) or (Path(path).suffix.casefold() not in DOCUMENTS and Path(path).is_file()):
            raise ValueError("This file cannot be part of a workspace")
    for url in rows(space.links, LINKS):
        if problem := link_problem(text(url)):
            raise ValueError(problem)
    space.screens = [numbers(box) for box in rows(space.screens, 16)]
    for value in (space.project, space.note, space.task, space.id, *rows(space.snippets, 20)):
        text(value)
    if space.project and (not local_path(space.project) or not space.project.casefold().endswith((".pacecrest", ".vela"))):
        raise ValueError("Invalid project file")
    if not all(type(flag) is bool for flag in (space.timer, space.ask, space.pinned, space.protected)):
        raise ValueError("Invalid switch")
    if not all(type(n) in (int, float) for n in (space.made, space.changed, space.used)):
        raise ValueError("Invalid time")
    return space


def from_dict(data):
    data = dict(data)
    data["apps"] = [App(**row) for row in rows(data.get("apps", []), APPS)]
    return check(Workspace(**data))


class Workspaces(QObject):
    """All workspaces of this Windows user."""
    changed = Signal()
    failed = Signal(str)

    def __init__(self, path=None, protect=None, parent=None):
        """@param path the encrypted file, or None to keep them in memory only."""
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.items = []
        self.lost = False
        if path and path.exists():
            self.load()

    def load(self):
        try:
            if self.path.stat().st_size > LARGEST:
                raise ValueError("Too large")
            data = json.loads(self.protect(self.path.read_bytes(), True))
            if data["version"] > VERSION:       # Made by a newer Pacecrest. Leave it alone.
                self.path, self.lost = None, True
                return
            self.items = [from_dict(row) for row in rows(data["items"], MOST)]
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            self.lost, self.items = True, []
            try:                # Keep the unreadable file instead of writing over it.
                self.path.replace(self.path.with_suffix(".unreadable"))
            except OSError:
                self.path = None

    def save(self):
        self.changed.emit()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw = self.protect(json.dumps({"version": VERSION, "items": [asdict(s) for s in self.items]}).encode())
            out = QSaveFile(str(self.path))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except OSError:
            self.failed.emit("Workspaces could not be saved")

    def get(self, key):
        return next((s for s in self.items if s.id == key), None)

    def put(self, space):
        """Add or replace. @return "" or what is wrong."""
        try:
            check(space)
        except ValueError as error:
            return str(error)
        space.changed = time.time()
        for at, old in enumerate(self.items):
            if old.id == space.id:
                self.items[at] = space
                break
        else:
            if len(self.items) >= MOST:
                return f"{MOST} workspaces is the most"
            self.items.append(space)
        self.save()
        return ""

    def remove(self, key):
        """@return a function that brings it back."""
        gone = self.get(key)
        self.items = [s for s in self.items if s.id != key]
        self.save()
        return lambda: gone is not None and self.put(gone) == ""

    def duplicate(self, key):
        space = self.get(key)
        if not space:
            return None
        twin = space.copy(f"{space.name} copy")
        return None if self.put(twin) else twin

    def used(self, key):
        if space := self.get(key):
            space.used = time.time()
            self.save()

    def ordered(self, asked=""):
        """Pinned first, then the latest used."""
        found = [s for s in self.items if asked.casefold() in s.name.casefold()]
        return sorted(found, key=lambda s: (not s.pinned, -max(s.used, s.made)))

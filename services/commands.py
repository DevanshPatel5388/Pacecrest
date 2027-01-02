"""Deliberate, local voice commands. No model, shell, network search or persistent index.

A folder is a grant, not a search hint. Links/reparse points, remote drives and
executable documents are excluded, and a selected result is checked again at launch.
"""
import ctypes
import difflib
import json
import os
import re
import stat
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

MAX_ROOTS, MAX_ALIASES, MAX_ENTRIES, MAX_DEPTH, MAX_RESULTS = 16, 40, 25000, 16, 7
MAX_SECONDS = 3
DOCUMENTS = frozenset(
    ".pdf .docx .xlsx .pptx .odt .ods .odp .txt .md .csv .json .xml .rtf "
    ".jpg .jpeg .png .webp .bmp .gif .tif .tiff .mp3 .wav .flac .m4a .mp4 .mkv .webm".split()
)
PRIVATE = frozenset(("appdata", "windows", "program files", "program files (x86)", "programdata",
                     "system volume information", "$recycle.bin", "credentials", "secrets",
                     "passwords", "private keys", "windows.old"))
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
HIDDEN = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2)
SYSTEM = getattr(stat, "FILE_ATTRIBUTE_SYSTEM", 4)
APPS = {"calculator": "calc.exe", "notepad": "notepad.exe"}


@dataclass(frozen=True)
class Command:
    action: str
    target: str = ""
    kind: str = ""
    value: int = 0


def normalize(text):
    """Normalize spoken and written names without turning them into paths."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def safe_words(text):
    return (isinstance(text, str) and 0 < len(text) <= 200 and
            not any(unicodedata.category(c).startswith("C") or c in '/\\:<>|*?"' for c in text))


def number(text):
    words = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    tens = "twenty thirty forty fifty sixty seventy eighty ninety".split()
    if text.isascii() and text.isdecimal() and len(text) <= 4:
        return int(text)
    if text == "one hundred":
        return 100
    if text in words:
        return words.index(text)
    first, _, last = text.replace("-", " ").partition(" ")
    if first in tens and (not last or last in words[1:10]):
        return 20 + tens.index(first) * 10 + (words.index(last) if last else 0)
    return None


def parse(text):
    """Only explicit, whole utterances are commands; never interpret a path or shell."""
    if not isinstance(text, str) or len(text) > 250 or any(unicodedata.category(c).startswith("C") for c in text):
        return None
    text = normalize(text).strip(" .!").removeprefix("please ").removesuffix(" please")
    if text in ("pause music", "pause playback"):
        return Command("pause")
    if text in ("resume music", "play music", "resume playback"):
        return Command("play")
    if text in ("next song", "next track", "previous song", "previous track"):
        return Command(text.split()[0])
    if text in ("take a screenshot", "take screenshot", "snip the screen"):
        return Command("snip")
    if text in ("stop timer", "stop the timer"):
        return Command("stop_timer")
    match = re.fullmatch(r"set (?:the )?volume to (.+?)(?:\s*(?:percent|%))", text)
    if match:
        value = number(match[1].strip())
        return Command("volume", value=value) if value is not None and 0 <= value <= 100 else None
    match = re.fullmatch(r"(?:start|set) (?:a |the )?(?:timer for )?([\w -]+?)[- ]*(seconds?|minutes?|hours?)(?: timer)?", text)
    if match:
        value = number(match[1].strip(" -"))
        seconds = (value or 0) * {"s": 1, "m": 60, "h": 3600}[match[2][0]]
        return Command("timer", value=seconds) if 1 <= seconds <= 86400 else None
    match = re.fullmatch(r"(open|find|resume) (.+)", text)
    if not match:
        return None
    action, target = match.groups()
    target = re.sub(r"^(?:my|the) ", "", target)
    kinds = {"folder": "folder", "file": "file", "document": "file", "note": "note", "notes": "note",
             "project": "project", "workspace": "workspace", "website": "site", "site": "site",
             "app": "app", "application": "app"}
    kind = ""
    for word, name in kinds.items():
        if target.startswith(word + " "):
            kind, target = name, target[len(word) + 1:]
            break
        if target.endswith(" " + word):
            kind, target = name, target[:-len(word) - 1]
            break
    if action == "resume":
        if kind != "workspace":
            return None
        action = "open"
    return Command(action, target, kind) if safe_words(target) else None


def local_drive(path):
    if not path.is_absolute() or str(path).startswith(("\\\\", "//")) or ".." in path.parts:
        return False
    if sys.platform == "win32":
        # Do not even stat UNC, mapped network drives or device paths.
        return bool(re.fullmatch(r"[A-Za-z]:", path.drive) and
                    ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in (2, 3))
    return True


def skipped(name, info):
    flags = getattr(info, "st_file_attributes", 0)
    return (not safe_words(name) or name.startswith((".", "$")) or name.casefold() in PRIVATE or
            stat.S_ISLNK(info.st_mode) or bool(flags & (REPARSE | HIDDEN | SYSTEM)))


def checked(path):
    """Canonical local path with no links or private components. Fail closed."""
    try:
        path = Path(path)
        if not local_drive(path):
            return None
        for part in reversed((path, *path.parents)):
            if part == Path(part.anchor):
                continue
            if skipped(part.name, part.lstat()):
                return None
        resolved = path.resolve(strict=True)
        if not local_drive(resolved):
            return None
        if resolved != path:
            # Also check expanded Windows short names, casing notwithstanding.
            for part in reversed((resolved, *resolved.parents)):
                if part != Path(part.anchor) and skipped(part.name, part.lstat()):
                    return None
        if sys.platform == "win32":
            for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "LOCALAPPDATA", "APPDATA"):
                value = os.environ.get(name)
                if value and resolved.is_relative_to(Path(value)):
                    return None
        return resolved
    except (OSError, ValueError, RuntimeError, TypeError):
        return None


def root_for(path):
    path = checked(path)
    # Never grant a whole drive, or the parent of all Windows user profiles.
    if not path or path == Path(path.anchor):
        return None
    try:
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or skipped(path.name, info):
            return None
    except OSError:
        return None
    if sys.platform == "win32" and path.name.casefold() == "users" and path.parent == Path(path.anchor):
        return None
    return path


def allowed(path, roots, kind=""):
    """Revalidate at use, including a removed grant or an executable substitution."""
    path = checked(path)
    if path is None or not any((root := root_for(r)) is not None and path.is_relative_to(root) for r in roots):
        return None
    try:
        info = path.lstat()
        if skipped(path.name, info):
            return None
        if stat.S_ISDIR(info.st_mode) and kind != "file":
            return path
        if stat.S_ISREG(info.st_mode) and kind != "folder" and path.suffix.casefold() in DOCUMENTS:
            return path
    except OSError:
        pass
    return None


@dataclass(frozen=True)
class Match:
    path: Path
    score: int
    alias: str = ""
    folder: bool = False


@dataclass(frozen=True)
class Found:
    matches: tuple
    complete: bool

    @property
    def exact(self):
        # Never launch automatically after a partial scan or a fuzzy match.
        exact = [m for m in self.matches if m.score == 0]
        return exact[0] if self.complete and len(exact) == 1 else None


def score(name, wanted, stem=""):
    name, stem, wanted = normalize(name), normalize(stem), normalize(wanted)
    spoken_extension = name.replace(".", " ") if stem else name
    if wanted in (name, stem, spoken_extension):
        return 0
    if name.startswith(wanted) or stem.startswith(wanted):
        return 1
    if wanted in name:
        return 2
    if len(wanted) >= 4 and max(difflib.SequenceMatcher(None, wanted, n).ratio() for n in (name, stem)) >= .78:
        return 3
    return None


def search(command, roots, aliases=(), cancelled=lambda: False, now=time.monotonic,
           limit=MAX_ENTRIES):
    """Bounded, on-demand name search. No content reads, no persistent index."""
    start, count, complete = now(), 0, True
    found = {}
    roots = tuple(r for raw in roots if (r := root_for(raw)) is not None)
    wanted = command.target

    def add(path, rank, alias=""):
        if rank is None:
            return
        path = allowed(path, roots, command.kind)
        if path and (path not in found or rank < found[path].score):
            found[path] = Match(path, rank, alias, path.is_dir())

    # Explicit aliases take precedence, but only while their target remains allowed.
    for alias, path in aliases:
        if normalize(alias) == normalize(wanted):
            add(path, 0, alias)
    if found:
        return Found(tuple(found.values()), True)

    def done():
        return cancelled() or count >= limit or now() - start >= MAX_SECONDS

    stack = [(r, 0) for r in reversed(roots)]
    seen = set()
    while stack:
        if done():
            complete = False
            break
        folder, depth = stack.pop()
        if folder in seen:
            continue
        seen.add(folder)
        # Revalidate before traversing (folder may have been replaced since enumeration).
        if not allowed(folder, roots, "folder"):
            complete = False
            continue
        add(folder, score(folder.name, wanted))
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if done():
                        complete = False
                        break
                    count += 1
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if skipped(entry.name, info):
                            continue
                        path = Path(entry.path)
                        if stat.S_ISDIR(info.st_mode):
                            if depth < MAX_DEPTH:
                                stack.append((path, depth + 1))
                            else:
                                complete = False
                            add(path, score(entry.name, wanted))
                        elif stat.S_ISREG(info.st_mode) and path.suffix.casefold() in DOCUMENTS:
                            add(path, score(entry.name, wanted, path.stem))
                    except OSError:
                        complete = False
        except OSError:
            complete = False
    # Retain all exact ambiguity information before applying the UI limit.
    matches = sorted(found.values(), key=lambda m: (m.score, str(m.path).casefold()))
    return Found(tuple(matches[:MAX_RESULTS]), complete and not cancelled() and
                 sum(m.score == 0 for m in matches) <= MAX_RESULTS)


class Locations:
    """Only explicit grants and aliases persist; use the application's account encryption."""

    def __init__(self, path=None, protect=None):
        self.path, self.protect = path, protect
        self.roots, self.aliases, self.broken = [], {}, False
        if path and path.exists():
            try:
                if path.stat().st_size > 512 * 1024:
                    raise ValueError
                data = json.loads(protect(path.read_bytes(), True))
                roots, aliases = data["roots"], data["aliases"]
                if (not isinstance(roots, list) or not isinstance(aliases, dict) or
                        len(roots) > MAX_ROOTS or len(aliases) > MAX_ALIASES or
                        any(not isinstance(r, str) for r in roots) or
                        any(not safe_words(k) or not isinstance(v, str) for k, v in aliases.items())):
                    raise ValueError
                self.roots, self.aliases = list(dict.fromkeys(roots)), aliases
            except (OSError, ValueError, TypeError, KeyError):
                self.broken = True

    def change(self, roots, aliases):
        if self.broken:
            return "Saved voice locations could not be read. No access was granted."
        if self.path:
            from PySide6.QtCore import QIODevice, QSaveFile
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                raw = self.protect(json.dumps({"roots": roots, "aliases": aliases}).encode())
                out = QSaveFile(str(self.path))
                if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                    raise OSError
            except (OSError, ValueError):
                return "Could not save voice locations. Access has not changed."
        self.roots, self.aliases = roots, aliases
        return ""

    def add(self, raw):
        root = root_for(raw)
        if not root:
            return "Choose a local, non-system folder (not a drive or a linked folder)."
        if str(root) in self.roots:
            return ""
        if len(self.roots) >= MAX_ROOTS:
            return f"Choose up to {MAX_ROOTS} folders."
        return self.change([*self.roots, str(root)], dict(self.aliases))

    def remove(self, root):
        roots = [r for r in self.roots if r != root]
        # Remove aliases outside remaining permissions (including missing files).
        aliases = {k: v for k, v in self.aliases.items() if allowed(v, roots)}
        return self.change(roots, aliases)

    def alias(self, name, path):
        parsed = parse("open " + name) if isinstance(name, str) else None
        name = parsed.target if parsed and parsed.kind in ("", "folder", "file") else ""
        path = allowed(path, self.roots, parsed.kind if parsed else "")
        if not safe_words(name) or not path:
            return "Choose a short name and a permitted file or folder."
        if name in APPS:
            return "Choose a name other than a built-in app."
        if len(self.aliases) >= MAX_ALIASES and name not in self.aliases:
            return f"Choose up to {MAX_ALIASES} aliases."
        return self.change(list(self.roots), {**self.aliases, name: str(path)})

    def unalias(self, name):
        return self.change(list(self.roots), {k: v for k, v in self.aliases.items() if k != name})


def open_app(name):
    """Only fixed Windows programs, no user arguments, no arbitrary executable."""
    if sys.platform != "win32" or name not in APPS:
        return False
    try:
        folder = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetSystemDirectoryW(folder, len(folder))
        if not 0 < size < len(folder):
            return False
        os.startfile(str(Path(folder.value) / APPS[name]))
        return True
    except OSError:
        return False

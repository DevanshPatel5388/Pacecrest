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
    ".py .js .ts .java .cs .c .cpp .h .hpp .go .rs .sql .css .yaml .yml .toml .ini "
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
            stat.S_ISLNK(info.st_mode) or bool(flags & (REPARSE | HIDDEN | SYSTEM | 0x1000 | 0x40000 | 0x400000)) or
            (stat.S_ISREG(info.st_mode) and info.st_nlink > 1))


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


def grant_snapshot(roots):
    """Identity of approved directory roots; reject deleted/replaced grants."""
    entries = []
    for raw in roots:
        root = root_for(raw)
        if root is None:
            continue
        try:
            entries.append((root, fingerprint(root.lstat())))
        except OSError:
            continue
    return tuple(entries)


def allowed(path, roots, kind="", source=False):
    """Revalidate at use, including a removed grant or an executable substitution."""
    # Reject out-of-scope candidates lexically *before* touching their paths.
    try:
        path = Path(path)
        if not local_drive(path):
            return None
        grants = tuple(root for r in roots if (root := root_for(r)) is not None)
        if not any(path.is_relative_to(root) for root in grants):
            return None
        path = checked(path)
    except (OSError, ValueError, TypeError):
        return None
    if path is None or not any(path.is_relative_to(root) for root in grants):
        return None
    try:
        info = path.lstat()
        if skipped(path.name, info):
            return None
        if stat.S_ISDIR(info.st_mode) and kind != "file":
            return path
        if stat.S_ISREG(info.st_mode) and kind != "folder" and path.suffix.casefold() in DOCUMENTS and (source or openable(path)):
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
    identity: tuple = ()
    modified: float = 0
    size: int = 0
    reason: str = ""
    source: str = "local"


def fingerprint(info):
    # Directories may gain children between search and selection.
    return (info.st_dev, info.st_ino, info.st_mode,
            0 if stat.S_ISDIR(info.st_mode) else info.st_mtime_ns,
            0 if stat.S_ISDIR(info.st_mode) else info.st_size,
            0 if stat.S_ISDIR(info.st_mode) else info.st_ctime_ns,
            0 if stat.S_ISDIR(info.st_mode) else info.st_nlink,
            getattr(info, "st_file_attributes", 0),
            getattr(info, "st_birthtime_ns", 0))


def verified(match, roots, source=False):
    path = allowed(match.path, roots, "folder" if match.folder else "file", source=source)
    try:
        return path if path and match.identity and fingerprint(path.lstat()) == match.identity else None
    except OSError:
        return None


@dataclass(frozen=True)
class Found:
    matches: tuple
    complete: bool
    scanned: int = 0
    content_limited: bool = False
    total: int = 0
    index_status: str = ""
    issues: tuple = ()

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


SOURCE_TYPES = frozenset(".py .js .ts .java .cs .c .cpp .h .hpp .go .rs .sql .css .yaml .yml .toml .ini".split())
TEXT_TYPES = frozenset((".txt", ".md", ".csv", ".json", ".xml")) | SOURCE_TYPES

def openable(path):
    """Never hand source scripts to shell associations; read locally instead."""
    return Path(path).suffix.casefold() not in SOURCE_TYPES
MAX_CONTENT_BYTES = 256 * 1024
MAX_CONTENT_TOTAL = 8 * 1024 * 1024
ADVANCED_RESULTS = 70


def folded(text):
    return "".join(c for c in unicodedata.normalize("NFKD", normalize(text))
                   if not unicodedata.combining(c))


def name_ranker(wanted):
    """Normalize the query once per search; exact names outrank all suggestions."""
    wanted = normalize(wanted)
    w = folded(wanted)
    tokens = set(re.findall(r"[^\W_]+", w))

    def rank(name, stem=""):
        if not wanted:
            return 1
        name, stem = normalize(name), normalize(stem)
        if wanted in (name, stem, name.replace(".", " ") if stem else name):
            return 0
        if name.startswith(wanted) or stem.startswith(wanted):
            return 1
        if wanted in name:
            return 2
        n = name if name.isascii() else folded(name)
        st = stem if stem.isascii() else folded(stem)
        if w in n or (tokens and tokens <= set(re.findall(r"[^\W_]+", n))):
            return 2
        if len(wanted) >= 4:
            for candidate in (n, st):
                if not candidate:
                    continue
                # SequenceMatcher cannot beat the length-only upper bound.
                if 2 * min(len(w), len(candidate)) < .78 * (len(w) + len(candidate)):
                    continue
                matcher = difflib.SequenceMatcher(None, w, candidate)
                if matcher.quick_ratio() >= .78 and matcher.ratio() >= .78:
                    return 3
        return None

    return rank


def advanced_score(name, wanted, stem=""):
    return name_ranker(wanted)(name, stem)


def read_bytes(path, identity, maximum):
    """Bounded literal content search; don't follow links or parse active formats."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        if skipped(path.name, os.fstat(fd)) or fingerprint(os.fstat(fd)) != identity:
            raise OSError("File changed")
        chunks, remaining = [], maximum + 1
        while remaining:
            data = os.read(fd, remaining)
            if not data:
                break
            chunks.append(data)
            remaining -= len(data)
        data = b"".join(chunks)
        if skipped(path.name, os.fstat(fd)) or fingerprint(os.fstat(fd)) != identity:
            raise OSError("File changed")
        return data[:maximum], len(data), len(data) > maximum
    finally:
        os.close(fd)


def read_text(path, identity, maximum):
    data, used, truncated = read_bytes(path, identity, maximum)
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    return data.decode(encoding, errors="replace"), used, truncated


def search(command, roots, aliases=(), cancelled=lambda: False, now=time.monotonic,
           limit=MAX_ENTRIES, progress=None, authorized=lambda: True, source=False):
    """One bounded on-demand scanner for legacy and advanced intents."""
    start, count, complete = now(), 0, True
    found = {}
    raw_roots = tuple(roots)
    grants = grant_snapshot(raw_roots)
    roots = tuple(root for root, _ in grants)
    complete = len(roots) == len(raw_roots)

    def still_granted():
        return not cancelled() and authorized() and grant_snapshot(roots) == grants
    wanted = command.target
    criteria = getattr(command, "criteria", None)
    advanced = criteria is not None
    from services import document_search, native_search
    content_limited, content_bytes = False, 0
    issues = set()
    index_status, indexed_mode, index_deadline = "", False, 0
    indexed_count = 0
    rank = name_ranker(wanted) if advanced else lambda name, stem="": score(name, wanted, stem)

    def done():
        return cancelled() or (now() >= index_deadline if indexed_mode else
                               count >= limit or now() - start >= MAX_SECONDS)

    def add(path, rank, alias="", info=None):
        nonlocal complete, content_limited, content_bytes
        if not local_drive(path) or rank is None or path in found and rank >= found[path].score:
            return
        if done():
            complete = False
            return
        if info is None:
            path = allowed(path, roots, command.kind, source=source)
            if not path:
                return
            try:
                info = path.lstat()
            except OSError:
                complete = False
                return
        folder = stat.S_ISDIR(info.st_mode)
        if criteria:
            if criteria.extensions and (folder or path.suffix.casefold() not in criteria.extensions):
                return
            stamp = info.st_mtime
            if criteria.created:
                stamp = getattr(info, "st_birthtime", None)
                if stamp is None:
                    complete = False
                    return
            if criteria.after is not None and stamp < criteria.after:
                return
            if criteria.before is not None and stamp >= criteria.before:
                return
            if criteria.content and folder:
                return
        path = allowed(path, roots, command.kind, source=source)
        if not path:
            return
        identity = fingerprint(info)
        try:
            if fingerprint(path.lstat()) != identity:
                complete = False
                return
        except OSError:
            complete = False
            return
        if criteria and criteria.content:
            if not still_granted():
                complete = False
                return
            suffix = path.suffix.casefold()
            if suffix not in TEXT_TYPES | document_search.FORMATS or content_bytes >= MAX_CONTENT_TOTAL:
                content_limited = True
                issues.add("unsupported" if suffix not in TEXT_TYPES | document_search.FORMATS else "size_limit")
                return
            try:
                if suffix in document_search.FORMATS:
                    budget = min(document_search.MAX_FILE, MAX_CONTENT_TOTAL-content_bytes)
                    if info.st_size > budget:
                        content_limited = True
                        issues.add("size_limit")
                        return
                    data, used, truncated = read_bytes(path, identity, budget)
                    content_bytes += used
                    if truncated:
                        content_limited = True
                        issues.add("size_limit")
                        return
                    deadline = index_deadline if indexed_mode else start + MAX_SECONDS
                    outcome = document_search.matches(data, suffix, criteria.content,
                        lambda: not still_granted(), max(0, deadline-now()))
                    hit, partial = outcome
                    content_limited |= partial
                    if partial:
                        issues.add(getattr(outcome, "status", "partial"))
                    if not hit:
                        return
                else:
                    raw, used, truncated = read_text(path, identity, min(MAX_CONTENT_BYTES, MAX_CONTENT_TOTAL-content_bytes))
                    content_bytes += used
                    content_limited |= truncated
                    if truncated:
                        issues.add("size_limit")
                    if folded(criteria.content) not in folded(raw):
                        return
                if not still_granted() or not verified(Match(path, rank, folder=folder, identity=identity), roots, source=source):
                    complete = False
                    return
            except (OSError, ValueError):
                content_limited = True
                issues.add("read_error")
                return
        reason = ("Personal name" if alias else "Content match" if criteria and criteria.content
                  else ("Exact name", "Prefix / filter", "Name tokens", "Similar name")[min(rank, 3)])
        found[path] = Match(path, rank, alias, folder, identity, info.st_mtime, info.st_size, reason, "index" if indexed_mode else "local")

    for alias, raw in aliases:
        if normalize(alias) == normalize(wanted):
            add(Path(raw), 0, alias)
    if found and (not criteria or criteria == type(criteria)()):
        return Found(tuple(found.values()), complete, 0, False, len(found)) if still_granted() else Found((), False)

    def ordering(m):
        order = criteria.order if criteria else "relevance"
        key = {"recent": -m.modified, "oldest": m.modified, "largest": -m.size,
               "smallest": m.size}.get(order, m.score)
        return (m.score if wanted else 0), key, -m.modified if advanced else 0, str(m.path).casefold()


    stack = [(r, 0) for r in reversed(roots)]
    seen = set()
    last_report = start
    previewed = False

    def report():
        nonlocal last_report, previewed
        if progress and ((found and not previewed) or now() - last_report >= .35) and still_granted():
            last_report = now()
            previewed = bool(found)
            sample = sorted(found.values(), key=ordering)[:ADVANCED_RESULTS]
            progress(Found(tuple(sample), False, count, content_limited, len(found)))

    while stack:
        if done() or not still_granted():
            complete = False
            break
        folder, depth = stack.pop()
        if folder in seen:
            continue
        seen.add(folder)
        if not allowed(folder, roots, "folder"):
            complete = False
            continue
        add(folder, rank(folder.name))
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if done():
                        complete = False
                        break
                    count += 1
                    report()
                    try:
                        # DirEntry can classify normal files without stat calls on
                        # many filesystems. All matching files/directories still
                        # receive full no-follow metadata and permission checks.
                        path = Path(entry.path)
                        folder_entry = entry.is_dir(follow_symlinks=False)
                        if not folder_entry:
                            if path.suffix.casefold() not in DOCUMENTS or (not source and not openable(path)):
                                continue
                            relevance = rank(entry.name, path.stem)
                            if relevance is None:
                                continue
                        else:
                            relevance = rank(entry.name)
                        # Windows DirEntry.stat() reports zero device, inode and
                        # link count. Never use that cached structure as an
                        # authorization fingerprint; obtain live metadata.
                        info = path.lstat() if sys.platform == "win32" else entry.stat(follow_symlinks=False)
                        if skipped(entry.name, info):
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            if depth < MAX_DEPTH:
                                stack.append((path, depth + 1))
                            else:
                                complete = False
                            add(path, relevance, info=info)
                        elif not folder_entry and stat.S_ISREG(info.st_mode):
                            add(path, relevance, info=info)
                        if found and not previewed:
                            report()
                    except OSError:
                        complete = False
        except OSError:
            complete = False

    # Local scan is authoritative for coverage. Supplement a bounded/incomplete
    # scan from the existing Windows index, but never upgrade it to exhaustive.
    if advanced and not complete and roots and still_granted() and sys.platform == "win32":
        index_status = "unavailable"
        hints = native_search.candidates(roots, command, lambda: not still_granted())
        if hints is not None:
            index_status = "supplemented"
            indexed_mode = True
            index_deadline = now() + .75
            for raw in hints:
                if done():
                    break
                try:
                    path = Path(raw)
                    # Reject ineligible paths before any file-system probes.
                    if not local_drive(path) or not any(path.is_relative_to(r) for r in roots):
                        continue
                    safe = allowed(path, roots, command.kind, source=source)
                    if safe is None:
                        continue
                    indexed_count += 1
                    add(safe, rank(safe.name, safe.stem))
                except (OSError, TypeError, ValueError):
                    continue
    if not still_granted():
        return Found((), False, count + indexed_count, content_limited, 0, index_status)
    matches = sorted(found.values(), key=ordering)
    cap = ADVANCED_RESULTS if advanced else MAX_RESULTS
    if advanced and criteria.limit:
        cap = min(cap, criteria.limit)
    exhaustive = (len(matches) <= cap if advanced else sum(m.score == 0 for m in matches) <= cap)
    return Found(tuple(matches[:cap]), complete and exhaustive and not cancelled() and not content_limited,
                 count + indexed_count, content_limited, len(matches), index_status, tuple(sorted(issues)))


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

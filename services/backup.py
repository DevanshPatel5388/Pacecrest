"""Puts everything a person made into one file with a password, and brings it back on any PC.

The saved files are encrypted for one Windows user, so a plain copy of them is useless on
another PC. A backup is opened here and locked again with the password. The key of the AI
service is left out, and so is what belongs to one screen.
"""
import base64
import json
import os
from datetime import datetime

from PySide6.QtCore import QIODevice, QSaveFile

FILES = ("todo.dat", "library.dat", "pinned.dat", "notes.dat", "agenda.dat", "launch.dat", "places.dat",
         "documents.dat")
LOCAL = ("screen", "todo/x", "todo/y", "todo/right")   # settings that only suit this PC
HEAD = b"PACECREST-BACKUP-1"
MOST = 256 * 1024 ** 2
SHORTEST = 8            # characters in a password
WAITING, BEFORE = "restore.waiting", "before-restore"


class Trouble(Exception):
    """Something to tell the person, in their words."""


def lock(password, salt):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return AESGCM(Scrypt(salt=salt, length=32, n=2 ** 16, r=8, p=1).derive(password.encode("utf-8")))


def write(path, raw):
    """Write a whole file, or leave the old one as it was."""
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
        raise OSError(out.errorString() or "disk error")


def save(target, password, folder, protect, settings):
    """Make a backup.

    @param folder where Pacecrest keeps its files. @param settings the QSettings, or None.
    @return the number of files in it.
    """
    if len(password) < SHORTEST:
        raise Trouble(f"Choose a password of at least {SHORTEST} characters")
    files = {}
    for name in FILES:
        if (folder / name).is_file():
            try:
                files[name] = base64.b64encode(protect((folder / name).read_bytes(), True)).decode("ascii")
            except OSError:
                raise Trouble(f"{name} cannot be read, so no backup was made") from None
    kept = {}
    for key in settings.allKeys() if settings else ():
        value = settings.value(key)
        if key not in LOCAL and isinstance(value, (str, int, float, bool)):
            kept[key] = value
    raw = json.dumps({"made": datetime.now().isoformat(timespec="minutes"), "files": files, "settings": kept}).encode()
    salt, once = os.urandom(16), os.urandom(12)
    try:
        write(target, HEAD + salt + once + lock(password, salt).encrypt(once, raw, HEAD))
    except OSError as error:
        raise Trouble(f"The backup could not be saved: {error}") from None
    return len(files)


def read(source, password):
    """Open and check a backup. @return its content."""
    from cryptography.exceptions import InvalidTag
    try:
        if source.stat().st_size > MOST:
            raise Trouble("This file is too large to be a backup")
        raw = source.read_bytes()
    except OSError:
        raise Trouble("The backup cannot be read") from None
    start = len(HEAD)
    if not raw.startswith(HEAD) or len(raw) < start + 44:
        raise Trouble("This is not a Pacecrest backup")
    salt, once = raw[start:start + 16], raw[start + 16:start + 28]
    try:
        content = json.loads(lock(password, salt).decrypt(once, raw[start + 28:], HEAD))
        files, kept = content["files"], content["settings"]
        if set(files) - set(FILES) or not all(isinstance(key, str) for key in kept):
            raise ValueError("unknown content")
        for text in files.values():
            base64.b64decode(text, validate=True)
        return content
    except InvalidTag:
        raise Trouble("The password is wrong, or the file is damaged") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Trouble("This backup is damaged") from None


def prepare(content, folder, protect):
    """Leave a backup ready for the next start. Files that are in use now stay untouched."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        write(folder / WAITING, protect(json.dumps(content).encode()))
    except OSError as error:
        raise Trouble(f"The backup could not be restored: {error}") from None


def finish(folder, protect, settings):
    """Bring back a prepared backup. Call before anything reads its file.

    What was here before is moved to a folder beside it. The folder of an earlier restore keeps
    its date in the name, so nothing is lost. A restore that fails puts everything back.
    @return True when a backup was brought back, False when it failed, None when none waited.
    """
    waiting = folder / WAITING
    if not waiting.is_file():
        return None
    old, moved, written = folder / BEFORE, [], []
    try:
        content = json.loads(protect(waiting.read_bytes(), True))
        parts = {name: protect(base64.b64decode(text)) for name, text in content["files"].items() if name in FILES}
        if old.is_dir() and any(old.iterdir()):
            stamp, n = f"{BEFORE}-{datetime.now():%Y%m%d-%H%M%S}", 1
            aside = folder / stamp
            while aside.exists():
                n += 1
                aside = folder / f"{stamp}-{n}"
            old.rename(aside)
        old.mkdir(exist_ok=True)
        for name in FILES:
            if (folder / name).is_file():
                (folder / name).replace(old / name)
                moved.append(name)
        for name, raw in parts.items():
            write(folder / name, raw)
            written.append(name)
        for key, value in content["settings"].items():
            settings.setValue(key, value)
        settings.sync()
        done = True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        done = False
        for name in written:
            if name not in moved:
                (folder / name).unlink(missing_ok=True)
        for name in moved:
            try:
                (old / name).replace(folder / name)
            except OSError:
                pass                # It stays in the folder of the old data.
    waiting.unlink(missing_ok=True)
    return done

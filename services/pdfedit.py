"""A PDF being edited: a list of pages from one or more files, and how each one is changed.

The originals are read into memory once and never written to. Saving makes a new file.

Pages of a protected file stay protected unless the person says otherwise: see PdfPlan.save.
"""
import io
import logging
import os
import secrets
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QSizeF
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter

from services.convert import Trouble

LARGEST = 300 * 1024**2
LONGEST_PASSWORD = 127      # bytes. AES-256 PDFs ignore everything after these.
KEEP, NEW, REMOVE = "keep", "new", "remove"

# For some passwords pypdf warns and names one of their characters. That must not reach a log.
logging.getLogger("pypdf._encryption").disabled = True


@dataclass(frozen=True)
class Lock:
    """How an opened file was protected."""
    user: object            # the password that opens it, "" for restrictions only, None when unknown
    flags: object           # what the file allows

    def __repr__(self):
        return "Lock(...)"          # A password must not reach a log through an error report.


@dataclass(frozen=True)
class Note:
    """Text put on a page. x and y run from 0 to 1 from the top left of the page as it is seen."""
    text: str
    x: float
    y: float
    size: int = 14          # points
    color: str = "#111111"
    turn: int = 0           # degrees clockwise. Text turns along with its page.


@dataclass(frozen=True)
class Sheet:
    """One page of the result."""
    file: int               # which opened file
    index: int              # page in that file
    turn: int = 0           # degrees clockwise, on top of the page's own rotation
    notes: tuple = ()


class Locked(Trouble):
    """The file needs a password, or another one."""


def letters(size):
    value = QFont()
    value.setFamilies(["Segoe UI", "Inter", "Noto Sans"])
    value.setPixelSize(size)
    return value


def draw_note(p, note, wide, tall):
    """Draw text on a page of that size. The painter's unit is one point."""
    p.save()
    p.translate(note.x * wide, note.y * tall)
    p.rotate(note.turn)
    p.setFont(letters(note.size))
    p.setPen(QColor(note.color))
    for row, line in enumerate(note.text.split("\n")):
        p.drawText(QPointF(0, p.fontMetrics().ascent() + row * p.fontMetrics().height()), line)
    p.restore()


def overlay(wide, tall, notes):
    """Draw notes on a clear page of that size in points. @return PDF bytes."""
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    paper = QPdfWriter(out)
    paper.setResolution(72)
    paper.setPageLayout(QPageLayout(QPageSize(QSizeF(wide, tall), QPageSize.Point, "", QPageSize.ExactMatch),
                                    QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    p = QPainter(paper)
    for note in notes:
        draw_note(p, note, wide, tall)
    p.end()
    return bytes(out.data())


def is_user_password(reader, password):
    """pypdf tries the owner password first, so ask for the user password by itself.

    This uses the inside of pypdf, whose version is pinned. The tests cover it.
    """
    from pypdf._encryption import AlgV4, AlgV5
    rules = reader._encryption
    secret, values = rules._encode_password(password), rules.values
    if rules.version >= 5:
        return bool(AlgV5.verify_user_password(rules.revision, secret, values.user_password_value,
                                               values.user_encryption_value))
    return bool(AlgV4.verify_user_password(secret, rules.revision, rules.key_size, values.owner_password_value,
                                           values.user_password_value, rules.permissions, rules.id1_entry,
                                           rules.encrypt_metadata))


def check(path, password, pages):
    """Make sure a written file is protected as meant, before it gets its name.

    @param password None for a file without protection. "" for one with restrictions only.
    """
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    if password is None:
        if reader.is_encrypted:
            raise ValueError("unexpected protection")
    else:
        if not reader.is_encrypted:
            raise ValueError("not protected")
        rules = reader.trailer["/Encrypt"]
        if (rules["/V"], rules["/R"]) != (5, 6):
            raise ValueError("not AES-256")
        if password and reader.decrypt(""):
            raise ValueError("opens without a password")
        if not reader.decrypt(password) or not is_user_password(reader, password):
            raise ValueError("the password does not open it")
    if len(reader.pages) != pages:
        raise ValueError("pages are missing")


class PdfPlan:
    """The pages in their new order, with undo."""

    def __init__(self):
        self.files = []         # (path, bytes, password)
        self.locks = []         # for each file its Lock, or None
        self.sheets = []
        self.past = []
        self.forms = False      # whether a file has fields or signatures that a new file may lose

    def add(self, path, password=""):
        """Append every page of a file."""
        from pypdf import PdfReader
        path = Path(path)
        if path.stat().st_size > LARGEST:
            raise Trouble("This PDF is too large to edit here")
        data = path.read_bytes()
        try:
            reader = PdfReader(io.BytesIO(data))
            lock = None
            if reader.is_encrypted:
                if reader.decrypt(""):              # Anyone can open it, but it limits what they may do.
                    password, user = "", ""
                elif password and reader.decrypt(password):
                    user = password if is_user_password(reader, password) else None
                else:
                    raise Locked("This password does not open the file" if password else "This PDF has a password")
                lock = Lock(user, reader.user_access_permissions)
            count = len(reader.pages)
            self.forms = self.forms or "/AcroForm" in reader.trailer["/Root"]
        except Trouble:
            raise
        except Exception:
            raise Trouble(f"{path.name} could not be read") from None
        if not count:
            raise Trouble(f"{path.name} has no pages")
        self.files.append((path, data, password))
        self.locks.append(lock)
        self.change(self.sheets + [Sheet(len(self.files) - 1, i) for i in range(count)])

    def change(self, sheets):
        self.past = [*self.past[-49:], self.sheets]
        self.sheets = list(sheets)

    def undo(self):
        """@return False when only the first file is left as it was opened."""
        if len(self.past) < 2:
            return False
        self.sheets = self.past.pop()
        return True

    def order(self, rows):
        """@param rows the old places in their new order."""
        if sorted(rows) == list(range(len(self.sheets))) and list(rows) != sorted(rows):
            self.change([self.sheets[row] for row in rows])

    def turn(self, rows, degrees):
        self.change([replace(s, turn=(s.turn + degrees) % 360, notes=tuple(turned(n, degrees) for n in s.notes))
                     if i in rows else s for i, s in enumerate(self.sheets)])

    def delete(self, rows):
        left = [s for i, s in enumerate(self.sheets) if i not in rows]
        if not left:
            raise Trouble("A PDF needs at least one page")
        self.change(left)

    def write_on(self, row, note):
        self.change([replace(s, notes=(*s.notes, note)) if i == row else s for i, s in enumerate(self.sheets)])

    def protected(self, rows=None):
        """@return the locks of the protected files whose pages would be saved."""
        used = {sheet.file for i, sheet in enumerate(self.sheets) if rows is None or i in rows}
        return [self.locks[n] for n in sorted(used) if self.locks[n]]

    def keepable(self, rows=None):
        """@return True when one known password, the same for every protected file, can be kept."""
        users = {lock.user for lock in self.protected(rows)}
        return len(users) == 1 and None not in users

    def protection_for(self, rows, password, protection, confirmed):
        """@return (password of the new file or None, owner password, what it allows or None)."""
        locks = self.protected(rows)
        if protection not in (KEEP, NEW, REMOVE):
            raise Trouble("Choose how to protect the new file")
        if protection == NEW and not password:
            raise Trouble("Type a new password")
        if locks and protection == REMOVE:
            if not confirmed:
                raise Trouble("Confirm that the new file may be opened without a password")
            return None, None, None
        user, flags = password or None, None
        if locks:
            flags = locks[0].flags
            for lock in locks[1:]:
                flags &= lock.flags
            if protection == KEEP:
                if password:
                    raise Trouble("Choose Set a new password to change the password")
                if not self.keepable(rows):
                    raise Trouble("The old password cannot be kept here. Set a new one or remove the protection.")
                user = locks[0].user
        if user and len(user.encode("utf-8")) > LONGEST_PASSWORD:
            raise Trouble("This password is too long")
        # The owner password of the original is not known, so the limits get one that nobody has.
        return user, secrets.token_urlsafe(32) if locks else None, flags

    def save(self, target, rows=None, password="", protection=KEEP, confirmed=False):
        """Write a new file, never over an existing one.

        @param rows only these pages, or None for all. @param password a password for the new file.
        @param protection KEEP, NEW or REMOVE, for pages that come from a protected file.
        @param confirmed the person agreed to save protected pages without protection.
        """
        from pypdf import PdfReader, PdfWriter
        from pypdf import Transformation
        user, owner, flags = self.protection_for(rows, password, protection, confirmed)
        target = Path(target)
        if target.exists():
            raise Trouble("A file with that name is already there")
        readers = {}
        writer = PdfWriter()
        for i, sheet in enumerate(self.sheets):
            if rows is not None and i not in rows:
                continue
            if sheet.file not in readers:
                _, data, key = self.files[sheet.file]
                readers[sheet.file] = PdfReader(io.BytesIO(data))
                if readers[sheet.file].is_encrypted:
                    readers[sheet.file].decrypt(key)
            page = writer.add_page(readers[sheet.file].pages[sheet.index])
            if sheet.turn:
                page.rotate(sheet.turn)
            if sheet.notes:
                page.transfer_rotation_to_content()
                box = page.cropbox
                layer = PdfReader(io.BytesIO(overlay(float(box.width), float(box.height), sheet.notes))).pages[0]
                page.merge_transformed_page(layer, Transformation().translate(float(box.left), float(box.bottom)))
        part = None
        try:
            if user is not None:
                more = {} if flags is None else {"permissions_flag": flags}
                writer.encrypt(user, owner, algorithm="AES-256", **more)
            made = io.BytesIO()
            writer.write(made)
            handle, name = tempfile.mkstemp(prefix=".pacecrest-", suffix=".part", dir=target.parent)
            part = Path(name)
            with os.fdopen(handle, "wb") as out:
                out.write(made.getvalue())
                out.flush()
                os.fsync(out.fileno())
            check(part, user, len(writer.pages))
            if target.exists():
                raise OSError("the name was taken meanwhile")
            part.rename(target)
        except OSError:
            raise Trouble("The new PDF could not be saved there") from None
        except Exception:
            raise Trouble("The new PDF could not be protected or checked, so nothing was saved") from None
        finally:
            if part:
                part.unlink(missing_ok=True)


def turned(note, degrees):
    """Keep a note on the same spot of the paper when the page is rotated."""
    x, y = note.x, note.y
    for _ in range(degrees % 360 // 90):
        x, y = 1 - y, x
    return replace(note, x=x, y=y, turn=(note.turn + degrees) % 360)

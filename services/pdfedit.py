"""A PDF being edited: a list of pages from one or more files, and how each one is changed.

The originals are read into memory once and never written to. Saving makes a new file.
"""
import io
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QSizeF
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter

from services.convert import Trouble

LARGEST = 300 * 1024**2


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


class PdfPlan:
    """The pages in their new order, with undo."""

    def __init__(self):
        self.files = []         # (path, bytes, password)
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
            if reader.is_encrypted and not reader.decrypt(password):
                raise Locked("This password does not open the file" if password else "This PDF has a password")
            count = len(reader.pages)
            self.forms = self.forms or "/AcroForm" in reader.trailer["/Root"]
        except Trouble:
            raise
        except Exception:
            raise Trouble(f"{path.name} could not be read") from None
        if not count:
            raise Trouble(f"{path.name} has no pages")
        self.files.append((path, data, password))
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

    def save(self, target, rows=None, password=""):
        """Write a new file. @param rows only these pages, or None for all."""
        from pypdf import PdfReader, PdfWriter
        from pypdf import Transformation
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
        if password:
            writer.encrypt(password, algorithm="AES-256")
        part = Path(target).with_name(Path(target).name + ".part")
        try:
            with open(part, "wb") as out:
                writer.write(out)
            part.rename(target)
        except OSError:
            part.unlink(missing_ok=True)
            raise Trouble("The new PDF could not be saved there") from None


def turned(note, degrees):
    """Keep a note on the same spot of the paper when the page is rotated."""
    x, y = note.x, note.y
    for _ in range(degrees % 360 // 90):
        x, y = 1 - y, x
    return replace(note, x=x, y=y, turn=(note.turn + degrees) % 360)

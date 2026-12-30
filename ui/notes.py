"""Quick notes: the list on the left, the paper on the right."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from ui.elements import BLUE, PAPER, QUIET, WHITE, Blank, Button, font
from ui.ink import veil


class NoteRow(QStyledItemDelegate):
    """The first line of a note above its time."""
    TALL = 46

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(self.TALL)
        size.setWidth(0)                # A long title is cut off, not scrolled to.
        return size

    def paint(self, p, option, index):
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(option.rect).adjusted(1, 1, -1, -2)
        on = bool(option.state & QStyle.State_Selected)
        p.setPen(Qt.NoPen)
        if on or option.state & QStyle.State_MouseOver:
            p.setBrush(QColor(BLUE) if on else veil(26))
            p.drawRoundedRect(box, 10, 10)
        for text, y, size, shade, weight in ((index.data(), 5, 13, PAPER if on else WHITE, QFont.DemiBold),
                                             (index.data(Qt.UserRole + 1), 23, 11, "#dcecff" if on else QUIET, QFont.Normal)):
            p.setPen(QColor(shade))
            p.setFont(font(size, weight))
            line = QRectF(box.x() + 11, box.y() + y, box.width() - 20, 17)
            p.drawText(line, Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(text or "", Qt.ElideRight, int(line.width())))
        p.restore()


class Rows(Blank, QListWidget):
    """The list on the left."""


class NotesPage(QWidget):
    """Writing here saves by itself."""
    copy = Signal(str)
    removed = Signal(object)        # carries a function that brings the note back
    NEW, LIST, PAPER = "New note", "Notes", "Note"
    ASK = "Write something. It is saved as you type."
    NONE = ("pencil", "No notes yet", "What you write shows up here")

    def __init__(self, notes):
        super().__init__()
        self.notes = notes
        self.key = ""               # the note on the paper, or empty for a new one
        self.spoken = ""            # the note that spoken words go to
        self.busy = False
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.new = Button(self.NEW)
        self.new.setObjectName("primary")
        self.new.clicked.connect(self.start)
        self.list = Rows()
        self.list.none = self.NONE
        self.list.setItemDelegate(NoteRow(self.list))
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setMouseTracking(True)
        self.list.setFixedWidth(248)
        self.list.setAccessibleName(self.LIST)
        self.list.currentItemChanged.connect(self.choose)
        left.addWidget(self.new)
        left.addWidget(self.list, 1)
        row.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(8)
        self.paper = QPlainTextEdit()
        self.paper.setPlaceholderText(self.ASK)
        self.paper.setAccessibleName(self.PAPER)
        self.paper.setStyleSheet("QPlainTextEdit{font-size:15px;padding:10px;}")
        self.paper.textChanged.connect(self.write)
        right.addWidget(self.paper, 1)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.when = QLabel()
        self.when.setObjectName("hint")
        line.addWidget(self.when, 1)
        self.copy_all, self.drop = Button("Copy"), Button("Delete")
        self.copy_all.clicked.connect(lambda: self.copy.emit(self.paper.toPlainText()))
        self.drop.clicked.connect(self.remove)
        line.addWidget(self.copy_all)
        line.addWidget(self.drop)
        self.line = line
        right.addLayout(line)
        row.addLayout(right, 1)
        notes.changed.connect(self.refresh)
        self.refresh()
        self.describe()

    def start(self):
        """Begin a new note."""
        self.open("")

    def open(self, key):
        """Put a note on the paper. An empty key gives an empty paper."""
        self.busy = True
        note = self.notes.get(key)
        self.key = note.id if note else ""
        self.paper.setPlainText(note.text if note else "")
        self.busy = False
        self.refresh()
        self.describe()
        self.paper.setFocus()

    def write(self):
        if not self.busy:
            self.busy = True
            before, self.key = self.key, self.notes.put(self.key, self.paper.toPlainText())
            if not before and not self.spoken:      # Typing while speaking has just begun this note.
                self.spoken = self.key
            self.busy = False
            self.refresh()
        self.describe()

    def expect_words(self):
        """Somebody begins to speak. The words belong to the note that is open now."""
        self.spoken = self.key

    def hear_words(self, text):
        """Write spoken words into the note that was open when the speaking began."""
        key = self.spoken
        if key == self.key or not key and not self.paper.toPlainText().strip():
            cursor = self.paper.textCursor()
            before = self.paper.toPlainText()[:cursor.position()]
            cursor.insertText((" " if before and not before[-1].isspace() else "") + text)
            self.paper.setTextCursor(cursor)
        else:                           # Another note is open by now.
            note = self.notes.get(key)
            self.notes.put(key if note else "", f"{note.text.rstrip()} {text}" if note else text)

    def refresh(self):
        """Show the list as it is now, with the open note marked."""
        if self.busy:
            return
        if self.key and not self.notes.get(self.key):
            self.key = ""
            self.busy = True
            self.paper.clear()
            self.busy = False
        rows = self.notes.rows
        self.list.blockSignals(True)
        while self.list.count() > len(rows):
            self.list.takeItem(self.list.count() - 1)
        for i, note in enumerate(rows):
            item = self.list.item(i)
            if item is None:
                item = QListWidgetItem()
                self.list.addItem(item)
            for role, value in ((Qt.DisplayRole, note.title), (Qt.UserRole, note.id), (Qt.UserRole + 1, note.when())):
                if item.data(role) != value:
                    item.setData(role, value)
        at = next((i for i, note in enumerate(rows) if note.id == self.key), -1)
        self.list.setCurrentRow(at)
        if at < 0:
            self.list.clearSelection()
        self.list.blockSignals(False)

    def describe(self):
        text, note = self.paper.toPlainText(), self.notes.get(self.key)
        count = len(text.split())
        self.when.setText(f"{count} {'word' if count == 1 else 'words'} \u2022 {note.when()}" if note else "")
        for button in (self.copy_all, self.drop):
            button.setEnabled(bool(text.strip()))

    def choose(self, item, _=None):
        if item and item.data(Qt.UserRole) != self.key:
            self.open(item.data(Qt.UserRole))

    def remove(self):
        if self.key:
            back = self.notes.remove(self.key)
            self.removed.emit(back)
            self.describe()

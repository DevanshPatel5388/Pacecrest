"""The Shelf page: files to keep at hand. What can be done with them shows once some are selected."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImageReader, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from batch import Batch
from services.library import INBOX
from ui.elements import Button, Choice
from utilities import Shelf


def suffixes(paths):
    return {Path(path).suffix.lower().lstrip(".") for path in paths}


class ShelfPage(QWidget):
    copy = Signal(object)               # files or text for the clipboard
    said = Signal(str)
    removed = Signal(object, str)       # a function that brings the files back, and what the button says

    def __init__(self, library, clipboard):
        super().__init__()
        self.library, self.clipboard = library, clipboard
        self.pictures = {bytes(kind).decode() for kind in QImageReader.supportedImageFormats()} - {"pdf"}
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 2, 0, 0)
        column.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.groups = Choice()
        self.groups.setAccessibleName("Collection")
        self.groups.addItems([INBOX, *(name for name in library.folders if name != INBOX)])
        self.new = Button("New collection")
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name, then Enter")
        self.name.setAccessibleName("Name of the new collection")
        self.name.setMaxLength(40)
        self.name.setFixedWidth(180)
        self.name.hide()
        self.paste = Button("Add copied files")
        self.clear = Button("Clear")
        self.clear.setToolTip("Empties this collection. Your files stay where they are.")
        for part in (self.groups, self.new, self.name):
            top.addWidget(part)
        top.addStretch()
        top.addWidget(self.paste)
        top.addWidget(self.clear)
        column.addLayout(top)
        self.files = Shelf()
        self.files.setAccessibleName("Files on the Shelf")
        self.files.none = ("shelf", "Drop files here", "They stay at hand until you need them. Drag them out into any app.")
        column.addWidget(self.files, 1)

        self.bar = QWidget()            # Always as tall as a button, so nothing jumps.
        self.bar.setFixedHeight(32)
        line = QHBoxLayout(self.bar)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.count = QLabel()
        self.count.setObjectName("hint")
        line.addWidget(self.count)
        line.addStretch()
        self.merge, self.split, self.png = Button("Merge PDFs"), Button("Split PDF"), Button("Convert to PNG")
        self.send, self.path, self.drop = Button("Copy"), Button("Copy path"), Button("Remove")
        self.send.setObjectName("next")
        self.split.setToolTip("Every page becomes a PDF of its own")
        self.drop.setToolTip("Takes them off the Shelf. Your files stay where they are.")
        self.actions = (self.merge, self.split, self.png, self.path, self.drop, self.send)
        for button in self.actions:
            line.addWidget(button)
        column.addWidget(self.bar)

        self.active = INBOX
        self.files.addItems(library.folders[INBOX])
        self.batch = Batch(self.files, self.said.emit)
        for button, kind in ((self.merge, "Merge PDFs"), (self.split, "Split PDF"), (self.png, "Batch PNG")):
            button.clicked.connect(lambda checked=False, k=kind: self.batch.start(k))
        self.batch.busy.connect(lambda on: [b.setEnabled(not on) for b in (self.merge, self.split, self.png)])
        self.new.clicked.connect(lambda: self.naming(True))
        self.name.returnPressed.connect(self.create)
        self.name.editingFinished.connect(lambda: self.naming(False))
        self.groups.currentTextChanged.connect(self.switch)
        self.paste.clicked.connect(lambda: self.files.collect(clipboard.mimeData()))
        self.clear.clicked.connect(lambda: self.take_off(range(self.files.count()), "Undo clear"))
        self.drop.clicked.connect(self.remove)
        self.send.clicked.connect(self.copy_files)
        self.path.clicked.connect(lambda: self.copy.emit("\n".join(self.files.paths())))
        for keys, action in ((QKeySequence.Delete, self.remove), (QKeySequence.Copy, self.copy_files)):
            QShortcut(keys, self.files, action, context=Qt.WidgetShortcut)
        self.files.itemSelectionChanged.connect(self.offer)
        model = self.files.model()
        for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset):
            signal.connect(self.keep)
        clipboard.dataChanged.connect(self.copied)
        self.offer()

    def rows(self):
        return [self.files.item(i).text() for i in range(self.files.count())]

    def keep(self, *_):
        """Remember what lies on the Shelf now."""
        self.library.folders[self.active] = self.rows()
        self.library.touch()
        self.offer()

    def offer(self):
        """Show only what can be done now."""
        paths, kinds, full = self.files.paths(), suffixes(self.files.paths()), self.files.count() > 0
        many = len(paths) > 1
        data = self.clipboard.mimeData()
        self.paste.setVisible(bool(data) and any(url.isLocalFile() for url in data.urls()))
        self.clear.setVisible(full)
        for button in self.actions:
            button.setVisible(bool(paths))
        self.merge.setVisible(many and kinds == {"pdf"})
        self.split.setVisible(len(paths) == 1 and kinds == {"pdf"})
        self.png.setVisible(bool(paths) and kinds <= self.pictures)
        self.path.setText("Copy paths" if many else "Copy path")
        self.path.updateGeometry()
        self.count.setText(f"{len(paths)} files selected" if many else "1 file selected" if paths
                           else "Click a file to see what you can do with it. Ctrl+click selects several." if full else "")

    def copied(self):
        if self.isVisible():            # Never look at what is copied while nobody looks at the Shelf.
            self.offer()

    def showEvent(self, event):
        self.offer()                    # Something else may be on the clipboard by now.
        super().showEvent(event)

    def naming(self, on):
        """Swap the button for the box that takes the name."""
        if on == self.name.isHidden():
            self.name.setVisible(on)
            self.new.setVisible(not on)
            self.name.clear()
            if on:
                self.name.setFocus()

    def create(self):
        folder = self.name.text().strip()
        if folder and self.groups.findText(folder) < 0:
            self.library.folders[folder] = []
            self.groups.addItem(folder)
            self.library.touch()
        if folder:
            self.groups.setCurrentText(folder)
        self.naming(False)

    def switch(self, folder):
        """Show another collection."""
        rows = list(self.library.folders.get(folder, []))
        self.active = folder            # Before the list changes, because every change is kept under this name.
        self.files.clear()
        self.files.addItems(rows)

    def remove(self):
        self.take_off([self.files.row(item) for item in self.files.selectedItems()], "Undo remove")

    def take_off(self, places, words):
        """Take files off the Shelf, and offer a way back. The files themselves are not touched."""
        gone = [(at, self.files.item(at).text()) for at in sorted(places)]
        if not gone:
            return
        folder = self.active

        def restore():
            self.groups.setCurrentText(folder)
            for at, path in gone:
                if not self.files.findItems(path, Qt.MatchExactly):
                    self.files.insertItem(min(at, self.files.count()), path)
        for at, _ in reversed(gone):
            self.files.takeItem(at)
        self.removed.emit(restore, words)

    def copy_files(self):
        paths = self.files.paths()
        if not paths:
            return
        if all(Path(path).exists() for path in paths):
            self.copy.emit(self.files.payload())
        else:
            self.said.emit("A selected file is missing \u2022 remove it, or put it back in its place")

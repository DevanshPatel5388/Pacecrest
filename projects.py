from pathlib import Path
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QListWidgetItem, QFileDialog, QInputDialog)
from PySide6.QtGui import QImage, QIcon, QPixmap
from PySide6.QtCore import Qt, QSize
from project_store import decode, save_project, load_project, export_notes
from ui.elements import Button, Choice
from ui.notes import Rows


class Projects(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.groups = {"Research": []}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(8)

        def button(label, action, tip=""):
            made = Button(label)
            made.setToolTip(tip)
            made.clicked.connect(lambda: self.run(action))
            return made

        def row(*parts):
            line = QHBoxLayout()
            line.setSpacing(8)
            for part in parts:
                line.addStretch() if part is None else line.addWidget(part, isinstance(part, QLineEdit))
            return line

        self.combo = Choice()
        self.combo.setAccessibleName("Project")
        self.combo.addItem("Research")
        self.combo.currentTextChanged.connect(self.render)
        self.save_as = button("Save\u2026", self.save, "Only you can open the file, on this PC")
        self.send_out = button("Export\u2026", self.export, "A folder that anyone can read, with your notes and pictures")
        layout.addLayout(row(self.combo, button("New project", self.new), button("Open\u2026", self.open_saved),
                             None, self.save_as, self.send_out,
                             button("Workspaces", lambda: panel.open_page("Workspaces"),
                                    "Open apps, files and sites together again")))
        self.list = Rows()
        self.list.setObjectName("recipes")
        self.list.setAccessibleName("In this project")
        self.list.setIconSize(QSize(64, 42))
        self.list.none = ("folder", "Collect everything on one topic",
                          "Write a note below. To add clips or files, select them on\n"
                          "Clipboard or Shelf first, then come back here.")
        self.list.itemSelectionChanged.connect(self.offer)
        layout.addWidget(self.list, 1)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Add a note, a quote or a link")
        self.note.returnPressed.connect(self.add_note)
        self.clips = button("", self.add_selected)
        self.files = button("", self.add_files)
        layout.addLayout(row(self.note, button("Add", self.add_note), self.clips, self.files))
        self.begin = button("Paste one by one", self.start,
                            "Copies the first one. Paste it, choose Copy next, and go on until the end.")
        self.take = button("Copy", self.copy)
        self.up = button("Move up", lambda: self.move_item(-1))
        self.down = button("Move down", lambda: self.move_item(1))
        self.drop = button("Remove", self.remove)
        self.bar = QWidget()            # Always as tall as a button, so nothing jumps.
        self.bar.setFixedHeight(32)
        line = row(self.begin, None, self.up, self.down, self.drop, self.take)
        line.setContentsMargins(0, 0, 0, 0)
        self.bar.setLayout(line)
        self.take.setObjectName("next")
        layout.addWidget(self.bar)
        self.render()

    def offer(self):
        """Show only what can be done now."""
        at, count = self.list.currentRow(), len(self.items)
        chosen = bool(self.list.selectedItems()) and 0 <= at < count
        for part in (self.save_as, self.send_out, self.begin):
            part.setVisible(count > 0)
        for part in (self.up, self.down, self.drop, self.take):
            part.setVisible(chosen)
        self.up.setEnabled(at > 0)
        self.down.setEnabled(at < count - 1)
        clips = len(self.panel.history.selected)
        files = len(self.panel.shelf.paths())
        for part, number, word in ((self.clips, clips, "clip"), (self.files, files, "file")):
            part.setText(f"Add {number} {word}" + ("" if number == 1 else "s"))
            part.updateGeometry()
            part.setVisible(number > 0)

    def showEvent(self, event):
        self.offer()                    # Other clips or files may be selected by now.
        super().showEvent(event)

    @property
    def items(self):
        return self.groups[self.combo.currentText()]

    def run(self, fn):
        try:
            fn()
        except (OSError, ValueError, TypeError, AttributeError):
            self.panel.status.setText("Action failed • check file, account and permissions")

    def create(self, title, rows):
        if not title.strip():
            return
        name = title.strip()
        while name in self.groups:
            name += " +"
        self.groups[name] = rows
        self.combo.addItem(name)
        self.combo.setCurrentText(name)

    def new(self):
        title, ok = QInputDialog.getText(self, "Project", "Name")
        if ok:
            self.create(title, [])

    def add(self, clips):
        total = sum(c.size for group in self.groups.values() for c in group)
        if total + sum(c.size for c in clips) > 64 * 1024**2:
            self.panel.status.setText("Project memory limit reached")
            return False
        from dataclasses import replace
        self.items.extend(replace(c) for c in clips)
        self.render()
        return True

    def add_note(self):
        text = self.note.text().strip()
        if text and self.add([decode(("text", text))]):
            self.note.clear()

    def add_selected(self):
        selected = self.panel.history.selected
        if not selected:
            self.panel.status.setText("Select cards in Clipboard first")
        elif self.add(selected):
            selected.clear()
            self.panel.refresh()
            self.offer()

    def add_files(self):
        paths = self.panel.shelf.paths()
        if not paths:
            self.panel.status.setText("Select files on the Shelf first")
        elif self.add([decode(("file", p)) for p in paths]):
            self.panel.shelf.clearSelection()
            self.offer()

    def render(self):
        self.list.clear()
        for i, clip in enumerate(self.items, 1):
            value = clip.value
            label = " ".join(clip.label.split())[:65]
            detail = f"Note   ·   {len(clip.label)} characters"
            if isinstance(value, Path):
                label = value.name
                detail = "File reference   ·   " + str(value.parent)[:48]
            elif isinstance(value, QImage):
                label = "Image"
                detail = f"{value.width()} × {value.height()}   ·   {clip.size/1048576:.1f} MiB"
            item = QListWidgetItem(f"{i:02}    {label}\n         {detail}")
            item.setToolTip("Item • " + clip.label[:250])
            if isinstance(clip.value, QImage):
                item.setIcon(QIcon(QPixmap.fromImage(clip.value.scaled(64, 48, Qt.KeepAspectRatio))))
            self.list.addItem(item)
        self.offer()

    def move_item(self, delta):
        index = self.list.currentRow()
        dest = index + delta
        if index >= 0 and 0 <= dest < len(self.items):
            self.items.insert(dest, self.items.pop(index))
            self.render()
            self.list.setCurrentRow(dest)

    def remove(self):
        at = self.list.currentRow()
        if 0 <= at < len(self.items):
            clip, items = self.items.pop(at), self.items
            self.render()

            def restore():
                items.insert(min(at, len(items)), clip)
                self.render()
            self.panel.offer_undo(restore, "Undo remove")

    def copy(self):
        if 0 <= self.list.currentRow() < len(self.items):
            self.panel.write(self.items[self.list.currentRow()].value)

    def start(self):
        if self.items:
            self.panel.history.queue = list(self.items)
            self.panel.history.selected.clear()
            self.panel.search.clear()
            self.panel.kind.setCurrentText("Queue")
            self.panel.open_page("Clipboard")
            self.panel.refresh()
            self.panel.status.setText("Choose Copy next, then press Ctrl+V. Repeat for each one.")

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save for this Windows account", "Project.pacecrest", "Pacecrest (*.pacecrest)")
        if path:
            try:
                save_project(path, self.combo.currentText(), self.items)
            except (OSError, ValueError, TypeError):
                self.panel.status.setText("The project could not be saved")
                return
            self.panel.status.setText("Saved protected project")

    def open_saved(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open project", "", "Pacecrest (*.pacecrest *.vela)")
        if path:
            try:
                title, clips = load_project(Path(path))
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
                self.panel.status.setText("This project cannot be opened. It may be damaged or from another account.")
                return
            self.create(title, [])
            self.add(clips)

    def export(self):
        path = QFileDialog.getExistingDirectory(self, "Export unencrypted notes, images and paths")
        if path:
            folder = Path(path) / "Pacecrest research"
            while folder.exists():
                folder = folder.with_name(folder.name + " +")
            try:
                export_notes(folder, self.combo.currentText(), self.items)
            except (OSError, ValueError):
                self.panel.status.setText("The notes could not be exported")
                return
            # What the person typed or saved is written as it is, but a password in it is worth a word.
            secret = any(map(self.panel.guard.holds_secret, self.items))
            self.panel.status.setText("Exported " + folder.name + (
                " \u2022 it holds what looks like a password or key" if secret else ""))

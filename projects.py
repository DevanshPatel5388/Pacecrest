from pathlib import Path
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QListWidget, QListWidgetItem, QFileDialog, QInputDialog)
from PySide6.QtGui import QImage, QIcon, QPixmap
from PySide6.QtCore import Qt, QSize
from project_store import decode, save_project, load_project, export_notes
from utilities import Shelf
from ui.elements import Button, Choice


class Projects(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.groups = {"Research": []}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(8)

        def row(*parts):
            line = QHBoxLayout()
            for part in parts:
                if isinstance(part, tuple):
                    label, action = part
                    part = Button(label)
                    if label == "Start queue":
                        part.setObjectName("primary")
                    if label in ("↑", "↓"):
                        part.setToolTip("Move up" if label == "↑" else "Move down")
                    part.clicked.connect(lambda checked=False, fn=action: self.run(fn))
                line.addWidget(part)
            layout.addLayout(line)

        self.combo = Choice()
        self.combo.addItem("Research")
        self.combo.currentTextChanged.connect(self.render)
        row(self.combo, ("New", self.new), ("Open", self.open_saved),
            ("Save", self.save), ("Export", self.export))
        self.list = QListWidget()
        self.list.setObjectName("recipes")
        self.list.setIconSize(QSize(64, 42))
        layout.addWidget(self.list)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Add a note, quote or source URL")
        self.note.returnPressed.connect(self.add_note)
        row(self.note, ("Add", self.add_note))
        row(("Add selected clips", self.add_selected), ("Add shelf files", self.add_files),
            ("↑", lambda: self.move_item(-1)), ("↓", lambda: self.move_item(1)),
            ("Remove", self.remove))
        row(("Start queue", self.start), ("Copy selected", self.copy))

        self.render()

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

    def add_files(self):
        paths = self.panel.findChild(Shelf).paths()
        if not paths:
            self.panel.status.setText("Select files on the Shelf first")
        self.add([decode(("file", p)) for p in paths])

    def render(self):
        self.list.clear()
        if not self.items:
            hint = QListWidgetItem("Add a note below or select clips and files from the other tabs.")
            hint.setFlags(Qt.NoItemFlags)
            self.list.addItem(hint)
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

    def move_item(self, delta):
        index = self.list.currentRow()
        dest = index + delta
        if index >= 0 and 0 <= dest < len(self.items):
            self.items.insert(dest, self.items.pop(index))
            self.render()
            self.list.setCurrentRow(dest)

    def remove(self):
        if 0 <= self.list.currentRow() < len(self.items):
            self.items.pop(self.list.currentRow())
            self.render()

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
            self.panel.status.setText("Recipe ready • Copy next or use your enabled shortcut")

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save for this Windows account", "Project.pacecrest", "Pacecrest (*.pacecrest)")
        if path:
            save_project(path, self.combo.currentText(), self.items)
            self.panel.status.setText("Saved protected project")

    def open_saved(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open project", "", "Pacecrest (*.pacecrest *.vela)")
        if path:
            title, clips = load_project(Path(path))
            self.create(title, [])
            self.add(clips)

    def export(self):
        path = QFileDialog.getExistingDirectory(self, "Export unencrypted notes, images and paths")
        if path:
            folder = Path(path) / "Pacecrest research"
            while folder.exists():
                folder = folder.with_name(folder.name + " +")
            export_notes(folder, self.combo.currentText(), self.items)
            self.panel.status.setText("Exported " + folder.name)

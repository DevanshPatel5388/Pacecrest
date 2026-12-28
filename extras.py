from utilities import Shelf, tools
from batch import add_batch
from PySide6.QtWidgets import QHBoxLayout, QLineEdit
from PySide6.QtCore import QMimeData, QUrl, Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QListWidget,
                               QPlainTextEdit, QLabel, QAbstractItemView)
from pathlib import Path
from ui.elements import Button, Choice


def extras(tabs, clipboard, write, history, status, offer_undo):
    def page(name):
        widget = QWidget()
        tabs.addTab(widget, name)
        column = QVBoxLayout(widget)
        column.setContentsMargins(0, 2, 0, 0)
        column.setSpacing(8)
        return column

    def buttons(*pairs):
        line = QHBoxLayout()
        line.setSpacing(8)
        for label, action in pairs:
            b = Button(label)
            b.clicked.connect(action)
            line.addWidget(b)
        line.addStretch()
        layout.addLayout(line)

    layout = page("Shelf")
    hint = QLabel("Drop files here • Ctrl-click to select several • drag out to copy")
    hint.setObjectName("hint")
    groups = Choice()
    groups.addItem("Inbox")
    name = QLineEdit()
    name.setPlaceholderText("New collection")
    row = QHBoxLayout()
    layout.addLayout(row)
    row.addWidget(groups)
    row.addWidget(name)
    add = Button("+")
    row.addWidget(add)
    row.addStretch()
    row.addWidget(hint)
    files = Shelf()
    layout.addWidget(files)
    folders = {}
    active = ["Inbox"]

    def clear_list(widget):
        rows = [widget.item(i).text() for i in range(widget.count())]
        if not rows:
            return
        folder = active[0]

        def restore():
            if widget is files:
                groups.setCurrentText(folder)
                rows[:] = [path for path in rows if not files.findItems(path, Qt.MatchExactly)]
            widget.insertItems(0, rows)

        offer_undo(restore)
        widget.clear()

    def switch(folder):
        folders[active[0]] = [files.item(i).text() for i in range(files.count())]
        files.clear()
        files.addItems(folders.get(folder, []))
        active[0] = folder

    def create():
        folder = name.text().strip()
        if folder and groups.findText(folder) < 0:
            groups.addItem(folder)
            groups.setCurrentText(folder)
            name.clear()

    add.clicked.connect(create)
    groups.currentTextChanged.connect(switch)

    def send_files():
        paths = [item.text() for item in files.selectedItems()]
        if not paths or not all(Path(p).exists() for p in paths):
            status.setText("Select available files first")
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        write(data)

    line = QHBoxLayout()
    layout.addLayout(line)
    for pair in [
        [("Add copied files", lambda: files.collect(clipboard.mimeData())), ("Copy selected files", send_files)],
        [("Copy paths", lambda: files.paths() and write(chr(10).join(files.paths()))), ("Clear shelf", lambda: clear_list(files))]
    ]:
        for label, callback in pair:
            control = Button(label)
            control.clicked.connect(callback)
            line.addWidget(control)
    add_batch(layout, files, status)

    layout = page("Snippets")
    notes = QListWidget()
    entry = QPlainTextEdit()
    entry.setPlaceholderText("Reusable text")
    layout.addWidget(notes)
    layout.addWidget(entry)

    def save():
        if entry.toPlainText().strip():
            notes.addItem(entry.toPlainText())
            entry.clear()

    entry.setFixedHeight(84)
    buttons(("Save snippet", save),
            ("Copy selected snippet", lambda: notes.currentItem() and write(notes.currentItem().text())),
            ("Clear snippets", lambda: clear_list(notes)))

    from PySide6.QtWidgets import QApplication
    if QApplication.platformName() == "windows":
        from PySide6.QtCore import QStandardPaths, QSaveFile, QIODevice, QTimer
        from project_store import protect
        import json

        app = QApplication.instance()
        path = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / "Vela" / "library.dat"

        def values(widget):
            return [widget.item(i).text() for i in range(widget.count())]

        def persist():
            """Atomically save only explicit snippets and file references."""
            timer.stop()
            folders[active[0]] = values(files)
            try:
                payload = json.dumps([folders, values(notes)]).encode()
                data = protect(payload)
                path.parent.mkdir(parents=True, exist_ok=True)
                out = QSaveFile(str(path))
                if not out.open(QIODevice.WriteOnly) or out.write(data) != len(data) or not out.commit():
                    raise OSError(out.errorString())
            except OSError as error:
                status.setText(f"Could not save library • {error}")

        def restore_library():
            if not path.exists():
                return True
            try:
                saved, snippets = json.loads(protect(path.read_bytes(), True))
                if not isinstance(saved, dict) or any(
                        not isinstance(rows, list) or not all(isinstance(x, str) for x in rows)
                        for rows in [snippets, *saved.values()]):
                    raise ValueError("Invalid library")
                folders.update(saved)
                groups.addItems([key for key in saved if key != "Inbox"])
                files.addItems(folders.get("Inbox", []))
                notes.addItems(snippets)
                return True
            except (OSError, ValueError, TypeError):
                QTimer.singleShot(0, lambda: status.setText("Library unavailable • saving disabled for this session"))
                return False

        if restore_library():
            timer = QTimer(notes)
            timer.setSingleShot(True)
            timer.timeout.connect(persist)
            for widget in (files, notes, groups):
                model = widget.model()
                for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.dataChanged):
                    signal.connect(lambda *_: timer.start(250))
            app.aboutToQuit.connect(lambda: persist() if timer.isActive() else None)

    layout = page("Tools")

    def plain():
        text = clipboard.text()
        if text:
            write(text)
        else:
            status.setText("Copy formatted text first")

    def merge():
        parts = [c.value for c in history.selected]
        if parts and all(isinstance(p, str) for p in parts):
            write("\n".join(parts))
        else:
            status.setText("Select only text cards in Clipboard")

    def resize():
        image = clipboard.image()
        if image.isNull():
            status.setText("Copy an image first")
        else:
            from PySide6.QtCore import Qt
            write(image.scaled(1200, 1200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                  if max(image.width(), image.height()) > 1200 else image)

    buttons(("Copy as plain text", plain), ("Join selected text cards with new lines", merge),
            ("Fit clipboard image within 1200 × 1200", resize))
    tabs.page("Tools").scan = tools(layout, clipboard, write, status)

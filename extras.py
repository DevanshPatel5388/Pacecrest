from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QPushButton, QListWidget,
                               QPlainTextEdit, QLabel, QAbstractItemView)
from pathlib import Path


def extras(tabs, clipboard, write, history, status):
    def page(name):
        widget = QWidget()
        tabs.addTab(widget, name)
        return QVBoxLayout(widget)

    def button(label, action):
        b = QPushButton(label)
        b.clicked.connect(action)
        layout.addWidget(b)

    layout = page("Shelf")
    layout.addWidget(QLabel("Copy files in Explorer, then add their paths here."))
    files = QListWidget()
    files.setSelectionMode(QAbstractItemView.MultiSelection)
    layout.addWidget(files)

    def collect():
        paths = {files.item(i).text() for i in range(files.count())}
        data = clipboard.mimeData()
        if data is None:
            status.setText('Clipboard is empty')
            return
        for url in data.urls():
            if url.isLocalFile() and url.toLocalFile() not in paths:
                files.addItem(url.toLocalFile())
                paths.add(url.toLocalFile())
        status.setText(f"{files.count()} references • select files to copy")

    def send_files():
        paths = [item.text() for item in files.selectedItems()]
        if not paths or not all(Path(p).exists() for p in paths):
            status.setText("Select available files first")
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        write(data)

    button("Add copied files", collect)
    button("Copy selected files", send_files)
    button("Clear shelf", files.clear)

    layout = page("Snippets")
    notes = QListWidget()
    entry = QPlainTextEdit()
    entry.setPlaceholderText("Reusable text • kept until exit")
    layout.addWidget(notes)
    layout.addWidget(entry)

    def save():
        if entry.toPlainText().strip():
            notes.addItem(entry.toPlainText())
            entry.clear()

    button("Save snippet", save)
    button("Copy selected snippet", lambda: notes.currentItem() and write(notes.currentItem().text()))
    button("Clear snippets", notes.clear)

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

    button("Copy as plain text", plain)
    button("Join selected text cards with new lines", merge)
    button("Fit clipboard image within 1200 × 1200", resize)
    layout.addStretch()
"""The Tools page: quick changes to what was copied."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ui.elements import Button
from utilities import tools


def extras(tabs, clipboard, write, history, status):
    widget = QWidget()
    tabs.addTab(widget, "Tools")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 2, 0, 0)
    layout.setSpacing(8)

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
            write(image.scaled(1200, 1200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                  if max(image.width(), image.height()) > 1200 else image)

    line = QHBoxLayout()
    line.setSpacing(8)
    for label, action in (("Copy as plain text", plain), ("Join selected text cards with new lines", merge),
                          ("Fit clipboard image within 1200 \u00d7 1200", resize)):
        button = Button(label)
        button.clicked.connect(action)
        line.addWidget(button)
    line.addStretch()
    layout.addLayout(line)
    widget.scan = tools(layout, clipboard, write, status)

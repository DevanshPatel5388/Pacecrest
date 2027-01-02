"""A searchable list for choosing which programs stay open during focus."""
from pathlib import PureWindowsPath

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout

import windows
from ui.elements import Button
from ui.ink import dress


class ProgramPicker(QDialog):
    """Ticks any number of programs, or adds one by its file."""

    def __init__(self, choices, parent=None, full=False):
        """@param full the choices hold full paths, and so does a program chosen by its file."""
        super().__init__(parent)
        self.full = full
        self.setWindowTitle("Choose programs")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        dress(self, "QListWidget::indicator{width:14px;height:14px;border-radius:4px;border:1px solid {quiet};}"
                    "QListWidget::indicator:checked{background:#1283ec;border-color:#1283ec;}")
        self.resize(380, 460)
        column = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search your programs")
        self.search.textChanged.connect(self.filter)
        column.addWidget(self.search)
        self.list = QListWidget()
        for exe, name in choices:
            self.add(exe, name)
        column.addWidget(self.list, 1)
        line = QHBoxLayout()
        browse, cancel, done = Button("Browse\u2026"), Button("Cancel"), Button("Add")
        browse.clicked.connect(self.browse)
        cancel.clicked.connect(self.reject)
        done.clicked.connect(self.accept)
        for button in (browse, cancel, done):
            button.setAutoDefault(False)
        line.addWidget(browse)
        line.addStretch()
        line.addWidget(cancel)
        line.addWidget(done)
        column.addLayout(line)

    def add(self, exe, name, ticked=False):
        item = QListWidgetItem(name, self.list)
        item.setData(Qt.UserRole, [exe, name])
        item.setToolTip(exe)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked if ticked else Qt.Unchecked)
        return item

    def filter(self, text):
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(text.casefold() not in item.text().casefold())

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a program", "", "Programs (*.exe)")
        if path:
            name = windows.title_of(path) if windows.WINDOWS else PureWindowsPath(path).stem
            self.search.clear()
            key = path if self.full else PureWindowsPath(path).name.casefold()
            self.list.scrollToItem(self.add(key, name, True))

    def chosen(self):
        rows = (self.list.item(row) for row in range(self.list.count()))
        return [item.data(Qt.UserRole) for item in rows if item.checkState() == Qt.Checked]

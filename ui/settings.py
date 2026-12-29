"""The Settings page, in two columns."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit, QSlider,
                               QVBoxLayout, QWidget)

from ui.elements import Button, Choice, Switch


class SettingsPage(QWidget):
    """Lays out the options. The panel decides what they do."""

    def __init__(self):
        super().__init__()
        columns = QHBoxLayout(self)
        columns.setContentsMargins(0, 2, 0, 0)
        columns.setSpacing(28)
        self.look, self.work = QVBoxLayout(), QVBoxLayout()
        for column in (self.look, self.work):
            column.setSpacing(7)
            columns.addLayout(column, 1)

        self.group(self.look, "Glass")
        self.themes = Choice()
        self.themes.addItems(["Aurora", "Glacier", "Ember"])
        self.look.addWidget(self.themes)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(175, 255)
        self.opacity.setAccessibleName("Glass opacity")
        self.opacity.setMinimumHeight(24)
        line = QHBoxLayout()
        line.addWidget(QLabel("Opacity"))
        line.addWidget(self.opacity, 1)
        self.look.addLayout(line)
        self.blur = Switch("See the desktop through the glass")
        self.blur.setChecked(True)
        self.live = Switch("Live glass (leaves open Pacecrest out of screenshots)")
        self.reduce = Switch("Reduce motion")
        for box in (self.blur, self.live, self.reduce):
            self.look.addWidget(box)
        self.group(self.look, "Position")
        self.tuck = Switch("Tuck the notch away when a window is under it")
        self.tuck.setChecked(True)
        self.tuck.setToolTip("Rest the pointer on the thin line to bring it back. Ctrl+Alt+H hides it completely.")
        self.look.addWidget(self.tuck)

        self.hover = Switch("Open when the pointer rests on the notch")
        self.hover.setChecked(True)
        self.hover.setToolTip("Over a window, the notch still waits for a click.")
        self.look.addWidget(self.hover)

        self.group(self.work, "Calendar")
        row = QHBoxLayout()
        row.setSpacing(6)
        self.calendar = QLineEdit()
        self.calendar.setPlaceholderText("Private iCal link, or choose an .ics file")
        self.calendar.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.calendar.setToolTip("The link opens your calendar. Pacecrest stores it encrypted and only reads from it.")
        choose = Button("File\u2026")
        choose.clicked.connect(self.choose_calendar)
        self.use = Button("Use")
        row.addWidget(self.calendar, 1)
        row.addWidget(choose)
        row.addWidget(self.use)
        self.work.addLayout(row)
        self.group(self.work, "To-do list, clipboard and media")
        self.todo = Switch("Show the to-do list on the desktop")
        self.todo.setChecked(True)
        self.work.addWidget(self.todo)
        self.player = Switch("Show media player on the notch")
        self.player.setChecked(True)
        self.lyrics = Switch("Find synced lyrics online (LRCLIB)")
        self.lyrics.setToolTip("Sends the title and artist of what you play to lrclib.net.")
        self.strip = Switch("Show the current line on the closed notch")
        self.strip.setChecked(True)
        self.shortcut = Switch("Ctrl+Alt+F8 pastes the next queued item")
        for box in (self.player, self.lyrics, self.strip):
            self.work.addWidget(box)
        self.work.addWidget(self.shortcut)
        note = QLabel("Skip these Windows apps during capture and shortcut paste")
        note.setObjectName("hint")
        self.work.addWidget(note)
        self.exclusions = QLineEdit("keepass.exe, keepassxc.exe, 1password.exe, bitwarden.exe")
        self.work.addWidget(self.exclusions)
        self.work.addStretch()
        self.quit = Button("Exit Pacecrest")
        self.work.addWidget(self.quit, 0, Qt.AlignRight)

    def group(self, column, name):
        label = QLabel(name)
        label.setObjectName("group")
        column.addWidget(label)

    def choose_calendar(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a calendar", "", "Calendar (*.ics)")
        if path:
            self.calendar.setText(path)
            self.use.click()

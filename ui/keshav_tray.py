"""@file keshav_tray.py
@brief The small row above the composer: what goes along with a question, and the next step.

Nothing is shown when there is nothing to show. Every item can be removed with one click.
"""
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.elements import Button


class Tray(QWidget):
    def __init__(self):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(2, 0, 2, 0)
        column.setSpacing(4)
        self.chips = QWidget()
        self.chip_row = QHBoxLayout(self.chips)
        self.chip_row.setContentsMargins(0, 0, 0, 0)
        self.chip_row.setSpacing(5)
        column.addWidget(self.chips)
        self.next = QWidget()
        row = QHBoxLayout(self.next)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setStyleSheet("font-size:12px;")
        self.go = Button("Do it")
        self.go.setObjectName("primary")
        self.skip = Button("Dismiss")
        for button in (self.go, self.skip):
            button.setFixedHeight(26)
        row.addWidget(self.text, 1)
        row.addWidget(self.go)
        row.addWidget(self.skip)
        column.addWidget(self.next)
        self.shown = None
        self.chips.hide()
        self.next.hide()
        self.hide()

    def show_items(self, items):
        """@param items (label, tooltip, remove) for each thing that goes along."""
        key = tuple((label, tip) for label, tip, _ in items)
        if key != self.shown:
            self.shown = key
            while self.chip_row.count():
                widget = self.chip_row.takeAt(0).widget()
                if widget:
                    widget.hide()
                    widget.deleteLater()
            for label, tip, remove in items[-4:]:
                button = Button(f"{label}  \u00d7".replace("&", "&&"))
                button.setFixedHeight(24)
                button.setToolTip(tip + " Click to remove.")
                button.setAccessibleName(f"Remove {label}")
                button.clicked.connect(lambda checked=False, drop=remove: drop())
                self.chip_row.addWidget(button)
            self.chip_row.addStretch()
        self.chips.setVisible(bool(items))
        self.fit()

    def show_step(self, text, can_run=True):
        """@param text the step in words, or "" for none."""
        self.text.setText(text)
        self.go.setEnabled(can_run)
        self.next.setVisible(bool(text))
        self.fit()

    def fit(self):
        self.setVisible(not (self.chips.isHidden() and self.next.isHidden()))

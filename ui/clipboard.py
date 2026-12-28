"""The Clipboard page: search, a gliding row of cards, and the paste queue buttons."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QLineEdit,
                               QListView, QListWidget, QVBoxLayout, QWidget)

from ui.elements import Button, Choice, ClipCard, Glide


class ClipboardPage(QWidget):
    """Lays out the controls. The panel decides what they do."""

    def __init__(self, clip_at, state_of):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(8)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search \u2022 click a card to copy, or its circle to select several")
        self.kind = Choice()
        self.kind.addItems(["All", "Images", "Text", "Pinned", "Queue"])
        self.capture = Button("Enable capture")
        self.capture.setCheckable(True)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.search, 1)
        top.addWidget(self.kind)
        top.addWidget(self.capture)
        layout.addLayout(top)

        self.cards = QListWidget()
        self.cards.setObjectName("cards")
        self.cards.setFlow(QListView.LeftToRight)
        self.cards.setWrapping(False)
        self.cards.setMouseTracking(True)
        self.cards.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.cards.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cards.setSelectionMode(QAbstractItemView.NoSelection)
        self.cards.setItemDelegate(ClipCard(self.cards, clip_at, state_of))
        self.cards.setIconSize(QSize(148, 74))
        self.cards.setFixedHeight(132)
        self.glide = Glide(self.cards, sideways=True)
        layout.addWidget(self.cards)
        self.empty = QLabel(self)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("hint")
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.together, self.enqueue, self.next = Button(""), Button(""), Button("")
        self.together.setObjectName("next")
        self.together.setToolTip("Copy every selected card, then press Ctrl+V once to paste them all in order")
        self.enqueue.setToolTip("Paste the selected cards one at a time")
        self.next.setObjectName("next")
        self.pin, self.delete, self.clear = Button("Pin / unpin"), Button("Remove"), Button("Clear history")
        for button in (self.together, self.enqueue, self.next):
            row.addWidget(button)
        row.addStretch()
        for button in (self.pin, self.delete, self.clear):
            row.addWidget(button)
        layout.addLayout(row)
        layout.addStretch()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(0, 44, self.width(), 120)

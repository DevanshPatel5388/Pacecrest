"""The Clipboard page: search, filters, a gliding row of cards, and the paste queue buttons."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel,
                               QListView, QListWidget, QVBoxLayout, QWidget)

from ui.elements import Button, ClipCard, Filters, Glide
from ui.search import Field


class ClipboardPage(QWidget):
    """Lays out the controls. The panel decides what they do."""

    def __init__(self, clip_at, state_of):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(8)
        self.search = Field(tab=False)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search \u2022 \u2191 \u2193 to pick \u2022 Enter to copy")
        self.kind = Filters(["All", "Pinned", "Text", "Links", "Colors", "Images", "Queue"])
        self.snippet = Button("New snippet")
        self.capture = Button("Enable capture")
        self.capture.setCheckable(True)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.search, 1)
        top.addWidget(self.snippet)
        top.addWidget(self.capture)
        layout.addLayout(top)
        layout.addWidget(self.kind)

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
        self.read, self.save = Button("Read text"), Button("Save picture\u2026")
        self.read.setToolTip("Copies the words in the picture")
        self.pin, self.delete, self.clear = Button("Pin"), Button("Remove"), Button("Clear history")
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        row.addWidget(self.hint)
        for button in (self.together, self.enqueue, self.next, self.read, self.save):
            row.addWidget(button)
        row.addStretch()
        for button in (self.pin, self.delete, self.clear):
            row.addWidget(button)
        row.setContentsMargins(0, 0, 0, 0)
        bar = QWidget()                 # Always as tall as a button, so nothing jumps.
        bar.setFixedHeight(32)
        bar.setLayout(row)
        layout.addWidget(bar)
        layout.addStretch()

    def offer(self, chosen, queue, pinned, full):
        """Show only what can be done now.

        @param chosen the selected clips. @param queue how many wait to be pasted one by one.
        @param pinned whether every selected clip is pinned. @param full whether there is any clip.
        """
        count = len(chosen)
        picture = count == 1 and chosen[0].kind() == "Images"
        self.together.setText(f"Copy {count} together" if count > 1 else "Copy")
        self.enqueue.setText("Paste one by one")
        self.next.setText(f"Copy next ({queue} left)")
        self.pin.setText("Unpin" if pinned else "Pin")
        for button, on in ((self.together, count > 0), (self.enqueue, count > 1), (self.next, queue > 0 and not count),
                           (self.read, picture), (self.save, picture), (self.pin, count > 0), (self.delete, count > 0),
                           (self.clear, full and not count)):
            button.setVisible(on)
            button.updateGeometry()
        self.hint.setVisible(full and not count and not queue)
        self.hint.setText("Click a card to copy it. Click its circle to select it.")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(0, 80, self.width(), 120)

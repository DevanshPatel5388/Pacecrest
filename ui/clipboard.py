"""The Clipboard page: what is protected, the history, and what can be done with the chosen cards."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFontDatabase, QImage, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListView, QListWidget, QMenu, QPlainTextEdit,
                               QVBoxLayout, QWidget)

from ui.elements import Button, ClipCard, Filters, Glide, font
from ui.icons import icon
from ui.ink import LEAF, WHITE
from ui.qr import QrCode
from ui.search import Field

PRIMARY = 3         # buttons for the chosen card, before "More"


class ResultView(QWidget):
    """Shows what an action made, before anything is copied."""
    closed = Signal()
    copy = Signal(object)

    def __init__(self):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = QLabel()
        self.title.setObjectName("group")
        self.take, self.back = Button("Copy result"), Button("Back")
        self.take.setObjectName("primary")
        for button in (self.take, self.back):
            button.setFixedHeight(28)
        head.addWidget(self.title, 1)
        head.addWidget(self.take)
        head.addWidget(self.back)
        column.addLayout(head)
        middle = QHBoxLayout()
        middle.setSpacing(10)
        self.code = QrCode(158)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignCenter)
        self.paper = QPlainTextEdit()
        self.paper.setReadOnly(True)
        self.paper.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.paper.setAccessibleName("Result")
        middle.addWidget(self.code)
        middle.addWidget(self.picture, 1)
        middle.addWidget(self.paper, 1)
        column.addLayout(middle, 1)
        self.value = ""
        self.take.clicked.connect(lambda: self.copy.emit(self.value))
        self.back.clicked.connect(self.closed.emit)
        self.hide()

    def open(self, title, text="", code="", picture=None, take="Copy result", value=None):
        """@param value the text or picture that the button copies, if not the text. "" hides the button."""
        self.title.setText(title)
        self.value = text if value is None else value
        self.take.setText(take)
        self.take.updateGeometry()
        self.take.setVisible(not (isinstance(self.value, str) and not self.value))
        self.code.setVisible(bool(code))
        self.code.show_text(code)
        self.picture.setVisible(isinstance(picture, QImage))
        if isinstance(picture, QImage):
            self.picture.setPixmap(QPixmap.fromImage(picture.scaled(780, 160, Qt.KeepAspectRatio,
                                                                    Qt.SmoothTransformation)))
        self.paper.setVisible(picture is None)
        self.paper.setPlainText(text)
        self.show()

    def reset(self):
        """Forget what was shown."""
        self.value = ""
        self.paper.clear()
        self.picture.clear()
        self.code.show_text("")
        self.hide()


class ClipboardPage(QWidget):
    """Lays out the controls. The panel decides what they do."""

    def __init__(self, clip_at, state_of):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("Clipboard")
        title.setFont(font(15))
        self.state = QLabel()
        self.state.setObjectName("hint")
        self.shield = QLabel()
        self.guarded = QLabel()
        self.guarded.setObjectName("hint")
        self.keep = Button("Keep a cleaned copy")
        self.keep.setToolTip("Keeps the text with the sensitive parts cut out")
        self.keep.hide()
        self.snippet = Button("New snippet")
        self.capture = Button("Enable capture")
        self.capture.setCheckable(True)
        for button in (self.keep, self.snippet, self.capture):
            button.setFixedHeight(28)
        head.addWidget(title)
        head.addSpacing(6)
        head.addWidget(self.state)
        head.addSpacing(6)
        head.addWidget(self.shield)
        head.addWidget(self.guarded)
        head.addStretch()
        head.addWidget(self.keep)
        head.addWidget(self.snippet)
        head.addWidget(self.capture)
        layout.addLayout(head)
        self.search = Field(tab=False)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search \u2022 \u2191 \u2193 to pick \u2022 Enter to copy")
        layout.addWidget(self.search)
        self.kind = Filters(["All", "Pinned", "Text", "Links", "Colors", "Images", "Queue"])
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
        self.result = ResultView()
        self.result.closed.connect(self.close_result)
        layout.addWidget(self.result, 1)
        self.empty = QLabel(self)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("hint")
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addStretch()

        row = QHBoxLayout()
        row.setSpacing(6)
        self.count = QLabel()
        self.count.setObjectName("hint")
        self.together = Button("")
        self.together.setObjectName("next")
        self.together.setToolTip("Copy every selected card, then press Ctrl+V once to paste them all in order")
        self.enqueue, self.next = Button(""), Button("")
        self.enqueue.setToolTip("Give them to the paste queue, for fields that take one at a time")
        self.next.setObjectName("next")
        self.read, self.save = Button("Read text"), Button("Save picture\u2026")
        self.acts = [Button("") for _ in range(PRIMARY)]
        self.more = Button("More")
        self.menu = QMenu(self)
        self.menu.setToolTipsVisible(True)
        self.more.clicked.connect(lambda: self.menu.popup(self.more.mapToGlobal(self.more.rect().bottomLeft())))
        self.pin, self.delete, self.clear = Button("Pin"), Button("Remove"), Button("Clear history")
        self.chosen_acts = []
        row.addWidget(self.count)
        row.addSpacing(6)
        for button in (self.together, self.enqueue, *self.acts, self.read, self.save, self.more, self.pin, self.delete):
            row.addWidget(button)
        row.addStretch()
        row.addWidget(self.next)
        row.addWidget(self.clear)
        for place, button in enumerate(self.acts):
            button.clicked.connect(lambda checked=False, at=place: self.run(at))
        self.bar = QWidget()
        self.bar.setFixedHeight(32)
        row.setContentsMargins(0, 0, 0, 0)
        self.bar.setLayout(row)
        layout.addWidget(self.bar)
        self.offer([], 0, False, False)

    def run(self, at):
        if at < len(self.chosen_acts):
            self.chosen_acts[at][1]()

    def offer(self, chosen, queue, pinned, full, primary=(), more=()):
        """Show only what can be done now.

        @param chosen the selected clips. @param queue how many wait to be pasted one by one.
        @param pinned whether every selected clip is pinned. @param full whether there is any clip.
        @param primary [(label, function, tip)] for the choice. @param more [(label, function)] for the menu.
        """
        count = len(chosen)
        picture = count == 1 and chosen[0].kind() == "Images"
        self.together.setText(f"Copy {count} together" if count > 1 else "Copy")
        self.enqueue.setText("Paste one by one")
        self.next.setText(f"Copy next ({queue} left)")
        self.pin.setText("Unpin" if pinned else "Pin")
        self.chosen_acts = list(primary)[:PRIMARY]
        for button, act in zip(self.acts, self.chosen_acts + [None] * PRIMARY):
            if act:
                button.setText(act[0])
                button.setToolTip(act[2])
        self.menu.clear()
        for label, function in more:
            self.menu.addAction(label, function)
        shown = [(self.together, count > 0), (self.enqueue, count > 1), (self.next, queue > 0 and not count),
                 (self.read, picture), (self.save, picture), (self.pin, count > 0), (self.delete, count > 0),
                 (self.clear, full), (self.more, bool(more))]
        shown += [(button, at < len(self.chosen_acts)) for at, button in enumerate(self.acts)]
        for button, on in shown:
            button.setVisible(on)
            button.updateGeometry()

    def show_protection(self, capturing, guarded, count, chosen):
        """The line at the top and the number at the bottom."""
        self.state.setText("\u25cf Capturing" if capturing else "Paused")
        self.state.setStyleSheet("color:%s;" % LEAF if capturing else "")
        mark = WHITE if guarded else "#ff9f43"
        self.shield.setPixmap(icon("shield", 14, mark, 2.0))
        self.guarded.setText("Secrets are held back" if guarded else "Protection is off")
        self.count.setText(f"{chosen} selected" if chosen else f"{count} {'item' if count == 1 else 'items'}" if count
                           else "")

    def open_result(self, title, **what):
        for part in (self.search, self.kind, self.cards, self.empty):
            part.hide()
        self.result.open(title, **what)

    def close_result(self):
        if self.result.isHidden():
            return
        self.result.reset()
        for part in (self.search, self.kind, self.cards):
            part.show()
        self.empty.setVisible(not self.cards.count())

    def hideEvent(self, event):
        super().hideEvent(event)
        self.close_result()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(0, 118, self.width(), 100)

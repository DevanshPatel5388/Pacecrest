"""Lyrics on screen: the page that glides along with the song, and the line on the closed notch."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedLayout, QVBoxLayout, QWidget

from ui.elements import WHITE, Button, Element, font
from ui.physics import FADE, Spring, Value
from ui.player import MediaView
from ui.ink import dress

GLIDE = Spring.of(0.62, 0.06)   # the page moves calmly from line to line
GAP = 13
WAIT = 3500                     # ms after scrolling by hand before the song leads again
MESSAGES = {
    "idle": ("Play a song to see its lyrics", ""),
    "searching": ("Looking for the lyrics\u2026", ""),
    "missing": ("No lyrics for this one", "The library does not have this song yet."),
    "offline": ("The lyrics library did not answer", "Check your internet connection."),
    "off": ("Sing along with synced lyrics",
            "Pacecrest sends the title and artist of what you play to lrclib.net, a free and open "
            "lyrics library. Nothing is sent until you turn this on.")}


class LyricsView(Element, QWidget):
    """All lines on one sprung sheet. The sung line is bright, the others wait dimmed."""
    squeeze = 0.0
    picked = Signal(float)

    def __init__(self, lyricist):
        super().__init__()
        self.lyricist = lyricist
        self.place = Value(self, 0, GLIDE, rest=.05)
        self.turn = Value(self, 1, FADE)
        self.now = self.before = -1
        self.boxes = []             # (top, height) of each line
        self.wide = 0
        self.free = QTimer(self)    # runs while the person looks around
        self.free.setSingleShot(True)
        self.free.setInterval(WAIT)
        self.free.timeout.connect(self.centre)
        self.setMouseTracking(True)
        self.setAccessibleName("Lyrics")
        lyricist.line.connect(self.sing)

    def lines(self):
        return self.lyricist.lyrics.lines if self.lyricist.lyrics else ()

    def synced(self):
        """Tell if the lines can follow the song. Without a position they are only read."""
        return self.lyricist.following()

    def refill(self):
        """Measure the lines of another song."""
        self.now, self.before = self.lyricist.index, -1
        self.turn.jump(1)
        self.free.stop()
        self.measure()
        self.place.jump(self.goal())
        self.update()

    def measure(self):
        self.boxes, top, self.wide = [], 0, self.width()
        metrics = QFontMetrics(font(19, QFont.Bold))
        for _, text in self.lines():
            box = metrics.boundingRect(0, 0, max(80, self.width() - 24), 2000, Qt.TextWordWrap, text or "\u266a")
            self.boxes.append((top, box.height()))
            top += box.height() + GAP

    def goal(self):
        """Where the sheet should rest: the sung line a little above the middle."""
        if not self.boxes:
            return 0.0
        if not self.synced():
            return self.height() / 2 - 12
        top, tall = self.boxes[max(0, self.now)]
        return top + tall / 2

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.width() != self.wide:
            self.measure()
        self.place.jump(self.goal())

    def sing(self, index):
        self.before, self.now = self.now, index
        self.turn.jump(0)
        self.turn.to(1)
        if not self.free.isActive():
            self.centre()

    def centre(self):
        if self.synced():
            self.place.to(self.goal())

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not delta or not self.boxes:
            event.ignore()          # Sideways swipes change the page.
            return
        last = self.boxes[-1][0] + self.boxes[-1][1]
        first = 0 if self.synced() else min(self.height() / 2 - 12, last)
        self.place.to(min(last, max(first, self.place.target - delta * .7)))
        self.free.start()
        event.accept()

    def line_at(self, y):
        y += self.place.value - self.height() * .46
        return next((i for i, (top, tall) in enumerate(self.boxes) if top - GAP / 2 <= y < top + tall + GAP / 2), -1)

    def mouseMoveEvent(self, event):
        hand = self.synced() and self.line_at(event.position().y()) >= 0
        self.setCursor(Qt.PointingHandCursor if hand else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        index = self.line_at(event.position().y())
        if index >= 0 and self.synced() and event.button() == Qt.LeftButton:
            self.free.stop()
            self.picked.emit(max(0.0, self.lines()[index][0] - self.lyricist.shift))

    def paintEvent(self, event):
        p = self.begin()
        p.setFont(font(19, QFont.Bold))
        p.setPen(QColor(WHITE))
        middle = self.height() * .46
        mix = min(1.0, max(0.0, self.turn.value))
        for i, ((_, text), (top, tall)) in enumerate(zip(self.lines(), self.boxes)):
            y = top - self.place.value + middle
            if y + tall < 0 or y > self.height():
                continue
            lit = mix if i == self.now else 1 - mix if i == self.before else 0.0
            if not self.synced():
                lit = .75
            edge = min(1.0, max(0.0, min(y + tall / 2, self.height() - y - tall / 2) / 46))
            p.save()
            p.setOpacity((.32 + .68 * lit) * edge)
            size = .955 + .045 * lit
            p.translate(12, y + tall / 2)
            p.scale(size, size)
            p.drawText(QRectF(0, -tall / 2, self.width() - 24, tall + 4), Qt.TextWordWrap, text or "\u266a")
            p.restore()


class LyricsPlayer(MediaView):
    """Cover, title and the three main buttons beside the lyrics."""

    def __init__(self):
        super().__init__(128, 18, 190, (15, 12), (17, 21))

    def arrange(self):
        column = QVBoxLayout(self)
        column.setContentsMargins(6, 4, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.art)
        column.addSpacing(10)
        column.addWidget(self.title)
        column.addWidget(self.artist)
        column.addSpacing(6)
        line = QHBoxLayout()
        line.setSpacing(4)
        for name in ("previous", "toggle", "next"):
            line.addWidget(self.buttons[name])
        line.addStretch()
        column.addLayout(line)
        column.addStretch()
        for name in ("quieter", "louder"):
            self.buttons[name].setParent(self)
            self.buttons[name].hide()

    def detail(self, track):
        return track.artist


class LyricsPage(QWidget):
    """The player on the left, the words on the right."""
    enable = Signal()

    def __init__(self, lyricist):
        super().__init__()
        self.lyricist = lyricist
        self.player = LyricsPlayer()
        self.view = LyricsView(lyricist)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(18)
        row.addWidget(self.player)
        side = QWidget()
        row.addWidget(side, 1)
        self.stack = QStackedLayout(side)
        words = QWidget()
        column = QVBoxLayout(words)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        column.addWidget(self.view, 1)
        self.timing = QWidget()
        line = QHBoxLayout(self.timing)
        line.setContentsMargins(12, 0, 0, 0)
        line.setSpacing(6)
        self.label = QLabel()
        self.label.setObjectName("hint")
        line.addWidget(self.label)
        self.controls = []

        def button(name, tip, action):
            made = Button(name)
            made.setFixedHeight(26)
            made.setToolTip(tip)
            made.setAccessibleName(tip)
            made.clicked.connect(lambda checked=False: (action(), self.show_shift()))
            self.controls.append(made)
            line.addWidget(made)
            return made

        button("Earlier", "Show the lines 0.1 seconds earlier", lambda: lyricist.nudge(.1))
        self.value = QLabel()
        self.value.setObjectName("hint")
        self.value.setAlignment(Qt.AlignCenter)
        self.value.setMinimumWidth(78)
        self.value.setAccessibleName("Timing adjustment")
        line.addWidget(self.value)
        button("Later", "Show the lines 0.1 seconds later", lambda: lyricist.nudge(-.1))
        self.reset = button("Reset", "Go back to the timing of the library", lambda: lyricist.set_shift(0))
        line.addStretch()
        source = QLabel("Lyrics from LRCLIB")
        source.setObjectName("hint")
        line.addWidget(source)
        column.addWidget(self.timing)
        self.stack.addWidget(words)
        empty = QWidget()
        column = QVBoxLayout(empty)
        column.setContentsMargins(12, 0, 60, 24)
        column.setSpacing(8)
        column.addStretch()
        self.head = QLabel()
        self.head.setFont(font(19, QFont.Bold))
        dress(self.head, "color:{ink};font-size:19px;font-weight:700;")
        self.note = QLabel()
        self.note.setWordWrap(True)
        dress(self.note, "color:{quiet};font-size:13px;")
        self.act = Button("Turn on lyrics")
        self.act.setObjectName("primary")
        self.act.clicked.connect(self.press)
        for part in (self.head, self.note):
            column.addWidget(part)
        column.addWidget(self.act, 0, Qt.AlignLeft)
        column.addStretch()
        self.stack.addWidget(empty)
        self.view.picked.connect(lambda at: self.player.command.emit("seek", at))
        lyricist.changed.connect(self.refresh)
        self.refresh()

    def show_shift(self):
        """Say what can be done about the timing, and how far it was moved."""
        synced = bool(self.lyricist.lyrics and self.lyricist.lyrics.synced)
        following = synced and self.lyricist.following()
        self.label.setText("Lyrics timing" if following else "This player does not say where the song is"
                           if synced else "No timed lyrics for this version")
        for part in (*self.controls, self.value):
            part.setVisible(following)
        shift = self.lyricist.shift
        self.value.setText(f"{abs(shift):.1f} s {'earlier' if shift > 0 else 'later'}" if shift else "0.0 s")
        self.reset.setEnabled(bool(shift))

    def press(self):
        self.enable.emit() if self.lyricist.state == "off" else self.lyricist.retry()

    def show_track(self, track):
        self.player.show_track(track)

    def refresh(self):
        state = self.lyricist.state
        if state == "found":
            self.stack.setCurrentIndex(0)
            self.show_shift()
            self.view.refill()
            return
        head, note = MESSAGES[state]
        self.head.setText(head)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.act.setVisible(state in ("off", "offline"))
        self.act.setText("Turn on lyrics" if state == "off" else "Try again")
        self.stack.setCurrentIndex(1)

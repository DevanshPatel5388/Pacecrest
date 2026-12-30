"""The welcome tour: three short steps with a small moving picture, then a few choices."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedLayout, QVBoxLayout, QWidget

from services.local import memory, suggest
from services.store import packaged
from ui.elements import BLUE, PAPER, Button, Switch, font
from ui.icons import icon
from ui.ink import veil
from ui.material import notch_path
from ui.physics import SHAPE, Value, clock


class Scene(QWidget):
    """A small screen that acts out one step, over and over."""
    BEAT = 1700     # ms in each state

    def __init__(self):
        super().__init__()
        self.setFixedSize(330, 206)
        self.step = 0
        self.keys = ""
        self.go = Value(self, 0, SHAPE)
        self.beat = QTimer(self)
        self.beat.setInterval(self.BEAT)
        self.beat.timeout.connect(lambda: self.go.to(0 if self.go.target else 1))
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def on_frame(self):
        self.update()

    def play(self, step):
        self.step = step
        self.go.jump(1 if clock.reduced else 0)
        if not clock.reduced:
            self.go.to(1)
        self.update()

    def showEvent(self, event):
        if not clock.reduced:
            self.beat.start()

    def hideEvent(self, event):
        self.beat.stop()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        go = min(1.0, max(0.0, self.go.value))
        screen = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        frame = QPainterPath()
        frame.addRoundedRect(screen, 18, 18)
        sky = QLinearGradient(screen.topLeft(), screen.bottomRight())
        for at, color in ((0, "#27457e"), (.55, "#7a5a9c"), (1, "#e39a7b")):
            sky.setColorAt(at, QColor(color))
        p.fillPath(frame, sky)
        p.setPen(veil(70))
        p.drawPath(frame)
        p.setClipPath(frame)
        p.setPen(Qt.NoPen)
        middle = screen.center().x()
        spread = self.go.value
        wide, tall = (76 + 150 * spread, 15 + 92 * spread) if self.step != 1 else (76 + 120 * spread, 15 + 62 * spread)
        if self.step == 2:
            wide, tall = 76 + 40 * spread, 15 + 26 * spread
        shape = QRectF(middle - wide / 2, 1, wide, max(8.0, tall))
        p.fillPath(notch_path(shape, min(16.0, shape.height() / 2), 5, 0), QColor(8, 9, 15, 245))
        p.setOpacity(max(0.0, go * 1.6 - .6))
        (self.home, self.search, self.drop)[min(self.step, 2)](p, shape)
        p.setOpacity(1)
        if self.step == 0:
            self.pointer(p, QPointF(middle + 70 * (1 - go) + 14, 120 - 92 * go))
        if self.step == 2:
            spot = QPointF(middle - 14, 128 - 104 * go)
            p.setOpacity(1 - max(0.0, go * 4 - 3) * .3)
            p.setBrush(QColor(PAPER))
            p.drawRoundedRect(QRectF(spot.x(), spot.y(), 28, 34), 5, 5)
            p.drawPixmap(spot + QPointF(6, 8), icon("file", 16, "#3c4a6b", 3.0))
            self.list(p, screen)

    def home(self, p, box):
        p.setBrush(QColor("#b06cff"))
        p.drawRoundedRect(QRectF(box.x() + 18, 30, 44, 44), 9, 9)
        for x, y, wide, power in ((74, 34, 66, 235), (74, 46, 44, 130), (74, 62, 78, 90)):
            p.setBrush(QColor(255, 255, 255, power))
            p.drawRoundedRect(QRectF(box.x() + x, y, wide, 5), 2.5, 2.5)
        for i, color in enumerate(("#30d158", "#ffb340", BLUE)):
            p.setBrush(QColor(color))
            p.drawEllipse(QRectF(box.x() + 170 + i * 16, 46, 11, 11))
        for i in range(5):
            p.setBrush(QColor(255, 255, 255, 60))
            p.drawRoundedRect(QRectF(box.x() + 44 + i * 30, 84, 15, 15), 4, 4)

    def search(self, p, box):
        p.setBrush(QColor(255, 255, 255, 36))
        p.drawRoundedRect(QRectF(box.x() + 14, 14, box.width() - 28, 20), 8, 8)
        p.drawPixmap(QPointF(box.x() + 20, 18), icon("search", 12, PAPER, 3.0))
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawRoundedRect(QRectF(box.x() + 38, 22, 52, 4), 2, 2)
        for i, color in enumerate((BLUE, "#6a43a8")):
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(box.x() + 18, 41 + i * 15, 10, 10), 3, 3)
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawRoundedRect(QRectF(box.x() + 34, 44 + i * 15, 90 - i * 26, 4), 2, 2)
        p.setOpacity(1)
        x, parts = 0, self.keys.split("+") if self.keys else []
        p.setFont(font(12, QFont.DemiBold))
        wides = [p.fontMetrics().horizontalAdvance(part) + 20 for part in parts]
        x = (self.width() - sum(wides) - 6 * max(0, len(wides) - 1)) / 2
        for part, wide in zip(parts, wides):
            key = QRectF(x, 140, wide, 28)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 225))
            p.drawRoundedRect(key, 8, 8)
            p.setPen(QColor("#20263a"))
            p.drawText(key, Qt.AlignCenter, part)
            x += wide + 6

    def drop(self, p, box):
        p.setPen(QColor(PAPER))
        p.setFont(font(10, QFont.DemiBold))
        p.drawText(box.adjusted(0, 6, 0, 0), Qt.AlignCenter, "Drop here")
        p.setPen(Qt.NoPen)

    def list(self, p, screen):
        """The to-do list on the desktop."""
        p.setOpacity(1)
        card = QRectF(screen.right() - 98, 66, 82, 92)
        p.setBrush(QColor(12, 14, 26, 190))
        p.drawRoundedRect(card, 12, 12)
        for i, color in enumerate(("#30d158", "#ffb340", "#64d2ff")):
            p.setBrush(QColor(color))
            p.drawEllipse(QRectF(card.x() + 12, card.y() + 18 + i * 22, 9, 9))
            p.setBrush(QColor(255, 255, 255, 190))
            p.drawRoundedRect(QRectF(card.x() + 28, card.y() + 20 + i * 22, 40 - i * 7, 5), 2.5, 2.5)

    def pointer(self, p, at):
        arrow = QPainterPath(at)
        for x, y in ((0, 17), (4.5, 13), (8, 20), (11, 18.5), (7.6, 11.8), (13, 11.5)):
            arrow.lineTo(at + QPointF(x, y))
        arrow.closeSubpath()
        p.setBrush(QColor(PAPER))
        p.setPen(QColor("#20263a"))
        p.drawPath(arrow)
        p.setPen(Qt.NoPen)


class Dots(QWidget):
    """Where the tour is."""

    def __init__(self, count):
        super().__init__()
        self.count, self.at = count, 0
        self.setFixedSize(count * 14 + 10, 24)

    def show_step(self, at):
        self.at = at
        self.setAccessibleName(f"Step {at + 1} of {self.count}")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        x = 0
        for i in range(self.count):
            wide = 18 if i == self.at else 7
            p.setBrush(QColor(BLUE) if i == self.at else veil(90))
            p.drawRoundedRect(QRectF(x, 8.5, wide, 7), 3.5, 3.5)
            x += wide + 7


def offline_note():
    """Say which model suits this PC, before anything is downloaded."""
    ram = memory()
    fits = f"This PC has {ram} GB, so {suggest(ram)} suits it. " if ram else ""
    return f"Ask offline with Qwen, or use your own AI. {fits}Under 8 GB, pick 0.8B or 2B. 9B needs 16 GB."


class WelcomePage(QWidget):
    """Says what matters in a minute. Nothing here is needed to use Pacecrest."""
    done = Signal(str)          # the page to open next

    def __init__(self):
        super().__init__()
        self.step = 0
        self.keys = {"search": "", "note": ""}
        whole = QVBoxLayout(self)
        whole.setContentsMargins(8, 20, 8, 0)
        whole.setSpacing(10)
        room = QWidget()
        self.stack = QStackedLayout(room)
        whole.addWidget(room, 1)
        tell = QWidget()
        row = QHBoxLayout(tell)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(34)
        self.scene = Scene()
        row.addWidget(self.scene, 0, Qt.AlignVCenter)
        words = QVBoxLayout()
        words.setSpacing(10)
        words.addStretch()
        self.head, self.text = QLabel(), QLabel()
        self.head.setStyleSheet("font-size:24px;font-weight:700;")
        self.text.setStyleSheet("font-size:14px;")
        for part in (self.head, self.text):
            part.setWordWrap(True)
            words.addWidget(part)
        words.addStretch()
        row.addLayout(words, 1)
        self.stack.addWidget(tell)
        self.stack.addWidget(self.choices())
        line = QHBoxLayout()
        line.setSpacing(8)
        self.dots = Dots(4)
        self.skip, self.back, self.next = Button("Skip"), Button("Back"), Button("Next")
        self.next.setObjectName("primary")
        self.skip.clicked.connect(lambda: self.done.emit("Home"))
        self.back.clicked.connect(lambda: self.show_step(self.step - 1))
        self.next.clicked.connect(self.forward)
        line.addWidget(self.dots)
        line.addStretch()
        for button in (self.skip, self.back, self.next):
            line.addWidget(button)
        whole.addLayout(line)
        self.show_step(0)

    def choices(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(8, 0, 8, 0)
        column.setSpacing(6)
        head = QLabel("Choose what you want")
        head.setStyleSheet("font-size:24px;font-weight:700;")
        column.addWidget(head)
        self.always = Switch("Always keep my clipboard history")
        self.lyrics, self.updates = Switch("Lyrics that follow the song"), Switch("Tell me about new versions")
        for box, note in ((self.always, "Your last 24 copies, in memory only and gone when you exit. Pinned ones stay. "
                                        "Password managers are left out."),
                          (self.lyrics, "Sends the title and artist of what you play to lrclib.net, a free lyrics library."),
                          (self.updates, "Asks GitHub once a day. Nothing is installed without you.")):
            column.addWidget(box)
            column.addWidget(self.hint(note))
            if box is self.updates and packaged():      # The Store updates its own apps.
                box.hide()
                column.itemAt(column.count() - 1).widget().hide()
        for name, note, page_name in (("Add a city", "Weather and world clocks. The place of the city for the weather goes to open-meteo.com.", "Today"),
                                      ("Set up AI", offline_note(), "Ask")):
            line = QHBoxLayout()
            line.setSpacing(12)
            button = Button(name)
            button.setFixedWidth(128)
            button.clicked.connect(lambda checked=False, n=page_name: self.done.emit(n))
            line.addWidget(button)
            line.addWidget(self.hint(note, 0), 1)
            column.addLayout(line)
        column.addWidget(self.hint("Everything else stays on this PC. You can change all of this in Settings.", 0))
        column.addStretch()
        return page

    @staticmethod
    def hint(text, inset=48):
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        label.setContentsMargins(inset, 0, 0, 2)
        return label

    def steps(self):
        search, note = (self.keys[name].replace("+", " + ") for name in ("search", "note"))
        return (("This is your notch",
                 "It stays at the top of your screen. Rest the pointer on it or click it, and it opens. "
                 "Click anywhere else to close it.\n\nWhen a window is under it, the notch becomes a thin line, "
                 "so your tabs stay free."),
                ("Find anything", (f"Press {search} anywhere, then type. " if search else "Open the search and type. ")
                 + "Notes, tasks, sites, snippets and sums, all in one box."
                 + (f"\n\n{note} opens an empty note, saved as you write." if note else "")),
                ("Drop it, plan it", "Drag files onto the notch to keep them at hand, or to turn them into a PDF.\n\n"
                 "Your to-do list lives on the desktop. Start a timer and it counts down in the notch."))

    def start(self, keys):
        """Begin again. @param keys the shortcuts that are in use now."""
        self.keys = {name: keys.get(name, "") for name in self.keys}
        self.scene.keys = self.keys["search"]
        self.show_step(0)

    def show_step(self, step):
        self.step = max(0, min(3, step))
        self.dots.show_step(self.step)
        self.back.setVisible(self.step > 0)
        self.skip.setVisible(self.step < 3)
        self.next.setText("Start" if self.step == 3 else "Next")
        self.stack.setCurrentIndex(int(self.step == 3))
        if self.step < 3:
            head, text = self.steps()[self.step]
            self.head.setText(head)
            self.text.setText(text)
            self.scene.play(self.step)

    def forward(self):
        self.done.emit("Home") if self.step == 3 else self.show_step(self.step + 1)

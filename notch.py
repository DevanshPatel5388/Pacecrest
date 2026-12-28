"""The collapsed notch: opens Vela, accepts files and hosts the mini player."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from media import volume

IDLE_SIZE = QSize(92, 32)
PLAYER_SIZE = QSize(392, 46)
ART = 34


def glyph(name, color="#eff4ff"):
    """Draw a control icon so it never turns into an emoji font glyph."""
    icon = QIcon(draw(name, color))
    icon.addPixmap(draw(name, "#56607d"), QIcon.Disabled)
    return icon


def draw(name, color):
    """Paint one control icon in the given colour."""
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(color))

    def shape(*points):
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))

    if name == "play":
        shape((11, 7), (25, 16), (11, 25))
    elif name == "pause":
        p.drawLine(11, 8, 11, 24)
        p.drawLine(21, 8, 21, 24)
    elif name == "next":
        shape((8, 9), (19, 16), (8, 23))
        p.drawLine(24, 9, 24, 23)
    elif name == "previous":
        shape((24, 9), (13, 16), (24, 23))
        p.drawLine(8, 9, 8, 23)
    elif name in ("louder", "quieter"):
        p.drawLine(8, 16, 24, 16)
        if name == "louder":
            p.drawLine(16, 8, 16, 24)
    else:  # open
        p.drawLine(9, 13, 16, 20)
        p.drawLine(16, 20, 23, 13)
    p.end()
    return pixmap


def cover(data):
    """Return a rounded square cover, or a music note when there is no artwork."""
    target = QPixmap(ART * 2, ART * 2)
    target.fill(Qt.transparent)
    source = QPixmap()
    p = QPainter(target)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(target.rect()), 14, 14)
    p.setClipPath(path)
    if data and source.loadFromData(data):
        source = source.scaled(target.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap((target.width() - source.width()) // 2,
                     (target.height() - source.height()) // 2, source)
    else:
        p.fillRect(target.rect(), QColor("#25345e"))
        p.setPen(QColor("#dfe6ff"))
        font = p.font()
        font.setPixelSize(36)
        p.setFont(font)
        p.drawText(target.rect(), Qt.AlignCenter, "\u266a")
    p.end()
    target.setDevicePixelRatio(2)
    return target


class Trigger(QPushButton):
    """The notch. Shows a small star when idle and a mini player during media."""

    def __init__(self, panel):
        super().__init__("✦    ⌄")
        self.panel = panel
        self.setAcceptDrops(True)
        self.track = None
        self.send = lambda name: None
        self.idle_text = self.text()
        self.idle_icon = QIcon()
        self.capturing = False

        self.player = QWidget(self)
        row = QHBoxLayout(self.player)
        row.setContentsMargins(8, 4, 8, 4)
        row.setSpacing(2)
        self.art = QLabel()
        self.art.setFixedSize(ART, ART)
        row.addWidget(self.art)
        row.addSpacing(6)
        words = QVBoxLayout()
        words.setSpacing(0)
        self.title = QLabel()
        self.artist = QLabel()
        for label, style in ((self.title, "font-size:13px;font-weight:600;"),
                             (self.artist, "font-size:11px;color:#a7bce1;")):
            label.setTextFormat(Qt.PlainText)
            label.setFixedWidth(132)
            label.setStyleSheet(style)
            words.addWidget(label)
        row.addLayout(words)
        row.addStretch()
        # Clicks on the cover or text fall through to the notch and open Vela.
        for widget in (self.art, self.title, self.artist):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.buttons = {}
        for name, tip, action in (
                ("previous", "Previous", lambda: self.send("previous")),
                ("toggle", "Play or pause", lambda: self.send("toggle")),
                ("next", "Next", lambda: self.send("next")),
                ("quieter", "Volume down", lambda: volume(-1)),
                ("louder", "Volume up", lambda: volume(1)),
                ("open", "Open Vela", panel.open_panel)):
            button = QPushButton()
            button.setObjectName("mini")
            button.setFixedSize(26, 30)
            button.setIconSize(QSize(16, 16))
            button.setFocusPolicy(Qt.NoFocus)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.setIcon(glyph("play" if name == "toggle" else name))
            if name in ("quieter", "louder"):
                button.setAutoRepeat(True)
            button.clicked.connect(lambda checked=False, fn=action: fn())
            row.addWidget(button)
            self.buttons[name] = button
        self.player.hide()

    def set_idle_icon(self, icon):
        self.idle_icon = icon
        self.setIcon(icon)
        self.setIconSize(QSize(26, 26))

    def set_capturing(self, on):
        """Keep the capture indicator visible in both notch modes."""
        self.capturing = on
        self.idle_text = "  ●" if on else "  ⌄"
        if not self.track:
            self.setText(self.idle_text)
        self.buttons["open"].setIcon(glyph("open", "#5fe0a0" if on else "#eff4ff"))
        self.buttons["open"].setToolTip("Open Vela • clipboard capture is on" if on else "Open Vela")

    def show_track(self, track):
        """Switch between the idle notch and the mini player."""
        resized = bool(track) != bool(self.track)
        old, self.track = self.track, track
        if track:
            if not old or old.art != track.art:
                self.art.setPixmap(cover(track.art))
            for label, text in ((self.title, track.title), (self.artist, track.artist)):
                label.setText(label.fontMetrics().elidedText(text, Qt.ElideRight, 126))
            self.buttons["toggle"].setIcon(glyph("pause" if track.playing else "play"))
            self.buttons["previous"].setEnabled(track.can_previous)
            self.buttons["next"].setEnabled(track.can_next)
            self.setToolTip(f"{track.title}\n{track.artist}\nScroll to change volume")
        else:
            self.setToolTip("Vela • click to open or drop files here")
        if resized:
            self.setText("" if track else self.idle_text)
            self.setIcon(QIcon() if track else self.idle_icon)
            self.setFixedSize(PLAYER_SIZE if track else IDLE_SIZE)
            self.player.setGeometry(self.rect())
            self.player.setVisible(bool(track))
            self.panel.place_notch()

    def wheelEvent(self, event):
        if self.track and event.angleDelta().y():
            volume(event.angleDelta().y())
            event.accept()
        else:
            super().wheelEvent(event)

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        from utilities import Shelf
        shelf = self.panel.findChild(Shelf)
        shelf.collect(event.mimeData())
        self.panel.status.setText(f"{shelf.count()} files in this shelf collection")
        self.panel.tabs.setCurrentIndex(1)
        event.setDropAction(Qt.CopyAction)
        event.accept()

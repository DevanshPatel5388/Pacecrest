"""The collapsed notch: opens Vela, accepts files and hosts the mini player."""
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPen,
                           QPixmap, QPolygonF)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from lastplayed import search_link
from media import volume

IDLE_SIZE = QSize(128, 32)
PLAYER_SIZE = QSize(404, 56)
ART = 40
ACCENT = "#8fa2ff"
THEME = "island"
THEMES = {  # background, text, quiet text, play button, play glyph
    "island": ("#000000", "#ffffff", "#9a9aa2", "#ffffff", "#000000"),
    "tint": (None, "#ffffff", "#d4d4dc", "#ffffff", "#111111"),
    "light": ("#f7f7f9", "#111114", "#62626b", "#111114", "#ffffff"),
}


def glyph(name, color="#ffffff"):
    """Draw a control icon so it never turns into an emoji font glyph."""
    icon = QIcon(draw(name, color))
    faded = QColor(color)
    faded.setAlpha(70)
    icon.addPixmap(draw(name, faded), QIcon.Disabled)
    return icon


def draw(name, color):
    """Paint one control icon in the given colour."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2, 2)
    pen = QPen(QColor(color), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(QColor(color))

    def shape(*points):
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))

    if name == "play":
        shape((11, 8), (25, 16), (11, 24))
    elif name == "pause":
        p.drawRoundedRect(QRectF(9, 8, 4, 16), 1, 1)
        p.drawRoundedRect(QRectF(19, 8, 4, 16), 1, 1)
    elif name == "next":
        shape((6, 9), (15, 16), (6, 23))
        shape((17, 9), (26, 16), (17, 23))
    elif name == "previous":
        shape((26, 9), (17, 16), (26, 23))
        shape((15, 9), (6, 16), (15, 23))
    else:  # speaker with minus or plus
        shape((4, 12), (9, 12), (15, 7), (15, 25), (9, 20), (4, 20))
        p.drawLine(20, 16, 28, 16)
        if name == "louder":
            p.drawLine(24, 12, 24, 20)
    p.end()
    return pixmap


def clock(seconds):
    """Format seconds as m:ss or h:mm:ss."""
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def accent(data):
    """Pick one lively colour from the cover art."""
    source = QPixmap()
    if not data or not source.loadFromData(data):
        return QColor(ACCENT)
    color = source.scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).toImage().pixelColor(0, 0)
    if color.hsvSaturation() < 30:
        return QColor(ACCENT)
    return QColor.fromHsv(color.hsvHue(), max(color.hsvSaturation(), 150), 235)

def cover(data):
    """Return a rounded square cover, or a music note when there is no artwork."""
    target = QPixmap(ART * 2, ART * 2)
    target.fill(Qt.transparent)
    source = QPixmap()
    p = QPainter(target)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(target.rect()), 18, 18)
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
    """The notch. Shows the current or last played track, or a small star."""

    def __init__(self, panel, theme=THEME):
        super().__init__()
        self.panel = panel
        self.theme = theme
        self.setAcceptDrops(True)
        self.track = None
        self.last = None
        self.send = lambda name: None
        self.reopen = lambda track: QDesktopServices.openUrl(QUrl(search_link(track)))
        self.capturing = False
        self.accent = QColor(ACCENT)
        _, ink, quiet, self.button_fill, self.button_ink = THEMES[theme]
        self.ink = ink

        self.player = QWidget(self)
        row = QHBoxLayout(self.player)
        row.setContentsMargins(10, 5, 12, 8)
        row.setSpacing(0)
        self.art = QLabel()
        self.art.setFixedSize(ART, ART)
        row.addWidget(self.art)
        row.addSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(1)
        self.title = QLabel()
        self.artist = QLabel()
        for label, style in ((self.title, f"font-size:13px;font-weight:600;color:{ink};"),
                             (self.artist, f"font-size:11px;color:{quiet};")):
            label.setTextFormat(Qt.PlainText)
            label.setFixedWidth(150)
            label.setStyleSheet("background:transparent;" + style)
            words.addStretch()
            words.addWidget(label)
        words.addStretch()
        row.addLayout(words)
        row.addStretch()
        # Clicks on the cover or text fall through to the notch and open Vela.
        for widget in (self.art, self.title, self.artist):
            widget.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.buttons = {}
        for name, tip, action in (
                ("previous", "Previous", lambda: self.send("previous")),
                ("toggle", "Play or pause", self.toggle_play),
                ("next", "Next", lambda: self.send("next")),
                ("quieter", "Volume down", lambda: volume(-1)),
                ("louder", "Volume up", lambda: volume(1))):
            button = QPushButton()
            main = name == "toggle"
            button.setFixedSize(30 if main else 28, 30)
            button.setIconSize(QSize(14, 14) if main else QSize(16, 16))
            button.setFocusPolicy(Qt.NoFocus)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            fill = self.button_fill if main else "transparent"
            hover = self.button_fill if main else "rgba(128,128,140,60)"
            button.setStyleSheet(
                f"QPushButton{{background:{fill};border:none;border-radius:15px;padding:0;}}"
                f"QPushButton:hover{{background:{hover};}}")
            button.setIcon(glyph("play" if main else name, self.button_ink if main else ink))
            if name in ("quieter", "louder"):
                button.setAutoRepeat(True)
                row.addSpacing(8 if name == "quieter" else 0)
            button.clicked.connect(lambda checked=False, fn=action: fn())
            row.addWidget(button)
            self.buttons[name] = button
        self.player.hide()

    def toggle_play(self):
        """Resume the open player, or look the song up again if it was closed."""
        if not self.track:
            return
        if self.track.live:
            self.send("toggle")
        else:
            self.reopen(self.track)

    def set_capturing(self, on):
        """Show a green dot while clipboard capture is on."""
        self.capturing = on
        self.update()

    def forget(self):
        self.last = None
        self.show_track(None)

    def show_track(self, track):
        """Show a live track; without one, fall back to the last one played."""
        if track:
            self.last = replace(track, playing=False, can_previous=False, can_next=False, live=False)
        else:
            track = self.last
        resized = bool(track) != bool(self.track)
        old, self.track = self.track, track
        if track:
            if not old or old.art != track.art:
                self.art.setPixmap(cover(track.art))
                self.accent = accent(track.art)
            detail = track.artist
            if not track.playing and track.position:
                detail = f"Paused at {clock(track.position)} \u2022 {track.artist}"
            for label, text in ((self.title, track.title), (self.artist, detail)):
                label.setText(label.fontMetrics().elidedText(text, Qt.ElideRight, 144))
            self.buttons["toggle"].setIcon(glyph("pause" if track.playing else "play", self.button_ink))
            self.buttons["toggle"].setToolTip(
                "Play or pause" if track.live else "Player closed: find this song again")
            self.buttons["previous"].setEnabled(track.can_previous)
            self.buttons["next"].setEnabled(track.can_next)
            self.setToolTip(f"{track.title}\n{track.artist}\nScroll to change volume")
        else:
            self.setToolTip("Vela \u2022 click to open or drop files here")
        if resized:
            self.setFixedSize(PLAYER_SIZE if track else IDLE_SIZE)
            self.player.setGeometry(self.rect())
            self.player.setVisible(bool(track))
            self.panel.place_notch()
        self.update()

    def paintEvent(self, event):
        """Draw the notch: flat against the screen edge, rounded underneath."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        width, height, radius = self.width(), self.height(), 20 if self.track else 15
        path = QPainterPath()
        path.moveTo(0, 0)
        path.lineTo(width, 0)
        path.lineTo(width, height - radius)
        path.quadTo(width, height, width - radius, height)
        path.lineTo(radius, height)
        path.quadTo(0, height, 0, height - radius)
        path.closeSubpath()
        base = THEMES[self.theme][0] if self.track else None
        fill = QColor(base or "#000000")
        if self.track and not base:  # Tint theme: a dark shade of the cover.
            fill = QColor.fromHsv(max(self.accent.hsvHue(), 0), self.accent.hsvSaturation(), 70)
        p.fillPath(path, fill)
        p.setPen(Qt.NoPen)
        if self.track and self.track.duration:
            track_width = width - 2 * radius
            p.setBrush(QColor(128, 128, 140, 80))
            p.drawRoundedRect(QRectF(radius, height - 5, track_width, 2), 1, 1)
            p.setBrush(self.accent)
            done = min(1.0, self.track.position / self.track.duration)
            p.drawRoundedRect(QRectF(radius, height - 5, track_width * done, 2), 1, 1)
        if not self.track:
            p.setBrush(QColor(ACCENT))
            x, y = width / 2, height / 2
            star = QPainterPath()
            star.moveTo(x, y - 8)
            for tip_x, tip_y in ((x + 8, y), (x, y + 8), (x - 8, y), (x, y - 8)):
                star.quadTo(x, y, tip_x, tip_y)
            p.drawPath(star)
        if self.capturing:
            p.setBrush(QColor("#4ade80"))
            p.drawEllipse(QPointF(width - 7, 8), 3, 3)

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

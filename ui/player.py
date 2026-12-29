"""Media controls. The small and the large player share one parent and differ only in layout."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from services import volume
from ui.elements import ORANGE, QUIET, WHITE, Cover, Element, IconButton, Slider, font
from ui.physics import SLIDE, Value


def clock(seconds):
    """Format seconds as m:ss or h:mm:ss."""
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def words(size, color, width, weight=QFont.Normal):
    """A plain one-line label that lets clicks through to the notch."""
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setFont(font(size, weight))
    label.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{int(weight)};background:transparent;")
    label.setFixedWidth(width)
    label.setAttribute(Qt.WA_TransparentForMouseEvents)
    return label


class MediaView(QWidget):
    """Shows one track and reports what the person asked for."""
    command = Signal(str, float)

    def __init__(self, cover, radius, text_width, sizes, glyphs):
        super().__init__()
        self.track = None
        self.text_width = text_width
        self.art = Cover(cover, radius)
        self.title = words(sizes[0], WHITE, text_width, QFont.DemiBold)
        self.artist = words(sizes[1], QUIET, text_width)
        small, large = glyphs
        self.buttons = {
            "previous": IconButton("previous", "Previous", small + 14, small),
            "toggle": IconButton("play", "Play or pause", large + 14, large),
            "next": IconButton("next", "Next", small + 14, small),
            "quieter": IconButton("quieter", "Volume down", small + 12, small - 1),
            "louder": IconButton("louder", "Volume up", small + 12, small - 1)}
        for name in ("previous", "toggle", "next"):
            self.buttons[name].clicked.connect(lambda checked=False, n=name: self.command.emit(n, 0.0))
        for name, way in (("quieter", -1), ("louder", 1)):
            self.buttons[name].setAutoRepeat(True)
            self.buttons[name].clicked.connect(lambda checked=False, w=way: self.change_volume(w))
        self.arrange()
        self.show_track(None)

    def arrange(self):
        raise NotImplementedError

    def change_volume(self, way):
        volume.nudge(way)

    def detail(self, track):
        if not track.playing and track.position:
            return f"Paused at {clock(track.position)} \u2022 {track.artist}"
        return track.artist

    def show_track(self, track):
        self.track = track
        self.art.set_art(track.art if track else b"")
        for label, text in ((self.title, track.title if track else "Nothing playing"),
                            (self.artist, self.detail(track) if track else "Play music or a video to control it here")):
            label.setText(label.fontMetrics().elidedText(text, Qt.ElideRight, self.text_width - 2))
        self.buttons["toggle"].show_icon("pause" if track and track.playing else "play")
        self.buttons["toggle"].setToolTip(
            "Play or pause" if not track or track.live else "Player closed: find this song again")
        self.buttons["toggle"].setEnabled(bool(track))
        self.buttons["previous"].setEnabled(bool(track and track.can_previous))
        self.buttons["next"].setEnabled(bool(track and track.can_next))


class CompactPlayer(MediaView):
    """The player on the closed notch."""

    def __init__(self):
        super().__init__(34, 9, 158, (13, 11), (14, 17))

    def arrange(self):
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 12, 9)
        row.setSpacing(0)
        row.addWidget(self.art)
        row.addSpacing(10)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(self.title)
        text.addWidget(self.artist)
        row.addLayout(text)
        row.addStretch()
        for name, button in self.buttons.items():
            if name == "quieter":
                row.addSpacing(6)
            row.addWidget(button)


class TimerFace(QWidget):
    """The running task and its remaining time on the closed notch."""

    def __init__(self):
        super().__init__()
        self.share = 0.0
        self.name = words(13, WHITE, 120, QFont.DemiBold)
        self.time = words(16, ORANGE, 66, QFont.DemiBold)
        self.time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 16, 2)
        row.setSpacing(8)
        row.addWidget(self.name)
        row.addStretch()
        row.addWidget(self.time)

    def show_timer(self, name, left, share):
        self.share = share
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.ElideRight, self.name.width() - 2))
        self.time.setText(clock(left))


class LyricStrip(Element, QWidget):
    """One line under the closed player. A new line pushes the old one up."""
    TALL = 24

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.text = self.old = ""
        self.move_ = Value(self, 1, SLIDE)

    def say(self, text):
        if text == self.text:
            return
        self.old, self.text = self.text, text
        self.move_.jump(0)
        self.move_.to(1)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(font(12, QFont.DemiBold))
        p.setPen(QColor(WHITE))
        t = self.move_.value
        room = self.rect().adjusted(18, 0, -18, -6)
        for text, y, power in ((self.old, -14 * t, 1 - 1.8 * t), (self.text, 14 * (1 - t), t)):
            if power > 0:
                p.setOpacity(min(1.0, power))
                p.drawText(QRectF(room).translated(0, y), Qt.AlignCenter,
                           p.fontMetrics().elidedText(text, Qt.ElideRight, room.width()))


class ClosedFace(QWidget):
    """Everything the closed notch can show: the player, a task timer, or both side by side."""
    PLAYER = (430, 52, 20)
    TIMER = (244, 38, 16)
    BOTH = (524, 52, 20)

    def __init__(self):
        super().__init__()
        self.player = CompactPlayer()
        self.timer = TimerFace()
        self.strip = LyricStrip()
        self.sung = False       # whether a lyric line is shown below the player
        self.track = None
        self.task = ""
        for part in (self.player, self.timer, self.strip):
            part.setParent(self)
        self.arrange()

    def shape(self):
        """@return (width, height, corner radius), or None when there is nothing to show."""
        if self.task and not (self.track and self.track.live):
            return self.TIMER   # A song that has ended gives way to the timer.
        shape = self.BOTH if self.task else self.PLAYER if self.track else None
        if shape and self.sung:
            return shape[0], shape[1] + LyricStrip.TALL, shape[2] + 2
        return shape

    def sing(self, text):
        """Show a lyric line. None removes the strip."""
        self.sung = text is not None
        if self.sung:
            self.strip.say(text)
        self.arrange()

    def on_strip(self, y):
        """Tell if a height in the closed notch lies on the lyric line."""
        return self.sung and self.shape() != self.TIMER and y > self.PLAYER[1] - 2

    def show_track(self, track):
        self.track = track
        if track:
            self.player.show_track(track)
        self.arrange()

    def show_timer(self, name, left, share):
        self.task = name
        if name:
            self.timer.show_timer(name, left, share)
        self.arrange()

    def arrange(self):
        shape = self.shape()
        if not shape:
            return
        self.setFixedSize(shape[0], shape[1])
        both = shape[0] == self.BOTH[0]
        self.player.setVisible(shape != self.TIMER)
        self.player.setGeometry(0, 0, self.PLAYER[0], self.PLAYER[1])
        self.timer.setVisible(bool(self.task))
        self.timer.name.setVisible(not both)  # Beside the player only the time fits.
        self.timer.setGeometry(self.PLAYER[0] - 4 if both else 0, 0,
                               self.BOTH[0] - self.PLAYER[0] + 4 if both else self.TIMER[0],
                               self.PLAYER[1] if both else shape[1])
        self.strip.setVisible(self.sung and shape != self.TIMER)
        self.strip.setGeometry(0, self.PLAYER[1] - 3, shape[0], LyricStrip.TALL + 3)

    def progress(self):
        """@return (share, colour) for the tucked line."""
        if self.task:
            return self.timer.share, ORANGE
        track = self.track
        return (track.position / track.duration if track and track.live and track.duration else 0), WHITE


class HomePlayer(MediaView):
    """The player on the Home page, with a position and a volume slider."""

    def __init__(self):
        super().__init__(118, 18, 182, (16, 12), (17, 21))

    def arrange(self):
        self.seek = Slider("Position")
        self.seek.moved.connect(self.jump)
        self.sound = Slider("Volume", 50)
        self.sound.moved.connect(self.set_volume)
        self.gone = words(10, QUIET, 60)
        self.left = words(10, QUIET, 60)
        self.left.setAlignment(Qt.AlignRight)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(18)
        row.addWidget(self.art)
        side = QVBoxLayout()
        side.setSpacing(0)
        side.addStretch()
        top = QHBoxLayout()
        top.setSpacing(4)
        names = QVBoxLayout()
        names.setSpacing(0)
        for item in (self.title, self.artist):
            names.addWidget(item)
        top.addLayout(names)
        self.words = IconButton("lyrics", "Show the lyrics", 28, 17)
        top.addWidget(self.words)
        side.addLayout(top)
        side.addSpacing(7)
        side.addWidget(self.seek)
        times = QHBoxLayout()
        times.addWidget(self.gone)
        times.addStretch()
        times.addWidget(self.left)
        side.addLayout(times)
        side.addSpacing(1)
        line = QHBoxLayout()
        line.setSpacing(2)
        for name in ("previous", "toggle", "next"):
            line.addWidget(self.buttons[name])
        line.addStretch()
        for part in (self.buttons["quieter"], self.sound, self.buttons["louder"]):
            line.addWidget(part)
            line.addSpacing(3)
        side.addLayout(line)
        side.addStretch()
        row.addLayout(side)

    def detail(self, track):
        return track.artist

    def show_track(self, track):
        super().show_track(track)
        timed = bool(track and track.duration)
        self.seek.setEnabled(bool(timed and track.live))
        self.seek.set_level(track.position / track.duration if timed else 0)
        self.gone.setText(clock(track.position) if timed else "")
        self.left.setText("\u2212" + clock(track.duration - track.position) if timed else "")

    def jump(self, share):
        if self.track and self.track.live and self.track.duration:
            self.command.emit("seek", share * self.track.duration)

    def set_volume(self, share):
        if not volume.set_level(share):
            self.read_volume()

    def change_volume(self, way):
        now = volume.level()
        if now is None or not volume.set_level(now + way * 0.04):
            volume.nudge(way)
        self.read_volume()

    def read_volume(self):
        """Match the slider to Windows, or hide it when the level cannot be read."""
        now = volume.level()
        self.sound.setVisible(now is not None)
        if now is not None:
            self.sound.set_level(now)

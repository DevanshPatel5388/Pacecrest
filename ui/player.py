"""Media controls. The small and the large player share one parent and differ only in layout."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from services import volume
from ui.elements import QUIET, WHITE, Cover, IconButton, Slider, font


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


class HomePlayer(MediaView):
    """The player on the Home page, with a position and a volume slider."""

    def __init__(self):
        super().__init__(118, 18, 214, (16, 12), (17, 21))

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
        for item in (self.title, self.artist):
            side.addWidget(item)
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

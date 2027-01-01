"""Media controls. The small and the large player share one parent and differ only in layout."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from services import volume
from ui.elements import QUIET, WHITE, Cover, Element, IconButton, Slider, font
from ui.icons import icon
from ui.physics import FADE, SLIDE, Value
from ui.physics import clock as motion
from ui.ink import AMBER, LEAF, MIST, ORANGE, PAPER, dress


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
    tone = next((mark for ink, mark in ((WHITE, "{ink}"), (QUIET, "{quiet}"), (ORANGE, "{orange}")) if color is ink),
                None) or QColor(color).name()
    dress(label, f"color:{tone};font-size:{size}px;font-weight:{int(weight)};background:transparent;")
    label.setFixedWidth(width)
    label.setAttribute(Qt.WA_TransparentForMouseEvents)
    return label


class MediaView(QWidget):
    """Shows one track and reports what the person asked for."""
    command = Signal(str, float)

    def __init__(self, cover, radius, text_width, sizes, glyphs, inks=(WHITE, QUIET)):
        super().__init__()
        self.track = None
        self.text_width = text_width
        self.art = Cover(cover, radius)
        self.title = words(sizes[0], inks[0], text_width, QFont.DemiBold)
        self.artist = words(sizes[1], inks[1], text_width)
        small, large = glyphs
        self.buttons = {
            "previous": IconButton("previous", "Previous", small + 14, small),
            "toggle": IconButton("play", "Play or pause", large + 14, large),
            "next": IconButton("next", "Next", small + 14, small),
            "quieter": IconButton("quieter", "Volume down", small + 12, small - 1),
            "louder": IconButton("louder", "Volume up", small + 12, small - 1)}
        for button in self.buttons.values():
            button.color = inks[0]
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
                            (self.artist, self.detail(track) if track else "Play music or a video")):
            label.setText(label.fontMetrics().elidedText(text, Qt.ElideRight, self.text_width - 2))
        self.buttons["toggle"].show_icon("pause" if track and track.playing else "play", self.buttons["next"].color)
        self.buttons["toggle"].setToolTip(
            "Play or pause" if not track or track.live else "Player closed: find this song again")
        self.buttons["toggle"].setEnabled(bool(track))
        self.buttons["previous"].setEnabled(bool(track and track.can_previous))
        self.buttons["next"].setEnabled(bool(track and track.can_next))


class SoundBars(QWidget):
    """Four bars that move on the cover while something plays. They follow time, not the sound."""

    def __init__(self, cover):
        super().__init__(cover)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(cover.rect())
        self.beat = QTimer(self)
        self.beat.setInterval(90)
        self.beat.timeout.connect(self.update)
        self.on = False

    def play(self, on):
        self.on = on
        self.setVisible(on)

    def showEvent(self, event):
        if not motion.reduced:
            self.beat.start()

    def hideEvent(self, event):
        self.beat.stop()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 92))
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        p.setBrush(QColor(PAPER))
        now = 0.6 if motion.reduced else time.monotonic()
        for i, (speed, start) in enumerate(((5.1, 0), (6.7, 1.9), (4.3, 3.1), (7.4, 4.6))):
            tall = 5 + 11 * abs(math.sin(now * speed / 2 + start))
            p.drawRoundedRect(QRectF(8.5 + i * 4.7, 26 - tall, 3, tall), 1.5, 1.5)


class CompactPlayer(MediaView):
    """The player on the closed notch."""

    def __init__(self):
        self.flashed = ""       # a short message in place of the artist
        super().__init__(34, 9, 158, (13, 11), (14, 17), (PAPER, MIST))
        self.bars = SoundBars(self.art)
        self.bars.play(False)

    def detail(self, track):
        return self.flashed or super().detail(track)

    def show_track(self, track):
        super().show_track(track)
        if hasattr(self, "bars"):
            self.bars.play(bool(track and track.playing and track.live))

    def flash(self, text):
        self.flashed = text
        self.show_track(self.track)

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
        self.task = self.flashed = ""
        self.name = words(13, PAPER, 120, QFont.DemiBold)
        self.time = words(16, AMBER, 66, QFont.DemiBold)
        self.time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 16, 2)
        row.setSpacing(8)
        row.addWidget(self.name)
        row.addStretch()
        row.addWidget(self.time)

    def show_timer(self, name, left, share):
        self.share, self.task = share, name
        self.write_name()
        self.time.setText(clock(left))

    def flash(self, text):
        self.flashed = text
        self.write_name()

    def write_name(self):
        self.name.setText(self.name.fontMetrics().elidedText(self.flashed or self.task, Qt.ElideRight,
                                                             self.name.width() - 2))


class Pop(Element, QWidget):
    """A short message on the closed notch: something was copied or done, or a level such as the volume.

    One icon fades into the next, and the bar glides to its new value.
    """
    WIDEST = 340        # a level row never stretches further than this

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.text = self.label = ""
        self.level = None
        self.mark = self.old = ("check", LEAF)
        self.fill = Value(self, 0, SLIDE)
        self.turn = Value(self, 1, FADE)        # from the old icon to the new one

    def say(self, text, level=None, mark=None, label=""):
        """@param mark icon name and colour in front of the text. @param label stands before the bar."""
        mark = mark or ("check", LEAF)
        if text and mark[0] != self.mark[0]:
            self.old = self.mark
            if self.text and self.isVisible():
                self.turn.jump(0)
                self.turn.to(1)
        if level is not None:
            self.fill.to(level) if self.level is not None and self.text else self.fill.jump(level)
        self.mark = mark
        self.text, self.level, self.label = text, level, label
        self.update()

    def symbol(self, p, x, y):
        share = min(1.0, max(0.0, self.turn.value))
        for mark, power in ((self.old, 1 - share), (self.mark, share)):
            if power > .01:
                p.setOpacity(power)
                p.drawPixmap(QPointF(x, y), icon(mark[0], 16, mark[1], 3.0))
        p.setOpacity(1.0)

    def paintEvent(self, event):
        p = self.begin()
        p.setPen(QColor(PAPER))
        if self.level is None:
            p.setFont(font(13, QFont.DemiBold))
            text = p.fontMetrics().elidedText(self.text, Qt.ElideMiddle, self.width() - 51)
            wide = p.fontMetrics().horizontalAdvance(text)
            x = (self.width() - wide - 23) / 2
            self.symbol(p, x, 10)
            p.drawText(QRectF(x + 23, 0, wide + 4, self.height() - 2), Qt.AlignVCenter, text)
            return
        width = min(self.width(), self.WIDEST)
        left = (self.width() - width) / 2
        self.symbol(p, left + 18, 10)
        start = left + 46
        p.setPen(QColor(PAPER))
        p.setFont(font(12, QFont.DemiBold))
        if self.label:
            text = p.fontMetrics().elidedText(self.label, Qt.ElideMiddle, int(width * .36))
            wide = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QRectF(start - 2, 0, wide + 4, self.height() - 2), Qt.AlignVCenter, text)
            start += wide + 10
        p.drawText(QRectF(left + width - 58, 0, 42, self.height() - 2), Qt.AlignVCenter | Qt.AlignRight,
                   f"{round(self.level * 100)}%")
        p.setPen(Qt.NoPen)
        bar = QRectF(start, 16, left + width - 64 - start, 5)
        p.setBrush(QColor(255, 255, 255, 66))
        p.drawRoundedRect(bar, 2.5, 2.5)
        p.setBrush(QColor(PAPER))
        share = min(1.0, max(0.0, self.fill.value))
        if share > .005:
            bar.setWidth(max(5.0, bar.width() * share))
            p.drawRoundedRect(bar, 2.5, 2.5)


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
        p.setPen(QColor(PAPER))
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
    NOTE = (218, 38, 16)
    VOLUME = (280, 38, 16)
    RUNNING = (340, 38, 16)     # a bar with a word before it
    UNDER = 34                  # height added below a player or a timer for something of the system

    def __init__(self):
        super().__init__()
        self.player = CompactPlayer()
        self.timer = TimerFace()
        self.strip = LyricStrip()
        self.sung = False       # whether a lyric line is shown below the player
        self.track = None
        self.task = ""
        self.pop = Pop()
        self.popped = False
        self.beside = Pop()     # the same below a player or a timer
        self.aside = False      # whether that one has something to show
        for part in (self.player, self.timer, self.strip, self.beside, self.pop):
            part.setParent(self)
        self.arrange()

    def base(self):
        """@return the shape of the player and the timer, or None when neither is there."""
        if self.task and not (self.track and self.track.live):
            return self.TIMER   # A song that has ended gives way to the timer.
        return self.BOTH if self.task else self.PLAYER if self.track else None

    def shape(self):
        """@return (width, height, corner radius), or None when there is nothing to show."""
        shape = self.base()
        if not shape:
            if not self.popped:
                return None
            if self.pop.level is None:
                return self.NOTE
            return self.RUNNING if self.pop.label else self.VOLUME
        more = self.UNDER if self.aside else LyricStrip.TALL if self.sung and shape != self.TIMER else 0
        return (shape[0], shape[1] + more, shape[2] + 2) if more else shape

    def say(self, text, level=None, mark=None, system=False, label=""):
        """Show a short message. Empty text ends it. A player keeps its place and buttons,
        so there Pacecrest's own message stands where the artist was, and beside a timer in its name.

        @param system something of Windows, such as the volume: it gets a row of its own below them.
        """
        under = bool(text) and system and self.base() is not None
        self.popped = bool(text) and not under
        if self.popped or not text:
            self.pop.say(text, level, mark, label)
        if under:
            self.beside.say(text, level, mark, label)
        self.aside = under
        self.player.flash("" if under else text)
        self.timer.flash("" if under else text)
        self.arrange()

    def sing(self, text):
        """Show a lyric line. None removes the strip."""
        self.sung = text is not None
        if self.sung:
            self.strip.say(text)
        self.arrange()

    def on_strip(self, y):
        """Tell if a height in the closed notch lies on the lyric line."""
        return self.sung and not self.aside and self.base() != self.TIMER and y > self.PLAYER[1] - 2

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
        shape, base = self.shape(), self.base()
        if not shape:
            return
        self.setFixedSize(shape[0], shape[1])
        alone = base is None
        self.pop.setVisible(alone)
        self.pop.setGeometry(0, 0, shape[0], shape[1])
        both = base == self.BOTH
        tall = self.PLAYER[1] if both or base == self.PLAYER else self.TIMER[1]
        self.player.setVisible(base in (self.PLAYER, self.BOTH))
        self.player.setGeometry(0, 0, self.PLAYER[0], self.PLAYER[1])
        self.timer.setVisible(bool(self.task))
        self.timer.name.setVisible(not both)  # Beside the player only the time fits.
        self.timer.setGeometry(self.PLAYER[0] - 4 if both else 0, 0,
                               self.BOTH[0] - self.PLAYER[0] + 4 if both else self.TIMER[0], tall)
        self.beside.setVisible(self.aside and not alone)
        self.beside.setGeometry(0, tall - 4, shape[0], self.UNDER + 4)
        self.strip.setVisible(self.sung and not self.aside and base in (self.PLAYER, self.BOTH))
        self.strip.setGeometry(0, self.PLAYER[1] - 3, shape[0], LyricStrip.TALL + 3)

    def progress(self):
        """@return (share, colour) for the tucked line."""
        if self.task:
            return self.timer.share, AMBER
        track = self.track
        return (track.position / track.duration if track and track.live and track.duration else 0), PAPER


class HomePlayer(MediaView):
    """The player on the Home page, with a position slider."""

    def __init__(self):
        super().__init__(118, 18, 182, (16, 12), (17, 21))

    def arrange(self):
        self.seek = Slider("Position")
        self.seek.moved.connect(self.jump)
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
        line.setSpacing(12)
        line.addStretch()
        for name in ("previous", "toggle", "next"):
            line.addWidget(self.buttons[name])
        line.addStretch()
        for name in ("quieter", "louder"):
            self.buttons[name].setParent(self)
            self.buttons[name].hide()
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

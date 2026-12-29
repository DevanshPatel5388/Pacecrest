"""Building blocks. Every one is an Element, so they all move, light up and fade alike."""
import math

from PySide6.QtCore import QEvent, QFileInfo, QObject, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (QAbstractScrollArea, QCheckBox, QComboBox, QFileIconProvider,
                               QPushButton, QStyle,
                               QStyledItemDelegate, QWidget)

from ui.icons import icon
from ui.material import tile
from ui.physics import FADE, PRESS, SLIDE, Value, clock, friction, rubber

WHITE = "#ffffff"
QUIET = "#c6cad6"
BLUE = "#0a84ff"
GREEN = "#30d158"
ORANGE = "#ffb340"
RED = "#ff7b72"
TRAVEL = 150        # how far a page slides while it blends


def font(size, weight=QFont.Normal):
    """The interface font at a pixel size."""
    value = QFont()
    value.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter"])
    value.setPixelSize(size)
    value.setWeight(weight)
    return value


class Element:
    """Shared physical behaviour, mixed into a Qt widget.

    press squeezes the element under the pointer, lift raises it on hover. Mass follows
    size, so large elements answer more slowly than small ones.
    """
    squeeze = 0.06

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.press = Value(self, 0, PRESS)
        self.lift = Value(self, 0, FADE)
        self.setAttribute(Qt.WA_Hover)

    def on_frame(self):
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        area = event.size().width() * event.size().height()
        self.press.mass = min(1.8, max(0.7, math.sqrt(area / 3600)))

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.isEnabled():
            self.lift.to(1)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.lift.to(0)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        event.accept()  # A press on an element never drags the notch.
        if self.isEnabled() and event.button() == Qt.LeftButton:
            self.press.to(1)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.press.to(0)

    def begin(self):
        """Return a painter scaled about the centre by the current press."""
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        middle = QPointF(self.width() / 2, self.height() / 2)
        size = 1 - self.squeeze * self.press.value
        p.translate(middle)
        p.scale(size, size)
        p.translate(-middle)
        if not self.isEnabled():
            p.setOpacity(0.38)
        return p


class Button(Element, QPushButton):
    """A glass button with a label."""
    corner = 11

    def sizeHint(self):
        text = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(max(32, text + 26), 32)

    minimumSizeHint = sizeHint

    def paintEvent(self, event):
        p = self.begin()
        strong = self.objectName() == "primary" or self.isChecked() or (
            self.objectName() == "next" and self.isEnabled())
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), self.corner, self.lift.value, BLUE if strong else None)
        if self.hasFocus() and self.focusPolicy() != Qt.NoFocus:
            p.setPen(QColor(255, 255, 255, 150))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), self.corner - 1, self.corner - 1)
        p.setPen(QColor(WHITE))
        p.setFont(font(13, QFont.DemiBold if strong else QFont.Medium))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())


class Choice(Element, QComboBox):
    """A glass drop-down list."""
    squeeze = 0.03

    def sizeHint(self):
        text = max((self.fontMetrics().horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=60)
        return QSize(min(240, max(96, text + 48)), 32)

    minimumSizeHint = sizeHint

    def paintEvent(self, event):
        p = self.begin()
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 11, max(self.lift.value, float(self.hasFocus())))
        p.setPen(QColor(WHITE))
        p.setFont(font(13))
        inside = self.rect().adjusted(12, 0, -28, 0)
        p.drawText(inside, Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.currentText(), Qt.ElideRight, inside.width()))
        p.setPen(QPen(QColor(QUIET), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 18, self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class IconButton(Element, QPushButton):
    """A round button showing one icon. The disc is optional."""
    squeeze = 0.16

    def __init__(self, name, tip, size=30, glyph=16, disc=False, parent=None):
        super().__init__(parent)
        self.name, self.glyph, self.disc = name, glyph, disc
        self.color = WHITE
        self.setFixedSize(size, size)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def show_icon(self, name, color=WHITE):
        self.name, self.color = name, color
        self.update()

    def paintEvent(self, event):
        p = self.begin()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.disc:
            tile(p, r, r.width() / 2, self.lift.value)
        elif self.lift.value > 0.01:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, int(36 * self.lift.value)))
            p.drawEllipse(r)
        x = (self.width() - self.glyph) / 2
        p.drawPixmap(QPointF(x, x), icon(self.name, self.glyph, self.color, 3.0))


class Tab(Element, QPushButton):
    """One page name in the header. The highlight behind it belongs to TabBar."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(text)
        width = self.fontMetrics().horizontalAdvance(text)
        self.setFixedSize(int(width * 0.98) + 24, 28)

    def paintEvent(self, event):
        p = self.begin()
        p.setFont(font(13, QFont.DemiBold))
        shade = QColor(WHITE) if self.isChecked() else QColor(QUIET)
        if not self.isChecked():
            shade.setAlpha(int(200 + 55 * self.lift.value))
        p.setPen(shade)
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        if self.hasFocus():
            p.setPen(QColor(255, 255, 255, 130))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 13, 13)


class TabBar(QWidget):
    """Tabs with one highlight that slides between them and stretches with its speed."""
    chosen = Signal(str)

    def __init__(self):
        super().__init__()
        self.tabs = {}
        self.x_, self.w_ = Value(self, 0, SLIDE), Value(self, 0, SLIDE)
        self.setFixedHeight(30)

    def on_frame(self):
        self.update()

    def add(self, name):
        tab = Tab(name, self)
        tab.move(sum(t.width() + 2 for t in self.tabs.values()), 1)
        tab.clicked.connect(lambda: self.chosen.emit(name))
        self.tabs[name] = tab
        self.setFixedWidth(tab.geometry().right() + 2)

    def select(self, name):
        for key, tab in self.tabs.items():
            tab.setChecked(key == name)
        tab = self.tabs.get(name)
        move = Value.to if self.w_.value and tab else Value.jump
        if tab:
            move(self.x_, tab.x())
        move(self.w_, tab.width() if tab else 0)
        self.update()

    def paintEvent(self, event):
        if self.w_.value < 1:
            return
        p = QPainter(self)
        stretch = min(14.0, abs(self.x_.speed) * 0.008)
        tile(p, QRectF(self.x_.value - stretch / 2, 1 + stretch / 8,
                       self.w_.value + stretch, 28 - stretch / 4), 14, .5)


class Switch(Element, QCheckBox):
    """A labelled on/off switch with a sprung knob."""
    squeeze = 0.0

    def __init__(self, text):
        super().__init__(text)
        self.knob = Value(self, 0, PRESS)
        self.toggled.connect(lambda on: self.knob.to(1 if on else 0))

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 56, 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = self.begin()
        p.setFont(font(13))
        p.setPen(QColor(WHITE))
        p.drawText(self.rect().adjusted(48, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        top = (self.height() - 22) / 2
        on = min(1.0, max(0.0, self.knob.value))
        p.setPen(QColor(255, 255, 255, 160) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 50))
        p.drawRoundedRect(QRectF(1, top, 38, 22), 11, 11)
        p.setBrush(QColor(48, 209, 88, int(255 * on)))
        p.drawRoundedRect(QRectF(1, top, 38, 22), 11, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(WHITE))
        wide = 18 + 4 * self.press.value
        p.drawRoundedRect(QRectF(3 + (34 - wide) * self.knob.value, top + 2, wide, 18), 9, 9)


class Slider(Element, QWidget):
    """A thin bar that thickens under the pointer. Values run from 0 to 1."""
    moved = Signal(float)

    def __init__(self, name, width=0):
        super().__init__()
        self.level = Value(self, 0, SLIDE)
        self.held = False
        self.setFixedHeight(16)
        if width:
            self.setFixedWidth(width)
        self.setAccessibleName(name)
        self.setToolTip(name)

    def set_level(self, value):
        """Follow an outside change, unless the person is dragging."""
        if not self.held:
            self.level.to(min(1.0, max(0.0, value)))

    def follow(self, event):
        self.level.jump(min(1.0, max(0.0, event.position().x() / max(1, self.width()))))
        self.update()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.held = True
        self.follow(event)

    def mouseMoveEvent(self, event):
        if self.held:
            self.follow(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.held:
            self.held = False
            self.moved.emit(self.level.value)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if not self.isEnabled():
            p.setOpacity(.5)
        thick = 4 + 3 * self.lift.value * self.isEnabled() + self.press.value
        bar = QRectF(0, (self.height() - thick) / 2, self.width(), thick)
        p.setBrush(QColor(255, 255, 255, 56))
        p.drawRoundedRect(bar, thick / 2, thick / 2)
        full = QPainterPath()
        full.addRoundedRect(bar, thick / 2, thick / 2)
        done = QPainterPath()
        done.addRect(QRectF(0, 0, self.width() * self.level.value, self.height()))
        p.fillPath(full & done, QColor(WHITE))


class Cover(Element, QWidget):
    """Album art with rounded corners. A new cover fades in over the old one."""

    def __init__(self, size, radius):
        super().__init__()
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.radius = radius
        self.old = self.art = None
        self.data = None
        self.mix = Value(self, 1, FADE)

    def set_art(self, data):
        if data == self.data:
            return
        self.data, self.old, self.art = data, self.art, None
        source = QPixmap()
        if data and source.loadFromData(data):
            side = self.width() * 3
            source = source.scaled(side, side, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self.art = source.copy((source.width() - side) // 2, (source.height() - side) // 2, side, side)
        self.mix.jump(0)
        self.mix.to(1)
        self.update()

    def paintEvent(self, event):
        p = self.begin()
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self.radius, self.radius)
        for art, power in ((self.old, 1 - self.mix.value), (self.art, self.mix.value)):
            p.setOpacity(min(1.0, max(0.0, power)))
            if art:
                fill = QBrush(art)
                fill.setTransform(QTransform.fromScale(1 / 3, 1 / 3))
                p.fillPath(path, fill)
            else:
                tile(p, QRectF(self.rect()), self.radius)
                glyph = self.width() * 4 // 10
                at = (self.width() - glyph) / 2
                p.drawPixmap(QPointF(at, at), icon("note", glyph, QUIET, 3.0))


class Crossfade(Element, QWidget):
    """Blends a picture of the old content into the new one, then steps aside."""

    def __init__(self, parent, grow=1.0):
        """@param grow size at which new content starts, relative to its final size."""
        super().__init__(parent)
        self.grow = grow
        self.way = 0
        self.corner = 0.0  # radius of the lower corners the pictures are cut to
        self.mix = Value(self, 1, FADE, rest=0.02)
        self.old = self.new = None
        self.after = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def run(self, old, new, after, way=0):
        """@param after called when the new content should become live.
        @param way 1 slides the new content in from the right, -1 from the left, 0 only blends.
        """
        self.finish()
        self.old, self.new, self.after, self.way = old, new, after, way
        if clock.reduced:
            self.finish()
            return
        self.mix.jump(0)
        self.show()
        self.raise_()
        self.mix.to(1)

    def finish(self):
        after, self.after = self.after, None
        self.old = self.new = None
        self.mix.jump(1)
        self.hide()
        if after:
            after()

    def on_frame(self):
        if self.after and self.mix.value >= 0.97:
            self.finish()
        else:
            self.update()

    def paintEvent(self, event):
        # The old picture leaves before the new one arrives, so text never overlaps for long.
        ratio = self.devicePixelRatioF()
        layer = QPixmap(self.size() * ratio)
        layer.setDevicePixelRatio(ratio)
        layer.fill(Qt.transparent)
        p = QPainter(layer)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        t = min(1.0, max(0.0, self.mix.value))
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        far = TRAVEL * self.way
        for shot, power, scale, x in ((self.old, max(0.0, 1 - 2.2 * t), 1.0, -far * t),
                                      (self.new, max(0.0, (t - .2) / .8), self.grow + (1 - self.grow) * t,
                                       far * (1 - t))):
            if shot is None or power <= 0:
                continue
            size = QSize(round(shot.width() / shot.devicePixelRatio()), round(shot.height() / shot.devicePixelRatio()))
            p.save()
            p.setOpacity(power)
            p.translate(self.width() / 2 + x, 0)
            p.scale(scale, scale)
            p.drawPixmap(QPointF(-size.width() / 2, 0), shot)
            p.restore()
        p.end()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(0, -2 * self.corner, 0, 0), self.corner, self.corner)
        layer.setDevicePixelRatio(1)
        fill = QBrush(layer)
        fill.setTransform(QTransform.fromScale(1 / ratio, 1 / ratio))
        p.fillPath(shape, fill)


class Glide(QObject):
    """Gives a scroll area momentum, friction and a rubber band at both ends."""

    def __init__(self, area: QAbstractScrollArea, sideways=False):
        super().__init__(area)
        self.area = area
        self.sideways = sideways
        self.speed = 0.0
        self.place = 0.0
        self.pull = Value(self, 0, SLIDE, rest=.3)
        self.owner = self  # The clock moves this object like any other body.
        area.viewport().installEventFilter(self)

    def bar(self):
        return self.area.horizontalScrollBar() if self.sideways else self.area.verticalScrollBar()

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Wheel or event.modifiers():
            return False
        bar = self.bar()
        if bar.maximum() <= bar.minimum() or clock.reduced:
            return False
        delta = event.angleDelta().y() or event.angleDelta().x()
        if not self.speed:
            self.place = float(bar.value())
        if delta * self.speed > 0:
            self.speed = 0.0
            self.place = float(bar.value())
        self.speed = max(-5200.0, min(5200.0, self.speed - delta * 4.2))
        clock.add(self)
        return True

    def step(self, dt):
        """Coast with friction. Hitting an end hands the leftover speed to the rubber band."""
        travelled, self.speed = friction(self.speed, dt)
        bar = self.bar()
        self.place += travelled
        if not bar.minimum() <= self.place <= bar.maximum():
            self.place = float(min(bar.maximum(), max(bar.minimum(), self.place)))
            self.pull.to(0, -self.speed * 0.45)
            self.speed = 0.0
        bar.setValue(round(self.place))
        if abs(self.speed) < 8:
            self.speed = 0.0
        return bool(self.speed)

    def on_frame(self):
        shift = round(rubber(self.pull.value, 60))
        self.area.viewport().move(self.home() + (QPoint(shift, 0) if self.sideways else QPoint(0, shift)))

    def home(self):
        edge = self.area.frameWidth()
        inside = self.area.contentsRect().topLeft()
        return inside if inside != QPoint() else QPoint(edge, edge)


class ClipCard(QStyledItemDelegate):
    """Draws one clipboard entry as a glass card."""
    SIZE = QSize(196, 118)

    def __init__(self, view, clip_at, state_of):
        """@param clip_at returns the clip for a row. @param state_of returns (order, pinned)."""
        super().__init__(view)
        self.clip_at, self.state_of = clip_at, state_of
        self.on_circle = False      # whether the last press was on the selection circle

    def sizeHint(self, option, index):
        return self.SIZE

    @staticmethod
    def circle(rect):
        """The selection circle of a card. @param rect the whole item."""
        return QRectF(rect.right() - 33, rect.top() + 11, 20, 20)

    def editorEvent(self, event, model, option, index):
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            self.on_circle = self.circle(option.rect).adjusted(-8, -8, 8, 8).contains(event.position())
        return super().editorEvent(event, model, option, index)

    def paint(self, p, option, index):
        clip = self.clip_at(index.row())
        if clip is None:
            return
        order, pinned = self.state_of(clip)
        r = QRectF(option.rect).adjusted(4, 4, -6, -4)
        p.save()
        tile(p, r, 16, 1.0 if option.state & QStyle.State_MouseOver else 0.0)
        thumb = getattr(clip, "thumbnail", None)
        inside = r.adjusted(13, 11, -13, -30)
        if thumb:
            thumb.paint(p, inside.toAlignedRect(), Qt.AlignCenter)
        else:
            p.setPen(QColor(WHITE))
            p.setFont(font(13))
            words = " ".join(clip.label.split())[:160]
            inside.setRight(self.circle(option.rect).left() - 2)
            p.setClipRect(inside)
            p.drawText(inside, Qt.TextWrapAnywhere if " " not in words else Qt.TextWordWrap, words)
            p.setClipping(False)
        p.setFont(font(11))
        p.setPen(QColor(QUIET))
        p.drawText(r.adjusted(13, 0, -13, -9), Qt.AlignLeft | Qt.AlignBottom, clip.about())
        if pinned:
            p.setPen(QColor("#ffd60a"))
            p.drawText(r.adjusted(13, 0, -13, -9), Qt.AlignRight | Qt.AlignBottom, "★ Pinned")
        spot = self.circle(option.rect)
        if not order and option.state & QStyle.State_MouseOver:
            p.setPen(QPen(QColor(WHITE), 1.5))
            p.setBrush(QColor(0, 0, 0, 110))
            p.drawEllipse(spot)
        if order:
            p.setPen(QPen(QColor(BLUE), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 15, 15)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(BLUE))
            p.drawEllipse(spot)
            p.setPen(QColor(WHITE))
            p.setFont(font(12, QFont.Bold))
            p.drawText(spot, Qt.AlignCenter, str(order))
        p.restore()


class FileTile(QStyledItemDelegate):
    """Draws one shelf file as a tile with its Windows icon and name."""

    def __init__(self, view):
        super().__init__(view)
        self.icons = QFileIconProvider()

    def sizeHint(self, option, index):
        return QSize(112, 100)

    def paint(self, p, option, index):
        file = QFileInfo(index.data())
        r = QRectF(option.rect).adjusted(4, 4, -4, -4)
        p.save()
        if not file.exists():
            p.setOpacity(.45)
        chosen = bool(option.state & QStyle.State_Selected)
        tile(p, r, 14, 1.0 if option.state & QStyle.State_MouseOver else 0.0, BLUE if chosen else None)
        art = self.icons.icon(file)
        spot = QRectF(r.center().x() - 18, r.top() + 12, 36, 36)
        if art.isNull():
            p.drawPixmap(spot.topLeft(), icon("file", 36, WHITE, 3.0))
        else:
            art.paint(p, spot.toAlignedRect())
        p.setFont(font(11))
        p.setPen(QColor(WHITE))
        name = p.fontMetrics().elidedText(file.fileName(), Qt.ElideMiddle, int(r.width()) - 12)
        p.drawText(r.adjusted(6, 0, -6, -10), Qt.AlignHCenter | Qt.AlignBottom, name)
        p.restore()

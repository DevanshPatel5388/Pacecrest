"""The glass: a blurred, tinted copy of the desktop, bent at the edges like a real lens."""
import math
from functools import lru_cache

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient, QTransform)

THEMES = [("#8f7bff", "#46d3ff"), ("#34d9a8", "#4cbcff"), ("#ff8f6b", "#da84ff")]
INDEX = 1.5      # refractive index of window glass
BEZEL = 18.0     # width of the curved edge in pixels
DEPTH = 26.0     # thickness of the glass in pixels
RINGS = 9


def lens(depth):
    """Trace a ray through the curved edge using Snell's law.

    @param depth distance from the rim, in pixels.
    @return (sideways shift of the ray in pixels, share of light reflected).
    """
    t = min(max(depth / BEZEL, 0.04), 1.0)
    height = math.sqrt(1 - (1 - t) ** 2)
    slope = (1 - t) / height * DEPTH / BEZEL
    into = math.atan(slope)
    inside = math.asin(math.sin(into) / INDEX)
    shift = height * DEPTH * math.tan(into - inside)
    base = ((INDEX - 1) / (INDEX + 1)) ** 2
    return shift, base + (1 - base) * (1 - math.cos(into)) ** 5  # Schlick's Fresnel term


LENS = [((i + 0.5) * BEZEL / RINGS, *lens((i + 0.5) * BEZEL / RINGS)) for i in range(RINGS)]


def notch_path(rect, radius, ear, inset=0.0):
    """Outline of the notch: flush with the screen edge, flared at the top, soft below.

    The corners ease into the sides instead of starting abruptly.
    """
    r = QRectF(rect.left() + inset, rect.top(), rect.width() - 2 * inset, rect.height() - inset)
    k = min(max(radius - inset, 2.0) * 1.25, r.width() / 2, r.height())
    ear = max(0.0, min(ear, r.height() - k)) if not inset else 0.0
    c = k * 0.36  # control point distance for a continuous curve
    path = QPainterPath(QPointF(r.left() - ear, r.top()))
    path.lineTo(r.right() + ear, r.top())
    path.quadTo(r.right(), r.top(), r.right(), r.top() + ear)
    path.lineTo(r.right(), r.bottom() - k)
    path.cubicTo(r.right(), r.bottom() - c, r.right() - c, r.bottom(), r.right() - k, r.bottom())
    path.lineTo(r.left() + k, r.bottom())
    path.cubicTo(r.left() + c, r.bottom(), r.left(), r.bottom() - c, r.left(), r.bottom() - k)
    path.lineTo(r.left(), r.top() + ear)
    path.quadTo(r.left(), r.top(), r.left() - ear, r.top())
    path.closeSubpath()
    return path


def blur(image, strength=5):
    """Soften an image by halving it repeatedly and growing it back."""
    size = image.size()
    small = image
    for _ in range(strength):
        small = small.scaled(max(1, small.width() // 2), max(1, small.height() // 2),
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    while small.width() * 2 < size.width():
        small = small.scaled(small.width() * 2, small.height() * 2,
                             Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return small.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def brightness(image):
    """Return the perceived brightness of the lightest part, 0 to 1."""
    tiny = image.scaled(8, 4, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return max(tiny.pixelColor(x, y).lightnessF() for x in range(8) for y in range(4))


class Glass:
    """Holds the backdrop and paints the notch body with it."""
    flush = 2   # rows at the screen edge, which is not a glass edge and gets no light

    def __init__(self):
        self.theme = 0
        self.alpha = 205       # tint strength, set by the opacity slider
        self.enabled = True    # False paints a solid notch
        self.backdrop = None
        self.ratio = 1.0       # backdrop pixels per screen unit
        self.area = QRect()
        self.light = 0.0
        self.grain = self.noise()

    @staticmethod
    def noise():
        """Fine grain that hides banding in the blur."""
        import random
        rng = random.Random(7)
        tile = QImage(96, 96, QImage.Format_ARGB32_Premultiplied)
        for y in range(96):
            for x in range(96):
                a = rng.randrange(9)
                tile.setPixelColor(x, y, QColor(255, 255, 255, a) if rng.random() < .5 else QColor(0, 0, 0, a))
        return QPixmap.fromImage(tile)

    def see(self, image, area, hidden=None):
        """Take a new picture of what is behind the notch.

        @param image desktop pixels covering area.
        @param area rectangle in screen coordinates.
        @param hidden part of area covered by the notch itself, filled from the row below it.
        """
        if image is None or image.isNull() or not self.enabled:
            self.backdrop = None
            self.light = 0.0
            return
        image = image.convertToFormat(QImage.Format_RGB32)
        image.setDevicePixelRatio(1)
        ratio = image.width() / max(1, area.width())
        if hidden:
            box = QRectF((hidden.x() - area.x()) * ratio, 0, hidden.width() * ratio,
                         (hidden.bottom() + 4 - area.y()) * ratio)
            row = image.copy(QRectF(box.x(), box.bottom(), box.width(), 2 * ratio).toAlignedRect())
            p = QPainter(image)
            p.drawImage(box, row)
            p.end()
        soft = blur(image)
        p = QPainter(soft)  # Livelier colour, as light scattered through frosted glass.
        p.setCompositionMode(QPainter.CompositionMode_SoftLight)
        p.setOpacity(0.6)
        p.drawImage(0, 0, soft.copy())
        p.end()
        self.light = brightness(soft)
        self.backdrop = QPixmap.fromImage(soft)
        self.ratio = ratio
        self.area = QRect(area)

    def look(self):
        """Changes whenever the glass would be painted differently."""
        return self.theme, self.alpha, self.backdrop.cacheKey() if self.backdrop else 0

    def tint(self):
        """Tint strength, raised over bright desktops so white text stays readable."""
        chosen = 0.30 + 0.62 * (self.alpha - 175) / 80
        needed = 1 - 0.22 / max(self.light, 0.22)
        return min(0.97, max(chosen, needed))

    def accent(self):
        return QColor(THEMES[self.theme][1])

    def paint(self, p, rect, radius, ear, amount, origin):
        """Paint the notch body.

        @param rect notch shape in widget coordinates.
        @param amount 0 is a solid black notch, 1 is full glass.
        @param origin screen position of the widget.
        """
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        body = self.outline(rect, radius, ear=ear)
        if amount > 0.02:
            self.shadow(p, rect, radius, amount)
        if amount < 0.02:
            p.fillPath(body, QColor(0, 0, 0))
            return
        first, second = (QColor(c) for c in THEMES[self.theme])
        if self.backdrop:
            place = QTransform.fromTranslate(self.area.x() - origin.x(), self.area.y() - origin.y())
            self.fill(p, body, place)
            self.refract(p, rect, radius, place)
        else:
            p.fillPath(body, QColor("#0b0d16"))
        p.fillPath(body, self.shade(rect))
        for color, x in ((first, rect.left() + rect.width() * .12), (second, rect.right() - rect.width() * .1)):
            glow = QRadialGradient(QPointF(x, rect.bottom() + 30), rect.width() * .42)
            glow.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 40))
            glow.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
            p.fillPath(body, glow)
        p.fillPath(body, QBrush(self.grain))
        self.rim(p, rect, radius)
        if amount < 0.98:
            p.fillPath(body, QColor(0, 0, 0, int(255 * (1 - amount))))

    def outline(self, rect, radius, inset=0.0, ear=0.0):
        """Shape of the glass. Other shapes override this."""
        return notch_path(rect, radius, ear, inset)

    def shade(self, rect):
        """Black at the screen edge, clearing into tinted glass below."""
        shade = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        tint = self.tint() if self.backdrop else 0.35
        shade.setColorAt(0, QColor(0, 0, 0, 255))
        shade.setColorAt(min(0.4, 22 / rect.height()), QColor(3, 4, 8, int(255 * max(tint, 0.86))))
        shade.setColorAt(min(0.9, 90 / rect.height()), QColor(9, 11, 19, int(255 * tint)))
        shade.setColorAt(1, QColor(12, 14, 24, int(255 * tint * 0.94)))
        return shade

    def fill(self, p, path, transform):
        brush = QBrush(self.backdrop)
        brush.setTransform(QTransform.fromScale(1 / self.ratio, 1 / self.ratio) * transform)
        p.fillPath(path, brush)

    def refract(self, p, rect, radius, place):
        """Bend the backdrop inward ring by ring where the glass curves."""
        if rect.height() < 3 * BEZEL:
            return
        middle, top = rect.center().x(), rect.top()
        step = BEZEL / RINGS
        for depth, shift, _ in LENS:
            ring = self.outline(rect, radius, depth - step / 2)
            ring.addPath(self.outline(rect, radius, depth + step / 2 + .6))  # odd-even leaves a band
            zoom = QTransform()
            zoom.translate(middle, top)
            zoom.scale(1 + 2 * shift / rect.width(), 1 + shift / rect.height())
            zoom.translate(-middle, -top)
            self.fill(p, ring, place * zoom)

    def rim(self, p, rect, radius):
        """Light the edge: strongest where the surface turns away, brighter under the light."""
        p.save()
        p.setClipRect(rect.adjusted(0, self.flush, 0, 0))
        p.setBrush(Qt.NoBrush)
        step = BEZEL / RINGS
        for depth, _, mirror in LENS:
            light = QLinearGradient(rect.bottomLeft(), rect.topRight())
            for at, power in ((0, 1.0), (.3, .35), (.7, .30), (1, .8)):
                light.setColorAt(at, QColor(255, 255, 255, int(min(1.0, mirror * 1.1) * 95 * power)))
            p.setPen(QPen(QBrush(light), step + .4))
            p.drawPath(self.outline(rect, radius, depth))
        edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        edge.setColorAt(0, QColor(255, 255, 255, 0 if self.flush else 130))
        edge.setColorAt(.35, QColor(255, 255, 255, 34))
        edge.setColorAt(1, QColor(255, 255, 255, 120))
        p.setPen(QPen(QBrush(edge), 1))
        p.drawPath(self.outline(rect, radius, .7))
        p.restore()

    def shadow(self, p, rect, radius, amount):
        """Contact shadow. It widens as the notch lifts off the desktop."""
        for i in range(12):
            grow = 2 + i * 2.2
            box = rect.adjusted(-grow, 0, grow, grow * 1.2)
            p.fillPath(notch_path(box, radius + grow, 0), QColor(0, 0, 0, int(8 * amount)))


class CardGlass(Glass):
    """A free-standing glass card with four round corners."""
    flush = 0
    least = 0.0     # weakest tint allowed, raised for windows full of small text

    def follow(self, other):
        """Use the palette and strength chosen for the notch."""
        self.theme, self.alpha, self.enabled = other.theme, other.alpha, other.enabled
        if not self.enabled:
            self.backdrop = None

    def outline(self, rect, radius, inset=0.0, ear=0.0):
        path = QPainterPath()
        soft = max(2.0, radius - inset)
        path.addRoundedRect(rect.adjusted(inset, inset, -inset, -inset), soft, soft)
        return path

    def shade(self, rect):
        tint = max(self.least, self.tint()) if self.backdrop else 0.35
        shade = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        shade.setColorAt(0, QColor(18, 20, 34, int(255 * tint * 0.92)))
        shade.setColorAt(1, QColor(10, 12, 22, int(255 * tint)))
        return shade

    def shadow(self, p, rect, radius, amount):
        for i in range(12):
            grow = 2 + i * 2.2
            box = rect.adjusted(-grow, -grow * .4, grow, grow * 1.3)
            p.fillPath(self.outline(box, radius + grow), QColor(0, 0, 0, int(7 * amount)))


@lru_cache(maxsize=1)
def wall_whole(path, fit, colour, stamp, width, height):
    """Draw the wallpaper for a whole screen. The stamp makes a changed file count as new.

    @param fit the Windows setting: 10 fill, 6 fit, 2 stretch, 22 span, 0 centre or tile.
    """
    out = QImage(width, height, QImage.Format_RGB32)
    out.fill(QColor(*colour))
    source = QImageReader(path)
    source.setDecideFormatFromContent(True)  # Windows keeps its copy without a file extension.
    picture = source.read() if path else QImage()
    if not picture.isNull():
        size = picture.size()
        if fit != "0":
            size.scale(out.size(), {"6": Qt.KeepAspectRatio, "2": Qt.IgnoreAspectRatio}.get(
                fit, Qt.KeepAspectRatioByExpanding))
        place = QRect(QPoint(0, 0), size)
        place.moveCenter(out.rect().center())
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(place, picture)
        p.end()
    return out


def wall_picture(wall, screen, area):
    """The part of the wallpaper behind an area.

    @param wall what windows.wallpaper() returned. @param screen, area in screen coordinates.
    """
    whole = wall_whole(*wall, screen.width(), screen.height())
    return whole.copy(area.translated(-screen.topLeft()))


def tile(p, rect, radius=14, lift=0.0, accent=None):
    """Paint a raised glass tile, the shared look of buttons and cards.

    @param lift 0 at rest, 1 when hovered.
    """
    p.setRenderHint(QPainter.Antialiasing)
    body = QPainterPath()
    body.addRoundedRect(rect, radius, radius)
    face = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    if accent:
        color = QColor(accent)
        face.setColorAt(0, color.lighter(112 + int(10 * lift)))
        face.setColorAt(1, color.darker(112))
    else:
        face.setColorAt(0, QColor(255, 255, 255, int(30 + 22 * lift)))
        face.setColorAt(1, QColor(255, 255, 255, int(16 + 18 * lift)))
    p.fillPath(body, face)
    edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    edge.setColorAt(0, QColor(255, 255, 255, int(70 + 40 * lift)))
    edge.setColorAt(.5, QColor(255, 255, 255, 14))
    edge.setColorAt(1, QColor(255, 255, 255, 30))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QBrush(edge), 1))
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)

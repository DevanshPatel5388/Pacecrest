"""Line icons drawn from one place, cached per size and colour."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

STROKE = 'fill="none" stroke="C" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
CLOUD = "M7 18a4 4 0 0 1-.500-8 6 6 0 0 1 11.500 1.500A3.300 3.300 0 0 1 17.500 18z"
SHAPES = {
    "pencil": f'<path d="M4 20l1-4.500L16.500 4a2 2 0 0 1 3 0l.500.500a2 2 0 0 1 0 3L8.500 19z" {STROKE}/>',
    "trash": f'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" {STROKE}/>',
    "search": f'<circle cx="10.500" cy="10.500" r="6.500" {STROKE}/><path d="M15.500 15.500L21 21" {STROKE}/>',
    "ask": f'<path d="M4 5h16v11H11l-5 4v-4H4z" {STROKE}/>',
    "lines": f'<path d="M5 3h14v18H5zM8.500 8h7M8.500 12h7M8.500 16h4" {STROKE}/>',
    "folder": f'<path d="M3 6h7l2 3h9v11H3z" {STROKE}/>',
    "wrench": f'<path d="M20.500 7.500a5 5 0 0 1-6.700 6L7 20.300 3.700 17l6.800-6.800a5 5 0 0 1 6-6.700L13.500 6.500l1 3 3 1z" {STROKE}/>',
    "up": f'<path d="M5 15l7-7 7 7" {STROKE}/>',
    "down": f'<path d="M5 9l7 7 7-7" {STROKE}/>',
    "mic": f'<rect x="9" y="2.500" width="6" height="11.500" rx="3" {STROKE}/><path d="M5 11.500a7 7 0 0 0 14 0M12 18.500V22" {STROKE}/>',
    "pin": f'<path d="M8.500 3h7l-1 7 3.500 4H6l3.500-4z" fill="C"/><path d="M12 14v7" {STROKE}/>',
    "check": f'<path d="M4 13l5 5L20 6" {STROKE}/>',
    "globe": f'<circle cx="12" cy="12" r="9" {STROKE}/><path d="M3 12h18M12 3c3.500 3 3.500 15 0 18M12 3c-3.500 3-3.500 15 0 18" {STROKE}/>',
    "bolt": '<path d="M13 2L5 14h6l-1 8 9-13h-6z" fill="C"/>',
    "timer": f'<circle cx="12" cy="13" r="8" {STROKE}/><path d="M12 9v4l3 2M9 2h6" {STROKE}/>',
    "lyrics": f'<path d="M4 6h16M4 11h16M4 16h7" {STROKE}/><circle cx="16" cy="18.500" r="2.300" fill="C"/><path d="M18.300 18.500V12" {STROKE}/>',
    "sun": f'<circle cx="12" cy="12" r="4.500" fill="C"/><path d="M12 2v2.500M12 19.500V22M2 12h2.500M19.500 12H22M5 5l1.700 1.700M17.300 17.300L19 19M19 5l-1.700 1.700M6.700 17.300L5 19" {STROKE}/>',
    "partly": f'<path d="M9 3v1.500M3.500 5.500l1 1M14.500 5.500l-1 1M6 10a3.500 3.500 0 0 1 6-2" {STROKE}/><path d="{CLOUD}" fill="C"/>',
    "cloud": f'<path d="{CLOUD}" fill="C"/>',
    "fog": f'<path d="M4 7h16M6 12h12M4 17h16" {STROKE}/>',
    "rain": f'<path d="{CLOUD}" fill="C" transform="translate(0 -4)"/><path d="M8 17l-1 4M12.500 17l-1 4M17 17l-1 4" {STROKE}/>',
    "snow": f'<path d="{CLOUD}" fill="C" transform="translate(0 -4)"/><path d="M7.500 18.500v.1M12 21v.1M16.500 18.500v.1" {STROKE}/>',
    "storm": f'<path d="{CLOUD}" fill="C" transform="translate(0 -4)"/><path d="M12.500 15.500l-2.500 3.500h4l-2.500 3.500" {STROKE}/>',
    "home": '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" fill="C"/>',
    "shelf": f'<path d="M4 5h16l1.5 9v4a2 2 0 0 1-2 2h-15a2 2 0 0 1-2-2v-4zM2.500 14H9a3 3 0 0 0 6 0h6.500" {STROKE}/>',
    "clipboard": f'<rect x="5" y="4.500" width="14" height="17" rx="2.500" {STROKE}/><rect x="8.500" y="2" width="7" height="5" rx="1.500" fill="C"/>',
    "settings": f'<path d="M4 7h9M19 7h1M4 17h1M11 17h9" {STROKE}/><circle cx="16" cy="7" r="2.600" {STROKE}/><circle cx="8" cy="17" r="2.600" {STROKE}/>',
    "previous": '<path d="M22 5v14l-10-7zM12 5v14L2 12z" fill="C" stroke="C" stroke-linejoin="round"/>',
    "next": '<path d="M2 5v14l10-7zM12 5v14l10-7z" fill="C" stroke="C" stroke-linejoin="round"/>',
    "play": '<path d="M7 4.500v15l13-7.500z" fill="C" stroke="C" stroke-width="2" stroke-linejoin="round"/>',
    "pause": '<rect x="5.500" y="4" width="4.500" height="16" rx="1.500" fill="C"/><rect x="14" y="4" width="4.500" height="16" rx="1.500" fill="C"/>',
    "quieter": f'<path d="M2 9h4l6-5v16l-6-5H2z" fill="C"/><path d="M16 12h6" {STROKE}/>',
    "louder": f'<path d="M2 9h4l6-5v16l-6-5H2z" fill="C"/><path d="M16 12h6M19 9v6" {STROKE}/>',
    "text": f'<path d="M3 8V4h4M17 4h4v4M21 16v4h-4M7 20H3v-4M8 9h8M12 9v7" {STROKE}/>',
    "snip": f'<circle cx="6" cy="6" r="3" {STROKE}/><circle cx="6" cy="18" r="3" {STROKE}/><path d="M8.500 8L20 18M8.500 16L20 6" {STROKE}/>',
    "mirror": f'<circle cx="12" cy="10" r="7" {STROKE}/><circle cx="12" cy="10" r="2.500" fill="C"/><path d="M7 21h10" {STROKE}/>',
    "plus": f'<path d="M12 5v14M5 12h14" {STROKE}/>',
    "chart": f'<path d="M5 20v-7M12 20V4M19 20v-11" {STROKE}/>',
    "size": f'<path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7" {STROKE}/>',
    "left": f'<path d="M15 5l-7 7 7 7" {STROKE}/>',
    "right": f'<path d="M9 5l7 7-7 7" {STROKE}/>',
    "close": f'<path d="M6 6l12 12M18 6L6 18" {STROKE}/>',
    "shield": f'<path d="M12 3l8 3v6c0 4.500-3.300 7.800-8 9-4.700-1.200-8-4.500-8-9V6z" {STROKE}/><path d="M12 8v4.500M12 16v.1" {STROKE}/>',
    "record": f'<circle cx="12" cy="12" r="8" {STROKE}/><circle cx="12" cy="12" r="3.500" fill="C"/>',
    "file": f'<path d="M6 2.500h8l5 5v14H6zM14 2.500v5h5" {STROKE}/>',
    "picture": f'<rect x="3" y="4.500" width="18" height="15" rx="2.500" {STROKE}/><path d="M4 17l5-5 4 4 3-3 4.500 4.500" {STROKE}/><circle cx="15.500" cy="9" r="1.500" fill="C"/>',
    "shrink": f'<path d="M20 10h-6V4M4 14h6v6M14 10l7-7M10 14l-7 7" {STROKE}/>',
    "phone": f'<rect x="6.500" y="2.500" width="11" height="19" rx="2.800" {STROKE}/><path d="M11 18.500h2" {STROKE}/>',
    "keys": f'<rect x="2.500" y="6" width="19" height="13" rx="2.500" {STROKE}/><path d="M6.500 10v.1M10.200 10v.1M13.800 10v.1M17.500 10v.1M8 15h8" {STROKE}/>',
    "undo": f'<path d="M8.500 4L4 8.500 8.500 13M4 8.500h10a5.500 5.500 0 0 1 0 11H9" {STROKE}/>',
    "headphones": f'<path d="M4 15v-2.500a8 8 0 0 1 16 0V15" {STROKE}/><rect x="3" y="14" width="4.500" height="7" rx="2" fill="C"/><rect x="16.500" y="14" width="4.500" height="7" rx="2" fill="C"/>',
    "bluetooth": f'<path d="M6.500 7.500l11 9L12 21V3l5.500 4.500-11 9" {STROKE}/>',
    "charge": f'<rect x="2" y="7" width="17" height="10" rx="3" {STROKE}/><path d="M22 10.500v3" {STROKE}/><rect x="4.500" y="9.500" width="8" height="5" rx="1.200" fill="C"/>',
    "low": f'<rect x="2" y="7" width="17" height="10" rx="3" {STROKE}/><path d="M22 10.500v3" {STROKE}/><rect x="4.500" y="9.500" width="2.600" height="5" rx="1" fill="C"/>',
    "muted": f'<path d="M2 9h4l6-5v16l-6-5H2z" fill="C"/><path d="M15.500 9l6 6M21.500 9l-6 6" {STROKE}/>',
    "mic_off": f'<rect x="9" y="2.500" width="6" height="11.500" rx="3" {STROKE}/><path d="M5 11.500a7 7 0 0 0 14 0M12 18.500V22M3.500 3.500l17 17" {STROKE}/>',
    "caps": f'<rect x="3" y="3" width="18" height="18" rx="4.500" {STROKE}/><path d="M12 7l4.500 5h-2.500v3h-4v-3H7.500z" fill="C"/><path d="M10 17.500h4" {STROKE}/>',
    "transfer": f'<path d="M8 20V5M4 9l4-4 4 4M16 4v15M12 15l4 4 4-4" {STROKE}/>',
    "saver": f'<path d="M5 19c0-9 6-14 15-14 0 9-5 15-14 14zM5 19c3-5 6-7 10-9" {STROKE}/>',
    "padlock": f'<rect x="5" y="10.500" width="14" height="10" rx="3" {STROKE}/><path d="M8 10.500V8a4 4 0 0 1 8 0v2.500" {STROKE}/>',
    "note": '<path d="M9 18V5l11-2v13" fill="none" stroke="C" stroke-width="2"/><circle cx="6.500" cy="18" r="2.800" fill="C"/><circle cx="17.500" cy="16" r="2.800" fill="C"/>',
}


def icon(name, size, color="#ffffff", ratio=2.0):
    """Return a sharp pixmap for one icon. @param color a name or a QColor."""
    return drawn(name, size, QColor(color).name(), ratio)


@lru_cache(maxsize=256)
def drawn(name, size, color, ratio):
    pixels = round(size * ratio)
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.transparent)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{SHAPES[name].replace("C" + chr(34), color + chr(34))}</svg>'
    p = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, pixels, pixels))
    p.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap

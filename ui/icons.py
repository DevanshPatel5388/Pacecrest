"""Line icons drawn from one place, cached per size and colour."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

STROKE = 'fill="none" stroke="C" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
SHAPES = {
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
    "note": '<path d="M9 18V5l11-2v13" fill="none" stroke="C" stroke-width="2"/><circle cx="6.500" cy="18" r="2.800" fill="C"/><circle cx="17.500" cy="16" r="2.800" fill="C"/>',
}


@lru_cache(maxsize=256)
def icon(name, size, color="#ffffff", ratio=2.0):
    """Return a sharp pixmap for one icon."""
    pixels = round(size * ratio)
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.transparent)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{SHAPES[name].replace("C" + chr(34), color + chr(34))}</svg>'
    p = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, pixels, pixels))
    p.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap

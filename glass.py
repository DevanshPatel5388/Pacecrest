from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QPoint, QParallelAnimationGroup
from PySide6.QtGui import QColor, QPainter, QLinearGradient, QPen
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect

THEMES = [("#b68aff", "#59dfff"), ("#4de4bc", "#4cbcff"), ("#ff9475", "#da84ff")]


class Glass(QFrame):
    theme = 0
    alpha = 239

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        edge = QLinearGradient(0, 0, self.width(), self.height())
        fill = QLinearGradient(0, 0, self.width(), self.height())
        a, b = THEMES[self.theme]
        for t, color in [(0, a), (.48, b), (1, a)]:
            edge.setColorAt(t, QColor(color))
        for t, color in [(0, a), (.36, "#10172e"), (.68, "#080e23"), (1, b)]:
            c = QColor(color)
            if t in (0, 1):
                c = c.darker(380)
            c.setAlpha(self.alpha)
            fill.setColorAt(t, c)
        p.setPen(QPen(edge, 1.7))
        p.setBrush(fill)
        p.drawRoundedRect(r, 21, 21)
        p.end()


def reveal(widget, start, end, duration, closing=False):
    old = getattr(widget, "motion", None)
    if old:
        if old.state() == old.State.Running:
            start = widget.pos()
        old.stop()
        old.deleteLater()
    group = widget.motion = QParallelAnimationGroup(widget)
    for prop, first, last in [(b"pos", start, end),
                              (b"windowOpacity", 1.0 if closing else 0.0, 0.0 if closing else 1.0)]:
        anim = QPropertyAnimation(widget, prop)
        anim.setDuration(duration)
        anim.setStartValue(first)
        anim.setEndValue(last)
        if prop == b"pos" and not closing:
            spring = QEasingCurve(QEasingCurve.OutElastic)
            spring.setAmplitude(1.0)
            spring.setPeriod(0.72)
            anim.setEasingCurve(spring)
        else:
            anim.setEasingCurve(QEasingCurve.InCubic if closing else QEasingCurve.OutCubic)
        group.addAnimation(anim)
    if closing:
        group.finished.connect(widget.hide)
    group.start()


def fade_page(widget, enabled):
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", effect)
    anim.setStartValue(0.35)
    anim.setEndValue(1.)
    anim.setDuration(140 if enabled else 0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.start()


def acrylic(widget, enabled):
    """Request Desktop Acrylic on Windows 11 22H2+, retaining Qt painting on failure."""
    import sys
    import ctypes as c
    from PySide6.QtWidgets import QApplication
    if sys.platform != "win32" or QApplication.platformName() != "windows" or sys.getwindowsversion().build < 22621:
        return False
    try:
        hwnd = c.c_void_p(int(widget.winId()))
        dwm = c.windll.dwmapi
        mode = c.c_int(3 if enabled else 1)  # DWMSBT_TRANSIENTWINDOW / NONE
        dark = c.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, c.byref(dark), 4)
        margins = (c.c_int * 4)(-1 if enabled else 0, 0, 0, 0)
        if dwm.DwmExtendFrameIntoClientArea(hwnd, c.byref(margins)) != 0:
            return False
        return dwm.DwmSetWindowAttribute(hwnd, 38, c.byref(mode), 4) == 0 and enabled
    except (AttributeError, OSError):
        return False

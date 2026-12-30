"""The colours of text and marks on the glass, for the dark and the light look.

Each ink is one shared QColor that changes when the look does. Whoever paints with
QColor(WHITE) therefore gets the right colour without knowing which look is on.
"""
from weakref import WeakKeyDictionary

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor
from shiboken6 import isValid

PAPER = "#ffffff"       # always white: on the black closed notch, and on coloured buttons
MIST = "#c6cad6"        # always light grey, for the closed notch
LEAF, AMBER = "#30d158", "#ffb340"      # always bright, for the closed notch


INKS = []       # (colour object, its versions for dark, light, dark and strong, light and strong)


def ink(dark, light, strong=None):
    """@return a shared colour with a dark, a light and optionally a high-contrast version."""
    shade = QColor(dark)
    INKS.append((shade, (dark, light, *(strong or (dark, light)))))
    return shade


WHITE = ink("#ffffff", "#141826")                                # main text
QUIET = ink("#c6cad6", "#454c60", ("#eceef5", "#232838"))        # secondary text
BLUE = "#0a84ff"
LINK = ink("#7cc0ff", "#0757b8")
GREEN = ink("#30d158", "#1b7a36")
ORANGE = ink("#ffb340", "#9a5200")
RED = ink("#ff7b72", "#b8291f")
GOLD = ink("#ffd35c", "#b97a00")


class Look(QObject):
    """Which look is on. changed asks everyone to paint again."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.light = self.strong = False
        self.dressed = WeakKeyDictionary()

    def set(self, light, strong):
        if (light, strong) == (self.light, self.strong):
            return
        self.light, self.strong = light, strong
        for shade, kinds in INKS:
            shade.setRgb(QColor(kinds[light + 2 * strong]).rgb())
        for widget in list(self.dressed):
            if isValid(widget):
                self.wear(widget)
            else:                       # Its window is closed, but something still remembers it.
                del self.dressed[widget]
        self.changed.emit()

    def wear(self, widget):
        widget.setStyleSheet(self.dressed[widget].replace("{ink}", WHITE.name()).replace("{quiet}", QUIET.name())
                             .replace("{green}", GREEN.name()).replace("{red}", RED.name())
                             .replace("{orange}", ORANGE.name())
                             .replace("{sheet}", "#f3f4f9" if self.light else "#10172e"))


look = Look()


def dress(widget, css):
    """Give a widget a style that follows the look. @param css may hold {ink}, {quiet}, {orange} and {sheet}."""
    look.dressed[widget] = css
    look.wear(widget)


def veil(alpha):
    """A thin layer that lifts a surface off the glass: white on dark glass, ink on light glass."""
    if look.strong:
        alpha = min(255, int(alpha * 1.5))
    return QColor(18, 24, 44, min(255, int(alpha * .8))) if look.light else QColor(255, 255, 255, min(255, alpha))

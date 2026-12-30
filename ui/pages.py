"""Named pages with a blended change between them."""
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QStackedLayout, QWidget

from ui.elements import Crossfade
from ui.physics import clock


def picture(widget):
    """Draw a widget into a transparent pixmap at screen sharpness."""
    ratio = widget.devicePixelRatioF()
    shot = QPixmap(widget.size() * ratio)
    shot.setDevicePixelRatio(ratio)
    shot.fill(Qt.transparent)
    QWidget.render(widget, shot, QPoint(), QRegion(), QWidget.DrawChildren)
    return shot


class Pages(QWidget):
    """Holds one widget per name. The notch follows heightChanged."""
    currentChanged = Signal(str)
    settled = Signal()          # the page has slid in, or was changed at once

    def __init__(self):
        super().__init__()
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.items = {}
        self.order = []         # names from left to right, for the direction of the slide
        self.name = ""
        self.fade = Crossfade(self)

    def addTab(self, widget, name):
        self.items[name] = widget
        self.stack.addWidget(widget)
        self.name = self.name or name

    def page(self, name):
        return self.items[name]

    def open(self, name):
        """Switch page. The new one is laid out first, so both pictures are final."""
        if name == self.name:
            return
        blend = self.isVisible() and not clock.reduced
        old = picture(self) if blend else None
        way = self.way_to(name)
        self.fade.finish()
        self.name = name
        used = QApplication.focusWidget()
        if used and self.isAncestorOf(used):    # Else Qt puts a ring on the first button of the new page.
            self.parentWidget().setFocus()
        self.stack.setCurrentWidget(self.items[name])
        self.currentChanged.emit(name)
        page = self.items[name]
        if blend:
            self.layout().activate()
            page.setGeometry(self.rect())
            new = picture(page)
            self.fade.setGeometry(self.rect())
            page.hide()
            self.fade.run(old, new, lambda: (page.show(), self.settled.emit()), way)
        else:
            self.settled.emit()

    def way_to(self, name):
        """@return 1 when the page lies to the right, -1 to the left, 0 when it has no place."""
        if name not in self.order or self.name not in self.order:
            return 0
        return 1 if self.order.index(name) > self.order.index(self.name) else -1

    def step(self, way):
        """Go to the neighbour on one side. The ends do not wrap."""
        if self.name in self.order:
            at = self.order.index(self.name) + way
            if 0 <= at < len(self.order):
                self.open(self.order[at])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fade.setGeometry(self.rect())

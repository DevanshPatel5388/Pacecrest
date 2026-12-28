"""Named pages with a blended change between them."""
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPixmap, QRegion
from PySide6.QtWidgets import QStackedLayout, QWidget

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

    def __init__(self):
        super().__init__()
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.items = {}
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
        self.fade.finish()
        self.name = name
        self.stack.setCurrentWidget(self.items[name])
        self.currentChanged.emit(name)
        page = self.items[name]
        if blend:
            self.layout().activate()
            page.setGeometry(self.rect())
            new = picture(page)
            self.fade.setGeometry(self.rect())
            page.hide()
            self.fade.run(old, new, page.show)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fade.setGeometry(self.rect())

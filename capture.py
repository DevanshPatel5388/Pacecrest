from PySide6.QtCore import Qt, QTimer, QRect
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QApplication, QWidget


class Region(QWidget):
    """Select a primary-screen crop, then drag to cover sensitive areas."""
    def __init__(self, panel):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.panel = panel
        self.setCursor(Qt.CrossCursor)
        self.start = None
        self.crop = QRect()
        self.box = QRect()
        self.masks = []
        panel.hide()
        panel.star.hide()
        QTimer.singleShot(220, self.begin)

    def begin(self):
        screen = QApplication.primaryScreen()
        self.source = screen.grabWindow(0)
        if self.source.isNull():
            self.panel.status.setText("Screen capture unavailable")
            self.close()
            return
        self.setGeometry(screen.geometry())
        self.show()
        self.activateWindow()
        self.setFocus()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.source)
        p.fillRect(self.rect(), QColor(2, 8, 20, 145))
        area = self.crop or self.box
        if not area.isEmpty():
            p.save()
            p.setClipRect(area)
            p.drawPixmap(self.rect(), self.source)
            for mask in self.masks:
                p.fillRect(mask, Qt.black)
            if self.crop and self.box:
                p.fillRect(self.box, Qt.black)
            p.restore()
            p.setPen(QPen(QColor("#63dfff"), 2))
            p.drawRect(area)
        p.fillRect(0, 0, self.width(), 36, QColor("#10172e"))
        p.setPen(Qt.white)
        p.drawText(QRect(0, 0, self.width(), 36), Qt.AlignCenter,
                   "Drag to crop   •   Esc cancels" if not self.crop else
                   "Drag to redact   •   Backspace undoes   •   Enter copies   •   Esc cancels")
        p.end()

    def mousePressEvent(self, event):
        self.start = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.box = QRect(self.start, event.position().toPoint()).normalized() & self.rect()
            self.update()

    def mouseReleaseEvent(self, event):
        self.mouseMoveEvent(event)
        if self.box.width() > 2 and self.box.height() > 2:
            if self.crop:
                self.masks.append(self.box & self.crop)
            else:
                self.crop = self.box
        self.box = QRect()
        self.start = None
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
        elif event.key() == Qt.Key_Backspace:
            if self.masks:
                self.masks.pop()
            else:
                self.crop = QRect()
            self.update()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.crop:
            img = self.source.toImage()
            img.setDevicePixelRatio(1)
            scale = img.width() / self.width()
            def pixels(rect):
                return QRect(round(rect.x()*scale), round(rect.y()*scale),
                             round(rect.width()*scale), round(rect.height()*scale))
            p = QPainter(img)
            for mask in self.masks:
                if mask:
                    p.fillRect(pixels(mask).adjusted(-1, -1, 1, 1), Qt.black)
            p.end()
            self.panel.save_capture(img.copy(pixels(self.crop)))
            self.close()

    def closeEvent(self, event):
        self.source = None
        self.panel.star.show()
        event.accept()

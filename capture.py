from math import atan2, cos, sin
from PySide6.QtCore import Qt, QTimer, QRect, QPointF, QSize
from PySide6.QtGui import QPainter, QColor, QImage, QPen, QPixmap
from PySide6.QtWidgets import QWidget, QHBoxLayout, QButtonGroup
from ui.elements import Button
from ui.ink import dress


def draw_marks(p, marks):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ff775e"), 3, Qt.SolidLine, Qt.RoundCap))
    for mode, a, b in marks:
        rect = QRect(a, b).normalized()
        if mode == "Highlight":
            p.fillRect(rect, QColor(255, 219, 40, 105))
        elif mode == "Box":
            p.drawRect(rect)
        elif mode == "Arrow":
            p.drawLine(a, b)
            angle = atan2(b.y()-a.y(), b.x()-a.x())
            for offset in (-0.5, 0.5):
                p.drawLine(QPointF(b), QPointF(b.x()-13*cos(angle+offset), b.y()-13*sin(angle+offset)))
    p.setRenderHint(QPainter.Antialiasing, False)
    for mode, a, b in marks:
        if mode == "Redact":
            p.fillRect(QRect(a, b).normalized().adjusted(-1,-1,1,1), Qt.black)
    p.restore()


class Region(QWidget):
    def __init__(self, panel, picture=None):
        """@param picture mark up this one instead of cropping the screen."""
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.panel = panel
        self.setCursor(Qt.CrossCursor)
        self.start = None
        self.crop = QRect()
        self.marks = []
        self.bar = QWidget(self)
        self.bar.setObjectName("annotation")
        self.bar.setAttribute(Qt.WA_StyledBackground)
        dress(self.bar, "QWidget#annotation {background:{sheet};border-radius:12px;}")
        self.bar.setCursor(Qt.ArrowCursor)
        layout = QHBoxLayout(self.bar)
        self.group = QButtonGroup(self)
        for i, name in enumerate(["Redact", "Arrow", "Highlight", "Box", "Undo", "Copy", "Cancel"]):
            button = Button(name)
            button.setFocusPolicy(Qt.NoFocus)
            layout.addWidget(button)
            if i < 4:
                button.setCheckable(True)
                self.group.addButton(button, i)
                button.setChecked(i == 0)
            else:
                button.clicked.connect([self.undo, self.copy, self.close][i-4])
        self.bar.hide()
        self.saved = None
        self.picture = picture
        panel.notch.collapse(give_back=False)
        panel.notch.hide()
        QTimer.singleShot(220 if picture is None else 0, self.begin)

    def begin(self):
        screen = self.panel.desktop.screen()
        if self.picture is not None:
            self.lay_out(screen.geometry())
            return
        self.source = screen.grabWindow(0)
        if self.source.isNull():
            self.panel.status.setText("Screen capture unavailable")
            self.close()
            return
        self.setGeometry(screen.geometry())
        self.show()
        self.activateWindow()
        self.setFocus()

    def lay_out(self, area):
        """Put the picture in the middle of a dark sheet, without losing any of its points."""
        room = area.size() - QSize(120, 160)
        picture = QImage(self.picture)
        picture.setDevicePixelRatio(1)
        scale = max(1.0, picture.width() / room.width(), picture.height() / room.height())
        sheet = QPixmap(round(area.width() * scale), round(area.height() * scale))
        sheet.fill(QColor("#10172e"))
        spot = QRect((sheet.width() - picture.width()) // 2, (sheet.height() - picture.height()) // 2,
                     picture.width(), picture.height())
        paint = QPainter(sheet)
        paint.drawImage(spot, picture)
        paint.end()
        self.source = sheet
        self.setGeometry(area)
        self.crop = QRect(round(spot.x() / scale), round(spot.y() / scale), round(spot.width() / scale),
                          round(spot.height() / scale))
        self.show()
        self.activateWindow()
        self.setFocus()
        self.bar.adjustSize()
        self.bar.move((area.width() - self.bar.width()) // 2, max(8, self.crop.top() - self.bar.height() - 8))
        self.bar.show()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.source)
        p.fillRect(self.rect(), QColor(2, 8, 20, 145))
        area = self.crop
        visible = self.marks.copy()
        if self.start is not None:
            if self.crop:
                visible.append((self.group.checkedButton().text(), self.start, self.end))
            else:
                area = QRect(self.start, self.end).normalized()
        if area:
            p.save()
            p.setClipRect(area)
            p.drawPixmap(self.rect(), self.source)
            draw_marks(p, visible)
            p.restore()
            p.setPen(QPen(QColor("#63dfff"), 2))
            p.drawRect(area)
        else:
            p.fillRect(0, 0, self.width(), 36, QColor("#10172e"))
            p.setPen(Qt.white)
            p.drawText(QRect(0,0,self.width(),36), Qt.AlignCenter, "Drag to crop   •   Esc cancels")
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = self.end = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return
        self.mouseMoveEvent(event)
        box = QRect(self.start, self.end).normalized() & self.rect()
        if self.crop and box.intersects(self.crop):
            self.marks.append((self.group.checkedButton().text(), self.start, self.end))
        elif not self.crop and min(box.width(), box.height()) > 2:
            self.crop = box
            self.bar.adjustSize()
            y = box.top()-self.bar.height()-8
            if y < 0:
                y = min(box.bottom()+8, self.height()-self.bar.height())
            self.bar.move((self.width()-self.bar.width())//2, y)
            self.bar.show()
        self.start = None
        self.update()

    def undo(self):
        if self.marks:
            self.marks.pop()
        else:
            self.crop = QRect()
            self.bar.hide()
        self.update()

    def copy(self):
        if not self.crop:
            return
        image = self.source.toImage()
        image.setDevicePixelRatio(1)
        p = QPainter(image)
        p.scale(image.width()/self.width(), image.height()/self.height())
        pixels = p.transform().mapRect(self.crop)
        draw_marks(p, self.marks)
        p.end()
        self.panel.save_capture(image.copy(pixels & image.rect()))
        self.close()
        if self.saved:
            self.saved()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.close()
        elif key == Qt.Key_Backspace or (key == Qt.Key_Z and event.modifiers() & Qt.ControlModifier):
            self.undo()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.copy()
        elif Qt.Key_1 <= key <= Qt.Key_4:
            self.group.button(key-Qt.Key_1).click()
        elif key == Qt.Key_Space and self.crop:
            self.bar.setVisible(not self.bar.isVisible())

    def closeEvent(self, event):
        self.source = None
        self.panel.notch.show()
        event.accept()

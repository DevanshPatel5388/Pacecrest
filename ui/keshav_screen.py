"""One-shot, reviewed screen sharing. No clipboard, screenshot files or background capture."""
import ctypes as c
from ctypes import wintypes as w

from PySide6.QtCore import Qt, QRect, QBuffer, QIODevice, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (QDialog, QLabel, QVBoxLayout, QDialogButtonBox,
                               QRubberBand, QPlainTextEdit)

import windows
from services.keshav import visual
from services.reader import Reader
from services.sensitive import classify, ORDINARY


def unseen(handle):
    """@return whether a "visible" window is not really on the screen: cloaked by Windows (a
    suspended Store app, another virtual desktop) or a helper of the tool-window kind."""
    hidden = w.DWORD()
    c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(handle), 14, c.byref(hidden), 4)    # DWMWA_CLOAKED
    return bool(hidden.value) or bool(windows.user.GetWindowLongW(w.HWND(handle), -20) & 0x80)


def windows_in_front():
    """Return visible non-minimized application windows in stacking order."""
    result = []
    if windows.WINDOWS:
        user = windows.user

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def visit(handle, _):
            hwnd = w.HWND(handle)
            if (user.IsWindowVisible(hwnd) and not user.IsIconic(hwnd)
                    and user.GetWindowTextLengthW(hwnd) and not windows.is_own(handle)
                    and not unseen(handle)):
                result.append((handle, windows.executable(handle)))
            return True
        user.EnumWindows(visit, 0)
    return result


def safe(target, blocked):
    if not windows.WINDOWS or windows.locked():
        return False
    visible = windows_in_front()
    if not visible or any(not exe or exe in blocked for _, exe in visible):
        return False
    return not target or visible[0] == target


class Crop(QLabel):
    def __init__(self, image):
        super().__init__()
        self.image = image
        preview = QPixmap.fromImage(image).scaled(660, 330, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        preview.setDevicePixelRatio(1)
        self.setPixmap(preview)
        self.setFixedSize(preview.size())
        self.band = QRubberBand(QRubberBand.Rectangle, self)
        self.start = None

    def mousePressEvent(self, event):
        self.start = event.position().toPoint()
        self.band.hide()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            rect = QRect(self.start, event.position().toPoint()).normalized().intersected(self.rect())
            self.band.setGeometry(rect)
            self.band.show()

    def mouseReleaseEvent(self, event):
        self.mouseMoveEvent(event)
        self.start = None

    def selection(self):
        if self.band.isHidden():
            return self.image
        box = self.band.geometry()
        if min(box.width(), box.height()) < 4:
            return None
        x, y = self.image.width()/self.width(), self.image.height()/self.height()
        return self.image.copy(int(box.x()*x), int(box.y()*y), int(box.width()*x), int(box.height()*y))


def jpeg(image):
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    if max(image.width(), image.height()) > 1920:
        image = image.scaled(1920, 1920, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if not image.save(data, "JPEG", 88):
        raise ValueError("Image encoding failed")
    return bytes(data.data().toBase64()).decode("ascii")


class Review(QDialog):
    def __init__(self, parent, image, link, model, local):
        super().__init__(parent)
        self.setWindowTitle("Review this snapshot")
        self.reader = Reader(self)
        layout = QVBoxLayout(self)
        destination = "Local" if local else "Cloud"
        self.info = QLabel(f"{destination}  ·  {link.service.name}  ·  {model}\n"
                           "Drag to select a region. Check for secrets before sending.\n"
                           "Only this question and selection go to the model. Answers stay in chat.")
        self.info.setTextFormat(Qt.PlainText)
        layout.addWidget(self.info)
        self.crop = Crop(image)
        layout.addWidget(self.crop, 0, Qt.AlignCenter)
        self.words = QPlainTextEdit()
        self.words.hide()
        layout.addWidget(self.words)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.send = self.buttons.addButton("Send image", QDialogButtonBox.AcceptRole)
        self.send.setEnabled(visual(link, model))
        if not self.send.isEnabled():
            layout.addWidget(QLabel("Image support unknown. Use Windows OCR for text only."))
        self.ocr = self.buttons.addButton("Read text locally", QDialogButtonBox.ActionRole)
        self.ocr.clicked.connect(self.read)
        self.buttons.rejected.connect(self.reject)
        self.send.clicked.connect(self.confirm)
        for button in self.buttons.buttons():
            button.setAutoDefault(False)
        layout.addWidget(self.buttons)
        self.reader.done.connect(self.show_words)
        self.reader.failed.connect(self.failed)
        self.finished.connect(lambda _: self.reader.stop())
        QTimer.singleShot(90000, self, self.reject)

    def read(self):
        image = self.crop.selection()
        if image is not None:
            self.send.setEnabled(False)
            self.ocr.setEnabled(False)
            self.crop.setDisabled(True)
            self.ocr.setText("Reading…")
            self.reader.read(image)

    def failed(self, reason):
        self.ocr.setText("OCR unavailable")
        self.ocr.setToolTip(reason)

    def show_words(self, text):
        self.crop.hide()
        self.ocr.hide()
        self.words.show()
        self.words.setPlainText(text[:10000])
        self.send.setText("Send edited text only")
        self.send.setEnabled(True)

    def confirm(self):
        if self.words.isVisible():
            words = self.words.toPlainText().strip()
            if not words or len(words) > 10000 or classify(words) != ORDINARY:
                self.send.setText("Remove sensitive or excess text first")
                return
            self.result_data = (None, words)
        else:
            image = self.crop.selection()
            if image is None:
                self.send.setText("Select a larger region")
                return
            self.result_data = (image, "")
        self.accept()


def sources():
    visible = windows_in_front()
    if visible:
        yield "Front window · " + visible[0][1], visible[0], QGuiApplication.primaryScreen()
    for i, screen in enumerate(QGuiApplication.screens(), 1):
        yield f"Display {i} · {screen.name()}", None, screen

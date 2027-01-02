"""Reviewed screen sharing. No clipboard, screenshot files or background capture.

A picture is taken only when the person asks: once from the review dialog, or, after they opted in
there, again from the same window when they send a follow-up question (class Watch).
"""
import ctypes as c
import time
from ctypes import wintypes as w

from PySide6.QtCore import Qt, QRect, QBuffer, QIODevice, QTimer
from PySide6.QtGui import QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QLabel, QVBoxLayout, QDialogButtonBox,
                               QRubberBand, QPlainTextEdit, QComboBox)

import windows
from services.keshav_vision import sees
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


WATCH_LIFETIME = 300        # seconds a window may be looked at again


def title_of(handle):
    if not windows.WINDOWS:
        return ""
    words = c.create_unicode_buffer(512)
    windows.user.GetWindowTextW(w.HWND(handle), words, 512)
    return words.value


class BitmapHeader(c.Structure):
    _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG), ("planes", w.WORD), ("bits", w.WORD),
                ("compression", w.DWORD), ("image_size", w.DWORD), ("x", w.LONG), ("y", w.LONG),
                ("used", w.DWORD), ("important", w.DWORD)]


def grab_window(handle):
    """Copy the screen where a window is. Reading the window itself gives black pictures for
    browsers and other programs that draw with the graphics card, and DWM's frame is the right
    rectangle on every monitor and scale. @return a QImage, null when it cannot be read."""
    box = w.RECT()
    # DWMWA_EXTENDED_FRAME_BOUNDS, in physical pixels.
    if c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(handle), 9, c.byref(box), c.sizeof(box)):
        return QImage()
    width, height = box.right - box.left, box.bottom - box.top
    if not (0 < width <= 16384 and 0 < height <= 16384):
        return QImage()
    user, gdi = c.WinDLL("user32"), c.WinDLL("gdi32")
    user.GetDC.restype, user.GetDC.argtypes = w.HDC, [w.HWND]
    user.ReleaseDC.argtypes = [w.HWND, w.HDC]
    gdi.CreateCompatibleDC.restype, gdi.CreateCompatibleDC.argtypes = w.HDC, [w.HDC]
    gdi.CreateCompatibleBitmap.restype = w.HBITMAP
    gdi.CreateCompatibleBitmap.argtypes = [w.HDC, c.c_int, c.c_int]
    gdi.SelectObject.restype, gdi.SelectObject.argtypes = w.HGDIOBJ, [w.HDC, w.HGDIOBJ]
    gdi.BitBlt.argtypes = [w.HDC, c.c_int, c.c_int, c.c_int, c.c_int, w.HDC, c.c_int, c.c_int, w.DWORD]
    gdi.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, c.c_void_p, c.c_void_p, w.UINT]
    gdi.DeleteObject.argtypes, gdi.DeleteDC.argtypes = [w.HGDIOBJ], [w.HDC]
    screen = user.GetDC(None)
    memory = gdi.CreateCompatibleDC(screen)
    bitmap = gdi.CreateCompatibleBitmap(screen, width, height)
    try:
        old = gdi.SelectObject(memory, bitmap)
        copied = gdi.BitBlt(memory, 0, 0, width, height, screen, box.left, box.top, 0x00CC0020 | 0x40000000)
        gdi.SelectObject(memory, old)
        header = BitmapHeader(size=c.sizeof(BitmapHeader), width=width, height=-height, planes=1, bits=32)
        pixels = c.create_string_buffer(width * height * 4)
        if not copied or not gdi.GetDIBits(screen, bitmap, 0, height, pixels, c.byref(header), 0):
            return QImage()
        return QImage(pixels, width, height, width * 4, QImage.Format_RGB32).copy()
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, screen)


def grab(target, display):
    """@return the picture of a window, or of a whole display when there is no target."""
    if target and windows.WINDOWS:
        c.windll.dwmapi.DwmFlush()          # Let the notch leave the composed picture first.
        return grab_window(target[0])
    return display.grabWindow(target[0] if target else 0).toImage()


def cut(image, fraction):
    """@param fraction (x, y, width, height) from 0 to 1, or None for all of it."""
    if not fraction:
        return image
    x, y, width, height = fraction
    return image.copy(int(x * image.width()), int(y * image.height()),
                      max(1, int(width * image.width())), max(1, int(height * image.height())))


class Watch:
    """Permission to look at one window again, for the follow-up questions of one chat.

    It takes no picture by itself: look() is called only when a question is sent. It refuses when
    the window is not in front, shows something else than was approved (its title changed), an
    excluded program is on screen, the PC is locked or the time is over.
    """

    def __init__(self, target, title, fraction, scope, chat, now=None):
        self.target, self.title, self.fraction = target, title, fraction
        self.scope, self.chat = scope, chat
        self.until = (time.monotonic() if now is None else now) + WATCH_LIFETIME

    @property
    def app(self):
        return self.target[1].removesuffix(".exe")

    def left(self, now=None):
        return max(0, int(self.until - (time.monotonic() if now is None else now)))

    def why_not(self, blocked, now=None):
        """@return "" when a look is allowed now, else the reason."""
        if not self.left(now):
            return "the time is over"
        if windows.locked():
            return "the PC is locked"
        if not safe(None, blocked):
            return "an excluded or unknown window is open"
        if not safe(self.target, blocked):
            return "that window is not in front"
        if title_of(self.target[0]) != self.title:
            return "the window now shows something else"
        return ""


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
    def __init__(self, parent, image, link, model, local, vision=None, window=False):
        """@param vision whether the model takes pictures, or None to find out from its name.
        @param window the picture shows one window, which may then be looked at again."""
        super().__init__(parent)
        vision = sees(link, model)[0] if vision is None else vision
        self.setWindowTitle("Review this snapshot")
        self.reader = Reader(self)
        layout = QVBoxLayout(self)
        destination = "Local" if local else "Cloud"
        self.info = QLabel(f"{destination}  ·  {link.service.name}  ·  {model}\n"
                           "Drag to select a region. Check for secrets before sending.\n"
                           "This question and selection go to the model. Answers stay in chat.")
        self.info.setTextFormat(Qt.PlainText)
        layout.addWidget(self.info)
        self.crop = Crop(image)
        layout.addWidget(self.crop, 0, Qt.AlignCenter)
        self.words = QPlainTextEdit()
        self.words.hide()
        layout.addWidget(self.words)
        self.after = QComboBox()
        self.after.setAccessibleName("Follow-up questions")
        self.after.addItem("Follow-ups: do not keep this", "once")
        self.after.addItem("Follow-ups: keep this snapshot for 5 minutes", "keep")
        if window and vision and local and link.kind in ("lmstudio", "ollama"):
            self.after.addItem(f"Follow-ups: look at this window again when I ask, for 5 minutes ({destination})",
                               "watch")
        layout.addWidget(self.after)
        self.fraction = None
        self.buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.send = self.buttons.addButton("Send image", QDialogButtonBox.AcceptRole)
        self.send.setEnabled(vision)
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
            if not self.crop.band.isHidden():
                box = self.crop.band.geometry()
                self.fraction = (box.x() / self.crop.width(), box.y() / self.crop.height(),
                                 box.width() / self.crop.width(), box.height() / self.crop.height())
            self.result_data = (image, "")
        self.accept()


def sources():
    visible = windows_in_front()
    if visible:
        yield "Front window · " + visible[0][1], visible[0], QGuiApplication.primaryScreen()
    for i, screen in enumerate(QGuiApplication.screens(), 1):
        yield f"Display {i} · {screen.name()}", None, screen

"""Windows-only shortcuts and opt-in capture exclusions."""
import ctypes as c
from ctypes import wintypes as w
import sys
from pathlib import PureWindowsPath
from PySide6.QtCore import QAbstractNativeEventFilter, QTimer

WINDOWS = sys.platform == 'win32'
if WINDOWS:
    user = c.windll.user32
    kernel = c.windll.kernel32
    user.GetForegroundWindow.restype = user.GetClipboardOwner.restype = w.HWND
    kernel.OpenProcess.restype = w.HANDLE


def executable(hwnd):
    if not hwnd:
        return ''
    pid = w.DWORD()
    user.GetWindowThreadProcessId(w.HWND(hwnd), c.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ''
    try:
        size = w.DWORD(1024)
        buffer = c.create_unicode_buffer(size.value)
        kernel.QueryFullProcessImageNameW(w.HANDLE(handle), 0, buffer, c.byref(size))
        return PureWindowsPath(buffer.value).name.casefold()
    finally:
        kernel.CloseHandle(w.HANDLE(handle))


def excluded(names):
    if not WINDOWS:
        return False
    return any(executable(hwnd) in names for hwnd in
               (user.GetClipboardOwner(), user.GetForegroundWindow()))


class PasteKey(QAbstractNativeEventFilter):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.active = False

    def register_open(self):
        from PySide6.QtWidgets import QApplication
        if WINDOWS and QApplication.platformName() == "windows":
            if not user.RegisterHotKey(None, 1802, 0x4003, 0x20):
                self.panel.status.setText("Ctrl+Alt+Space unavailable • another app may use it")
                return
            QApplication.instance().aboutToQuit.connect(lambda: user.UnregisterHotKey(None, 1802))

    def enable(self, on):
        if not WINDOWS:
            return False
        if self.active:
            user.UnregisterHotKey(None, 1801)
        self.active = bool(on and user.RegisterHotKey(None, 1801, 0x4003, 0x77))
        return self.active

    def nativeEventFilter(self, kind, message):
        if WINDOWS and bytes(kind).startswith(b'windows'):
            msg = w.MSG.from_address(int(message))
            if msg.message == 0x312 and msg.wParam == 1802:
                self.panel.open_panel()
                return True, 0
            if self.active and msg.message == 0x312 and msg.wParam == 1801:
                target = user.GetForegroundWindow()
                self.send(target, 30)
                return True, 0
        return False, 0

    def send(self, target, retries):
        panel = self.panel
        if not self.active or panel.isVisible() or not target or not panel.history.queue:
            return
        if target != user.GetForegroundWindow() or executable(target) in panel.blocked():
            return
        if any(user.GetAsyncKeyState(k) & 0x8000 for k in [16, 17, 18, 91, 92, 119]):
            if retries:
                QTimer.singleShot(30, lambda: self.send(target, retries-1))
            return
        if panel.advance() and target == user.GetForegroundWindow():
            for key, flags in [(17, 0), (86, 0), (86, 2), (17, 2)]:
                user.keybd_event(key, 0, flags, 0)

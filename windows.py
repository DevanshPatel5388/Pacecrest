"""Windows-only shortcuts and opt-in capture exclusions."""
import ctypes as c
from ctypes import wintypes as w
import os
import sys
from functools import lru_cache
from pathlib import PureWindowsPath
from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from services.shortcuts import ACTIONS, parse

WINDOWS = sys.platform == 'win32'
if WINDOWS:
    user = c.windll.user32
    kernel = c.windll.kernel32
    user.GetForegroundWindow.restype = user.GetClipboardOwner.restype = w.HWND
    kernel.OpenProcess.restype = w.HANDLE
    user.FindWindowExW.restype = w.HWND


def executable(hwnd):
    return PureWindowsPath(path_of(hwnd)).name.casefold() if hwnd else ''


def is_own(hwnd):
    """Tell if a window belongs to Pacecrest."""
    pid = w.DWORD()
    user.GetWindowThreadProcessId(w.HWND(hwnd), c.byref(pid))
    return pid.value == kernel.GetCurrentProcessId()


def scale_of(hwnd):
    """Display scaling of a window: 1.0 is 100%."""
    return (user.GetDpiForWindow(w.HWND(hwnd)) or 96) / 96


def zoom():
    """How much larger than usual the person wants Pacecrest."""
    return float(os.environ.get("QT_SCALE_FACTOR") or 1)


def path_of(hwnd):
    """Full path of the program that owns a window."""
    pid = w.DWORD()
    user.GetWindowThreadProcessId(w.HWND(hwnd), c.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ''
    try:
        size = w.DWORD(1024)
        buffer = c.create_unicode_buffer(size.value)
        kernel.QueryFullProcessImageNameW(w.HANDLE(handle), 0, buffer, c.byref(size))
        return buffer.value
    finally:
        kernel.CloseHandle(w.HANDLE(handle))


@lru_cache(maxsize=256)
def title_of(path):
    """The name a program gives itself, such as Google Chrome, or its file name."""
    plain = PureWindowsPath(path).stem
    info = c.windll.version
    size = info.GetFileVersionInfoSizeW(path, None)
    if not size:
        return plain
    data = c.create_string_buffer(size)
    if not info.GetFileVersionInfoW(path, 0, size, data):
        return plain
    at, length = c.c_void_p(), w.UINT()
    if not info.VerQueryValueW(data, "\\VarFileInfo\\Translation", c.byref(at), c.byref(length)) or length.value < 4:
        return plain
    language, page = c.cast(at, c.POINTER(w.WORD))[0:2]
    key = f"\\StringFileInfo\\{language:04x}{page:04x}\\FileDescription"
    if not info.VerQueryValueW(data, key, c.byref(at), c.byref(length)) or not length.value:
        return plain
    return c.wstring_at(at).strip()[:60] or plain


def program(hwnd):
    """@return (lower case file name, name for people) of the program behind a window."""
    path = path_of(hwnd)
    if path.casefold().endswith("applicationframehost.exe"):  # Store apps live in a shared frame.
        inner = user.FindWindowExW(w.HWND(hwnd), None, "Windows.UI.Core.CoreWindow", None)
        path = path_of(inner) if inner else path
    return (PureWindowsPath(path).name.casefold(), title_of(path)) if path else ('', '')


def has_protocol(scheme):
    """Tell if a program, installed from the web or the Store, opens links of this kind."""
    if not WINDOWS:
        return False
    size = w.DWORD(260)
    name = c.create_unicode_buffer(size.value)
    # ASSOCF_IS_PROTOCOL, ASSOCSTR_FRIENDLYAPPNAME
    return c.windll.shlwapi.AssocQueryStringW(0x1000, 4, scheme, None, name, c.byref(size)) == 0


def keep_clipboard():
    """Hand what was copied over to Windows, so it can still be pasted after Pacecrest has closed."""
    if WINDOWS:
        c.windll.ole32.OleFlushClipboard()


def window_titles():
    """Titles of the visible windows."""
    if not WINDOWS:
        return []
    found = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(hwnd, _):
        size = user.GetWindowTextLengthW(w.HWND(hwnd))
        if size and user.IsWindowVisible(w.HWND(hwnd)):
            text = c.create_unicode_buffer(size + 1)
            user.GetWindowTextW(w.HWND(hwnd), text, size + 1)
            found.append(text.value)
        return True
    user.EnumWindows(look, 0)
    return found


def press_play(program_name):
    """Send the play key to one program only, so no other player reacts.

    @param program_name file name in lower case, such as spotify.exe.
    @return True when a window of the program received it.
    """
    if not WINDOWS:
        return False
    found = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(hwnd, _):
        if (user.IsWindowVisible(w.HWND(hwnd)) and user.GetWindowTextLengthW(w.HWND(hwnd))
                and executable(hwnd) == program_name):
            found.append(hwnd)
            return False
        return True
    user.EnumWindows(look, 0)
    if found:  # WM_APPCOMMAND, APPCOMMAND_MEDIA_PLAY_PAUSE
        user.PostMessageW(w.HWND(found[0]), 0x0319, w.WPARAM(found[0]), w.LPARAM(14 << 16))
    return bool(found)


def open_programs():
    """@return [file name, name] of every program with a window on the taskbar."""
    if not WINDOWS:
        return []
    found = {}

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(hwnd, _):
        hidden = w.DWORD()
        c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(hwnd), 14, c.byref(hidden), 4)
        if (user.IsWindowVisible(w.HWND(hwnd)) and not hidden.value and user.GetWindowTextLengthW(w.HWND(hwnd))
                and not user.GetWindowLongW(w.HWND(hwnd), -20) & 0x80 and not is_own(hwnd)):
            exe, name = program(hwnd)
            if exe:
                found[exe] = name
        return True

    user.EnumWindows(look, 0)
    return [[exe, name] for exe, name in found.items()]


def put_over(hwnd, box):
    """Place a window above the others, in real pixels, without giving it the keyboard."""
    left, top, right, bottom = box
    user.SetWindowPos(w.HWND(hwnd), w.HWND(-1), left, top, right - left, bottom - top, 0x10)


def minimize(hwnd):
    if WINDOWS:
        user.ShowWindow(w.HWND(hwnd), 6)


def excluded(names):
    if not WINDOWS:
        return False
    return any(executable(hwnd) in names for hwnd in
               (user.GetClipboardOwner(), user.GetForegroundWindow()))


def foreground():
    """Return the window the person is working in."""
    return user.GetForegroundWindow() if WINDOWS else None


def give_back(hwnd):
    """Return the keyboard to the window that had it before Pacecrest opened."""
    if WINDOWS and hwnd and user.IsWindow(w.HWND(hwnd)):
        user.SetForegroundWindow(w.HWND(hwnd))


def accept_focus(hwnd, on):
    """Let clicks activate a window, or keep the person's current window active."""
    if not WINDOWS:
        return
    set_style(hwnd, 0x08000000, not on)  # WS_EX_NOACTIVATE


def hide_from_capture(hwnd, on):
    """Leave a window out of screen pictures. Needs Windows 10 2004. @return success."""
    if not WINDOWS or sys.getwindowsversion().build < 19041:
        return False
    return bool(user.SetWindowDisplayAffinity(w.HWND(hwnd), 0x11 if on else 0))


def set_style(hwnd, flag, on):
    """Switch one extended window style. @return True if it changed."""
    read, write = user.GetWindowLongPtrW, user.SetWindowLongPtrW
    read.restype = write.restype = c.c_ssize_t
    read.argtypes = [w.HWND, c.c_int]
    write.argtypes = [w.HWND, c.c_int, c.c_ssize_t]
    style = read(hwnd, -20)
    fresh = style | flag if on else style & ~flag
    if fresh != style:
        write(hwnd, -20, fresh)
    return fresh != style


def pass_clicks(hwnd, on):
    """Let every click fall through a window to whatever is below it."""
    if WINDOWS:
        set_style(hwnd, 0x20, on)  # WS_EX_TRANSPARENT


def class_of(hwnd):
    name = c.create_unicode_buffer(64)
    user.GetClassNameW(w.HWND(hwnd), name, 64)
    return name.value


SHELL = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")


def frame_of(hwnd):
    """Visible bounds in real pixels, without the invisible resize border."""
    box = w.RECT()
    if c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(hwnd), 9, c.byref(box), c.sizeof(box)):
        user.GetWindowRect(w.HWND(hwnd), c.byref(box))
    return box


def window_under(hwnd, width, height):
    """Tell if another program's window reaches under the top centre of a window.

    @param width, height size of the area to keep clear, in real pixels.
    @return the handle of that window, or 0.
    """
    if not WINDOWS:
        return 0
    own = w.RECT()
    user.GetWindowRect(w.HWND(hwnd), c.byref(own))
    middle = (own.left + own.right) // 2
    left, right, top, bottom = middle - width // 2, middle + width // 2, own.top, own.top + height
    found = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(other, _):
        if not user.IsWindowVisible(w.HWND(other)) or user.IsIconic(w.HWND(other)):
            return True
        pid = w.DWORD()
        user.GetWindowThreadProcessId(w.HWND(other), c.byref(pid))
        style = user.GetWindowLongW(w.HWND(other), -20)
        # Pacecrest itself, tool windows and click-through overlays do not count.
        if pid.value == kernel.GetCurrentProcessId() or style & (0x80 | 0x20 | 0x08000000):
            return True
        hidden = w.DWORD()
        c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(other), 14, c.byref(hidden), 4)
        if hidden.value or class_of(other) in SHELL:
            return True
        box = frame_of(other)
        if box.left < right and box.right > left and box.top < bottom and box.bottom > top:
            found.append(other)
            return False
        return True

    user.EnumWindows(look, 0)
    return found[0] if found else 0


def moving_window():
    """Tell if the person is dragging or resizing a window right now."""
    if not WINDOWS:
        return False

    class Info(c.Structure):
        _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("windows", w.HWND * 6), ("caret", w.RECT)]
    info = Info(size=c.sizeof(Info))
    thread = user.GetWindowThreadProcessId(w.HWND(user.GetForegroundWindow()), None)
    return bool(user.GetGUIThreadInfo(thread, c.byref(info)) and info.flags & 2)


def clipboard_sequence():
    """A number that Windows raises at every change of the clipboard."""
    return user.GetClipboardSequenceNumber() if WINDOWS else 0


def empty_clipboard(sequence):
    """Empty the clipboard, but only while it still holds what was there at this sequence number.

    The number is checked while the clipboard is open, so nothing newer can arrive in between.
    @return False when something else was copied or another program holds the clipboard.
    """
    if not WINDOWS or not user.OpenClipboard(None):
        return False
    try:
        return user.GetClipboardSequenceNumber() == sequence and bool(user.EmptyClipboard())
    finally:
        user.CloseClipboard()


class SessionWatch(QAbstractNativeEventFilter):
    """Calls back when the person leaves: lock, sleep, sign-out or another user."""
    LEFT = {2, 4, 6, 7}         # console or remote disconnect, logoff, lock

    def __init__(self, left):
        super().__init__()
        self.left = left

    def start(self, hwnd):
        if WINDOWS:
            c.windll.wtsapi32.WTSRegisterSessionNotification(w.HWND(hwnd), 0)

    def nativeEventFilter(self, kind, message):
        if WINDOWS and bytes(kind).startswith(b'windows'):
            msg = w.MSG.from_address(int(message))
            # WM_WTSSESSION_CHANGE, WM_POWERBROADCAST with suspend, WM_ENDSESSION
            if (msg.message == 0x2B1 and msg.wParam in self.LEFT or msg.message == 0x218 and msg.wParam == 4
                    or msg.message == 0x16 and msg.wParam):
                self.left()
        return False, 0


def locked():
    """Tell if the Windows session is locked."""
    if not WINDOWS:
        return False
    data, size = c.c_void_p(), w.DWORD()
    wts = c.windll.wtsapi32
    if not wts.WTSQuerySessionInformationW(None, w.DWORD(0xFFFFFFFF), 25, c.byref(data), c.byref(size)):
        return False
    try:  # WTSINFOEXW: level, padding, session id, connection state, lock flag
        return size.value >= 20 and c.cast(data, c.POINTER(c.c_long))[4] == 0
    finally:
        wts.WTSFreeMemory(data)


def rest_on_desktop(hwnd):
    """Keep a window on the desktop: behind programs, yet visible after Show desktop.

    @return "raised", "lowered" or "" when nothing had to change.
    """
    if not WINDOWS:
        return ""
    own = w.RECT()
    user.GetWindowRect(w.HWND(hwnd), c.byref(own))
    user.WindowFromPoint.restype = user.GetAncestor.restype = w.HWND
    front = user.GetForegroundWindow()
    topmost = bool(user.GetWindowLongW(w.HWND(hwnd), -20) & 0x8)
    middle = w.POINT((own.left + own.right) // 2, (own.top + own.bottom) // 2)
    over = user.GetAncestor(w.HWND(user.WindowFromPoint(middle)), 2)
    keep = 0x1 | 0x2 | 0x10  # same size, same place, no focus
    if not topmost and over and class_of(over) in ("Progman", "WorkerW"):
        user.SetWindowPos(w.HWND(hwnd), w.HWND(-1), 0, 0, 0, 0, keep)
        return "raised"
    if topmost and front and class_of(front) not in SHELL:
        user.SetWindowPos(w.HWND(hwnd), w.HWND(-2), 0, 0, 0, 0, keep)
        user.SetWindowPos(w.HWND(hwnd), w.HWND(1), 0, 0, 0, 0, keep)
        return "lowered"
    return ""


def send_to_back(hwnd):
    if WINDOWS:
        user.SetWindowPos(w.HWND(hwnd), w.HWND(1), 0, 0, 0, 0, 0x13)


def wallpaper():
    """@return (path, fit, colour, stamp) of the desktop picture. The stamp changes with it."""
    if not WINDOWS:
        return "", "10", (0, 0, 0), 0
    import os
    import winreg
    path = c.create_unicode_buffer(520)
    user.SystemParametersInfoW(0x73, 520, path, 0)
    fit, colour = "10", (0, 0, 0)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
            fit = winreg.QueryValueEx(key, "WallpaperStyle")[0]
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Colors") as key:
            colour = tuple(int(part) for part in winreg.QueryValueEx(key, "Background")[0].split())
    except (OSError, ValueError):
        pass
    copy = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Themes\TranscodedWallpaper")
    file = (path.value if os.path.exists(path.value) else copy) if path.value else ""
    try:
        stamp = os.stat(file).st_mtime if file else 0
    except OSError:
        file, stamp = "", 0
    return file, str(fit), colour, stamp


class Hotkeys(QAbstractNativeEventFilter):
    """The shortcuts that work in every program."""
    FIRST = 1801

    def __init__(self, panel, acts):
        """@param acts {name in services.shortcuts.ACTIONS: function}. "paste" is handled here."""
        super().__init__()
        self.panel = panel
        self.acts = acts
        self.names = list(ACTIONS)
        self.keys = {}          # name: text of the keys, also when another program holds them
        self.held = set()       # names that Windows gave us
        self.paused = False

    @property
    def works(self):
        from PySide6.QtWidgets import QApplication
        return WINDOWS and QApplication.platformName() == "windows"

    def use(self, name, text):
        """Choose the keys of an action. @return False when another program holds them."""
        self.drop(name)
        self.keys[name] = text
        return self.take(name)

    def take(self, name):
        found = parse(self.keys.get(name, ""))
        if not found or not self.works or self.paused:
            return True
        if not user.RegisterHotKey(None, self.FIRST + self.names.index(name), found[0] | 0x4000, found[1]):
            return False
        self.held.add(name)
        return True

    def drop(self, name):
        if name in self.held:
            user.UnregisterHotKey(None, self.FIRST + self.names.index(name))
            self.held.discard(name)

    def pause(self, on):
        """Let go of every shortcut while the person presses new ones."""
        self.paused = on
        for name in self.names:
            self.drop(name) if on else self.take(name)

    def stop(self):
        for name in self.names:
            self.drop(name)

    def nativeEventFilter(self, kind, message):
        if WINDOWS and bytes(kind).startswith(b'windows'):
            msg = w.MSG.from_address(int(message))
            if msg.message == 0x312 and 0 <= msg.wParam - self.FIRST < len(self.names):
                name = self.names[msg.wParam - self.FIRST]
                if name == "paste":
                    self.send(user.GetForegroundWindow(), 30)
                else:
                    self.acts[name]()
                return True, 0
        return False, 0

    def send(self, target, retries):
        panel = self.panel
        if "paste" not in self.held or panel.is_open or not target or not panel.history.queue:
            return
        if target != user.GetForegroundWindow() or executable(target) in panel.blocked():
            return
        if any(user.GetAsyncKeyState(k) & 0x8000 for k in [16, 17, 18, 91, 92, parse(self.keys["paste"])[1]]):
            if retries:
                QTimer.singleShot(30, lambda: self.send(target, retries-1))
            return
        if panel.advance() and target == user.GetForegroundWindow():
            for key, flags in [(17, 0), (86, 0), (86, 2), (17, 2)]:
                user.keybd_event(key, 0, flags, 0)

"""Looks at windows and places them. Every Windows call of Smart Workspaces is here.

Boxes are (x, y, width, height) in real pixels. Saved boxes are parts of a display's work area,
so they still fit after a change of resolution, scaling or orientation.
"""
import ctypes as c
import os
import subprocess
from ctypes import wintypes as w
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

import windows
from services.focus import SYSTEM
from services.workspaces import App, program_problem


@dataclass(frozen=True)
class Monitor:
    name: str
    area: tuple                 # all of it
    work: tuple                 # without the taskbar
    primary: bool = False


@dataclass(frozen=True)
class Window:
    hwnd: int
    target: str                 # program path, or "app:<id>"
    name: str
    box: tuple
    state: str = "normal"

    @property
    def exe(self):
        return App(self.target, self.name).exe


def home_of(box, monitors):
    """The display that shows most of a box."""
    def shared(m):
        x, y, wide, tall = m.area
        return (max(0, min(box[0] + box[2], x + wide) - max(box[0], x))
                * max(0, min(box[1] + box[3], y + tall) - max(box[1], y)))
    best = max(monitors, key=shared)
    return best if shared(best) else next((m for m in monitors if m.primary), monitors[0])


def normalize(window, monitors):
    """@return the App that puts this window back where it is."""
    home = home_of(window.box, monitors)
    x, y, wide, tall = home.work
    box = [(window.box[0] - x) / wide, (window.box[1] - y) / tall, window.box[2] / wide, window.box[3] / tall]
    return App(window.target, window.name, [round(n, 4) for n in box], window.state, home.name,
               monitors.index(home))


def target_box(app, monitors):
    """Where a saved window goes now. It always ends up fully visible."""
    home = next((m for m in monitors if m.name == app.monitor), None)
    if not home:
        home = (monitors[app.index] if 0 <= app.index < len(monitors)
                else next((m for m in monitors if m.primary), monitors[0]))
    x, y, wide, tall = home.work
    width = min(wide, max(200, round(app.box[2] * wide)))
    height = min(tall, max(120, round(app.box[3] * tall)))
    left = min(x + wide - width, max(x, x + round(app.box[0] * wide)))
    top = min(y + tall - height, max(y, y + round(app.box[1] * tall)))
    return left, top, width, height


def arrange(apps, layout):
    """Give the apps the boxes of a ready-made layout."""
    count = len(apps)
    if layout in ("Side by side", "Grid") and count:
        columns = count if layout == "Side by side" else max(1, round(count ** .5 + .49))
        lines = -(-count // columns)
        for at, app in enumerate(apps):
            app.box = [round((at % columns) / columns, 4), round((at // columns) / lines, 4),
                       round(1 / columns, 4), round(1 / lines, 4)]
            app.state = "normal"
    return apps


class Desk:
    """This PC. Tests put another object in its place."""

    def locked(self):
        return windows.locked()

    def monitors(self):
        if not windows.WINDOWS:
            return []

        class Info(c.Structure):
            _fields_ = [("size", w.DWORD), ("area", w.RECT), ("work", w.RECT), ("flags", w.DWORD),
                        ("name", w.WCHAR * 32)]
        found = []
        kind = c.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, c.POINTER(w.RECT), w.LPARAM)
        user = windows.user
        user.GetMonitorInfoW.argtypes = [w.HANDLE, c.c_void_p]

        def look(handle, *_):
            info = Info(size=c.sizeof(Info))
            if user.GetMonitorInfoW(handle, c.byref(info)):
                def box(r):
                    return r.left, r.top, r.right - r.left, r.bottom - r.top
                found.append(Monitor(info.name, box(info.area), box(info.work), bool(info.flags & 1)))
            return True

        user.EnumDisplayMonitors(None, None, kind(look), 0)
        return sorted(found, key=lambda m: (not m.primary, m.area))

    def windows(self, private=()):
        """Visible program windows that may be part of a workspace. No title is read or kept.

        @param private program file names the person never wants looked at.
        """
        if not windows.WINDOWS:
            return []
        user, found = windows.user, []
        hide = {name.casefold() for name in private} | SYSTEM
        mine = elevated(windows.kernel.GetCurrentProcessId())
        screens = self.monitors()

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def look(hwnd, _):
            cloaked = w.DWORD()
            c.windll.dwmapi.DwmGetWindowAttribute(w.HWND(hwnd), 14, c.byref(cloaked), 4)
            if (not user.IsWindowVisible(w.HWND(hwnd)) or cloaked.value or not user.GetWindowTextLengthW(w.HWND(hwnd))
                    or user.GetWindowLongW(w.HWND(hwnd), -20) & 0x80 or windows.is_own(hwnd)
                    or windows.class_of(hwnd) in windows.SHELL):
                return True
            window = self.describe(hwnd, screens, mine)
            if window and PureWindowsPath(window.target).name.casefold() not in hide and window.exe not in hide:
                found.append(window)
            return True

        user.EnumWindows(look, 0)
        return found

    def describe(self, hwnd, screens, mine):
        """@return the Window, or None for one that cannot or may not be handled."""
        pid = w.DWORD()
        windows.user.GetWindowThreadProcessId(w.HWND(hwnd), c.byref(pid))
        exe, name = windows.program(hwnd)
        path = windows.path_of(hwnd)
        if path.casefold().endswith("applicationframehost.exe"):
            windows.user.FindWindowExW.restype = w.HWND
            inner = windows.user.FindWindowExW(w.HWND(hwnd), None, "Windows.UI.Core.CoreWindow", None)
            if not inner:
                return None
            windows.user.GetWindowThreadProcessId(w.HWND(inner), c.byref(pid))
            path = windows.path_of(inner)
        if not path or exe in SYSTEM or (elevated(pid.value) and not mine):
            return None
        store = app_id(pid.value)
        target = f"app:{store}" if store else path
        if program_problem(target):
            return None
        placement = Placement(length=c.sizeof(Placement))
        windows.user.GetWindowPlacement(w.HWND(hwnd), c.byref(placement))
        state = "min" if windows.user.IsIconic(w.HWND(hwnd)) else "max" if placement.show == 3 else "normal"
        rect = w.RECT()
        if state == "min":      # Where it returns to, given relative to the primary work area.
            rect = placement.normal
            shift = next((m for m in screens if m.primary), None)
            if shift:
                rect = w.RECT(rect.left + shift.work[0] - shift.area[0], rect.top + shift.work[1] - shift.area[1],
                              rect.right + shift.work[0] - shift.area[0], rect.bottom + shift.work[1] - shift.area[1])
        else:
            windows.user.GetWindowRect(w.HWND(hwnd), c.byref(rect))
        box = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
        if state == "normal" and any(box == m.area for m in screens):
            return None         # Full screen apps are left alone.
        return Window(int(hwnd), target, name or PureWindowsPath(path).stem, box, state)

    def place(self, hwnd, box, state):
        """Move one window. @return True when it is where it should be."""
        user, handle = windows.user, w.HWND(hwnd)
        placement = Placement(length=c.sizeof(Placement))
        if not user.GetWindowPlacement(handle, c.byref(placement)):
            return False
        placement.show, placement.flags = 4, 0          # Show without taking the keyboard.
        user.SetWindowPlacement(handle, c.byref(placement))
        user.SetWindowPos.argtypes = [w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT]
        for _ in range(2):      # A move to a display with other scaling resizes the window once.
            if not user.SetWindowPos(handle, None, *box, 0x14):
                return False
        rect = w.RECT()
        user.GetWindowRect(handle, c.byref(rect))
        close = abs(rect.left - box[0]) <= 40 and abs(rect.top - box[1]) <= 40
        if state == "max":
            user.ShowWindow(handle, 3)
        elif state == "min":
            user.ShowWindow(handle, 7)
        return close

    def launch(self, app):
        """Start a program. No arguments, no shell, no request for more rights."""
        if problem := program_problem(app.target):
            raise OSError(problem)
        if app.target.startswith("app:"):
            os.startfile("shell:AppsFolder\\" + app.target[4:])
            return
        if not Path(app.target).is_file():
            raise FileNotFoundError(app.target)
        plain = {k: v for k, v in os.environ.items() if not k.startswith(("QT_", "_PYI", "_MEI"))}
        subprocess.Popen([app.target], cwd=str(Path(app.target).parent), env=plain, close_fds=True)

    def open_file(self, path):
        os.startfile(path)


class Placement(c.Structure):
    _fields_ = [("length", w.UINT), ("flags", w.UINT), ("show", w.UINT), ("min", w.POINT), ("max", w.POINT),
                ("normal", w.RECT)]


def process(pid):
    windows.kernel.OpenProcess.restype = w.HANDLE
    return windows.kernel.OpenProcess(0x1000, False, pid)


def elevated(pid):
    """@return True when a program runs with more rights, or will not say."""
    handle = process(pid)
    if not handle:
        return True
    token = w.HANDLE()
    advapi = c.windll.advapi32
    advapi.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)]
    try:
        if not advapi.OpenProcessToken(handle, 0x8, c.byref(token)):
            return True
        value, size = w.DWORD(), w.DWORD()
        advapi.GetTokenInformation(token, 20, c.byref(value), 4, c.byref(size))
        windows.kernel.CloseHandle(token)
        return bool(value.value)
    finally:
        windows.kernel.CloseHandle(w.HANDLE(handle))


def app_id(pid):
    """@return the id of a Store app, or ""."""
    handle = process(pid)
    if not handle:
        return ""
    try:
        size = w.UINT(256)
        buffer = c.create_unicode_buffer(size.value)
        call = windows.kernel.GetApplicationUserModelId
        call.argtypes = [w.HANDLE, c.POINTER(w.UINT), w.LPWSTR]
        return "" if call(handle, c.byref(size), buffer) else buffer.value
    finally:
        windows.kernel.CloseHandle(w.HANDLE(handle))

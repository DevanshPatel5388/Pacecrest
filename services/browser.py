"""Reads the program in front and, in a browser, the address in its address bar.

Uses Windows UI Automation, the interface screen readers use. Page contents are never read.
"""
import ctypes as c
from collections import deque
from ctypes import wintypes as w
from dataclasses import dataclass

import windows

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe",
            "chromium.exe", "librewolf.exe", "waterfox.exe", "zen.exe"}
EDIT, COMBO = 50004, 50003
CLOSED = {50030, 50009, 50010, 50011}    # pages and menus: never searched, and large
CONTROL_TYPE, HAS_FOCUS, AUTOMATION_ID, CLASS_NAME, VALUE = 30003, 30008, 30011, 30012, 30045
MOST_NODES = 500    # a browser frame is far smaller than this


@dataclass(frozen=True)
class Front:
    """The window the person is looking at."""
    hwnd: int = 0
    exe: str = ""           # lower case file name, empty for Pacecrest itself
    name: str = ""          # name for people
    address: str = None     # text of the address bar, None when there is none
    typing: bool = False    # the address bar has the keyboard
    box: tuple = (0, 0, 0, 0)   # the part to cover, in real pixels


class GUID(c.Structure):
    _fields_ = [("a", c.c_uint32), ("b", c.c_uint16), ("c", c.c_uint16), ("d", c.c_ubyte * 8)]

    @classmethod
    def of(cls, text):
        import uuid
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class VARIANT(c.Structure):
    _fields_ = [("kind", c.c_ushort), ("pad", c.c_ushort * 3), ("value", c.c_void_p), ("more", c.c_void_p)]


class Part:
    """A COM object that is released together with its Python owner."""

    def __init__(self, address):
        self.address = address

    def call(self, index, kinds=(), *values):
        """Call a method by its place in the interface. @return True on success."""
        table = c.cast(self.address, c.POINTER(c.c_void_p))[0]
        method = c.cast(table, c.POINTER(c.c_void_p))[index]
        return c.WINFUNCTYPE(c.c_long, c.c_void_p, *kinds)(method)(self.address, *values) >= 0

    def part(self, index, kinds=(), *values):
        """Call a method that hands back another object."""
        out = c.c_void_p()
        good = self.call(index, (*kinds, c.POINTER(c.c_void_p)), *values, c.byref(out))
        return Part(out.value) if good and out.value else None

    def read(self, key):
        """@return a property as text, number or truth value, or None."""
        out = VARIANT()
        if not self.call(10, (c.c_int, c.POINTER(VARIANT)), key, c.byref(out)):
            return None
        try:
            if out.kind == 8:
                return c.wstring_at(out.value) if out.value else ""
            if out.kind == 3:
                return (out.value or 0) & 0xffffffff
            return bool((out.value or 0) & 0xffff) if out.kind == 11 else None
        finally:
            c.windll.oleaut32.VariantClear(c.byref(out))

    def box(self):
        out = w.RECT()
        return out if self.call(43, (c.POINTER(w.RECT),), c.byref(out)) else None

    def __del__(self):
        if self.address:
            self.call(2)
            self.address = None


class Reader:
    """Looks at the window in front. Create and use it on one thread."""

    def __init__(self):
        self.root = self.walker = None
        self.bars = {}      # browser window -> its address bar
        c.windll.ole32.CoInitializeEx(None, 0)
        out = c.c_void_p()
        kind, face = (GUID.of(text) for text in ("ff48dba4-60ef-4201-aa87-54103eef594e",
                                                 "30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"))
        if c.windll.ole32.CoCreateInstance(c.byref(kind), None, 1, c.byref(face), c.byref(out)) >= 0:
            self.root = Part(out.value)
            self.walker = self.root.part(14)

    def close(self):
        self.bars.clear()
        self.root = self.walker = None
        c.windll.ole32.CoUninitialize()

    def front(self):
        hwnd = windows.foreground()
        if not hwnd or windows.is_own(hwnd):
            return Front()
        exe, name = windows.program(hwnd)
        frame = windows.frame_of(hwnd)
        top = frame.top + round(32 * windows.scale_of(hwnd))  # Leave the title bar usable.
        address, typing = None, False
        if exe in BROWSERS:
            bar = self.bar(hwnd)
            if bar:
                address, typing, box = bar.read(VALUE), bar.read(HAS_FOCUS), bar.box()
                if address is None:
                    self.bars.pop(hwnd, None)  # The window was rebuilt; look again next time.
                elif box and frame.top < box.bottom < frame.bottom:
                    top = box.bottom + round(8 * windows.scale_of(hwnd))
        return Front(hwnd, exe, name, address, bool(typing), (frame.left, top, frame.right, frame.bottom))

    def bar(self, hwnd):
        if hwnd not in self.bars:
            found = self.find(hwnd) if self.walker else None
            if not found:
                return None
            if len(self.bars) > 20:
                self.bars.clear()
            self.bars[hwnd] = found
        return self.bars[hwnd]

    def find(self, hwnd):
        """Walk the browser's own controls, never into the page, to the address bar."""
        start = self.root.part(6, (w.HWND,), hwnd)
        line, first, seen = deque([start] if start else []), None, 0
        while line and seen < MOST_NODES:
            parent = line.popleft()  # Must stay referenced, or it is released during the call.
            child = self.walker.part(4, (c.c_void_p,), parent.address)
            while child and seen < MOST_NODES:
                seen += 1
                kind = child.read(CONTROL_TYPE)
                if kind in (EDIT, COMBO) and (  # Chromium has a text box, Firefox a combo box.
                        child.read(CLASS_NAME) == "OmniboxViewViews" or child.read(AUTOMATION_ID) == "urlbar-input"):
                    return child
                if kind == EDIT:
                    first = first or child
                elif kind not in CLOSED:
                    line.append(child)
                child = self.walker.part(6, (c.c_void_p,), child.address)
        return first

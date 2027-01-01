"""Asks Windows Hello whether the person at the PC is its owner.

Windows shows its own prompt and keeps the PIN, face or fingerprint. Pacecrest only learns yes or no.
A desktop program has to hand over its window, which the packaged Windows Runtime projection cannot do,
so the two calls are made here (IUserConsentVerifierInterop).
"""
import ctypes as c
import sys
import uuid
from ctypes import wintypes as w

from PySide6.QtCore import QObject, QTimer

WINDOWS = sys.platform == "win32"
CLASS = "Windows.Security.Credentials.UI.UserConsentVerifier"
INTEROP = "39E050C3-4E74-441A-8DC0-B81104DF949C"          # IUserConsentVerifierInterop
STATICS = "AF4F3F91-564C-4DDC-B8B5-973447627C65"          # IUserConsentVerifierStatics
ASK = "fd596ffd-2318-558f-9dbe-d21df43764a5"              # IAsyncOperation<UserConsentVerificationResult>
LOOK = "ddd384f3-d818-5d83-ab4b-32119c28587c"             # IAsyncOperation<UserConsentVerifierAvailability>
INFO = "00000036-0000-0000-C000-000000000046"             # IAsyncInfo

AVAILABLE, NONE, UNSURE = "available", "none", "unsure"
VERIFIED = 0


def guid(text):
    return (c.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def method(thing, slot, *kinds, result=None):
    """@return the function in one slot of a COM object's table. A failed call raises OSError."""
    table = c.cast(thing, c.POINTER(c.POINTER(c.c_void_p)))[0]
    make = c.WINFUNCTYPE(result or c.HRESULT, c.c_void_p, *kinds)(table[slot])
    return lambda *values: make(thing, *values)


def release(thing):
    if thing:
        method(thing, 2, result=c.c_ulong)()


def factory(interface):
    """@return the factory of UserConsentVerifier with this interface."""
    base = c.WinDLL("combase")
    base.RoInitialize(0)        # Already done by Qt: then this only says so.
    name, found = c.c_void_p(), c.c_void_p()
    base.WindowsCreateString.argtypes = [w.LPCWSTR, w.UINT, c.POINTER(c.c_void_p)]
    base.WindowsDeleteString.argtypes = [c.c_void_p]
    base.RoGetActivationFactory.argtypes = [c.c_void_p, c.c_void_p, c.POINTER(c.c_void_p)]
    base.RoGetActivationFactory.restype = base.WindowsCreateString.restype = c.HRESULT
    base.WindowsCreateString(CLASS, len(CLASS), c.byref(name))
    try:
        base.RoGetActivationFactory(name, guid(interface), c.byref(found))
    finally:
        base.WindowsDeleteString(name)
    return found


class Hello(QObject):
    """One question at a time. The answers arrive later; nothing here blocks the window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.operation = None
        self.answer = None
        self.waited = 0
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.poll)

    def available(self, answer):
        """@param answer gets AVAILABLE, NONE (no Windows Hello here) or UNSURE."""
        if not WINDOWS:
            answer(NONE)
            return

        def told(value):
            # 0 available, 1 no device, 2 not set up, 3 turned off by policy, 4 busy
            answer(AVAILABLE if value == 0 else NONE if value in (1, 2, 3) else UNSURE)

        try:
            statics, operation = factory(STATICS), c.c_void_p()
            try:
                method(statics, 6, c.POINTER(c.c_void_p))(c.byref(operation))
            finally:
                release(statics)
        except (OSError, ValueError, AttributeError):
            answer(UNSURE)
            return
        self.follow(operation, told)

    def verify(self, hwnd, message, answer):
        """Show the prompt of Windows Hello. @param answer gets True only after a real success."""
        if not WINDOWS:
            answer(False)
            return
        try:
            interop, operation, text = factory(INTEROP), c.c_void_p(), c.c_void_p()
            base = c.WinDLL("combase")
            base.WindowsCreateString.argtypes = [w.LPCWSTR, w.UINT, c.POINTER(c.c_void_p)]
            base.WindowsDeleteString.argtypes = [c.c_void_p]
            base.WindowsCreateString(message, len(message), c.byref(text))
            try:
                method(interop, 6, w.HWND, c.c_void_p, c.c_void_p, c.POINTER(c.c_void_p))(
                    hwnd, text, guid(ASK), c.byref(operation))
            finally:
                base.WindowsDeleteString(text)
                release(interop)
        except (OSError, ValueError, AttributeError):
            answer(False)
            return
        self.follow(operation, lambda value: answer(value == VERIFIED))

    def follow(self, operation, answer):
        self.cancel()
        self.operation, self.answer, self.waited = operation, answer, 0
        self.timer.start()

    def poll(self):
        self.waited += 1
        value = -1
        try:
            info = c.c_void_p()
            method(self.operation, 0, c.c_void_p, c.POINTER(c.c_void_p))(guid(INFO), c.byref(info))
            try:
                state = c.c_int()
                method(info, 7, c.POINTER(c.c_int))(c.byref(state))
            finally:
                release(info)
            if state.value == 0 and self.waited < 1200:     # Still asking, for at most two minutes.
                return
            if state.value == 1:
                result = c.c_int(-1)
                method(self.operation, 8, c.POINTER(c.c_int))(c.byref(result))
                value = result.value
        except (OSError, ValueError):
            value = -1
        answer = self.answer
        self.drop()
        if answer:
            answer(value)

    def cancel(self):
        """Give up the question that is open. Its answer is never delivered."""
        if self.operation:
            try:
                info = c.c_void_p()
                method(self.operation, 0, c.c_void_p, c.POINTER(c.c_void_p))(guid(INFO), c.byref(info))
                try:
                    method(info, 9)()
                finally:
                    release(info)
            except (OSError, ValueError):
                pass
        self.drop()

    def drop(self):
        self.timer.stop()
        try:
            release(self.operation)
        except (OSError, ValueError):
            pass
        self.operation = self.answer = None

"""What Windows tells about the screen and the power, and the lock keys.

Brightness, battery saver and the charger arrive as power messages that Windows sends to a window of
Pacecrest. The lock keys have no message, so their lights are looked at a few times a second. No
keyboard hook is used, and no typed key is read.
"""
import ctypes as c
import sys
import time
import uuid

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal

BRIGHTNESS = "aded5e82-b909-4619-9949-f5d71dac0bcb"     # of the built-in screen
SAVER = "e00958c0-c213-4ace-ac77-fecced2eeea5"          # battery saver on or off
SOURCE = "5d3e9a59-e9d5-4b00-a6bd-ff34ff516548"         # charger or battery
POWER, RESUMED, SETTING, CHANGED = 0x218, 0x12, 0x8013, 0xA
SETTLE = 3.0        # seconds in which a new brightness comes from Windows itself, not from a person
LOCKS = (("Caps Lock", 0x14), ("Num Lock", 0x90), ("Scroll Lock", 0x91))
EVERY = 250         # ms between two looks at the lock keys


class Guid(c.Structure):
    _fields_ = [("bytes", c.c_ubyte * 16)]

    @classmethod
    def of(cls, text):
        return cls((c.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


class Setting(c.Structure):
    """POWERBROADCAST_SETTING with a number in it."""
    _fields_ = [("which", c.c_ubyte * 16), ("size", c.c_ulong), ("value", c.c_ubyte * 4)]


class Message(c.Structure):
    _fields_ = [("window", c.c_void_p), ("message", c.c_uint), ("wparam", c.c_size_t), ("lparam", c.c_ssize_t)]


def lock_state():
    """@return whether Caps Lock, Num Lock and Scroll Lock are on."""
    if sys.platform != "win32":
        return ()
    user = c.windll.user32
    user.GetKeyState(0)         # Brings the key states of this thread up to date.
    return tuple(bool(user.GetKeyState(code) & 1) for _, code in LOCKS)


class SystemWatch(QObject):
    brightness = Signal(int)        # percent, of the built-in screen
    saver = Signal(bool)
    source = Signal()               # the charger came or went, or the charge moved
    resumed = Signal()
    lock = Signal(str, bool)        # name, on

    def __init__(self, parent=None, locks=lock_state, clock=time.monotonic):
        super().__init__(parent)
        self.read_locks, self.clock = locks, clock
        self.values = {}            # setting: the value Windows told last
        self.quiet_until = 0.0
        self.locks = None
        self.registered = []
        self.filter = None
        self.timer = QTimer(self)
        self.timer.setInterval(EVERY)
        self.timer.timeout.connect(self.look)

    def watch_locks(self, on):
        """Look at the lock keys, or stop looking."""
        if on and not self.timer.isActive():
            self.locks = None           # What changed while nobody looked is not news.
            self.look()
            self.timer.start()
        elif not on:
            self.timer.stop()

    def start(self, window):
        """@param window handle that receives the power messages."""
        if sys.platform != "win32":
            return
        watch = self

        class Filter(QAbstractNativeEventFilter):
            def nativeEventFilter(self, kind, message):
                if kind == b"windows_generic_MSG":
                    sent = Message.from_address(int(message))
                    if sent.message == POWER:
                        watch.take(sent.wparam, sent.lparam)
                return False, 0

        from PySide6.QtCore import QCoreApplication
        self.filter = Filter()
        QCoreApplication.instance().installNativeEventFilter(self.filter)
        register = c.windll.user32.RegisterPowerSettingNotification
        register.restype, register.argtypes = c.c_void_p, [c.c_void_p, c.c_void_p, c.c_ulong]
        for setting in (BRIGHTNESS, SAVER, SOURCE):
            asked = Guid.of(setting)
            handle = register(window, c.byref(asked), 0)
            if handle:
                self.registered.append(handle)

    def take(self, event, data):
        """One power message from Windows."""
        if event == RESUMED:
            self.quiet_until = self.clock() + SETTLE
            self.locks = None
            self.resumed.emit()
        elif event == CHANGED:
            self.source.emit()
        elif event == SETTING and data:
            now = Setting.from_address(data)
            if now.size >= 4:
                self.heard(str(uuid.UUID(bytes_le=bytes(now.which))), int.from_bytes(bytes(now.value), "little"))

    def heard(self, setting, value):
        before, self.values[setting] = self.values.get(setting), value
        if before is None or before == value:       # The first answer is only where things stand.
            return
        if setting == SOURCE:
            self.quiet_until = self.clock() + SETTLE
            self.source.emit()
        elif setting == SAVER:
            self.quiet_until = self.clock() + SETTLE        # It dims the screen by itself.
            self.saver.emit(bool(value))
        elif setting == BRIGHTNESS and value <= 100 and self.clock() >= self.quiet_until:
            self.brightness.emit(value)

    def look(self):
        """Tell which lock keys changed since the last look."""
        now = self.read_locks()
        before, self.locks = self.locks, now
        if before is not None:
            for (name, _), old, new in zip(LOCKS, before, now):
                if old != new:
                    self.lock.emit(name, new)

    def stop(self):
        self.timer.stop()
        if self.filter:
            from PySide6.QtCore import QCoreApplication
            QCoreApplication.instance().removeNativeEventFilter(self.filter)
            self.filter = None
        for handle in self.registered:
            c.windll.user32.UnregisterPowerSettingNotification(c.c_void_p(handle))
        self.registered.clear()

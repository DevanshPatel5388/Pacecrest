"""Hears from Windows when the sound changes: volume, mute, microphone and the output device.

Windows calls Pacecrest, so nothing is asked again and again. The objects that Windows calls are
built here with ctypes, as the rest of services/volume.py calls Windows without a package.
"""
import ctypes as c
import sys
import uuid

from PySide6.QtCore import QObject, Qt, Signal

from services.volume import ENUMERATOR, I_ENUMERATOR, I_VOLUME, call, guid

RENDER, CAPTURE = 0, 1
I_UNKNOWN = "00000000-0000-0000-C000-000000000046"
I_VOLUME_CALLBACK = "657804FA-D6AD-4496-8A60-352752AF4F89"
I_DEVICE_CALLBACK = "7991EEC9-7E89-4D85-8390-6C703CEC60C0"
NAME_KEY = "a45c254e-df1c-4efd-8020-67d146a850e0", 14      # PKEY_Device_FriendlyName
HEADPHONES = ("headphone", "headset", "earphone", "earbud", "buds", "airpods", "hands-free")


class Volume(c.Structure):
    """AUDIO_VOLUME_NOTIFICATION_DATA, as far as it is read."""
    _fields_ = [("source", c.c_byte * 16), ("muted", c.c_int), ("level", c.c_float), ("channels", c.c_uint)]


class Key(c.Structure):
    _fields_ = [("group", c.c_byte * 16), ("number", c.c_ulong)]


class Variant(c.Structure):
    """A PROPVARIANT that holds a text."""
    _fields_ = [("kind", c.c_ushort), ("a", c.c_ushort), ("b", c.c_ushort), ("d", c.c_ushort),
                ("value", c.c_void_p), ("more", c.c_void_p)]


def function_type(*kinds):
    factory = getattr(c, "WINFUNCTYPE", c.CFUNCTYPE)     # Tests also build these away from Windows.
    return factory(c.c_long, c.c_void_p, *kinds)


class Listener:
    """A COM object that Windows can call. methods is a list of (argument types, function)."""

    def __init__(self, interface, methods):
        known = {uuid.UUID(I_UNKNOWN).bytes_le, uuid.UUID(interface).bytes_le}

        def query(this, wanted, out):
            if c.string_at(wanted, 16) in known:
                c.cast(out, c.POINTER(c.c_void_p))[0] = this
                return 0
            c.cast(out, c.POINTER(c.c_void_p))[0] = None
            return -2147467262                          # E_NOINTERFACE

        rows = [(function_type(c.c_void_p, c.c_void_p), query), (function_type(), lambda this: 1),
                (function_type(), lambda this: 1)]      # It lives as long as Python holds it.
        for kinds, function in methods:
            rows.append((function_type(*kinds), self.guarded(function)))
        self.functions = [kind(function) for kind, function in rows]
        self.table = (c.c_void_p * len(self.functions))(*[c.cast(f, c.c_void_p).value for f in self.functions])
        self.object = c.c_void_p(c.addressof(self.table))
        self.address = c.c_void_p(c.addressof(self.object))

    @staticmethod
    def guarded(function):
        def run(this, *values):
            try:
                function(*values)
            except Exception:       # Nothing may travel back into Windows.
                pass
            return 0
        return run


def release(pointer):
    if pointer:
        table = c.cast(pointer, c.POINTER(c.POINTER(c.c_void_p))).contents
        c.WINFUNCTYPE(c.c_ulong, c.c_void_p)(table[2])(pointer)


def text_of(pointer):
    """Read a string that COM made, and free it."""
    if not pointer:
        return ""
    try:
        return c.wstring_at(pointer)
    finally:
        c.windll.ole32.CoTaskMemFree(c.c_void_p(pointer))


def default_device(finder, flow):
    """@return (device, id) of the default device for playing or recording, or (None, "")."""
    device, name = c.c_void_p(), c.c_void_p()
    try:
        call(finder, 4, c.c_int(flow), c.c_int(1), c.byref(device))     # GetDefaultAudioEndpoint
        call(device, 5, c.byref(name))                                  # GetId
    except OSError:
        release(device)
        return None, ""
    return device, text_of(name.value)


def friendly_name(device):
    store, value = c.c_void_p(), Variant()
    try:
        call(device, 4, c.c_uint(0), c.byref(store))        # OpenPropertyStore, to read
        key = Key(guid(NAME_KEY[0]), NAME_KEY[1])
        call(store, 5, c.byref(key), c.byref(value))        # GetValue
        return c.wstring_at(value.value) if value.kind == 31 and value.value else ""
    except OSError:
        return ""
    finally:
        c.windll.ole32.PropVariantClear(c.byref(value))
        release(store)


class SoundWatch(QObject):
    """volume carries level 0 to 1 and muted; microphone carries muted; output carries a name."""
    volume = Signal(float, bool)
    microphone = Signal(bool)
    output = Signal(str, bool)          # name, whether it looks like headphones
    heard = Signal(int, float, bool)    # from the threads of Windows: flow, level, muted
    moved = Signal(int)                 # from the threads of Windows: the default device of a flow changed

    def __init__(self, parent=None):
        super().__init__(parent)
        self.finder = c.c_void_p()
        self.controls = {}              # flow: volume interface
        self.listeners = {}             # flow: what Windows calls. Kept, so a late call cannot hit nothing.
        self.names = {}                 # flow: id of the device in use
        self.seen = {}                  # flow: (percent, muted) said last
        self.devices = None
        self.heard.connect(self.take, Qt.QueuedConnection)
        self.moved.connect(self.follow, Qt.QueuedConnection)

    def start(self):
        """@return False when Windows cannot tell about changes here."""
        if sys.platform != "win32":
            return False
        ole = c.windll.ole32
        if ole.CoCreateInstance(c.byref(ENUMERATOR), None, 23, c.byref(I_ENUMERATOR), c.byref(self.finder)) < 0:
            return False
        ignore = lambda *values: None
        self.devices = Listener(I_DEVICE_CALLBACK, [
            ((c.c_void_p, c.c_uint), ignore),                           # OnDeviceStateChanged
            ((c.c_void_p,), ignore),                                    # OnDeviceAdded
            ((c.c_void_p,), ignore),                                    # OnDeviceRemoved
            ((c.c_int, c.c_int, c.c_void_p), self.default_changed),     # OnDefaultDeviceChanged
            ((c.c_void_p, c.c_void_p), ignore)])                        # OnPropertyValueChanged
        try:
            call(self.finder, 6, self.devices.address)                  # RegisterEndpointNotificationCallback
        except OSError:
            self.devices = None
            return False
        for flow in (RENDER, CAPTURE):
            self.listeners[flow] = Listener(I_VOLUME_CALLBACK,
                                            [((c.c_void_p,), lambda data, f=flow: self.notified(f, data))])
            self.follow(flow, quietly=True)
        return True

    def default_changed(self, flow, role, _):
        if role == 1:                   # Once for each change, not once for every use of a device.
            self.moved.emit(flow)

    def follow(self, flow, quietly=False):
        """Listen to the device that is the default now."""
        if not self.finder:
            return
        device, name = default_device(self.finder, flow)
        before = self.names.get(flow)
        self.unhook(flow)
        self.names[flow] = name
        if not device:
            return
        control = c.c_void_p()
        try:
            call(device, 3, c.byref(I_VOLUME), c.c_uint(23), c.c_void_p(), c.byref(control))    # Activate
            value, muted = c.c_float(), c.c_int()
            call(control, 9, c.byref(value))
            call(control, 15, c.byref(muted))
            self.seen[flow] = round(value.value * 100), bool(muted.value)
            call(control, 3, self.listeners[flow].address)              # RegisterControlChangeNotify
            self.controls[flow] = control
            if flow == RENDER and not quietly and name != before:
                said = friendly_name(device)
                if said:
                    self.output.emit(said, any(word in said.lower() for word in HEADPHONES))
        except OSError:
            release(control)
        finally:
            release(device)

    def notified(self, flow, data):
        """Runs on a thread of Windows: only read and pass on."""
        now = Volume.from_address(data)
        self.heard.emit(flow, now.level, bool(now.muted))

    def take(self, flow, level, muted):
        now = round(level * 100), muted
        before, self.seen[flow] = self.seen.get(flow), now
        if now == before:
            return
        if flow == RENDER:
            self.volume.emit(level, muted)
        elif before is None or before[1] != muted:      # The level of a microphone is not worth a message.
            self.microphone.emit(muted)

    def unhook(self, flow):
        control = self.controls.pop(flow, None)
        if control:
            try:
                call(control, 4, self.listeners[flow].address)      # UnregisterControlChangeNotify
            except OSError:
                pass
            release(control)

    def stop(self):
        for flow in list(self.controls):
            self.unhook(flow)
        if self.finder:
            if self.devices:
                try:
                    call(self.finder, 7, self.devices.address)
                except OSError:
                    pass
            release(self.finder)
        self.finder, self.devices = c.c_void_p(), None
        self.names.clear()
        self.seen.clear()

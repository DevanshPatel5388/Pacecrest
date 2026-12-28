"""System volume: reads and sets the level, or presses the volume keys if it cannot."""
import ctypes as c
import sys
import uuid


def guid(text):
    return (c.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


ENUMERATOR = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
I_ENUMERATOR = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
I_VOLUME = guid("5CDF2C82-841E-4546-9722-0CF74078229A")


def call(pointer, slot, *args):
    """Call one method of a COM object by its position in the interface."""
    table = c.cast(pointer, c.POINTER(c.POINTER(c.c_void_p))).contents
    kinds = [type(a) if isinstance(a, c._SimpleCData) else c.c_void_p for a in args]
    method = c.WINFUNCTYPE(c.c_long, c.c_void_p, *kinds)(table[slot])
    if method(pointer, *args) < 0:
        raise OSError("Audio device unavailable")


def endpoint(action):
    """Run action with the volume interface of the current output device, then release it."""
    ole = c.windll.ole32
    owned = []
    try:
        finder, device, control = c.c_void_p(), c.c_void_p(), c.c_void_p()
        if ole.CoCreateInstance(c.byref(ENUMERATOR), None, 23, c.byref(I_ENUMERATOR), c.byref(finder)) < 0:
            raise OSError("Audio service unavailable")
        owned.append(finder)
        call(finder, 4, c.c_int(0), c.c_int(1), c.byref(device))  # GetDefaultAudioEndpoint
        owned.append(device)
        call(device, 3, c.byref(I_VOLUME), c.c_uint(23), c.c_void_p(), c.byref(control))  # Activate
        owned.append(control)
        return action(control)
    finally:
        for item in reversed(owned):
            c.WINFUNCTYPE(c.c_ulong, c.c_void_p)(
                c.cast(item, c.POINTER(c.POINTER(c.c_void_p))).contents[2])(item)


def level():
    """Return the system volume from 0 to 1, or None when it cannot be read."""
    if sys.platform != "win32":
        return None

    def read(control):
        value = c.c_float()
        call(control, 9, c.byref(value))
        return value.value
    try:
        return endpoint(read)
    except OSError:
        return None


def set_level(value):
    """Set the system volume from 0 to 1. @return False when it cannot be set."""
    if sys.platform != "win32":
        return False
    try:
        endpoint(lambda control: call(control, 7, c.c_float(min(1.0, max(0.0, value))), c.c_void_p()))
        return True
    except OSError:
        return False


def nudge(direction):
    """Press the Windows volume key once. Windows shows its own volume overlay."""
    if sys.platform != "win32":
        return
    key = 0xAF if direction > 0 else 0xAE
    for flags in (1, 3):  # extended key down, then up
        c.windll.user32.keybd_event(key, 0, flags, 0)

"""Watches the battery of this PC and the Bluetooth devices that connect to it.

Everything is asked from Windows. Nothing is stored or sent.
"""
import re
import sys
import uuid
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

EVERY = 4000            # ms between two looks
LOW = (20, 10)          # percent at which to warn, once each
AUDIO = ("0000110B", "0000111E", "00001108")    # Bluetooth services of speakers, headphones and headsets


@dataclass(frozen=True)
class Battery:
    percent: int
    plugged: bool


@dataclass(frozen=True)
class Device:
    """A connected Bluetooth device. percent is None when it does not tell its charge."""
    name: str
    audio: bool
    percent: int | None = None


def battery():
    """@return the battery of this PC, or None when it has none."""
    if sys.platform != "win32":
        return None
    import ctypes as c

    class Status(c.Structure):
        _fields_ = [("plugged", c.c_ubyte), ("flag", c.c_ubyte), ("percent", c.c_ubyte), ("saver", c.c_ubyte),
                    ("left", c.c_ulong), ("full", c.c_ulong)]
    now = Status()
    if not c.windll.kernel32.GetSystemPowerStatus(c.byref(now)) or now.flag & 128 or now.percent > 100:
        return None
    return Battery(now.percent, now.plugged == 1)


class Nodes:
    """Reads the device list of Windows through its configuration manager."""
    NAME = ("a45c254e-df1c-4efd-8020-67d146a850e0", 14)
    PLAIN = ("b725f130-47ef-101a-a5f1-02608c9eebac", 10)
    CONNECTED = ("83da6326-97a6-4088-9453-a1923f573b29", 15)
    CHARGE = ("104ea319-6ee2-4701-bd47-8ddbf425bbe5", 2)

    def __init__(self):
        import ctypes as c
        self.c, self.api = c, c.windll.cfgmgr32

    def ids(self, bus):
        """@param bus for example BTHENUM. @return the instance id of every present device on it."""
        c, size = self.c, self.c.c_ulong()
        flags = 0x1 | 0x100     # of this bus, present
        if self.api.CM_Get_Device_ID_List_SizeW(c.byref(size), c.c_wchar_p(bus), flags) or size.value < 2:
            return []
        text = (c.c_wchar * size.value)()
        if self.api.CM_Get_Device_ID_ListW(c.c_wchar_p(bus), text, size, flags):
            return []
        return [name for name in text[:].split("\0") if name]

    def read(self, name, key):
        """@return the raw bytes of one property of a device, or None."""
        c = self.c

        class Key(c.Structure):
            _fields_ = [("group", c.c_byte * 16), ("number", c.c_ulong)]
        node, kind, size = c.c_ulong(), c.c_ulong(), c.c_ulong(1024)
        if self.api.CM_Locate_DevNodeW(c.byref(node), c.c_wchar_p(name), 0):
            return None
        asked = Key((c.c_byte * 16).from_buffer_copy(uuid.UUID(key[0]).bytes_le), key[1])
        data = (c.c_ubyte * 1024)()
        if self.api.CM_Get_DevNode_PropertyW(node, c.byref(asked), c.byref(kind), data, c.byref(size), 0):
            return None
        return bytes(data[:size.value])

    def title(self, name):
        raw = self.read(name, self.NAME) or self.read(name, self.PLAIN) or b""
        return raw.decode("utf-16-le", "replace").strip("\0 ")


def devices(nodes=None):
    """@return the Bluetooth devices that are connected now, by address."""
    if nodes is None:
        if sys.platform != "win32":
            return {}
        nodes = Nodes()
    every = nodes.ids("BTHENUM") + nodes.ids("BTHLE")
    found = {}
    for name in every:
        match = re.match(r"(?:BTHENUM|BTHLE)\\DEV_([0-9A-F]{12})\\", name, re.I)
        if not match or (nodes.read(name, nodes.CONNECTED) or b"\0")[0] == 0:
            continue
        address = match[1].upper()
        parts = [other for other in every if address in other.upper()]
        charge = next((raw[0] for part in parts if (raw := nodes.read(part, nodes.CHARGE))), None)
        audio = any(code in part.upper() for part in parts for code in AUDIO)
        title = nodes.title(name)
        if title:
            found[address] = Device(title, audio, charge if charge is not None and charge <= 100 else None)
    return found


class Power(QObject):
    """Tells what changed. said carries a text, an icon name and how urgent it is, 0 to 2."""
    changed = Signal()
    said = Signal(str, str, int)

    def __init__(self, parent=None, battery=battery, devices=devices):
        super().__init__(parent)
        self.read_battery, self.read_devices = battery, devices
        self.battery, self.devices = None, None
        self.about_battery = self.about_devices = True
        self.warned = set()
        self.timer = QTimer(self)
        self.timer.setInterval(EVERY)
        self.timer.timeout.connect(self.look)

    def start(self):
        self.look()
        self.timer.start()

    def look(self):
        """Look once. The first look is silent."""
        old, now = self.battery, self.read_battery()
        self.battery = now
        try:
            here = self.read_devices() if self.about_devices else {}
        except OSError:
            here = {}
        before, self.devices = self.devices, here
        if now and self.about_battery:
            self.watch_charge(old, now)
        if before is not None and self.about_devices:
            for key, device in here.items():
                if key not in before:
                    charge = f" \u2022 {device.percent}%" if device.percent is not None else ""
                    self.said.emit(device.name + charge, "headphones" if device.audio else "bluetooth", 0)
            for key, device in before.items():
                if key not in here:
                    self.said.emit(f"{device.name} off", "headphones" if device.audio else "bluetooth", 0)
        if old != now or before != here:
            self.changed.emit()

    def watch_charge(self, old, now):
        if now.plugged:
            self.warned.clear()
        if old and old.plugged != now.plugged:
            self.said.emit(f"{'Charging' if now.plugged else 'On battery'} \u2022 {now.percent}%", "charge", 0)
        reached = [mark for mark in LOW if now.percent <= mark and mark not in self.warned]
        if reached and not now.plugged:
            self.warned.update(reached)
            self.said.emit(f"Battery low \u2022 {now.percent}%", "low", 2 if now.percent <= LOW[1] else 1)

    def main_device(self):
        """The device worth showing: headphones first, then one that tells its charge."""
        rows = sorted((self.devices or {}).values(), key=lambda d: (not d.audio, d.percent is None, d.name))
        return rows[0] if rows and (rows[0].audio or rows[0].percent is not None) else None

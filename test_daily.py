"""Notes, shortcuts, power, backup and the looks of the glass."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QMimeData, QSettings, Qt, QUrl
from PySide6.QtGui import QColor, QImage, QKeyEvent
from PySide6.QtWidgets import QApplication

from pacecrest import Pacecrest, style
from services import backup
from services.media import Track
from services.moments import clock_text
from services.notes import Note, Notes
from services.power import Battery, Device, Nodes, Power, devices
from services.shortcuts import ACTIONS, parse, spell
from services.updates import Updates, newer
from ui.ink import QUIET, WHITE, look
from ui.material import CardGlass, Glass, cover_colors
from ui.physics import clock
from utilities import Shelf
from version import VERSION


def secret(raw, decrypt=False):
    """Stands in for the Windows encryption."""
    if decrypt:
        if not raw.startswith(b"locked:"):
            raise OSError("not ours")
        return raw[7:][::-1]
    return b"locked:" + raw[::-1]


def picture(*colors):
    image = QImage(60, 60, QImage.Format_RGB32)
    for x in range(60):
        for y in range(60):
            image.setPixelColor(x, y, QColor(colors[x * len(colors) // 60]))
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


class Daily(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.folder = Path(self.box.name)

    def test_shortcut_text(self):
        self.assertEqual(parse("Ctrl+Alt+Space"), (3, 0x20))
        self.assertEqual(parse("Shift+F5"), (4, 0x74))
        for wrong in ("", "Shift+A", "A", "Ctrl+", "Ctrl+Quit", "Hyper+A"):
            self.assertIsNone(parse(wrong), wrong)
        self.assertEqual(spell(["Shift", "Ctrl"], 0x4E), "Ctrl+Shift+N")
        self.assertEqual(spell(["Shift"], 0x4E), "")
        self.assertTrue(all(parse(keys) for _, keys in ACTIONS.values() if keys))

    def test_notes_are_kept_encrypted(self):
        path = self.folder / "notes.dat"
        notes = Notes(path, secret)
        key = notes.put("", "Milk\nand bread")
        self.assertEqual(notes.put(key, "Milk\nand eggs"), key)
        second = notes.put("", "\n  Call Sam")
        notes.stop()
        self.assertNotIn(b"Milk", path.read_bytes())
        again = Notes(path, secret)
        self.assertEqual([row.title for row in again.rows], ["Call Sam", "Milk"])
        back = again.remove(second)
        self.assertEqual(len(again.rows), 1)
        back()
        self.assertEqual(again.rows[0].id, second)
        self.assertEqual(again.put(second, "  \n"), "")
        self.assertIsNone(again.get(second))
        again.timer.stop()
        path.write_bytes(b"broken")
        self.assertEqual(Notes(path, secret).rows, [])
        self.assertTrue(path.with_suffix(".unreadable").exists())
        now = datetime(2026, 3, 2, 9)
        self.assertEqual(Note("1", "a", "2026-03-01T08:05:00").when(now), f"Yesterday {clock_text(datetime(2026, 3, 1, 8, 5))}")
        self.assertEqual(Note("1", "a", "2025-12-31T08:05:00").when(now), "31 December 2025")

    def test_power_speaks_once(self):
        state = {"battery": Battery(50, False), "devices": {}}
        power = Power(None, lambda: state["battery"], lambda: dict(state["devices"]))
        said = []
        power.said.connect(lambda text, mark, level: said.append((text, level)))

        def then(battery=None, **found):
            state["battery"] = battery or state["battery"]
            state["devices"] = found
            said.clear()
            power.look()
            return list(said)
        self.assertEqual(then(), [])
        self.assertEqual(then(Battery(20, False)), [("Battery low \u2022 20%", 1)])
        self.assertEqual(then(Battery(19, False)), [])
        self.assertEqual(then(Battery(9, False)), [("Battery low \u2022 9%", 2)])
        self.assertEqual(then(Battery(9, True)), [("Charging \u2022 9%", 0)])
        self.assertEqual(then(Battery(8, False)), [("On battery \u2022 8%", 0), ("Battery low \u2022 8%", 2)])
        buds = Device("Buds", True, 70)
        self.assertEqual(then(a=buds), [("Buds \u2022 70%", 0)])
        self.assertEqual(power.main_device(), buds)
        self.assertEqual(then(), [("Buds off", 0)])
        power.about_devices = False
        self.assertEqual(then(a=buds), [])

    def test_bluetooth_devices_are_read_from_their_parts(self):
        class Fake:
            CONNECTED, CHARGE = Nodes.CONNECTED, Nodes.CHARGE
            head, mouse, away = (rf"{bus}\DEV_{address}\7&1" for bus, address in (
                ("BTHENUM", "AABBCCDDEEFF"), ("BTHLE", "112233445566"), ("BTHENUM", "999999999999")))
            service = r"BTHENUM\{0000111E-0000-1000-8000-00805F9B34FB}_VID&1\7&1&AABBCCDDEEFF_C00000000"

            def ids(self, bus):
                return [name for name in (self.head, self.mouse, self.away, self.service) if name.startswith(bus + "\\")]

            def read(self, name, key):
                if key == self.CONNECTED:
                    return b"\0" if name == self.away else b"\xff"
                return {self.service: b"\x46", self.mouse: b"\xff"}.get(name)

            def title(self, name):
                return {self.head: "Buds", self.mouse: "Mouse", self.away: "Old phone"}[name]
        self.assertEqual(devices(Fake()), {"AABBCCDDEEFF": Device("Buds", True, 70),
                                           "112233445566": Device("Mouse", False, None)})

    def test_backup_moves_to_another_pc(self):
        here, there, file = self.folder / "here", self.folder / "there", self.folder / "all.pacecrest"
        here.mkdir()
        (here / "notes.dat").write_bytes(secret(b'["mine"]'))
        (here / "assistant.dat").write_bytes(secret(b"secret key"))
        old = QSettings(str(self.folder / "old.ini"), QSettings.IniFormat)
        old.setValue("theme", "Ember")
        old.setValue("screen", "Left one")
        with self.assertRaises(backup.Trouble):
            backup.save(file, "short", here, secret, old)
        self.assertEqual(backup.save(file, "long enough", here, secret, old), 1)
        self.assertNotIn(b"mine", file.read_bytes())
        with self.assertRaisesRegex(backup.Trouble, "password"):
            backup.read(file, "wrong password")
        content = backup.read(file, "long enough")
        self.assertNotIn("assistant.dat", content["files"])
        self.assertEqual(content["settings"], {"theme": "Ember"})
        there.mkdir()
        (there / "notes.dat").write_bytes(secret(b'["other"]'))
        (there / "todo.dat").write_bytes(secret(b"{}"))
        backup.prepare(content, there, secret)
        self.assertEqual(secret((there / "notes.dat").read_bytes(), True), b'["other"]')   # Nothing yet.
        new = QSettings(str(self.folder / "new.ini"), QSettings.IniFormat)
        self.assertTrue(backup.finish(there, secret, new))
        self.assertEqual(secret((there / "notes.dat").read_bytes(), True), b'["mine"]')
        self.assertEqual(secret((there / backup.BEFORE / "notes.dat").read_bytes(), True), b'["other"]')
        self.assertFalse((there / "todo.dat").exists())
        self.assertEqual(new.value("theme"), "Ember")
        self.assertFalse(backup.finish(there, secret, new))

    def test_damaged_backups_are_refused(self):
        file = self.folder / "bad.pacecrest"
        for raw in (b"", b"hello", backup.HEAD + b"x" * 80):
            file.write_bytes(raw)
            with self.assertRaises(backup.Trouble):
                backup.read(file, "long enough")
        (self.folder / backup.WAITING).write_bytes(secret(json.dumps({"files": 3}).encode()))
        self.assertFalse(backup.finish(self.folder, secret, None))
        self.assertFalse((self.folder / backup.WAITING).exists())

    def test_cover_colors(self):
        red, blue = (QColor(name).hsvHue() for name in cover_colors(picture("#d02020", "#d02020", "#2030d0")))
        self.assertTrue(red < 25 or red > 345)
        self.assertTrue(215 < blue < 255)
        for dull in (b"", b"not a picture", picture("#808080", "#202020")):
            self.assertIsNone(cover_colors(dull))

    def test_text_stays_readable_in_both_looks(self):
        """The worst desktop for each look must still leave a clear difference to the text."""
        self.addCleanup(look.set, False, False)

        def bright(color):
            parts = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
                     for c in (color.redF(), color.greenF(), color.blueF())]
            return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]
        for light in (False, True):
            for strong in (False, True):
                look.set(light, strong)
                for glass in (Glass(), CardGlass()):
                    glass.light, glass.dark = 1.0, 0.0
                    back = 0 if light else 255
                    tint = glass.tint()
                    face = (243, 245, 251) if light else (9, 11, 19)
                    behind = QColor(*(round(f * tint + back * (1 - tint)) for f in face))
                    for ink, least in ((WHITE, 7), (QUIET, 4.5)):
                        one, two = sorted((bright(QColor(ink)), bright(behind)))
                        self.assertGreater((two + .05) / (one + .05), least, (light, strong, ink.name(), behind.name()))

    def test_versions(self):
        self.assertEqual(newer("v0.10.0", "0.9.9"), "0.10.0")
        for tag in ("v0.9.9", "0.9.8", "nonsense", "", "v1.0.0-beta"):
            self.assertEqual(newer(tag, "0.9.9"), "", tag)
        setup = Path(__file__).with_name("Pacecrest.iss").read_text(encoding="utf-8")
        self.assertIn(f"AppVersion={VERSION}\n", setup)
        self.assertIn(f"VersionInfoVersion={VERSION}\n", setup)
        updates, said = Updates(ask=lambda: "v99.0.0"), []
        updates.found.connect(said.append)
        updates.take("v99.0.0")
        self.assertEqual(said, [])          # Off until it is turned on.
        updates.set_enabled(True)
        updates.take("v99.0.0")
        updates.take("v99.0.0")
        updates.set_enabled(False)
        self.assertEqual(said, ["99.0.0", ""])
        self.assertFalse(updates.timer.isActive())

    def test_welcome_tour(self):
        pacecrest = Pacecrest()
        self.addCleanup(pacecrest.shut_down)
        pacecrest.show_tour()
        clock.settle()
        page = pacecrest.welcome
        self.assertEqual((pacecrest.tabs.name, pacecrest.head.isVisible()), ("Welcome", False))
        for step in range(3):
            self.assertEqual(page.step, step)
            self.assertFalse(pacecrest.notch.grab().isNull())
            page.next.click()
            clock.settle()
        self.assertFalse(page.lyrics.isChecked())
        page.lyrics.setChecked(True)
        page.updates.setChecked(False)
        page.next.click()
        clock.settle()
        self.assertEqual(pacecrest.tabs.name, "Home")
        self.assertTrue(pacecrest.find_lyrics.isChecked())
        self.assertFalse(pacecrest.options.updates.isChecked())
        pacecrest.find_lyrics.setChecked(False)
        pacecrest.show_update("9.9.9")
        self.assertEqual(pacecrest.update_.text(), "Get 9.9.9")
        self.assertFalse(pacecrest.update_.isHidden())

    def test_everything_together(self):
        self.app.setStyleSheet(style())
        pacecrest = Pacecrest()
        self.addCleanup(self.app.setStyleSheet, "")
        self.addCleanup(look.set, False, False)
        self.addCleanup(pacecrest.shut_down)
        page = pacecrest.options
        pacecrest.open_note()
        clock.settle()
        self.assertEqual((pacecrest.tabs.name, pacecrest.is_open), ("Notes", True))
        pacecrest.note_page.paper.setPlainText("Umbrella for Lina")
        self.assertEqual(pacecrest.note_page.list.count(), 1)
        self.assertIn("Umbrella for Lina", [row.name for row in pacecrest.look_up("lina")])
        pacecrest.note_page.drop.click()
        self.assertEqual(pacecrest.notes.rows, [])
        pacecrest.undo.click()
        self.assertEqual(pacecrest.notes.rows[0].text, "Umbrella for Lina")

        pacecrest.notch.show_track(Track("p", "Song", "Singer", True, True, True, picture("#d02020"), 1, 9))
        self.assertTrue(pacecrest.glass.colors)
        page.tint.setChecked(False)
        self.assertIsNone(pacecrest.glass.colors)

        for mode in ("Light", "Dark"):
            page.mode.setCurrentText(mode)
            self.assertEqual(look.light, mode == "Light")
            for name in pacecrest.tabs.items:
                pacecrest.open_page(name)
                clock.settle()
                self.assertFalse(pacecrest.notch.grab().isNull())
        self.assertIn(WHITE.name(), self.app.styleSheet())

        box = page.keys["note"]
        pacecrest.open_page("Settings")
        page.show_group("Shortcuts")
        clock.settle()
        self.app.processEvents()

        def press(key, mods=Qt.NoModifier):
            self.app.sendEvent(box, QKeyEvent(QEvent.KeyPress, key, mods))
        box.click()
        self.assertTrue(pacecrest.key.paused)
        press(Qt.Key_J)
        self.assertTrue(box.listening)
        press(Qt.Key_J, Qt.ControlModifier | Qt.ShiftModifier)
        self.assertFalse(pacecrest.key.paused)
        self.assertEqual(pacecrest.key.keys["note"], "Ctrl+Shift+J")
        page.keys["search"].chosen.emit("Ctrl+Shift+J")       # The same keys never do two things.
        self.assertEqual(pacecrest.key.keys["note"], "")
        self.assertEqual(pacecrest.door.keys, "Ctrl Shift J")
        self.assertEqual(box.text(), "Off")

        data, file = QMimeData(), self.folder / "photo.png"
        file.write_bytes(b"x")
        data.setUrls([QUrl.fromLocalFile(str(file))])
        pacecrest.dropped(data)         # On the Shelf that people see, not in the list of Documents.
        clock.settle()
        self.assertTrue(pacecrest.shelf.isVisibleTo(pacecrest))
        self.assertEqual((pacecrest.shelf.count(), pacecrest.documents.findChild(Shelf).count()), (1, 0))

        pacecrest.tell("Battery low \u2022 9%", "low", 2)
        self.assertEqual(pacecrest.status.text(), "Battery low \u2022 9%")
        pacecrest.notch.collapse()


if __name__ == "__main__":
    unittest.main()

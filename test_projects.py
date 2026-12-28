import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from project_store import encode, decode, export_notes, save_project, load_project
from history import Clip
from quick import transform
from pacecrest import Pacecrest


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_mixed(self):
        v = Pacecrest()
        p = v.projects
        p.add([decode(("text", "first")), decode(("file", "/missing-pacecrest-test.png"))])
        p.list.setCurrentRow(1)
        p.move_item(-1)
        p.start()
        self.assertFalse(v.advance())
        self.assertEqual(len(v.history.queue), 2)
        v.history.queue.clear()
        p.start()
        self.assertEqual(v.history.queue[1].value, "first")
        v.notch.close()
        v.close()

    def test_images(self):
        image = QImage(25, 30, QImage.Format_RGB32)
        image.fill(0)
        item = decode(encode(Clip("photo", image, image.sizeInBytes())))
        self.assertEqual(item.value.size(), image.size())
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "notes"
            export_notes(folder, "Research", [item, decode(("text", "example.org"))])
            self.assertTrue((folder / "capture-1.png").exists())
            self.assertIn("example.org", (folder / "Notes.md").read_text())

    def test_actions(self):
        self.assertEqual(transform("Remove duplicate lines", "a\nb\na"), "a\nb")
        self.assertEqual(transform("Trim lines", "  one "), "one")
        with self.assertRaises(ValueError):
            transform("Format JSON", "invalid")

    @unittest.skipUnless(os.name == "nt", "Windows account protection")
    def test_account_save(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.pacecrest"
            save_project(path, "Test", [decode(("text", "one"))])
            self.assertEqual(load_project(path)[1][0].value, "one")

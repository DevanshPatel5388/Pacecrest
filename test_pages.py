"""The Shelf, Snippets and Projects pages, and the clipboard history that starts by itself."""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from history import Clip
from pacecrest import Pacecrest, style
from services.library import Library, Snippets
from ui.physics import clock


def turn(raw, decrypt=False):
    return bytes(b ^ 90 for b in raw)


class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_file_of_older_versions_and_back(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "library.dat"
            path.write_bytes(turn(json.dumps([{"Inbox": ["/a"], "Trip": []}, ["Office\nFloor 2", "Bye"]]).encode()))
            library = Library(path, turn)
            snippets = Snippets(library)
            self.assertEqual(([s.title for s in snippets.rows], snippets.rows[0].when()), (["Office", "Bye"], "Floor 2"))
            snippets.put("", "New one")
            library.folders["Trip"] = ["/b"]
            snippets.stop()
            again = Library(path, turn)
            self.assertEqual(again.texts, ["New one", "Office\nFloor 2", "Bye"])
            self.assertEqual(again.folders, {"Inbox": ["/a"], "Trip": ["/b"]})

    def test_a_file_that_cannot_be_read_is_left_alone(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "library.dat"
            path.write_bytes(b"nonsense")
            library = Library(path, turn)
            self.assertTrue(library.broken)
            library.texts = ["x"]
            library.save()
            self.assertEqual(path.read_bytes(), b"nonsense")


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(style())

    def setUp(self):
        self.v = Pacecrest()
        self.v.notch.click()
        clock.settle()

    def tearDown(self):
        self.v.notch.close()
        self.v.deleteLater()
        self.app.processEvents()

    def shown(self, *buttons):
        clock.settle()          # Until the change of page has ended, the page itself is hidden.
        self.app.processEvents()
        return [b.text() for b in buttons if b.isVisibleTo(self.v)]

    def test_shelf_offers_what_fits_the_selection(self):
        page = self.v.shelf_page
        self.v.open_page("Shelf")
        self.assertEqual(self.shown(*page.actions, page.clear), [])
        page.files.addItems(["/a.pdf", "/b.pdf", "/c.png"])
        self.assertEqual(self.shown(*page.actions, page.clear), ["Clear"])
        page.files.item(0).setSelected(True)
        self.assertEqual(self.shown(*page.actions), ["Split PDF", "Copy path", "Remove", "Copy"])
        page.files.item(1).setSelected(True)
        self.assertEqual(self.shown(*page.actions), ["Merge PDFs", "Copy paths", "Remove", "Copy"])
        page.files.item(2).setSelected(True)
        self.assertEqual(self.shown(*page.actions), ["Copy paths", "Remove", "Copy"])

    def test_shelf_collections_and_undo(self):
        page = self.v.shelf_page
        self.v.open_page("Shelf")
        page.files.addItems(["/a", "/b", "/c"])
        page.files.item(1).setSelected(True)
        page.drop.click()
        self.assertEqual(page.rows(), ["/a", "/c"])
        page.new.click()
        page.name.setText("Trip")
        page.create()
        self.assertEqual((page.active, page.rows(), page.new.isHidden()), ("Trip", [], False))
        page.files.addItem("/d")
        self.assertEqual(self.v.library.folders, {"Inbox": ["/a", "/c"], "Trip": ["/d"]})
        self.v.undo_clear()
        self.assertEqual((page.active, page.rows()), ("Inbox", ["/a", "/b", "/c"]))
        self.assertEqual(self.v.library.folders["Trip"], ["/d"])

    def test_snippets_are_written_like_notes(self):
        page = self.v.snippet_page
        self.v.new_snippet()
        page.paper.setPlainText("12 Harbour Street")
        self.assertEqual([s.text for s in self.v.snippets.rows], ["12 Harbour Street"])
        page.drop.click()
        self.assertFalse(self.v.snippets.rows)
        self.v.undo_clear()
        self.assertEqual(page.list.count(), 1)

    def test_projects_start_with_three_buttons(self):
        v, page = self.v, self.v.projects
        v.open_page("Projects")
        later = (page.save_as, page.send_out, page.begin, page.up, page.down, page.drop, page.take, page.clips, page.files)
        self.assertEqual(self.shown(*later), [])
        page.note.setText("Ask about the ferry")
        page.add_note()
        self.assertEqual(self.shown(*later), ["Save\u2026", "Export\u2026", "Paste one by one"])
        page.list.setCurrentRow(0)
        self.assertEqual(self.shown(page.up, page.down, page.drop, page.take), ["Move up", "Move down", "Remove", "Copy"])
        page.drop.click()
        self.assertEqual(len(page.items), 0)
        v.undo_clear()
        self.assertEqual(len(page.items), 1)
        clip = Clip("one", "one", 3)
        v.history.add(clip)
        v.history.toggle(clip)
        v.open_page("Home")
        v.open_page("Projects")
        self.assertEqual(self.shown(page.clips, page.files), ["Add 1 clip"])
        page.clips.click()
        self.assertEqual((len(page.items), self.shown(page.clips)), (2, []))

    def test_clipboard_history_can_always_be_on(self):
        v = self.v
        self.assertFalse(v.capture.isChecked())
        v.show_tour()
        v.welcome.always.setChecked(True)
        v.welcomed("Home")
        self.assertTrue(v.options.always.isChecked() and v.capture.isChecked())
        v.capture.setChecked(False)         # A pause does not change the choice.
        self.assertTrue(v.options.always.isChecked())
        v.options.always.setChecked(False)
        self.assertFalse(v.capture.isChecked())

    def test_clipboard_history_starts_with_pacecrest(self):
        from ui.settings import SettingsPage
        build = SettingsPage.build_data

        def chosen(page, column):
            build(page, column)
            page.always.setChecked(True)
        with patch.object(SettingsPage, "build_data", chosen):
            other = Pacecrest()
        self.assertTrue(other.capture.isChecked())
        other.notch.close()
        other.deleteLater()


if __name__ == "__main__":
    unittest.main()

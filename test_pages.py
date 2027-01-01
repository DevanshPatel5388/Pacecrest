"""The Shelf, Snippets and Projects pages, and the clipboard history that starts by itself."""
import json
import os
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from history import Clip
from pacecrest import Pacecrest, style
from services import moments
from services.library import Library, Snippets
from services.launch import Site
from services.todo import Task
from ui.material import blur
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


class SmallTests(unittest.TestCase):
    def test_time_follows_windows(self):
        for name, evening, night in (("en_US", "8:00 PM", "12:30 AM"), ("en_GB", "20:00", "00:30")):
            with patch.object(moments.QLocale, "system", staticmethod(lambda n=name: QLocale(n))):
                self.assertEqual((moments.spell_time("20:00"), moments.spell_time("00:30")), (evening, night))
                self.assertEqual(moments.clock_text(datetime(2026, 1, 2, 20, 0, 59)), evening)

    def test_blur_is_even_and_keeps_the_light(self):
        plain = QImage(400, 300, QImage.Format_RGB32)
        plain.fill(QColor(120, 60, 200))
        soft = blur(plain)
        for x, y in ((0, 0), (399, 0), (200, 150), (399, 299)):
            self.assertEqual(soft.pixelColor(x, y).name(), plain.pixelColor(x, y).name())
        half = QImage(800, 600, QImage.Format_RGB32)
        half.fill(QColor("white"))
        p = QPainter(half)
        p.fillRect(400, 0, 400, 600, QColor("black"))
        p.end()
        for ratio in (1, 2):
            soft = blur(half, ratio)
            row = [soft.pixelColor(x, 300).lightness() for x in range(800)]
            self.assertEqual(soft.size(), half.size())
            self.assertLessEqual(max(abs(a - b) for a, b in zip(row, row[1:])), 4 // ratio + 1)    # No edge is left.
            self.assertGreater(row[0], 215)
            self.assertLess(row[-1], 40)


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

    def test_clipboard_shows_only_what_can_be_done(self):
        v, page = self.v, self.v.clip_page
        v.open_page("Clipboard")
        buttons = (page.together, page.enqueue, page.next, page.read, page.save, page.pin, page.delete, page.clear)
        self.assertEqual(self.shown(*buttons), [])
        image = QImage(20, 20, QImage.Format_RGB32)
        image.fill(0)
        picture, text = Clip("Image", image, 1600), Clip("one", "one", 3)
        for clip in (text, picture):
            v.history.add(clip)
        v.refresh()
        self.assertEqual(self.shown(*buttons), ["Clear history"])
        v.history.toggle(picture)
        v.refresh()
        self.assertEqual(self.shown(*buttons),
                         ["Copy", "Read text", "Save picture\u2026", "Pin", "Remove", "Clear history"])
        v.history.toggle(text)
        v.refresh()
        self.assertEqual(self.shown(*buttons),
                         ["Copy 2 together", "Paste one by one", "Pin", "Remove", "Clear history"])
        page.enqueue.click()
        self.assertEqual(self.shown(*buttons), ["Copy next (2 left)", "Clear history"])
        v.history.toggle(picture)
        page.pin.click()
        v.history.toggle(picture)
        v.refresh()
        self.assertEqual(page.pin.text(), "Unpin")
        page.pin.click()
        self.assertFalse(v.pins)

    def test_words_in_a_picture_are_copied(self):
        v = self.v
        v.words_read("Platform 4")
        self.assertEqual(v.cb.text(), "Platform 4")
        self.assertFalse(v.history.items)           # Capture is off.
        v.capture.setChecked(True)
        v.words_read("Platform 5")
        self.assertEqual([clip.value for clip in v.history.items], ["Platform 5"])
        v.words_read("")
        self.assertEqual(v.cb.text(), "Platform 5")
        self.assertNotIn("Tools", v.tabs.items)
        self.assertIn("Copy as plain text", v.actions)

    def test_no_tab_gets_a_ring_by_itself(self):
        v = self.v
        v.notch.activateWindow()
        self.app.processEvents()
        self.assertTrue(v.isActiveWindow())
        for name in ("Notes", "More", "Shelf", "Snippets", "Projects", "Phone", "Home"):
            v.open_page(name)
            clock.settle()
            self.app.processEvents()
            self.assertIn(self.app.focusWidget(), (v, v.note_page.paper, v.snippet_page.paper), name)
        v.open_page("Notes")
        clock.settle()
        self.assertTrue(v.note_page.paper.hasFocus())
        v.open_page("Shelf")
        v.shelf.addItem("/a.pdf")
        v.shelf.item(0).setSelected(True)
        clock.settle()
        QTest.mouseClick(v.shelf_page.drop, Qt.LeftButton)      # The button hides itself.
        self.assertFalse(any(tab.hasFocus() for tab in v.bar.tabs.values()))

    def test_home_shows_the_next_task_and_the_latest_note(self):
        v, home, todo = self.v, self.v.home, self.v.tasks.todo
        self.assertEqual((home.task.head, home.paper.head), ("Plan your day", "Write a note"))
        self.assertTrue(home.task.button.isHidden())
        todo.put(Task(id="walk", name="Walk", minutes=30))
        self.assertEqual((home.task.head, home.task.note), ("Walk", "Next task \u2022 30 min"))
        home.task.button.click()
        self.assertTrue(todo.running)
        self.assertEqual((home.task.button.name, home.task.note), ("pause", "30 min left"))
        home.task.button.click()
        self.assertFalse(todo.running)
        todo.check("walk", True)
        self.assertEqual(home.task.head, "All done for today")
        home.task.clicked.emit()
        self.assertEqual(v.tabs.name, "Today")
        key = v.notes.put("", "Call the dentist")
        self.assertEqual(home.paper.head, "Call the dentist")
        home.paper.clicked.emit()
        self.assertEqual((v.tabs.name, v.note_page.key), ("Notes", key))

    def test_home_grows_for_more_sites(self):
        v = self.v
        v.open_page("Home")
        sites = [Site(f"https://{i}.example", str(i)) for i in range(8)]
        for count, tall in ((2, v.home.LOW), (3, v.home.HIGH), (8, v.home.HIGH), (0, v.home.LOW)):
            v.launch.sites = sites[:count]
            v.launch.changed.emit()
            clock.settle()
            self.app.processEvents()
            self.assertAlmostEqual(v.notch.h.value, tall, delta=1)
            self.assertLessEqual(v.sites.geometry().right(), v.home.width())
            self.assertLessEqual(v.sites.geometry().bottom(), v.home.height())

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

import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from history import Clip, color_of
from services import convert
from services.convert import Converter, Trouble, free_name, text_to_pdf, write_docx
from services.pdfedit import Locked, Note, PdfPlan, turned
from services.pdfview import PdfView
from ui.physics import clock


def words(path, password=""):
    """The text of every page."""
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    if password:
        reader.decrypt(password)
    return [" ".join((page.extract_text() or "").split()) for page in reader.pages]


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        letters = Path(os.environ.get("WINDIR", "")) / "Fonts" / "segoeui.ttf"
        if letters.is_file():       # Offscreen Qt on Windows knows no fonts and would draw nothing.
            QFontDatabase.addApplicationFont(str(letters))

    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name)

    def pdf(self, name, *pages):
        """Make a PDF with one line on each page."""
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        for text in pages:
            source, part = self.folder / "part.txt", self.folder / "part.pdf"
            source.write_text(text, encoding="utf-8")
            text_to_pdf(source, part)
            writer.append(PdfReader(io.BytesIO(part.read_bytes())))
        writer.write(str(self.folder / name))
        return self.folder / name


class ConvertTest(Files):
    def alone(self):
        """Pretend that neither Office nor LibreOffice is installed."""
        for name in ("office_app", "libre_office"):
            change = patch.object(convert, name, lambda *_: "")
            change.start()
            self.addCleanup(change.stop)

    def test_text_works_without_any_program(self):
        self.alone()
        source = self.folder / "Caf\u00e9 & plan.txt"
        source.write_text("First line\nSecond line", encoding="utf-8")
        made, note = convert.convert(source)
        self.assertEqual((made.name, note), ("Caf\u00e9 & plan.pdf", ""))
        self.assertEqual(words(made), ["First line Second line"])
        again, _ = convert.convert(source)
        self.assertEqual(again.name, "Caf\u00e9 & plan (2).pdf")   # Nothing is ever replaced.
        self.assertEqual(source.read_text(encoding="utf-8"), "First line\nSecond line")

    def test_pdf_becomes_word_text_without_any_program(self):
        self.alone()
        made, note = convert.convert(self.pdf("a.pdf", "Tea < coffee & milk", "Page two"))
        self.assertIn("Text only", note)
        with zipfile.ZipFile(made) as pack:
            body = pack.read("word/document.xml").decode()
        self.assertIn("Tea &lt; coffee &amp; milk", body)
        self.assertIn('w:type="page"', body)

    def test_trouble_is_explained_and_leaves_nothing(self):
        self.alone()
        word, bad = self.folder / "a.docx", self.folder / "bad.pdf"
        write_docx(word, [["x"]])
        bad.write_bytes(b"not a pdf")
        for path, part in ((word, "needs Microsoft Office"), (bad, "could not be read")):
            with self.assertRaises(Trouble) as caught:
                convert.convert(path)
            self.assertIn(part, str(caught.exception))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["a.docx", "bad.pdf"])

    @unittest.skipUnless(convert.libre_office(), "Needs LibreOffice")
    def test_libre_office(self):
        word = self.folder / "Plan.docx"
        write_docx(word, [["Quarterly plan"], ["Page two"]])
        with patch.object(convert, "office_app", lambda path: ""):
            made, note = convert.convert(word)
            self.assertEqual((words(made), note), (["Quarterly plan", "Page two"], ""))
            back, note = convert.convert(made)
        self.assertEqual((back.name, note), ("Plan (2).docx", ""))
        with zipfile.ZipFile(back) as pack:
            self.assertIn("Quarterly", pack.read("word/document.xml").decode())

    def test_queue_and_list(self):
        self.alone()
        store, said, done = self.folder / "list.dat", [], []
        turn = lambda raw, decrypt=False: raw[::-1]
        bot = Converter(store, turn)
        bot.failed.connect(said.append)
        bot.finished.connect(lambda path, note: done.append(Path(path).name))
        good, bad = self.folder / "good.txt", self.folder / "bad.docx"
        good.write_text("ok")
        bad.write_bytes(b"x")
        bot.add([bad, good])
        for _ in range(500):
            if not bot.busy:
                break
            QTest.qWait(10)
        self.assertEqual((done, len(said)), (["good.pdf"], 1))
        self.assertTrue(said[0].startswith("bad.docx:"))
        self.assertEqual(Converter(store, turn).recent, [str(self.folder / "good.pdf")])
        bot.forget()
        self.assertTrue((self.folder / "good.pdf").exists())    # Only the list is emptied.


class PdfTest(Files):
    def test_order_delete_merge_and_undo(self):
        plan = PdfPlan()
        plan.add(self.pdf("a.pdf", "one", "two", "three"))
        plan.add(self.pdf("b.pdf", "four"))
        plan.order([3, 0, 1, 2])
        plan.delete({1})
        plan.save(self.folder / "out.pdf")
        self.assertEqual(words(self.folder / "out.pdf"), ["four", "two", "three"])
        plan.undo()
        plan.save(self.folder / "some.pdf", {0, 1})
        self.assertEqual(words(self.folder / "some.pdf"), ["four", "one"])
        self.assertEqual(words(self.folder / "a.pdf"), ["one", "two", "three"])
        with self.assertRaises(Trouble):
            plan.delete(set(range(4)))

    def test_text_and_rotation(self):
        plan = PdfPlan()
        plan.add(self.pdf("a.pdf", "one"))
        plan.write_on(0, Note("Approved \u00e9", .5, .5, 20))
        plan.turn({0}, 90)
        self.assertEqual((plan.sheets[0].notes[0].turn, plan.sheets[0].turn), (90, 90))
        plan.save(self.folder / "out.pdf")
        text = words(self.folder / "out.pdf")[0]
        self.assertIn("one", text)
        self.assertIn("Approved", text)
        view = PdfView((self.folder / "out.pdf").read_bytes())
        self.assertGreater(*view.size(0))       # A tall page now lies on its side.
        view.close()
        note = Note("x", .2, .1)
        back = turned(turned(note, 90), 270)
        self.assertAlmostEqual(back.x + back.y * 10, 1.2)
        self.assertEqual(back.turn, 0)

    def test_password(self):
        plan = PdfPlan()
        plan.add(self.pdf("a.pdf", "secret words"))
        locked = self.folder / "locked.pdf"
        plan.save(locked, password="p\u00e4ss 1")
        self.assertNotIn(b"secret", locked.read_bytes())
        for password in ("", "wrong"):
            with self.assertRaises(Locked):
                PdfPlan().add(locked, password)
        again = PdfPlan()
        again.add(locked, "p\u00e4ss 1")
        again.save(self.folder / "open.pdf", protection="remove", confirmed=True)
        self.assertEqual(words(self.folder / "open.pdf"), ["secret words"])
        with self.assertRaises(Trouble):
            convert.pdf_text(locked)


class ScreenTest(Files):
    def setUp(self):
        super().setUp()
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        from pacecrest import Pacecrest
        self.v = Pacecrest()

    def tearDown(self):
        self.app.clipboard().clear()
        self.v.editor.close()
        self.v.notch.close()
        self.v.deleteLater()
        self.app.processEvents()

    def test_drops_go_where_they_fit(self):
        v = self.v
        plan, picture = self.pdf("a.pdf", "one"), self.folder / "a.png"
        picture.write_bytes(b"x")
        self.assertEqual(v.page_for([str(plan)]), "Documents")
        self.assertEqual(v.page_for([str(plan), str(picture)]), "Shelf")
        self.assertEqual(v.page_for([]), "Shelf")
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(plan)), QUrl.fromLocalFile(str(picture))])
        page, given = v.documents, []
        self.assertEqual(page.to_pdf.usable(data), [])
        page.change.given.disconnect()
        page.change.given.connect(given.extend)
        page.change.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
        self.assertEqual([Path(path).name for path in given], ["a.pdf"])

    def test_editor(self):
        v = self.v
        v.edit_pdf([str(self.pdf("a.pdf", "one", "two", "three"))])
        clock.settle()
        self.app.processEvents()
        editor = v.editor
        self.assertTrue(editor.isVisible() and not editor.grab().isNull())
        self.assertFalse(editor.back.isEnabled())
        editor.reorder([2, 0, 1])
        self.assertEqual([s.index for s in editor.plan.sheets], [2, 0, 1])
        self.assertEqual(editor.list.rows(), [1])       # The chosen page stays chosen.
        editor.turn(90)
        editor.words.setText("Hello")
        self.assertIsNotNone(editor.view.trial)
        editor.write(.4, .4)
        self.assertEqual((editor.words.text(), editor.view.trial), ("", None))
        self.assertFalse(editor.grab().isNull())
        editor.delete()
        editor.undo()
        editor.lock.setText("key")
        editor.again.setText("key")
        editor.ask_where = lambda suggestion: suggestion
        editor.save(None)
        made = self.folder / "a (edited).pdf"
        self.assertIn("Hello", words(made, "key")[1])
        self.assertEqual(v.converter.recent, [str(made)])
        editor.list.clearSelection()
        editor.save(set())
        self.assertIn("Select the pages", editor.note.text())
        editor.close()
        self.assertEqual((editor.plan.files, editor.shots, editor.lock.text(), editor.again.text()), ([], {}, "", ""))
        broken = self.folder / "broken.pdf"
        broken.write_bytes(b"nope")
        v.edit_pdf([str(broken)])
        self.assertFalse(editor.isVisible())
        self.assertIn("broken.pdf", v.status.text())

    def test_clipboard_kinds_keyboard_and_pins(self):
        v = self.v
        for text in ("A plain note", "https://example.com/a", "#0A84FF", "Second note"):
            v.history.add(Clip(text, text, len(text)))
        v.refresh()
        self.assertEqual([clip.kind() for clip in v.history.items], ["Text", "Colors", "Links", "Text"])
        self.assertEqual({n: v.kind.counts[n] for n in ("All", "Text", "Links", "Colors")},
                         {"All": 4, "Text": 2, "Links": 1, "Colors": 1})
        v.kind.setCurrentText("Colors")
        self.assertEqual([clip.label for clip in v.visible_clips], ["#0A84FF"])
        v.kind.setCurrentText("All")
        with patch("pacecrest.protect", lambda raw, decrypt=False: raw[::-1]):
            v.pinned_file = self.folder / "pinned.dat"
            v.cards.itemDelegate().on_mark = "pin"
            v.toggle(v.cards.item(2))
            v.cards.itemDelegate().on_mark = ""
            self.assertNotIn(b"plain", v.pinned_file.read_bytes()[::-1])    # Only pinned clips reach the disk.
            v.clear()
            self.assertEqual([clip.label for clip in v.history.items], ["https://example.com/a"])
            v.history.items, v.kept = [], []
            v.pins.clear()
            v.load_pins()
            self.assertEqual([clip.label for clip in v.pins], ["https://example.com/a"])
            v.cards.itemDelegate().on_mark = "drop"
            v.refresh()
            v.toggle(v.cards.item(0))
            self.assertFalse(v.pinned_file.exists())
        v.cards.itemDelegate().on_mark = ""
        for text in ("red bike", "red car"):
            v.history.add(Clip(text, text, 8))
        v.search.setText("red")
        v.search.step.emit(1)
        v.search.returnPressed.emit()
        self.assertEqual(v.cb.text(), "red bike")

    def test_colors(self):
        for text, found in (("#abc", "#aabbcc"), (" rgb(10, 132, 255) ", "#0a84ff"), ("rgba(0,0,0,.5)", "#000000"),
                            ("rgb(300,0,0)", ""), ("#12", ""), ("issue #123456", ""), ("#0a84ff80", "#0a84ff")):
            self.assertEqual(color_of(text), found, text)
        self.assertEqual(free_name(self.folder, "a", ".pdf").name, "a.pdf")


if __name__ == "__main__":
    unittest.main()

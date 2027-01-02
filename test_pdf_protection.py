"""Issue #6: a protected PDF must not be saved unprotected without the person knowing."""
import io
import unittest
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions as May

from services.convert import Trouble
from services.pdfedit import KEEP, NEW, REMOVE, Locked, PdfPlan
from services.pdfview import PdfView
from test_documents import Files, ScreenTest, words
from ui.physics import clock

UNICODE = "p\u00e4ss \u5bc6\u7801 \U0001f511"


class Protected(Files):
    def locked(self, name, user, *pages, owner=None, algorithm="AES-256", **more):
        plain = self.pdf("plain-" + name, *(pages or ("one",)))
        writer = PdfWriter(clone_from=str(plain))
        writer.encrypt(user, owner, algorithm=algorithm, **more)
        writer.write(str(self.folder / name))
        plain.unlink()
        return self.folder / name

    def plan(self, *files):
        plan = PdfPlan()
        for path, password in files:
            plan.add(path, password)
        return plan

    def assert_locked(self, path, password, pages):
        reader = PdfReader(str(path))
        self.assertTrue(reader.is_encrypted)
        self.assertEqual((reader.trailer["/Encrypt"]["/V"], reader.trailer["/Encrypt"]["/R"]), (5, 6))
        for wrong in ("", "wrong"):
            self.assertFalse(PdfReader(str(path)).decrypt(wrong))
        self.assertEqual(words(path, password), pages)

    def nothing_new(self, *names):
        self.assertEqual(sorted(p.name for p in self.folder.iterdir() if not p.name.startswith("part.")),
                         sorted(names))


class ProtectionTest(Protected):
    def test_keeps_the_password_by_default(self):
        for algorithm in ("AES-256", "AES-128"):
            source = self.locked(f"{algorithm}.pdf", UNICODE, "one", "two", algorithm=algorithm)
            before = source.read_bytes()
            out = self.folder / f"out-{algorithm}.pdf"
            self.plan((source, UNICODE)).save(out)
            self.assert_locked(out, UNICODE, ["one", "two"])
            view = PdfView(out.read_bytes(), UNICODE)       # A second reader, the one the editor draws with.
            view.close()
            self.assertEqual(source.read_bytes(), before)

    def test_no_password_in_logs(self):
        source = self.locked("a.pdf", UNICODE)
        with self.assertNoLogs(level="WARNING"):
            self.plan((source, UNICODE)).save(self.folder / "out.pdf")

    def test_page_work_keeps_it(self):
        plan = self.plan((self.locked("a.pdf", "key", "one", "two", "three"), "key"))
        plan.order([2, 0, 1])
        plan.turn({0}, 90)
        plan.delete({1})
        plan.save(self.folder / "all.pdf")
        plan.save(self.folder / "part.out.pdf", {1})
        self.assert_locked(self.folder / "all.pdf", "key", ["three", "two"])
        self.assert_locked(self.folder / "part.out.pdf", "key", ["two"])

    def test_change_and_remove(self):
        plan = self.plan((self.locked("a.pdf", "key"), "key"))
        plan.save(self.folder / "new.pdf", password=UNICODE, protection=NEW)
        self.assert_locked(self.folder / "new.pdf", UNICODE, ["one"])
        self.assertFalse(PdfReader(str(self.folder / "new.pdf")).decrypt("key"))
        with self.assertRaises(Trouble):
            plan.save(self.folder / "open.pdf", protection=REMOVE)
        self.assertFalse((self.folder / "open.pdf").exists())
        plan.save(self.folder / "open.pdf", protection=REMOVE, confirmed=True)
        self.assertFalse(PdfReader(str(self.folder / "open.pdf")).is_encrypted)

    def test_refused_saves_write_nothing(self):
        plan = self.plan((self.locked("a.pdf", "key"), "key"))
        for options in (dict(protection=NEW), dict(password="x"), dict(protection=None),
                        dict(protection=NEW, password="x" * 128)):
            with self.assertRaises(Trouble):
                plan.save(self.folder / "out.pdf", **options)
        with self.assertRaises(Trouble):
            plan.save(self.folder / "a.pdf")            # Never over the original.
        self.nothing_new("a.pdf")

    def test_failures_leave_no_file(self):
        plan = self.plan((self.locked("a.pdf", "key"), "key"))
        out = self.folder / "out.pdf"
        for target, error in (("pypdf.PdfWriter.encrypt", RuntimeError), ("pypdf.PdfWriter.write", OSError),
                              ("services.pdfedit.os.fsync", OSError), ("services.pdfedit.check", ValueError),
                              ("pathlib.Path.rename", OSError)):
            with patch(target, side_effect=error("boom")), self.assertRaises(Trouble):
                plan.save(out)
            self.nothing_new("a.pdf")
        with patch("pypdf.PdfWriter.encrypt", lambda *a, **k: None), self.assertRaises(Trouble):
            plan.save(out)                              # Encryption that silently did nothing is caught.
        self.nothing_new("a.pdf")

    def test_merging(self):
        a, b = self.locked("a.pdf", "one", "A"), self.locked("b.pdf", "two", "B")
        clear = self.pdf("c.pdf", "C")
        mixed = self.plan((clear, ""), (a, "one"))
        mixed.save(self.folder / "mixed.pdf")
        self.assert_locked(self.folder / "mixed.pdf", "one", ["C", "A"])
        mixed.save(self.folder / "clear-only.pdf", {0})
        self.assertFalse(PdfReader(str(self.folder / "clear-only.pdf")).is_encrypted)
        two = self.plan((a, "one"), (b, "two"))
        self.assertFalse(two.keepable())
        with self.assertRaises(Trouble):
            two.save(self.folder / "no.pdf")
        self.assertFalse((self.folder / "no.pdf").exists())
        two.save(self.folder / "both.pdf", password="three", protection=NEW)
        self.assert_locked(self.folder / "both.pdf", "three", ["A", "B"])
        same = self.plan((a, "one"), (self.locked("d.pdf", "one", "D"), "one"))
        same.save(self.folder / "same.pdf")
        self.assert_locked(self.folder / "same.pdf", "one", ["A", "D"])

    def test_owner_password_cannot_be_kept(self):
        plan = self.plan((self.locked("a.pdf", "reader", owner="boss"), "boss"))
        self.assertFalse(plan.keepable())
        with self.assertRaises(Trouble):
            plan.save(self.folder / "out.pdf", protection=KEEP)

    def test_restrictions_stay(self):
        source = self.locked("a.pdf", "", owner="boss", permissions_flag=May.PRINT)
        plan = self.plan((source, ""))
        plan.save(self.folder / "out.pdf")
        made = PdfReader(str(self.folder / "out.pdf"))
        self.assertTrue(made.is_encrypted and made.decrypt(""))
        self.assertEqual(made.user_access_permissions, PdfReader(str(source)).user_access_permissions)

    def test_bad_input(self):
        source = self.locked("a.pdf", "key")
        for password in ("", "wrong"):
            with self.assertRaises(Locked):
                PdfPlan().add(source, password)
        broken = self.folder / "broken.pdf"
        broken.write_bytes(source.read_bytes()[:200])
        with self.assertRaises(Trouble):
            PdfPlan().add(broken, "key")
        self.assertNotIn("key", repr(self.plan((source, "key")).locks))


class ProtectionScreenTest(Protected, ScreenTest):
    def edit(self, *files):
        passwords = dict(files)
        with patch("ui.pdfeditor.QInputDialog.getText",
                   lambda *a, **k: (next(v for n, v in passwords.items() if n.name in a[2]), True)):
            self.v.edit_pdf([str(path) for path, _ in files])
        clock.settle()
        self.app.processEvents()
        self.v.editor.ask_where = lambda suggestion: suggestion
        return self.v.editor

    def test_default_cancel_and_confirm(self):
        editor = self.edit((self.locked("a.pdf", "key"), "key"))
        self.assertEqual(editor.choice(), KEEP)
        self.assertTrue(editor.protection.isVisible() and editor.badge.isVisible() and not editor.lock.isVisible())
        editor.choices[REMOVE].click()
        self.assertIn("anyone with access", editor.warning.text())
        with patch.object(editor, "confirm_removal", return_value=False):
            editor.save(None)
        self.nothing_new("a.pdf")
        editor.choices[NEW].click()
        editor.lock.setText("fresh")
        editor.again.setText("typo")
        editor.save(None)
        self.nothing_new("a.pdf")
        self.assertIn("do not match", editor.note.text())
        editor.again.setText("fresh")
        editor.save(None)
        self.assert_locked(self.folder / "a (edited).pdf", "fresh", ["one"])
        with patch.object(editor, "confirm_removal", return_value=True):
            editor.choices[REMOVE].click()
            editor.save({0})
        self.assertFalse(PdfReader(str(self.folder / "a (pages).pdf")).is_encrypted)

    def test_the_question_defaults_to_not_removing(self):
        editor = self.edit((self.locked("a.pdf", "key"), "key"))
        seen = []

        def answer(box):
            seen.append((box.text(), box.defaultButton().text().replace("&", "")))

        with patch("ui.pdfeditor.QMessageBox.exec", answer):
            self.assertFalse(editor.confirm_removal())
        self.assertIn("anyone with access", seen[0][0])
        self.assertEqual(seen[0][1], "Cancel")

    def test_the_person_chooses_where_to_save(self):
        editor = self.edit((self.locked("a.pdf", "key"), "key"))
        del editor.ask_where
        dialog = "ui.pdfeditor.QFileDialog.getSaveFileName"
        with patch(dialog, return_value=("", "")):
            editor.save(None)
        self.nothing_new("a.pdf")
        other = self.folder / "other"
        other.mkdir()
        with patch(dialog, return_value=(str(other / "mine"), "")):
            editor.save(None)
        self.assert_locked(other / "mine.pdf", "key", ["one"])
        before = (self.folder / "a.pdf").read_bytes()
        with patch(dialog, return_value=(str(self.folder / "a.pdf"), "")):
            editor.save(None)                           # Choosing the original does not replace it.
        self.assertEqual((self.folder / "a.pdf").read_bytes(), before)
        self.assert_locked(self.folder / "a (2).pdf", "key", ["one"])

    def test_the_password_question_is_not_at_the_top(self):
        places = []

        def answer(editor, *rest):
            places.append(editor.geometry())
            return "key", True

        with patch("ui.pdfeditor.QInputDialog.getText", answer):
            self.v.edit_pdf([str(self.locked("a.pdf", "key"))])
        self.assertGreater(places[0].width(), 600)      # Placed before the question is asked.

    def test_different_passwords_need_a_choice(self):
        editor = self.edit((self.locked("a.pdf", "one"), "one"), (self.locked("b.pdf", "two"), "two"))
        self.assertIsNone(editor.choice())
        self.assertFalse(editor.choices[KEEP].isEnabled())
        editor.save(None)
        self.assertIn("Choose how", editor.note.text())
        self.nothing_new("a.pdf", "b.pdf")


del ScreenTest          # Its tests run in test_documents.

if __name__ == "__main__":
    unittest.main()

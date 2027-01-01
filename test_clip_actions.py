"""The local clipboard actions: what each kind of clip offers and what each action makes."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from history import Clip
from pacecrest import Pacecrest
from services import smart


class Transforms(unittest.TestCase):
    def test_kinds(self):
        for text, kind in {"hello there": smart.TEXT, '{"a": 1}': smart.JSON, "[1, 2]": smart.JSON,
                           "{not json}": smart.TEXT, "https://example.com/x": smart.URL, "www.example.com": smart.URL,
                           "ann@example.com": smart.EMAIL, "mailto:ann@example.com": smart.EMAIL,
                           r"C:\Users\Ann\a file.txt": smart.PATH, r'"D:\x\y.png"': smart.PATH,
                           r"\\server\share\a.docx": smart.PATH, "def f(x):\n    return x(1)\n": smart.CODE,
                           "const a = 1;\nif (a) {\n  go();\n}": smart.CODE,
                           "Dear Ann,\nSee you on Friday.\nBest, Ben": smart.TEXT}.items():
            with self.subTest(text=text):
                self.assertEqual(smart.kind_of(text), kind)

    def test_tracking_goes_and_everything_else_stays_as_written(self):
        link, gone = smart.clean_link("https://shop.example/p?id=7&utm_source=a&q=a%20b&fbclid=xyz#top")
        self.assertEqual((link, gone), ("https://shop.example/p?id=7&q=a%20b#top", ["utm_source", "fbclid"]))
        self.assertEqual(smart.clean_link("https://youtu.be/abc?si=123&t=42")[0], "https://youtu.be/abc?t=42")
        # "si" means something on other sites, and sign-in values are never touched.
        for keep in ("https://example.com/?si=1", "https://example.com/?token=abc&code=9&state=z",
                     "https://example.com/plain"):
            self.assertEqual(smart.clean_link(keep), (keep, []))
        for signed in ("https://b.example/f?X-Amz-Signature=0a&utm_source=x", "https://b.example/f?sig=1&fbclid=2"):
            with self.assertRaises(ValueError):
                smart.clean_link(signed)

    def test_json(self):
        text = '{"b": [1, {"c": null, "d": "yes"}], "a": true, "e": {}}'
        self.assertEqual(json.loads(smart.format_json(text)), json.loads(text))
        self.assertEqual(smart.minify_json('{ "a" : 1 }'), '{"a":1}')
        self.assertIn("Valid JSON", smart.check_json(text))
        with self.assertRaisesRegex(ValueError, "line 1"):
            smart.check_json("{oops}")
        self.assertEqual(smart.to_yaml(text), 'b:\n  - 1\n  - c: null\n    d: "yes"\na: true\ne: {}')
        self.assertEqual(smart.compare('{"a":1,"b":2}', '{"b":2,"a":1}', True), "No differences")
        self.assertIn('+  "a": 3', smart.compare('{"a":1}', '{"a":3}', True))

    def test_text(self):
        self.assertEqual(smart.squeeze("  a   b  \n\n\n\nc  "), "  a b\n\nc")
        self.assertEqual(smart.sentence("HELLO. how are YOU"), "Hello. How are you")
        self.assertEqual(smart.merge(["a\n", "b"]), "a\nb")
        self.assertEqual(smart.without_repeats(["a\nb", "b\nc"]), "a\nb\nc")
        self.assertIn("-two", smart.compare("one\ntwo", "one\nthree"))
        self.assertEqual(smart.domain("ann@Example.COM"), "example.com")
        self.assertEqual(smart.domain("www.example.com/x"), "www.example.com")

    def test_code_is_only_read(self):
        self.assertEqual(smart.format_code("x = 1   \ny = 2  ", smart.CODE), "x = 1\ny = 2")
        self.assertIn("<b>", smart.format_code("<a><b>1</b></a>", smart.CODE))
        with self.assertRaises(ValueError):
            smart.format_code('<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>', smart.CODE)
        for path in ("run.EXE", "a.ps1", "a.lnk", r"C:\x\y.bat"):
            self.assertTrue(smart.runs(path), path)
        self.assertFalse(smart.runs("notes.txt"))


class Actions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        if os.name == "nt":
            self.skipTest("Avoid changing the real Windows clipboard")
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        home = patch.dict(os.environ, {"HOME": temporary.name, "APPDATA": temporary.name,
                                       "LOCALAPPDATA": temporary.name})
        home.start()
        self.addCleanup(home.stop)
        self.v = Pacecrest()
        self.addCleanup(self.app.clipboard().clear)
        self.addCleanup(self.v.notch.hide)
        self.v.notch.click()
        self.v.open_page("Clipboard")

    def choose(self, *values):
        v = self.v
        clips = [Clip(str(value)[:80], value, 10) for value in values]
        v.history.items = clips[:]
        v.history.selected = clips[:]
        v.refresh()
        page = v.clip_page
        return ([label for label, *_ in page.chosen_acts],
                {action.text(): action for action in page.menu.actions()})

    def test_each_kind_has_its_own_actions(self):
        picture = QImage(8, 8, QImage.Format_RGB32)
        cases = {"plain words": (["Summarize (AI)", "Fix writing (AI)"], "Count words"),
                 '{"a": 1}': (["Format", "Validate"], "Convert to YAML"),
                 "https://example.com/?utm_source=x": (["Open", "Clean link"], "QR code"),
                 "ann@example.com": (["Write email", "Copy domain"], "Add to project"),
                 "def f():\n    return g()\n": (["Tidy", "Explain (AI)"], "Count words"),
                 r"C:\Temp\a.txt": (["Open", "Show in folder"], "Copy file name")}
        for value, (bar, menu) in cases.items():
            with self.subTest(value=value):
                shown, more = self.choose(value)
                self.assertEqual(shown, bar)
                self.assertIn(menu, more)
        shown, more = self.choose(picture)
        self.assertFalse(shown)
        self.assertTrue({"Scan QR code", "Mark up\u2026", "Add to Shelf\u2026"} <= set(more))
        self.assertFalse(self.v.clip_page.read.isHidden() or self.v.clip_page.save.isHidden())
        shown, more = self.choose("one", "two")
        self.assertFalse(shown)
        self.assertTrue({"Compare", "Merge", "Merge without repeated lines"} <= set(more))
        self.assertIn("Compare JSON", self.choose('{"a":1}', '{"a":2}')[1])

    def test_a_result_is_shown_first_and_copied_only_when_asked(self):
        self.app.clipboard().setText("untouched")
        self.choose('{"a":1}')
        page = self.v.clip_page
        page.acts[0].click()
        self.assertFalse(page.result.isHidden())
        self.assertTrue(page.cards.isHidden())
        self.assertEqual(page.result.paper.toPlainText(), '{\n  "a": 1\n}')
        self.assertEqual(self.app.clipboard().text(), "untouched")
        page.result.take.click()
        self.assertEqual(self.app.clipboard().text(), '{\n  "a": 1\n}')
        page.result.back.click()
        self.assertEqual((page.result.isHidden(), page.cards.isHidden(), page.result.paper.toPlainText()),
                         (True, False, ""))

    def test_the_cleaned_link_is_previewed(self):
        self.app.clipboard().setText("untouched")
        self.choose("https://example.com/?id=1&utm_medium=mail")
        self.v.clip_page.acts[1].click()
        self.assertEqual(self.app.clipboard().text(), "untouched")
        self.v.clip_page.result.take.click()
        self.assertEqual(self.app.clipboard().text(), "https://example.com/?id=1")

    def test_ai_actions_send_the_chosen_clip_and_only_on_click(self):
        sent = []
        self.v.ask.put = lambda order, shown: sent.append(order)
        self.choose("please shorten me")
        self.assertFalse(sent)
        self.v.clip_page.acts[0].click()
        self.assertEqual(len(sent), 1)
        self.assertIn("please shorten me", sent[0])

    def test_ai_refuses_a_secret_from_anywhere(self):
        sent = []
        self.v.ask.put = lambda order, shown: sent.append(order)
        self.app.clipboard().setText("password = 'correct horse'")
        self.v.ask.work_on_copy("Summarize")
        self.assertFalse(sent)
        self.assertIn("not sent", self.v.ask.trouble)
        self.v.translate.send = lambda: sent.append("translate")
        self.v.translate.paste()
        self.assertFalse(sent)

    def test_paths_open_only_what_is_safe(self):
        opened = []
        self.v.browse = lambda url: opened.append(url) or True
        program = self.folder / "tool.bat"
        note = self.folder / "note.txt"
        program.write_text("echo hi")
        note.write_text("hello")
        self.choose(program)                                    # A file reference, as projects give them.
        self.v.clip_page.acts[0].click()
        self.assertFalse(opened)
        self.assertIn("not opened", self.v.status.text())
        _, more = self.choose(note)
        more["Preview"].trigger()
        self.assertEqual(self.v.clip_page.result.paper.toPlainText(), "hello")
        self.v.clip_page.close_result()
        self.v.clip_page.acts[0].click()
        self.assertEqual(opened, [QUrl.fromLocalFile(str(note))])

    def test_a_qr_code_in_a_picture_is_read(self):
        try:
            import zxingcpp  # noqa: F401
        except ImportError:
            self.skipTest("the code reader is not installed")
        import segno
        rows = segno.make("https://example.com/qr", error="m", micro=False).matrix
        picture = QImage((len(rows) + 8) * 6, (len(rows) + 8) * 6, QImage.Format_RGB32)
        picture.fill(QColor("white"))
        paint = QPainter(picture)
        for y, row in enumerate(rows):
            for x, dark in enumerate(row):
                if dark:
                    paint.fillRect((x + 4) * 6, (y + 4) * 6, 6, 6, QColor("black"))
        paint.end()
        _, more = self.choose(picture)
        more["Scan QR code"].trigger()
        self.assertEqual(self.v.clip_page.result.paper.toPlainText(), "https://example.com/qr")

    def test_an_export_says_when_it_holds_a_secret(self):
        page = self.v.projects
        page.items.append(Clip("note", "password = 'correct horse'", 30))
        with patch("projects.QFileDialog.getExistingDirectory", return_value=str(self.folder)):
            page.export()
        self.assertIn("password or key", self.v.status.text())

    def test_a_clip_is_checked_for_secrets_only_once(self):
        self.v.capture.setChecked(True)
        self.app.clipboard().setText("ordinary words " * 1000)
        with patch("services.guard.classify") as check:
            self.v.rows()
            self.v.rows()
            for clip in self.v.history.items:
                self.assertTrue(self.v.guard.eligible(clip))
        self.assertFalse(check.called)

    def test_large_items_stay_responsive(self):
        v = self.v
        for number in range(24):
            self.app.clipboard().setText(f"{number} " + "a long line of ordinary words. " * 3000)
        v.capture.setChecked(True)
        start = time.perf_counter()
        self.app.clipboard().setText("another " * 50_000)          # 400 thousand characters
        self.assertLess(time.perf_counter() - start, 3)
        v.history.selected = v.history.items[:1]
        start = time.perf_counter()
        v.refresh()
        self.assertLess(time.perf_counter() - start, 2)


if __name__ == "__main__":
    unittest.main()

"""Clipboard privacy: detection, capture, undo, expiry and everything secrets must stay out of.

Every credential here is made up on the spot or is a published test number. None opens anything.
"""
import contextlib
import io
import json
import os
import random
import string
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from history import Clip
from pacecrest import Pacecrest
from project_store import export_notes
from services import sensitive
from services.guard import NOTICE, Recovery
from services.hello import AVAILABLE, NONE, UNSURE


def made(prefix, length, alphabet=string.ascii_letters + string.digits):
    """A synthetic key: the right shape, random content."""
    chooser = random.Random(f"{prefix}{length}")
    return prefix + "".join(chooser.choice(alphabet) for _ in range(length))


KEYS = {"Google": made("AIza", 35), "OpenAI": made("sk-proj-", 48), "Claude": made("sk-ant-api03-", 80),
        "Grok": made("xai-", 60), "GitHub": made("ghp_", 36), "GitHub fine": made("github_pat_", 50),
        "AWS": made("AKIA", 16, string.ascii_uppercase), "Slack": made("xoxb-", 40), "Stripe": made("sk_test_", 30),
        "JWT": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ0ZXN0In0." + made("", 20),
        "unknown": made("", 40)}
CARDS = ("4111 1111 1111 1111", "4111-1111-1111-1111", "5555555555554444", "378282246310005", "6011111111111117")
PEM = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END OPENSSH PRIVATE KEY-----"
EMBEDDED = {"in JSON": json.dumps({"service": "x", "apiKey": KEYS["Google"]}),
            "several": f"one {KEYS['GitHub']}\ntwo {KEYS['OpenAI']}\n",
            "private key": f"notes\n{PEM}\n",
            "in an address": f"https://example.com/cb?access_token={made('', 32)}&page=2",
            "sign in address": "https://ann:S3cret-pass@example.com/x",
            "database": "postgres://app:pa55word@db.local:5432/shop",
            "connection string": "Server=db;Database=shop;User Id=sa;Password=Str0ng!Pass;",
            ".env": "DEBUG=1\nDB_PASSWORD=hunter2\n",
            "in code": 'client = Client(password="correct horse")',
            "bearer": "Authorization: Bearer " + made("", 40),
            "SIN": "SIN 046 454 286",
            "recovery": "Recovery codes\nab12c-9fk3q\n77aa1-b2c3d\n"}
ORDINARY = ("Meet at 5pm on Friday", "https://youtu.be/dQw4w9WgXcQ?si=abcdEFGH1234", "+1 416 555 0199",
            "d670460b4b4aece5915caf5c68d12f560a9fe3e4", "550e8400-e29b-41d4-a716-446655440000",
            r"C:\Users\Ann\Documents\Report2024.final.docx", "token = get_token()", "max_tokens = 4000",
            "Your password is incorrect", "password: str", "api_key = os.environ['KEY']", "Order 1234567890123456",
            "#0a84ff", "if key == Qt.Key_Escape:\n    self.close()")


class Detection(unittest.TestCase):
    def test_made_up_keys_are_caught(self):
        for name, key in KEYS.items():
            for text in (key, f"here it is: {key} thanks"):
                if name == "unknown" and text != key:
                    continue                        # Only a lone word of unknown shape is judged.
                with self.subTest(name=name, text=text[:12]):
                    self.assertIn(sensitive.classify(text), (sensitive.SENSITIVE, sensitive.POTENTIAL))

    def test_cards_need_a_right_check_digit(self):
        for card in CARDS:
            self.assertEqual(sensitive.classify(card), sensitive.SENSITIVE, card)
        self.assertEqual(sensitive.classify("4111 1111 1111 1112"), sensitive.ORDINARY)

    def test_secrets_inside_other_text(self):
        for name, text in EMBEDDED.items():
            with self.subTest(name):
                self.assertEqual(sensitive.classify(text), sensitive.SENSITIVE)

    def test_everyday_text_is_ordinary(self):
        for text in ORDINARY:
            with self.subTest(text=text):
                self.assertEqual(sensitive.classify(text), sensitive.ORDINARY)

    def test_hidden_in_markup_and_split_by_unseen_characters(self):
        page = f'<div><input type="hidden" value="{KEYS["Google"]}">Hello</div>'
        self.assertEqual(sensitive.classify("Hello", page), sensitive.SENSITIVE)
        key = KEYS["OpenAI"]
        self.assertEqual(sensitive.classify(key[:6] + "\u200b" + key[6:]), sensitive.SENSITIVE)

    def test_what_cannot_be_checked_is_not_called_safe(self):
        self.assertEqual(sensitive.classify("a" * (sensitive.LONGEST + 1)), sensitive.UNCLASSIFIED)
        with patch.object(sensitive, "findings", side_effect=RuntimeError(KEYS["GitHub"])):
            self.assertEqual(sensitive.classify("anything"), sensitive.UNCLASSIFIED)

    def test_redaction_keeps_only_what_is_clean(self):
        self.assertEqual(sensitive.redact("HOST=db\nDB_PASSWORD=hunter2"), "HOST=db\nDB_PASSWORD=[removed]")
        self.assertEqual(sensitive.redact(KEYS["GitHub"]), "")
        self.assertNotIn("b3BlbnNz", sensitive.redact(f"start\n{PEM}"))

    def test_long_hostile_text_stays_quick(self):
        for text in ("token:" * 80_000, "?key=" * 99_000, "eyJ" * 160_000, "ab+." * 124_000, "1234 " * 99_000):
            start = time.perf_counter()
            sensitive.classify(text)
            self.assertLess(time.perf_counter() - start, 4, text[:8])

    def test_recovery_expires_and_is_given_once(self):
        now = [100.0]
        held = Recovery(lambda: now[0])
        held.keep("first", 10)
        held.keep("second", 10)                     # A second clear replaces the first.
        now[0] += 9.9
        self.assertEqual(held.take(), "second")
        self.assertIsNone(held.take())
        held.keep("third", 10)
        now[0] += 10
        self.assertFalse(held.waiting)
        self.assertIsNone(held.take())
        held.keep("nothing", 0)
        self.assertIsNone(held.take())


class InTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        home = patch.dict(os.environ, {"HOME": temporary.name, "APPDATA": temporary.name,
                                       "LOCALAPPDATA": temporary.name})
        home.start()
        self.addCleanup(home.stop)
        if os.name == "nt":
            self.skipTest("Avoid changing the real Windows clipboard")
        v = self.v = Pacecrest()
        self.addCleanup(self.close)
        v.options.hello.setChecked(False)
        v.capture.setChecked(True)

    def close(self):
        self.v.guard.forget()
        self.v.guard.expiry.stop()
        self.v.cb.dataChanged.disconnect(self.v.read)
        self.v.cb.dataChanged.disconnect(self.v.guard.changed)
        self.v.notch.hide()
        self.app.clipboard().clear()

    def copy(self, value):
        """Copy the way another program does."""
        if isinstance(value, QMimeData):
            self.app.clipboard().setMimeData(value)
        elif isinstance(value, QImage):
            self.app.clipboard().setImage(value)
        else:
            self.app.clipboard().setText(value)
        self.app.processEvents()

    def values(self):
        return [clip.value for clip in self.v.history.items]

    def said(self):
        return self.v.status.text() + " " + self.v.undo.text()

    def test_ordinary_text_is_kept_and_normal_paste_still_works(self):
        self.copy("Buy milk")
        self.assertEqual(self.values(), ["Buy milk"])
        self.assertEqual(self.app.clipboard().text(), "Buy milk")

    def test_secrets_are_left_on_the_clipboard_but_never_kept(self):
        every = [*KEYS.values(), *CARDS, *EMBEDDED.values()]
        for secret in every:
            self.copy(secret)
            self.assertEqual(self.app.clipboard().text(), secret)       # Windows copy and paste are untouched.
        self.assertFalse(self.v.history.items or self.v.history.queue or self.v.history.selected)
        self.assertFalse(self.v.visible_clips)

    def test_the_notice_says_nothing_about_the_secret(self):
        self.v.notch.click()
        self.v.open_page("Clipboard")
        self.copy(KEYS["OpenAI"])
        self.assertEqual(self.v.status.text(), NOTICE)
        self.assertNotIn(KEYS["OpenAI"][-6:], self.said())

    def test_secret_in_rich_text_excludes_the_whole_item(self):
        data = QMimeData()
        data.setText("Welcome")
        data.setHtml(f'<a href="https://x.example/?k=1" data-key="{KEYS["GitHub"]}">Welcome</a>')
        self.copy(data)
        self.assertFalse(self.v.history.items)

    def test_clear_brings_back_only_ordinary_items(self):
        picture = QImage(4, 4, QImage.Format_RGB32)
        picture.fill(QColor("red"))
        self.copy("first")
        self.copy(picture)
        self.copy("second")
        self.v.history.add(Clip("slipped in", EMBEDDED[".env"], 40))  # As if an older rule had let it in.
        self.v.clear()
        self.assertFalse(self.v.history.items)
        self.assertIn("restored for 10 seconds", self.v.status.text())
        self.v.undo_clear()
        self.assertEqual(self.values(), ["second", "first"])           # No picture, no secret.

    def test_undo_expires(self):
        now = [50.0]
        self.v.guard.recovery.clock = lambda: now[0]
        self.copy("soon gone")
        self.v.clear()
        now[0] += 11
        self.v.undo_clear()
        self.assertFalse(self.v.history.items)
        self.assertIn("too late", self.v.status.text())

    def test_the_timer_takes_the_button_away(self):
        self.v.guard.undo_for = .05
        self.copy("brief")
        self.v.clear()
        until = time.monotonic() + 3
        while self.v.guard.recovery.what is not None and time.monotonic() < until:
            self.app.processEvents()
        self.assertIsNone(self.v.restore_clear)
        self.assertTrue(self.v.undo.isHidden())

    def test_a_second_clear_replaces_the_first(self):
        self.copy("old")
        self.v.clear()
        self.copy("new")
        self.v.clear()
        self.v.undo_clear()
        self.assertEqual(self.values(), ["new"])

    def test_lock_sleep_and_quit_drop_what_was_cleared(self):
        for leave in (self.v.left_the_pc, self.v.shut_down):
            self.copy("private enough")
            self.v.clear()
            restore = self.v.restore_clear
            leave()
            self.assertTrue(self.v.undo.isHidden())
            restore()
            self.assertFalse(self.v.history.items)
            if leave == self.v.shut_down:
                break

    def test_undo_keeps_the_newer_clipboard(self):
        self.copy("before")
        self.v.clear()
        self.copy("after")
        self.v.undo_clear()
        self.assertEqual(self.values(), ["after", "before"])
        self.assertEqual(self.app.clipboard().text(), "after")

    def test_strict_mode_and_protection_off_disable_undo(self):
        self.v.options.undo_for.setCurrentText("Off (strict)")
        self.copy("one")
        self.v.clear()
        self.assertTrue(self.v.undo.isHidden())
        self.v.options.undo_for.setCurrentText("10 seconds")
        self.v.options.protect.setChecked(False)
        self.copy("two")
        self.v.clear()
        self.assertTrue(self.v.undo.isHidden())

    def with_hello(self, state, verified):
        v = self.v
        v.options.hello.setChecked(True)
        asked = []
        v.hello.available = lambda answer: answer(state)
        v.hello.verify = lambda hwnd, message, answer: (asked.append(message), answer(verified))
        self.copy("behind Hello")
        v.clear()
        v.undo_clear()
        return asked, self.values()

    def test_windows_hello_success(self):
        asked, values = self.with_hello(AVAILABLE, True)
        self.assertTrue(asked)
        self.assertEqual(values, ["behind Hello"])

    def test_windows_hello_failure_or_cancel(self):
        for state in (AVAILABLE, UNSURE):
            _, values = self.with_hello(state, False)
            self.assertFalse(values)
            self.assertFalse(self.v.guard.recovery.waiting)

    def test_windows_hello_missing(self):
        self.v.options.hello_chosen = False
        v = self.v
        v.options.hello.setChecked(True)
        v.options.hello_chosen = False                  # On by default, never set by the person.
        v.hello.available = lambda answer: answer(NONE)
        self.copy("no Hello here")
        v.clear()
        v.undo_clear()
        self.assertEqual(self.values(), ["no Hello here"])
        v.options.hello_chosen = True                   # Asked for, so its absence closes the door.
        v.clear()
        v.undo_clear()
        self.assertFalse(self.values())

    def test_locked_or_expired_while_hello_was_asking(self):
        v = self.v
        v.options.hello.setChecked(True)
        v.hello.available = lambda answer: answer(AVAILABLE)
        waiting = []
        v.hello.verify = lambda hwnd, message, answer: waiting.append(answer)
        self.copy("asked about")
        v.clear()
        v.undo_clear()
        v.left_the_pc()
        waiting.pop()(True)
        self.assertFalse(v.history.items)

    def test_old_pins_with_secrets_are_removed_from_disk_too(self):
        v = self.v
        with patch("pacecrest.protect", lambda raw, decrypt=False: raw[::-1]), \
                patch("project_store.protect", lambda raw, decrypt=False: raw[::-1]):
            v.pinned_file = self.folder / "pinned.dat"
            rows = [["text", "keep me"], ["text", EMBEDDED["database"]]]
            v.pinned_file.write_bytes(json.dumps(rows).encode()[::-1])
            v.history.items, v.kept = [], []
            v.pins.clear()
            v.folder = self.folder
            old = self.folder / "before-restore" / "pinned.dat"
            old.parent.mkdir()
            old.write_bytes(json.dumps(rows).encode()[::-1])
            v.load_pins()
            self.assertNotIn(b"pa55word", old.read_bytes()[::-1])
            self.assertEqual(self.values(), ["keep me"])
            self.assertNotIn(b"pa55word", v.pinned_file.read_bytes()[::-1])

    def test_search_queue_projects_and_exports_stay_clean(self):
        v = self.v
        self.copy("apple note")
        self.copy(KEYS["GitHub"])
        v.history.selected = v.history.items[:]
        v.history.enqueue()
        self.assertNotIn(KEYS["GitHub"], [clip.value for clip in v.history.queue])
        self.assertNotIn(KEYS["GitHub"], " ".join(row.name + row.words for row in v.rows()))
        v.projects.groups["Research"] = [Clip("typed", EMBEDDED[".env"], 30), Clip("ok", "ok", 2)]
        self.assertNotIn("hunter2", " ".join(row.words for row in v.rows() if row.head == "Projects"))
        export_notes(self.folder / "out", "x", v.history.items)
        self.assertNotIn(KEYS["GitHub"], (self.folder / "out" / "Notes.md").read_text(encoding="utf-8"))

    def test_a_secret_is_removed_from_the_clipboard_after_its_time(self):
        self.copy(KEYS["Grok"])
        self.assertTrue(self.v.guard.expiry.isActive())
        self.assertEqual(self.v.guard.expiry.interval(), 60_000)
        self.assertTrue(self.v.guard.expire())
        self.assertEqual(self.app.clipboard().text(), "")

    def test_an_old_timer_never_removes_something_newer(self):
        self.copy(KEYS["Grok"])
        stamp = self.v.guard.secret_stamp
        self.copy("newer and harmless")
        self.v.guard.secret_stamp = stamp                   # As if the timer had not noticed.
        self.assertFalse(self.v.guard.expire())
        self.assertEqual(self.app.clipboard().text(), "newer and harmless")

    def test_manual_expiry_and_clear_history(self):
        self.v.options.expiry.setCurrentText("Leave it until I clear it")
        self.copy(KEYS["Grok"])
        self.assertFalse(self.v.guard.expiry.isActive())
        self.assertEqual(self.app.clipboard().text(), KEYS["Grok"])
        self.v.clear()
        self.assertEqual(self.app.clipboard().text(), "")

    def test_clear_leaves_an_ordinary_clipboard_alone(self):
        self.copy("stays on the clipboard")
        self.v.clear()
        self.assertEqual(self.app.clipboard().text(), "stays on the clipboard")

    def test_many_quick_changes(self):
        for number in range(60):
            self.copy(f"note {number}" if number % 2 else made("ghp_", 36 + number % 3))
        self.assertTrue(all(str(value).startswith("note ") for value in self.values()))
        self.assertEqual(len(self.values()), 24)

    def test_a_failing_check_keeps_nothing_and_quotes_nothing(self):
        out, errors = io.StringIO(), io.StringIO()
        with patch.object(sensitive, "findings", side_effect=ValueError(KEYS["GitHub"])), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            self.copy("text " + KEYS["GitHub"])
        self.assertFalse(self.v.history.items)
        self.assertNotIn(KEYS["GitHub"], out.getvalue() + errors.getvalue() + self.said())

    def test_copying_a_saved_secret_marks_it_and_expires_it(self):
        self.assertTrue(self.v.write(EMBEDDED["connection string"]))      # Such as a snippet.
        formats = self.app.clipboard().mimeData().formats()
        self.assertTrue(any("CanIncludeInClipboardHistory" in name for name in formats))
        self.assertTrue(self.v.guard.expiry.isActive())
        self.assertFalse(self.v.history.items)

    def test_redacted_copy_only_while_the_clipboard_is_unchanged(self):
        self.copy("HOST=db\nDB_PASSWORD=hunter2")
        self.v.keep_redacted()
        self.assertEqual(self.values(), ["HOST=db\nDB_PASSWORD=[removed]"])
        self.v.history.items = []
        self.copy("HOST=db\nDB_PASSWORD=hunter2")
        self.copy("something else")
        self.v.history.items = []
        self.v.keep_redacted()
        self.assertFalse(self.v.history.items)

    def test_delete_all_takes_pins_and_saved_files(self):
        v = self.v
        with patch("pacecrest.protect", lambda raw, decrypt=False: raw[::-1]):
            v.pinned_file = self.folder / "pinned.dat"
            self.copy("pinned one")
            v.pins.add(v.history.items[0])
            v.refresh()
            (self.folder / "before-restore").mkdir()
            (self.folder / "before-restore" / "pinned.dat").write_bytes(b"old")
            v.folder = self.folder
            self.assertTrue(v.pinned_file.exists())
            v.delete_clipboard_data()
        self.assertFalse(v.history.items or v.pins)
        self.assertFalse(v.pinned_file.exists())
        self.assertFalse((self.folder / "before-restore" / "pinned.dat").exists())


if __name__ == "__main__":
    unittest.main()

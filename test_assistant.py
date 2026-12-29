import json
import os
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services import assistant as service
from services.assistant import SERVICES, Assistant, pieces, usable
from ui.ask import AskPage, TranslatePage, as_html

KEY = "made-up-key-123"


class Fake(BaseHTTPRequestHandler):
    """A small stand-in for an AI service, on this computer."""
    seen, words, moved = [], ["Hel", "lo **you**"], []

    def log_message(self, *_):
        pass

    def reply(self, code, data, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/moved/models":
            self.send_response(302)
            self.send_header("Location", "/v1/models?stolen")
            self.end_headers()
        elif "stolen" in self.path:
            self.moved.append(self.headers["Authorization"])
            self.reply(200, b"{}")
        elif self.headers["Authorization"] != f"Bearer {KEY}":
            self.reply(401, b"{}")
        else:
            self.reply(200, json.dumps({"data": [{"id": "models/gemini-3.9-flash"}, {"id": "models/gemini-3.10-flash"},
                                                 {"id": "models/gemini-3.10-flash-image"}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append(body)
        if body["model"] == "busy":
            self.reply(429, b'{"error": "secret detail"}')
            return
        rows = [{"choices": []}] + [{"choices": [{"delta": {"content": w}}]} for w in self.words]
        text = "".join(f"data: {json.dumps(row)}\n\n" for row in rows) + ": note\n\ndata: [DONE]\n\n"
        self.reply(200, text.encode(), "text/event-stream")


def until(good, seconds=5):
    end = time.monotonic() + seconds
    while not good() and time.monotonic() < end:
        QTest.qWait(10)
    return good()


class AssistantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Fake.seen.clear()
        Fake.words = ["Hel", "lo **you**"]
        here = {**SERVICES, "gemini": replace(SERVICES["gemini"], base=self.base + "/v1")}
        change = patch.object(service, "SERVICES", here)
        change.start()
        self.addCleanup(change.stop)

    def connected(self, path=None):
        bot = Assistant(path, lambda raw, decrypt=False: raw[::-1])
        bot.connect_to("gemini", f" {KEY} ")
        self.assertTrue(until(lambda: bot.ready))
        return bot

    def test_models_are_sorted_and_filtered(self):
        self.assertEqual(usable("gemini", ["gemini-3.10-pro", "gemini-3.9-flash", "gemini-3.10-flash", "text-embedding-1",
                                           "gemini-3.10-flash-image"])[0], "gemini-3.10-flash")
        self.assertEqual(usable("openai", ["gpt-9-audio", "gpt-9", "chat-latest", "whisper-1"]), ["chat-latest", "gpt-9"])
        self.assertEqual(usable("ollama", ["anything:7b", "nomic-embed-text"]), ["anything:7b"])

    def test_stream_survives_odd_lines(self):
        self.assertEqual(list(pieces([b"", b": hi", b"data: {broken", b'data: {"choices":[{"delta":{"content":"A"}}]}',
                                      b'data: {"choices":[{"delta":{}}]}', b"data: [DONE]", b'data: {"choices":[]}'])), ["A"])

    def test_key_is_checked_saved_and_forgotten(self):
        with tempfile.TemporaryDirectory() as folder:
            path, said = Path(folder) / "assistant.dat", []
            bot = Assistant(path, lambda raw, decrypt=False: raw[::-1])
            bot.checked.connect(lambda kind, key, found, trouble: said.append(trouble))
            bot.connect_to("gemini", "wrong-key-999")
            self.assertTrue(until(lambda: said))
            self.assertIn("did not accept the key", said[0])
            self.assertFalse(bot.ready or path.exists())
            bot = self.connected(path)
            self.assertEqual(bot.model, "gemini-3.10-flash")
            self.assertNotIn(KEY.encode(), path.read_bytes())
            again = Assistant(path, lambda raw, decrypt=False: raw[::-1])
            self.assertEqual((again.key, again.ready), (KEY, True))
            again.disconnect_service()
            self.assertFalse(path.exists())

    def test_key_never_follows_a_redirect(self):
        away = replace(SERVICES["gemini"], base=self.base + "/moved")
        with self.assertRaises(service.Trouble):
            service.call(away, "/models", KEY)
        self.assertEqual(Fake.moved, [])

    def test_conversation(self):
        self.assertEqual(AskPage(Assistant()).stack.currentIndex(), 1)     # The form comes first.
        page = AskPage(self.connected())
        page.box.setText("Say <b>hello</b>")
        page.send()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual(page.answer(), "Hello **you**")
        shown = page.paper.toPlainText()
        self.assertIn("Say <b>hello</b>", shown)
        self.assertIn("Hello you", shown)
        self.assertEqual([m["role"] for m in Fake.seen[0]["messages"]], ["system", "user"])
        page.box.setText("Again")
        page.send()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual([m["role"] for m in Fake.seen[1]["messages"]], ["system", "user", "assistant", "user"])
        self.app.clipboard().setText("A long note")
        page.work_on_copy("Summarize")
        self.assertIn("A long note", Fake.seen[-1]["messages"][-1]["content"] if until(lambda: len(Fake.seen) == 3) else "")
        page.halt()
        self.assertEqual(page.number, 0)

    def test_trouble_gives_the_question_back(self):
        page = AskPage(self.connected())
        page.assistant.model = "busy"
        page.box.setText("Hello?")
        page.send()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((page.box.text(), page.talk), ("Hello?", []))
        self.assertIn("limit", page.paper.toPlainText())
        self.assertNotIn("secret", page.paper.toPlainText())

    def test_answers_cannot_bring_html(self):
        self.assertNotIn("<img", as_html('Hi <img src="https://example.com/x.png"> there'))

    def test_translation(self):
        page = TranslatePage(self.connected())
        Fake.words = ["Fre", "nch\nGood ", "morning\nSee you"]
        page.source.setPlainText("Bonjour\n\u00c0 bient\u00f4t")
        page.send()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((page.found.text(), page.result.toPlainText()), ("From French", "Good morning\nSee you"))
        self.assertIn("into English", Fake.seen[0]["messages"][0]["content"])
        Fake.words = ["English\nBonjour"]
        page.turn()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((page.language.currentText(), page.result.toPlainText()), ("French", "Bonjour"))
        page.source.setPlainText("x" * 5001)
        page.send()
        self.assertEqual(page.number, 0)

    def test_pages_in_the_notch(self):
        from pacecrest import Pacecrest
        from ui.physics import clock
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        pacecrest = Pacecrest()
        pacecrest.notch.expand()
        for name in ("Ask", "Translate"):
            pacecrest.open_page(name)
            clock.settle()
            self.assertTrue(pacecrest.bar.tabs["Ask"].isChecked())
        from PySide6.QtWidgets import QLineEdit, QListWidget
        actions = pacecrest.tabs.page("Actions")
        box, rows = actions.findChild(QLineEdit), actions.findChild(QListWidget)
        box.setText("trim")
        self.assertEqual(rows.count(), 1)       # No AI is offered before one is connected.
        pacecrest.assistant.kind, pacecrest.assistant.model = "gemini", "m"
        asked = []
        pacecrest.ask_about = asked.append
        box.setText("why is the sky blue")
        self.assertEqual(rows.item(0).text(), "Ask AI: why is the sky blue")
        box.returnPressed.emit()
        self.assertEqual(asked, ["why is the sky blue"])
        pacecrest.notch.close()


if __name__ == "__main__":
    unittest.main()

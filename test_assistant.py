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
from services.assistant import SERVICES, Assistant, Link, own_address, pieces, spares, usable
from ui.ask import AskPage, TranslatePage, as_html

KEY = "made-up-key-123"


class Fake(BaseHTTPRequestHandler):
    """A small stand-in for an AI service, on this computer."""
    seen, words, moved = [], ["Hel", "lo **you**"], []
    troubles = {"busy": (429, b'{"error": "secret detail"}')}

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
        trouble = self.troubles.get(body["model"])
        if trouble:
            self.reply(*trouble)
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
            bot.checked.connect(lambda link, trouble: said.append(trouble))
            bot.connect_to("gemini", "wrong-key-999")
            self.assertTrue(until(lambda: said))
            self.assertIn("did not accept the key", said[0])
            self.assertFalse(bot.ready or path.exists())
            bot = self.connected(path)
            self.assertEqual(bot.model, "gemini-3.10-flash")
            self.assertNotIn(KEY.encode(), path.read_bytes())
            again = Assistant(path, lambda raw, decrypt=False: raw[::-1])
            self.assertEqual((again.links[0].key, again.ready), (KEY, True))
            again.remove(0)
            self.assertFalse(path.exists())

    def test_key_never_follows_a_redirect(self):
        away = replace(SERVICES["gemini"], base=self.base + "/moved")
        with self.assertRaises(service.Trouble):
            service.call(away, "/models", KEY)
        self.assertEqual(Fake.moved, [])

    def test_conversation(self):
        empty = AskPage(Assistant())
        self.assertEqual((empty.chip.text(), empty.panel), ("Connect an AI", None))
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
        page.assistant.links[0].model, page.assistant.links[0].models = "busy", ["busy"]
        page.box.setText("Hello?")
        page.send()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((page.box.text(), page.talk), ("Hello?", []))
        self.assertIn("limit", page.paper.toPlainText())
        self.assertNotIn("secret", page.paper.toPlainText())

    def ask(self, bot):
        """@return the answer, the news about who gave it, and the trouble."""
        got = {"text": "", "news": "", "end": None}
        bot.part.connect(lambda n, text: got.update(text=got["text"] + text))
        bot.answered.connect(lambda n, news: got.update(news=news))
        bot.ended.connect(lambda n, trouble: got.update(end=trouble))
        bot.ask([dict(role="user", content="Hi")])
        self.assertTrue(until(lambda: got["end"] is not None, 12))
        for signal in (bot.part, bot.answered, bot.ended):
            signal.disconnect()
        return got["text"], got["news"], got["end"]

    def several(self, *names):
        """An Assistant with a link for each (kind, model) pair, all on the stand-in."""
        here = {**service.SERVICES, "groq": replace(SERVICES["groq"], base=self.base + "/v1"),
                "openai": replace(SERVICES["openai"], base=self.base + "/v1")}
        change = patch.object(service, "SERVICES", here)
        change.start()
        self.addCleanup(change.stop)
        change = patch.object(service, "AGAIN", .01)
        change.start()
        self.addCleanup(change.stop)
        change = patch.object(Fake, "troubles", {
            "full": (429, b'{"error":{"details":[{"quotaId":"PerDayPerProject"}]}}'), "down": (503, b"{}"),
            "gone": (404, b"{}"), "broke": (402, b"{}"), "refused": (401, b"{}"), "long": (400, b"{}")})
        change.start()
        self.addCleanup(change.stop)
        bot = Assistant()
        bot.links = [Link(kind, KEY, model, [model]) for kind, model in names]
        bot.pass_on = bot.cloud = True        # Automatic fallback is what most of these are about.
        return bot

    def test_the_next_ai_answers(self):
        for model, why in (("full", "limit is reached"), ("down", "overloaded"), ("refused", "did not accept the key"),
                           ("broke", "no credit"), ("long", "refused the request")):
            bot = self.several(("openai", model), ("groq", "good"))
            text, news, trouble = self.ask(bot)
            self.assertEqual((text, trouble), ("Hello **you**", ""), model)
            self.assertIn("Answered by Groq", news)
            self.assertIn(why, news)
        bot = self.several(("openai", "good"), ("groq", "good"))
        self.assertEqual(self.ask(bot)[1], "")          # The first one works, so there is nothing to tell.

    def test_a_limit_is_remembered(self):
        bot = self.several(("openai", "full"), ("groq", "good"))
        self.ask(bot)
        self.assertGreater(bot.rests(bot.links[0]), 3000)
        Fake.seen.clear()
        self.assertIn("resting", self.ask(bot)[1])
        self.assertEqual([body["model"] for body in Fake.seen], ["good"])
        bot.set_pass_on(False)
        self.assertIn("limit", self.ask(bot)[2])

    def test_an_overloaded_model_is_asked_again_and_then_replaced(self):
        bot = self.several(("gemini", "down"))
        bot.links[0].models = ["down", "gemini-3.9-flash", "gemini-3.9-flash-lite", "gemini-3.9-pro"]
        text, news, trouble = self.ask(bot)
        self.assertEqual([body["model"] for body in Fake.seen], ["down", "down", "gemini-3.9-flash"])
        self.assertEqual((text, trouble), ("Hello **you**", ""))
        self.assertIn("gemini-3.9-flash", news)

    def test_a_model_that_is_gone_is_replaced_for_good(self):
        bot = self.several(("gemini", "gone"))
        self.assertEqual(self.ask(bot)[0], "Hello **you**")
        self.assertEqual(bot.model, "gemini-3.10-flash")

    def test_nobody_can_answer(self):
        text, _, trouble = self.ask(self.several(("openai", "down"), ("groq", "full")))
        self.assertEqual(text, "")
        self.assertIn("None of your AIs", trouble)
        self.assertIn("OpenAI is overloaded", trouble)
        self.assertIn("Groq says your limit", trouble)

    def test_half_an_answer_is_not_started_again(self):
        bot = self.several(("openai", "good"), ("groq", "good"))
        with patch.object(service, "pieces", lambda reply: (_ for _ in ()).throw(service.Trouble("x", "busy"))):
            self.assertEqual(self.ask(bot)[0], "")

        def half(reply):
            yield "Half"
            raise service.Trouble("x", "busy")
        with patch.object(service, "pieces", half):
            text, _, trouble = self.ask(bot)
        self.assertEqual(text, "Half")
        self.assertIn("broke off", trouble)

    def test_errors_inside_a_stream(self):
        with self.assertRaises(service.Trouble):
            list(pieces([b'data: [{"error":{"code":503,"message":"overloaded"}}]']))
        self.assertEqual(list(pieces([b'data: {"choices":[{"delta":{"content":[{"type":"thinking","thinking":[]},'
                                      b'{"type":"text","text":"Yes"}]}}]}'])), ["Yes"])

    def test_list_of_ais(self):
        with tempfile.TemporaryDirectory() as folder:
            path, turn = Path(folder) / "assistant.dat", lambda raw, decrypt=False: raw[::-1]
            path.write_bytes(turn(json.dumps(dict(kind="gemini", key=KEY, model="m", models=["m"])).encode()))
            bot = Assistant(path, turn)         # As version 0.15 saved it.
            self.assertEqual((bot.links[0].key, bot.model), (KEY, "m"))
            bot.connect_to("own", KEY, self.base + "/v1/chat/completions")
            self.assertTrue(until(lambda: len(bot.links) == 2))
            self.assertEqual(bot.links[1].service.name, "127.0.0.1")
            bot.raise_link(1)
            bot.choose("gemini-3.9-flash")
            again = Assistant(path, turn)
            self.assertEqual([link.kind for link in again.links], ["own", "gemini"])
            self.assertEqual(again.links[0].model, "gemini-3.9-flash")
            self.assertEqual((again.chosen()[0].kind, again.model), ("gemini", "m"))     # The order is not the choice.
            again.connect_to("own", KEY, self.base + "/v1")      # The same service again: a new key, not a new row.
            self.assertTrue(until(lambda: not again.checking))
            self.assertEqual((len(again.links), again.links[0].model), (2, "gemini-3.9-flash"))
            manage = AskPage(again).manage
            manage.try_all()
            self.assertTrue(until(lambda: manage.test.isEnabled()))
            self.assertEqual(manage.heard_of[again.links[0].id], ("Works", True))
            again.remove(0)
            again.remove(0)
            self.assertFalse(again.ready or path.exists())

    def test_own_addresses(self):
        self.assertEqual(own_address(" https://a.example/v1/chat/completions "), "https://a.example/v1")
        self.assertEqual(own_address("http://localhost:8080/v1/"), "http://localhost:8080/v1")
        for wrong in ("", "a.example/v1", "http://a.example/v1", "ftp://a.example", "https://me:pw@a.example/v1",
                      "https://a.example/v1?key=1", "https://a.example:x/v1"):
            self.assertEqual(own_address(wrong), "", wrong)

    def test_models_of_each_service(self):
        self.assertEqual(usable("openrouter", ["z/big", "a/small:free", "openrouter/free"])[:2], ["openrouter/free", "a/small:free"])
        self.assertEqual(usable("anthropic", ["claude-opus-9", "claude-sonnet-9", "claude-sonnet-8"])[0], "claude-sonnet-9")
        self.assertEqual(usable("groq", ["whisper-large-v3", "llama-guard-4", "openai/gpt-oss-120b"]), ["openai/gpt-oss-120b"])
        self.assertEqual(spares(Link("openai", "", "a", ["a", "b"])), [])       # Another model could cost more.
        self.assertEqual(spares(Link("openrouter", "", "x/y", ["x/y", "a:free"])), [])
        self.assertEqual(spares(Link("gemini", "", "gemini-3-pro", ["gemini-3-pro", "gemini-3.1-flash-lite", "gemini-3-flash",
                                                                   "gemini-3.1-flash"])), ["gemini-3.1-flash", "gemini-3.1-flash-lite"])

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
        pacecrest.open_search()
        clock.settle()
        finder = pacecrest.finder
        finder.box.setText("why is the sky blue")
        self.assertEqual([row.does for row in finder.results.rows], ["Connect an AI first"])
        pacecrest.assistant.links = [Link("gemini", "", "m")]
        asked = []
        pacecrest.ask_about = asked.append
        finder.refresh()
        finder.box.returnPressed.emit()
        self.assertEqual(asked, ["why is the sky blue"])
        pacecrest.notch.close()


if __name__ == "__main__":
    unittest.main()

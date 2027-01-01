"""The Ask workspace: one conversation with any connected AI, and what is allowed to travel.

The numbers name the scenarios of docs/ASK_REDESIGN.md. Every AI here is a stand-in on this
computer, so what each one really received can be checked.
"""
import json
import os
import tempfile
import threading
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services import assistant as service
from services import context, local
from services.assistant import SERVICES, Assistant, Link
from services.chats import Chats
from services.names import friendly
from services.wire import Trouble
from ui.ask import AskPage, as_html

app = QApplication.instance() or QApplication([])
KEY = "made-up-key-123"


def until(good, seconds=5):
    for _ in range(int(seconds * 100)):
        if good():
            return True
        QTest.qWait(10)
    return good()


class Fake(BaseHTTPRequestHandler):
    """Several stand-in AIs in one: the first part of the address says which."""
    seen = []                       # (which, body)
    troubles = {}                   # which: (status, reply)
    wait = threading.Event()        # cleared: answers wait

    def log_message(self, *_):
        pass

    def reply(self, code, data, kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers["Authorization"] != f"Bearer {KEY}":
            self.reply(401, b"{}")
        else:
            self.reply(200, json.dumps({"data": [{"id": "gemini-3.9-flash"}, {"id": "gemini-3.10-flash"}]}).encode())

    def do_POST(self):
        which = self.path.split("/")[1]
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append((which, body))
        if which in self.troubles:
            self.reply(*self.troubles[which])
            return
        self.wait.wait(5)
        text = f'data: {json.dumps({"choices": [{"delta": {"content": "From " + which}}]})}\n\ndata: [DONE]\n\n'
        self.reply(200, text.encode(), "text/event-stream")


class AskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Fake.seen.clear()
        Fake.troubles.clear()
        Fake.wait.set()
        base = f"http://127.0.0.1:{self.server.server_port}"
        # The stand-ins are on this computer, so the online ones get a name that says they are not.
        places = {name: replace(SERVICES[name], base=f"{base}/{name}/v1")
                  for name in ("gemini", "groq", "openai", "ollama")}
        for target, name, value in ((service, "SERVICES", {**SERVICES, **places}), (service, "AGAIN", .01),
                                    (service, "local", lambda address: "/ollama/" in address),
                                    (context, "local", lambda address: "/ollama/" in address),
                                    (local, "online", lambda: True)):
            change = patch.object(target, name, value)
            change.start()
            self.addCleanup(change.stop)

    def page(self, *kinds, chats=None):
        """An Ask page with these connected: "ollama" is the AI on this PC, the others are online."""
        bot = Assistant()
        bot.links = [Link(kind, KEY if kind != "ollama" else "", f"{kind}-a", [f"{kind}-a", f"{kind}-b"])
                     for kind in kinds]
        return AskPage(bot, chats or Chats())

    def use(self, page, kind, model=""):
        page.switch(next(link.id for link in page.assistant.links if link.kind == kind), model)

    def say(self, page, text):
        page.box.setText(text)
        page.send()
        self.assertTrue(until(lambda: not page.number), "no answer")

    def received(self, at=-1):
        """@return which AI got a request, and the texts of the conversation in it."""
        which, body = Fake.seen[at]
        return which, [m["content"] for m in body["messages"] if m["role"] != "system"]

    def test_01_first_connection_then_chat(self):
        page = AskPage(Assistant(), Chats())
        self.assertEqual(page.chip.text(), "Connect an AI")
        page.box.setText("Kept while connecting")
        page.open_panel(page.form)
        page.form.service.setCurrentIndex(page.form.service.findData("gemini"))
        page.form.key.setText(KEY)
        page.form.join()
        self.assertTrue(until(lambda: page.assistant.ready and page.panel is None))
        self.assertEqual(page.box.text(), "Kept while connecting")
        self.assertIn("Cloud", page.chip.text())
        self.assertIn("connected", page.notice_text.text())
        self.say(page, page.box.text())
        self.assertEqual(page.answer(), "From gemini")

    def test_02_connecting_during_a_chat_keeps_it_and_offers_the_new_one(self):
        page = self.page("ollama")
        self.say(page, "Local one")
        page.box.setText("half typed")
        page.open_panel(page.form)
        page.form.service.setCurrentIndex(page.form.service.findData("gemini"))
        page.form.key.setText(KEY)
        page.form.join()
        self.assertTrue(until(lambda: len(page.assistant.links) == 2 and page.panel is None))
        self.assertEqual((page.box.text(), len(page.talk), page.assistant.chosen()[0].kind), ("half typed", 2, "ollama"))
        self.assertEqual(page.notice_use.text(), "Use Google Gemini")
        page.use_new()
        self.assertEqual(page.assistant.chosen()[0].kind, "gemini")

    def test_03_04_local_to_cloud_and_back_in_one_chat(self):
        page = self.page("ollama", "openai")
        self.say(page, "First")
        chat = page.chats.current["id"]
        self.use(page, "openai")
        page.box.setText("Follow up")
        page.send()
        self.assertEqual((page.number, page.box.text(), len(Fake.seen)), (0, "Follow up", 1))     # asks first
        self.assertTrue(page.gate.isVisibleTo(page))
        page.allow()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual(self.received(), ("openai", ["First", "From ollama", "Follow up"]))
        self.assertEqual(page.box.text(), "")
        self.use(page, "ollama")
        self.say(page, "Back home")
        self.assertEqual(self.received()[0], "ollama")
        self.assertEqual(self.received()[1][-3:], ["Follow up", "From openai", "Back home"])
        self.assertEqual((page.chats.current["id"], len(page.talk)), (chat, 6))
        self.assertEqual([m["model"] for m in page.talk[1::2]], ["ollama-a", "openai-a", "ollama-a"])
        self.use(page, "openai")        # Allowed once for this chat: no second question.
        self.say(page, "Again")
        self.assertIn("Back home", self.received()[1])

    def test_05_another_model_of_the_same_ai(self):
        page = self.page("gemini")
        self.say(page, "One")
        self.use(page, "gemini", "gemini-b")
        self.say(page, "Two")
        self.assertEqual([body["model"] for _, body in Fake.seen], ["gemini-a", "gemini-b"])
        self.assertEqual([m["model"] for m in page.talk[1::2]], ["gemini-a", "gemini-b"])
        self.assertEqual(page.assistant.links[0].model, "gemini-a")     # The preferred one is a setting.

    def test_06_declining_keeps_local_messages_here(self):
        page = self.page("ollama", "openai")
        self.say(page, "Secret")
        self.use(page, "openai")
        page.box.setText("New only")
        page.send()
        page.only_new()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual(self.received(), ("openai", ["New only"]))
        self.say(page, "Next")
        self.assertEqual(self.received(), ("openai", ["New only", "From openai", "Next"]))
        self.assertNotIn("Secret", json.dumps([body for which, body in Fake.seen if which == "openai"]))
        page.shared.clear()             # Revoked: it asks again.
        page.box.setText("Third")
        page.send()
        self.assertIsNotNone(page.waiting)
        page.hold(None)                 # Cancel keeps the draft and sends nothing.
        self.assertEqual((page.box.text(), page.number), ("Third", 0))

    def test_07_17_an_unavailable_ai_is_not_replaced_without_fallback(self):
        page = self.page("openai", "groq", "ollama")
        Fake.troubles["openai"] = (503, b"{}")
        self.say(page, "Hello")
        self.assertEqual({which for which, _ in Fake.seen}, {"openai"})
        self.assertEqual((page.box.text(), page.talk), ("Hello", []))
        self.assertIn("overloaded", page.paper.toPlainText())
        self.assertIn("Choose another AI", page.paper.toPlainText())

    def test_08_an_unavailable_local_ai_never_goes_online(self):
        bot = Assistant()
        bot.links = [Link("qwen", "", "Qwen3.5 2B", ["Qwen3.5 2B"]), Link("groq", KEY, "g", ["g"])]
        bot.pass_on = bot.cloud = bot.share = True
        page = AskPage(bot, Chats())
        self.say(page, "Private")
        self.assertEqual(Fake.seen, [])
        self.assertEqual(page.box.text(), "Private")
        self.assertIn("Qwen is not set up", page.trouble)

    def test_09_a_wrong_key_is_not_kept(self):
        page = self.page("ollama")
        page.open_panel(page.form)
        page.form.service.setCurrentIndex(page.form.service.findData("gemini"))
        page.form.key.setText("wrong-key-99999")
        page.form.join()
        self.assertTrue(until(lambda: "key" in page.form.say.text()))
        self.assertEqual((len(page.assistant.links), page.panel), (1, page.form))
        self.assertIn("did not accept the key", page.form.say.text())
        self.assertNotIn("wrong-key", page.form.say.text())

    def test_10_a_key_that_stops_working(self):
        page = self.page("openai")
        self.say(page, "One")
        Fake.troubles["openai"] = (401, b"{}")
        self.say(page, "Two")
        self.assertEqual((len(page.talk), page.box.text()), (2, "Two"))
        self.assertIn("Update the key", page.paper.toPlainText())
        page.act_on("connect/again")
        self.assertEqual((page.panel, page.form.service.currentData()), (page.form, "openai"))
        self.assertEqual(len(page.talk), 2)

    def test_11_changing_the_ai_while_it_answers(self):
        page = self.page("openai", "groq")
        Fake.wait.clear()
        page.box.setText("Slow")
        page.send()
        self.assertTrue(until(lambda: Fake.seen))
        self.use(page, "groq")
        page.send()                     # Nothing is typed, and one request runs at a time.
        Fake.wait.set()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((page.talk[-1]["model"], page.talk[-1]["content"], len(Fake.seen)), ("openai-a", "From openai", 1))
        self.assertIn("groq-a", page.chip.toolTip())

    def test_12_stop_then_ask_something_else(self):
        page = self.page("openai")
        Fake.wait.clear()
        page.box.setText("Stop me")
        page.send()
        first = page.number
        page.box.setText("A second one")
        page.send()                     # Not twice at once.
        self.assertEqual(page.number, first)
        page.halt()
        self.assertEqual((page.number, page.box.text()), (0, "A second one"))
        Fake.wait.set()
        self.say(page, "A second one")
        QTest.qWait(100)                # The stopped answer must not turn up later.
        self.assertEqual([m["content"] for m in page.talk][-2:], ["A second one", "From openai"])

    def test_13_connections_open_and_close_without_losing_anything(self):
        page = self.page("openai", "groq")
        self.say(page, "Hi")
        page.box.setText("draft")
        page.show()
        page.show_picker()
        page.picker.manage.emit()
        self.assertEqual(page.panel, page.manage)
        QTest.keyClick(page.manage.test, Qt.Key_Escape)
        self.assertEqual((page.panel, page.box.text(), len(page.talk)), (None, "draft", 2))
        page.hide()

    def test_14_disconnecting_the_chosen_ai(self):
        page = self.page("openai", "groq")
        self.say(page, "Hi")
        page.assistant.remove(0)
        self.assertIsNone(page.assistant.chosen())      # Not silently the other online one.
        self.assertEqual((page.chip.text(), len(page.talk), page.talk[1]["content"]), ("Choose an AI", 2, "From openai"))
        page.box.setText("Who now?")
        page.send()
        self.assertEqual((page.number, page.box.text(), len(Fake.seen)), (0, "Who now?", 1))
        page = self.page("openai", "ollama")
        page.assistant.remove(0)                        # Moving to this PC sends nothing anywhere.
        self.assertEqual(page.assistant.chosen()[0].kind, "ollama")

    def test_15_resizing_with_the_selector_open(self):
        page = self.page("openai", "groq")
        page.resize(760, 360)
        page.show()
        page.show_picker()
        for size in ((360, 300), (760, 560), (420, 320)):
            page.resize(*size)
            app.processEvents()
            self.assertTrue(page.rect().contains(page.picker.card.geometry().adjusted(0, 9, 0, -9)), size)
        page.hide()

    def test_16_keyboard_only(self):
        page = self.page("openai", "groq")
        page.resize(760, 360)
        page.show()
        page.activateWindow()
        page.box.setFocus()
        QTest.keyClicks(page.box, "line")
        QTest.keyClick(page.box, Qt.Key_Return, Qt.ShiftModifier)
        QTest.keyClicks(page.box, "two")
        self.assertEqual(page.box.text(), "line\ntwo")
        self.assertTrue(page.chip.focusPolicy() & Qt.TabFocus and page.clip.focusPolicy() & Qt.TabFocus)
        page.chip.setFocus()
        QTest.keyClick(page.chip, Qt.Key_Space)
        self.assertEqual(page.panel, page.picker)
        QTest.keyClick(page.picker.list, Qt.Key_Down)
        QTest.keyClick(page.picker.list, Qt.Key_Return)
        self.assertEqual((page.panel, page.assistant.model), (None, "openai-b"))
        QTest.keyClick(page.box, Qt.Key_Return)
        self.assertTrue(until(lambda: not page.number and page.talk))
        self.assertEqual(self.received()[1], ["line\ntwo"])
        page.show_menu()
        QTest.keyClick(page.menu.list, Qt.Key_Escape)
        self.assertIsNone(page.panel)
        page.hide()

    def test_18_fallback_without_cloud_permission(self):
        page = self.page("openai", "groq", "ollama")
        page.assistant.pass_on = True
        Fake.troubles["openai"] = (503, b"{}")
        self.say(page, "Hello")
        self.assertNotIn("groq", [which for which, _ in Fake.seen])
        self.assertEqual((page.talk[-1]["content"], page.talk[-1]["kind"], page.talk[-1]["here"]),
                         ("From ollama", "ollama", True))
        self.assertIn("Answered by", page.talk[-1]["note"])

    def test_fallback_to_the_cloud_sends_no_earlier_messages_unless_allowed(self):
        page = self.page("openai", "groq")
        page.assistant.pass_on = page.assistant.cloud = True
        self.say(page, "Earlier")
        Fake.troubles["openai"] = (503, b"{}")
        self.say(page, "Now")
        self.assertEqual(self.received(), ("groq", ["Now"]))
        self.assertEqual((page.talk[-1]["model"], page.talk[-1]["kind"]), ("groq-a", "groq"))
        page.assistant.share = True
        self.say(page, "More")
        self.assertEqual(self.received(), ("groq", ["Earlier", "From openai", "Now", "From groq", "More"]))

    def test_paid_ais_never_step_in(self):
        page = self.page("groq", "openai")
        page.assistant.pass_on = page.assistant.cloud = True
        Fake.troubles["groq"] = (503, b"{}")
        self.say(page, "Hello")
        self.assertNotIn("openai", [which for which, _ in Fake.seen])

    def test_19_too_long_for_the_model(self):
        qwen = Link("qwen", "", "Qwen3.5 2B", ["Qwen3.5 2B"])
        old = [dict(role=role, content="x" * 3400, here=True) for role in ("user", "assistant") * 3]
        messages, left = context.build("s", old, "short", qwen, qwen.model)
        self.assertEqual((left, len(messages)), (1, 6))
        with self.assertRaises(Trouble):
            context.build("s", [], "x" * 20000, qwen, qwen.model)
        bot = Assistant()
        bot.links = [qwen]
        page = AskPage(bot, Chats())
        page.attach("y" * 11000 + " z" * 4000)
        page.box.setText("and this " + "w" * 7000)
        page.send()
        self.assertEqual((page.number, page.talk, bool(page.attached)), (0, [], True))
        self.assertIn("too long", page.trouble)
        self.assertTrue(page.box.text().startswith("and this"))

    def test_20_copied_text_retry_and_copy(self):
        page = self.page("openai", "groq")
        app.clipboard().setText("A long note")
        page.take_copy()
        self.assertTrue(page.copied.isVisibleTo(page))
        self.say(page, "What is this?")
        self.assertIn("A long note", self.received()[1][-1])
        self.assertEqual((page.attached, page.copied.isVisibleTo(page)), ("", False))
        self.use(page, "groq")
        page.retry()
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((len(page.talk), page.talk[-1]["content"]), (2, "From groq"))
        Fake.troubles["groq"] = (503, b"{}")
        page.retry()                    # A retry that fails keeps the answer that was there.
        self.assertTrue(until(lambda: not page.number))
        self.assertEqual((len(page.talk), page.talk[-1]["content"]), (2, "From groq"))
        copied = []
        page.copy.connect(copied.append)
        page.talk[-1]["content"] = "Do this:\n```\nls -a\n```"
        page.act_on("copy/1")
        page.act_on("code/1/0")
        self.assertEqual(copied, ["Do this:\n```\nls -a\n```", "ls -a"])

    def test_a_short_question_hugs_the_right_and_a_long_one_reads_from_the_left(self):
        page = self.page("openai")
        page.resize(700, 400)
        page.show()
        page.talk += [dict(role="user", content=t, shown=t) for t in ("Hi there", "A long question " * 30)]
        page.draw(True)
        short, long = page.paper.bubbles
        self.assertGreater(page.paper.bubble(short).left(), page.paper.bubble(long).left() + 100)
        self.assertTrue(long.cellAt(0, 1).firstCursorPosition().block().blockFormat().alignment() & Qt.AlignLeft)
        page.hide()

    def test_an_answer_cannot_press_the_pages_own_links(self):
        shown = as_html("[click](act:retry/0) [web](https://example.com) <a href='act:pick'>x</a>")
        self.assertNotIn('href="act:', shown)
        self.assertIn('href="https://example.com"', shown)

    def test_older_settings_start_without_fallback_and_keep_the_first_ai(self):
        with tempfile.TemporaryDirectory() as folder:
            path, turn = Path(folder) / "assistant.dat", lambda raw, decrypt=False: raw[::-1]
            rows = [dict(kind=k, key=KEY, model="m", models=["m"]) for k in ("groq", "gemini")]
            path.write_bytes(turn(json.dumps(dict(links=rows, pass_on=True)).encode()))
            bot = Assistant(path, turn)
            self.assertEqual((bot.pass_on, bot.cloud, bot.share, bot.chosen()[0].kind), (False, False, False, "groq"))
            bot.use(bot.links[1].id)
            bot.raise_link(1)
            again = Assistant(path, turn)
            self.assertEqual((again.chosen()[0].kind, again.links[0].kind), ("gemini", "gemini"))
            self.assertNotIn(KEY.encode(), path.read_bytes())

    def test_friendly_names(self):
        for kind, model, name in (("qwen", "Qwen3.5 4B", "Qwen 3.5 4B"), ("gemini", "gemini-3.5-flash-lite", "Gemini 3.5 Flash Lite"),
                                  ("chatgpt", "gpt-5.1-mini", "GPT-5.1 mini"), ("groq", "openai/gpt-oss-120b", "GPT-OSS 120B"),
                                  ("anthropic", "claude-sonnet-4-5-20250929", "Claude Sonnet 4.5"),
                                  ("openrouter", "meta-llama/llama-3:free", "Llama 3 (free)"), ("openrouter", "openrouter/free", "Best free model"),
                                  ("ollama", "llama3.2:3b", "Llama3.2 3B")):
            self.assertEqual(friendly(kind, model), name, model)


if __name__ == "__main__":
    unittest.main()

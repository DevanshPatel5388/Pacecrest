"""Chat history and switching the AI inside a chat."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from services.assistant import Assistant, Link
from services.chats import Chats
from ui.ask import AskPage

app = QApplication.instance() or QApplication([])


def same(data, back):
    return data[::-1]


def two():
    bot = Assistant()
    bot.links = [Link("qwen", "", "Qwen3.5 2B", ["Qwen3.5 2B"]), Link("groq", "k" * 20, "a", ["a", "b"])]
    return bot


class ChatsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "chats.dat"
        asked = patch.object(Assistant, "ask", lambda bot, messages: 1)
        asked.start()
        self.addCleanup(asked.stop)

    def answer(self, page, question, text="Yes"):
        page.put(question)
        page.hear(1, text)
        page.end(1, "")

    def test_new_chat_keeps_the_old_one_after_a_restart(self):
        page = AskPage(two(), Chats(self.path, same))
        self.answer(page, "First")
        first = page.chats.current["id"]
        page.clear()
        self.assertEqual(page.talk, [])
        self.answer(page, "Second")
        page = AskPage(two(), Chats(self.path, same))
        self.assertEqual([page.chats.title(c) for c in page.chats.kept], ["Second", "First"])
        self.assertEqual(page.talk[0]["content"], "Second")
        page.open_chat(first)
        self.assertEqual(page.talk[0]["content"], "First")
        self.assertNotIn(b"First", self.path.read_bytes())
        page.delete_chat(first)
        self.assertEqual((len(page.chats.kept), page.talk), (1, []))
        page.delete_all()
        self.assertEqual(len(page.chats.kept), 1)       # The first click only asks.
        page.delete_all()
        self.assertEqual(Chats(self.path, same).kept, [])

    def test_a_chat_with_qwen_goes_online_only_after_a_yes(self):
        bot = two()
        page = AskPage(bot, Chats())
        self.answer(page, "Private")
        page.switch(bot.links[1].id)
        self.assertEqual((bot.chosen()[0].kind, bot.links[0].kind), ("groq", "qwen"))
        page.box.setText("Now online")
        page.send()
        self.assertEqual((len(page.talk), page.waiting, page.box.text()), (2, ("Now online", "", False), "Now online"))
        page.allow()
        page.end(1, "")
        self.assertIsNone(page.waiting)
        page.switch(bot.links[1].id, "b")
        self.assertEqual(bot.model, "b")

    def test_the_choice_of_ai_stays_after_a_restart(self):
        bot = two()
        bot.use(bot.links[1].id, "b")
        page = AskPage(bot, Chats(self.path, same))
        self.answer(page, "Online")
        message = Chats(self.path, same).kept[0]["talk"][1]
        self.assertEqual((message["by"], message["model"], message["here"]), ("Groq", "b", False))


if __name__ == "__main__":
    unittest.main()

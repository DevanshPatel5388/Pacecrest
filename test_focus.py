import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services.browser import Front
from services.focus import Focus, host_of, site_allowed
from services.todo import Task, Todo


class FocusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_sites(self):
        for text, host in (("https://www.YouTube.com/watch?v=1", "youtube.com"), ("youtube.com/a b", "youtube.com"),
                           ("docs.google.com:443/x", "docs.google.com"), ("how to cook rice", ""), ("", ""), (None, ""),
                           ("chrome://settings", ""), ("about:blank", ""), ("file:///C:/a.html", ""),
                           ("localhost:3000", ""), ("192.168.0.1", ""), ("http://user@evil.com:80/", "evil.com"),
                           ("youtube", ""), ("http://[bad", "")):
            self.assertEqual(host_of(text), host, text)
        self.assertTrue(site_allowed("docs.google.com", ["google.com"]))
        self.assertFalse(site_allowed("notgoogle.com", ["google.com"]))
        self.assertFalse(site_allowed("google.com", ["docs.google.com"]))
        self.assertTrue(site_allowed("accounts.google.com", []))

    def test_rules_follow_the_timer(self):
        now = [0.0]
        todo = Todo()
        focus = Focus(todo, seconds=lambda: now[0])
        asked, cleared = [], []
        focus.asked.connect(lambda kind, key, name, front: asked.append(key))
        focus.cleared.connect(lambda: cleared.append(1))
        french = Task("French", focus=True, sites=["tv5monde.com"], apps=[["anki.exe", "Anki"]])
        plain = Task("Walk")
        todo.put(french)
        todo.put(plain)
        web = Front(1, "chrome.exe", "Chrome", "https://www.youtube.com/feed")
        game = Front(2, "game.exe", "Game")

        def blocked(front):
            asked.clear()
            focus.judge(front)
            return bool(asked)

        self.assertFalse(blocked(web))  # No timer, no focus.
        todo.start(french.id)
        self.assertTrue(blocked(web))
        self.assertEqual(asked, ["youtube.com"])
        self.assertTrue(blocked(game))
        for fine in (Front(), Front(3, "taskmgr.exe", "Task Manager"), Front(4, "anki.exe", "Anki"),
                     replace(web, address="apprendre.tv5monde.com/fr"), replace(web, address=None),
                     replace(web, address="chrome://newtab")):
            self.assertFalse(blocked(fine), fine)
        blocked(web)
        self.assertFalse(blocked(replace(web, address="youtube.com.au", typing=True)))  # Still typing.
        self.assertTrue(blocked(replace(web, typing=True)))  # A click in the address bar is no way out.
        focus.allow("site", "youtube.com", "youtube.com")
        focus.let_through("app", "game.exe")
        self.assertFalse(blocked(web) or blocked(game))
        self.assertEqual(todo.task(french.id).sites, ["tv5monde.com", "youtube.com"])
        now[0] = 301
        self.assertTrue(blocked(game))  # The short pass is over.
        self.assertEqual(todo.task(french.id).apps, [["anki.exe", "Anki"]])
        focus.skip()
        self.assertTrue(todo.running)
        self.assertFalse(blocked(game))
        todo.pause()
        todo.start(french.id)
        self.assertTrue(blocked(game))  # A new start is a new focus.
        todo.start(plain.id)
        self.assertFalse(blocked(game))
        todo.stop()

    def test_old_lists_still_open(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "todo.dat"
            path.write_text(json.dumps({"tasks": [{"name": "Old", "minutes": 30, "id": "a"}], "days": {}}))
            task = Todo(path, lambda raw, decrypt=False: raw).tasks[0]
            self.assertEqual((task.name, task.focus, task.sites), ("Old", False, []))

    def test_editor_and_cover(self):
        from pacecrest import Pacecrest
        if self.app.platformName() != "offscreen":
            self.skipTest("Needs offscreen Qt to leave the real clipboard alone")
        pacecrest = Pacecrest()
        tasks, editor = pacecrest.tasks, pacecrest.tasks.editor
        tasks.add()
        narrow = editor.width()
        QTest.keyClicks(editor.name, "French")
        editor.focus.setChecked(True)
        self.assertGreater(editor.width(), narrow)
        for text in ("https://www.tv5monde.com/lesson/4", "not a site", "wordreference.com"):
            editor.allowed.site.setText(text)
            editor.allowed.add_site()
        self.assertEqual(editor.allowed.sites(), ["tv5monde.com", "wordreference.com"])
        editor.allowed.remove("site", "wordreference.com")
        editor.save()
        todo = tasks.todo
        task = todo.tasks[0]
        self.assertEqual((task.focus, task.sites), (True, ["tv5monde.com"]))
        todo.start(task.id)
        web = Front(1, "chrome.exe", "Chrome", "youtube.com", False, (100, 120, 900, 700))
        tasks.focus.judge(web)
        cover = tasks.cover
        self.assertTrue(cover.isVisible())
        self.assertEqual(cover.geometry().getRect(), (100, 120, 800, 580))
        self.assertIn("youtube.com", cover.title.text())
        cover.buttons["add"].click()
        self.assertFalse(cover.isVisible())
        self.assertIn("youtube.com", todo.tasks[0].sites)
        tasks.focus.judge(Front(2, "game.exe", "Game", None, False, (0, 0, 100, 100)))
        self.assertTrue(cover.isVisible() and cover.width() >= 360)
        todo.pause()
        self.assertFalse(cover.isVisible())
        tasks.stop()
        pacecrest.notch.close()


if __name__ == "__main__":
    unittest.main()

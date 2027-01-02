import tempfile
import unittest
from pathlib import Path
from services.assistant import Link
from services.keshav import Sentences, with_capture, visual, command, find, allowed


class Core(unittest.TestCase):
    def test_stream(self):
        s = Sentences(True)
        self.assertEqual(list(s.feed("Hello. **See** [this](https://abc)")), ["Hello."])
        self.assertEqual(list(s.feed(". More. ", True)), ["See this."])

    def test_code(self):
        # Behaviour change: a code block is still never read, but is announced once,
        # so that a listener knows the answer holds something to look at.
        s = Sentences()
        fence = chr(96)*3
        self.assertEqual(list(s.feed(fence+"print('secret')\n")), ["The code is on screen."])
        self.assertEqual(list(s.feed("more = 'secret'\n"+fence[:2])), [])
        self.assertEqual(list(s.feed(fence[2:]+"Done", True)), ["Done"])
        self.assertTrue(s.cut)

    def test_inline_code_and_comparisons_are_said(self):
        for text, said in (("Press `Ctrl+C` to copy.", "Press Ctrl+C to copy."),
                           ("It holds when x < 5 and y > 3.", "It holds when x < 5 and y > 3."),
                           ("Set max_size to 10.", "Set max_size to 10."),
                           ("Use a port, e.g. 443. Done.", "Use a port, e.g. 443.|Done."),
                           ("A <b>bold</b> word.", "A bold word.")):
            self.assertEqual("|".join(Sentences().feed(text, True)), said)

    def test_questions_are_never_taken_for_file_commands(self):
        for text in ("Find the derivative of x squared", "Open a savings account, how does that work?",
                     "find me a good recipe for dinner", "Find my mistake in this code", "open the pod bay doors",
                     "Find out why the sky is blue", "Open source licences, explain them",
                     "find my way to learn French"):
            self.assertIsNone(command(text), text)
        for text, want in (("Open my Networking folder", ("open", "networking")),
                           ('find "budget 2026"', ("find", "budget 2026")),
                           ("open report.pdf", ("open", "report.pdf")),
                           ("find the routing lab document", None), ("open calculator", ("open", "calculator")),
                           ("find my r\u00e9sum\u00e9", ("find", "r\u00e9sum\u00e9"))):
            self.assertEqual(command(text), want, text)

    def test_visual(self):
        self.assertTrue(visual(Link("gemini", "", ""), "gemini-2.5-flash"))
        self.assertFalse(visual(Link("qwen", "", ""), "gpt-4o"))
        self.assertFalse(visual(Link("ollama", "", ""), "llava:cloud"))
        body = [dict(content="rules"), dict(content="why?")]
        result = with_capture(body, ("abc", ""))
        self.assertIn("base64,abc", str(result))
        self.assertNotIn("abc", str(body))
        self.assertIn("OCR only", str(with_capture(body, ("", "words"))))

    def test_command(self):
        self.assertEqual(command("Open my Networking folder."), ("open", "networking"))
        for bad in ("open ../bad", "open C:\\bad", "delete everything", "please run cmd"):
            self.assertIsNone(command(bad))

    def test_scope(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root/"lab.exe").touch()
            (root/"Lab.pdf").touch()
            self.assertEqual(find(root, "lab", lambda: False), [root/"Lab.pdf"])
            self.assertFalse(allowed(root.parent, root))
            self.assertEqual(find(root, "lab", lambda: True), [])


import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtGui import QImage
from ui.keshav_screen import Review, jpeg
from pacecrest import Pacecrest
from services.wire import Trouble

app = QApplication.instance() or QApplication([])


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = Pacecrest()
        cls.k = cls.panel.keshav

    @classmethod
    def tearDownClass(cls):
        cls.panel.shut_down()
        cls.panel.notch.close()
        cls.panel.notch.deleteLater()
        cls.panel.deleteLater()
        from PySide6.QtCore import QEvent
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        import gc
        gc.collect()

    def setUp(self):
        self.k.stop()
        self.k.prefs.update(enabled=True, mode=0, local=False)
        self.k.apply()
        self.ask = self.panel.ask
        self.ask.clear()
        self.ask.box.clear()
        self.bot = self.panel.assistant
        self.bot.links = [Link("openai", "", "gpt-4o"), Link("gemini", "", "gemini-2.5-flash")]
        self.bot.picked = None
        self.bot.pass_on = True

    def wait(self):
        for _ in range(100):
            QTest.qWait(10)
            if not self.ask.number:
                return
        self.fail("Ask did not complete")

    def test_settings(self):
        with patch.object(self.k.speaker, "ready", return_value=False):
            QTimer.singleShot(20, lambda: app.activeModalWidget().accept())
            self.k.configure()
        self.assertEqual(self.k.prefs["name"], "Keshav")

    def test_pin_failure(self):
        with patch.object(self.bot, "words", side_effect=Trouble("bad model", "model")) as words:
            self.ask.put("Why?", capture=("fake-image", ""))
            self.wait()
            self.assertEqual(words.call_count, 1)
            self.assertEqual(words.call_args.args[0].kind, "openai")

    def test_snapshot_is_ephemeral(self):
        with patch.object(self.bot, "words", return_value=["A decline."]) as words:
            self.ask.put("earlier secret")
            self.wait()
            self.ask.put("Why?", capture=("fake-image", ""))
            self.wait()
            sent = str(words.call_args.args[2])
            self.assertNotIn("earlier secret", sent)
            self.assertIn("fake-image", sent)
            self.assertNotIn("fake-image", str(self.ask.talk))
            self.ask.put("Simpler please")
            self.wait()
            self.assertNotIn("fake-image", str(words.call_args.args[2]))
            self.assertIn("A decline.", str(words.call_args.args[2]))

    def test_local(self):
        self.k.prefs["local"] = True
        self.k.apply()
        with patch.object(self.bot, "ask") as ask:
            self.assertFalse(self.ask.put("private"))
            ask.assert_not_called()
        self.assertTrue(self.k.voice.local_only)

    def test_preview(self):
        image = QImage(320, 200, QImage.Format_RGB32)
        image.fill(0)
        dialog = Review(self.panel, image, self.bot.links[0], "gpt-4o", False)
        self.assertTrue(dialog.send.isEnabled())
        self.assertTrue(jpeg(dialog.crop.selection()).startswith("/9j"))
        dialog.reject()
        self.assertFalse(hasattr(dialog, "result_data"))
        dialog.deleteLater()

    def test_voice_and_chat(self):
        self.k.prefs.update(mode=2)
        speaker = self.k.speaker
        class Output:
            def state(self):
                from types import SimpleNamespace
                return SimpleNamespace(name="Ready")

            def availableVoices(self):
                return []

            def stop(self):
                pass

            def say(self, text):
                said.append(text)

            def setVolume(self, value):
                pass

            def setRate(self, value):
                pass
        said = []
        with patch.object(speaker, "engine", Output()), patch.object(self.bot, "words", return_value=["First. ", "Last."]):
            self.ask.hear_words("What?", True)
            self.wait()
            self.assertEqual(said, ["First.", "Last."])
            self.assertEqual(self.ask.answer(), "First. Last.")
            self.assertEqual(len(self.ask.talk), 2)
            self.k.stop()
            speaker.feed(999, "Unexpected.", True)
            self.assertEqual(len(said), 2)

    def test_temporary(self):
        self.k.prefs["temporary"] = True
        self.k.apply()
        self.assertIsNone(self.ask.chats.path)
        self.assertIsNot(self.ask.chats, self.k.saved_chats)
        self.k.prefs["temporary"] = False
        self.k.apply()
        self.assertIs(self.ask.chats, self.k.saved_chats)

    def test_command_adapter(self):
        from unittest.mock import Mock
        from PySide6.QtWidgets import QMessageBox
        commands = Mock()
        with patch.object(self.panel, "voice_commands", commands, create=True), \
                patch.object(self.panel, "open_search"), patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.assertTrue(self.k.route("Hey Keshav, open Networking folder"))
            commands.spoken.assert_called_once_with("open Networking folder")

    def test_screen_route(self):
        with patch.object(self.k, "screen") as screen:
            self.ask.box.setText("Why is this graph declining?")
            self.ask.send()
            screen.assert_called_once()
            self.assertFalse(self.ask.number)

    def test_cancel_job(self):
        from unittest.mock import Mock
        done = self.k.done = Mock()
        old = self.k.serial
        self.k.stop()
        self.k.finish(old, ["a"])
        done.assert_not_called()

    def test_wake_threshold(self):
        from unittest.mock import Mock
        wake = self.k.wake
        fake = wake.process = Mock()
        fake.canReadLine.side_effect = [True, True, False]
        fake.readLine.side_effect = [b"ready", b"42"]
        wake.threshold = 85
        wake.read(fake)
        self.assertIs(wake.process, fake)
        self.assertIn("Mic on", self.k.waiting)
        fake.canReadLine.side_effect = [True]
        fake.readLine.side_effect = [b"95"]
        with patch.object(self.k, "listen") as listen, patch.object(self.ask, "isVisible", return_value=True):
            self.panel.notch.is_open = True
            wake.read(fake)
            self.assertIsNone(wake.process)
            listen.assert_called_once()
            self.panel.notch.is_open = False

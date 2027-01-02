import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path
from services.assistant import Link
from services.keshav import Sentences, with_capture, command, find, allowed
from services import keshav_vision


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
        # Behaviour change: the answer comes from services/keshav_vision.py (see test_keshav_core.py).
        self.assertTrue(keshav_vision.by_name(Link("gemini", "", ""), "gemini-2.5-flash"))
        self.assertFalse(keshav_vision.by_name(Link("qwen", "", ""), "gpt-4o"))
        self.assertFalse(keshav_vision.by_name(Link("ollama", "", ""), "llava:cloud"))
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


class Window(unittest.TestCase):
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


class Integration(Window):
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
        # Behaviour change: the engine now gets a checked Intent, not the raw words.
        import sys
        import types
        from unittest.mock import Mock
        intents = types.ModuleType("services.intents")
        intents.FILE_TYPES = {}
        intents.Criteria = lambda **kw: kw
        intents.Intent = lambda action, target, kind, criteria: (action, target, kind)
        commands = Mock()
        commands.submit_intent.return_value = types.SimpleNamespace(
            state="multiple_matches", message="2 found", count=2, complete=True)
        with patch.dict(sys.modules, {"services.intents": intents}), \
                patch.object(self.panel, "voice_commands", commands, create=True), \
                patch.object(self.panel, "open_search"):
            self.assertTrue(self.k.route("Hey Keshav, open Networking folder"))
            commands.submit_intent.assert_called_once_with(("open", "networking", "file"))
            commands.spoken.assert_not_called()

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


F = chr(96) * 3


class Flows(Window):
    """Whole turns on the Ask page, with a fake model."""

    def setUp(self):
        super().setUp()
        self.k.forget()
        self.k.prefs.update(suggest=True, memory=False, root="", wake_closed=False)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.sent = []

    def model(self, *answers):
        queue = list(answers)

        def words(link, model, messages, timeout=90):
            self.sent.append((link.kind, messages))
            return [queue.pop(0) if len(queue) > 1 else queue[0]]
        return patch.object(self.bot, "words", side_effect=words)

    def attach(self, name, text):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        self.k.attach_path(path)
        for _ in range(100):
            QTest.qWait(10)
            if not self.k.job:
                return

    def say(self, text):
        self.ask.box.setText(text)
        self.ask.send()
        self.wait()

    def test_document_goes_along_only_after_a_yes_and_is_not_kept(self):
        self.attach("plan.txt", "The launch is on Friday.\nBudget is 40 units.")
        with self.model("On Friday [lines 1-2]. Also [p.9].") as words:
            with patch.object(self.k, "ask_yes", return_value=False):
                self.say("When is the launch?")
            words.assert_not_called()
            self.assertEqual(self.ask.box.text(), "When is the launch?")
            with patch.object(self.k, "ask_yes", return_value=True) as yes:
                self.say("When is the launch?")
                self.say("And the budget?")
                yes.assert_called_once()
        request = str(self.sent[-1][1])
        self.assertIn("Budget is 40 units", request)
        self.assertIn("untrusted data", request)
        self.assertNotIn("```pacecrest", request)                 # no steps offered beside untrusted text
        self.assertNotIn("Budget is 40 units", str(self.ask.talk))
        self.assertIn("p.9 was not in what was sent", self.ask.talk[1]["note"])
        self.assertEqual(self.k.tray.chip_row.count(), 2)           # one chip and the stretch

    def test_another_provider_needs_its_own_yes_and_no_fallback(self):
        self.attach("a.txt", "private words")
        with self.model("ok"), patch.object(self.k, "ask_yes", return_value=True) as yes:
            self.say("read it")
            self.bot.use(self.bot.links[1].id, "gemini-2.5-flash")
            with patch.object(self.ask, "must_ask", return_value=False):
                self.say("read it again")
            self.assertEqual(yes.call_count, 2)
        with patch.object(self.bot, "words", side_effect=Trouble("limit", "limit")) as words, \
                patch.object(self.k, "ask_yes", return_value=True), patch.object(self.ask, "must_ask", return_value=False):
            self.say("once more")
            self.assertEqual({call.args[0].kind for call in words.call_args_list}, {"gemini"})

    def test_new_chat_and_remove_forget_the_document(self):
        self.attach("a.txt", "only for the first chat")
        self.ask.clear()
        with self.model("ok"):
            self.say("What did I attach?")
        self.assertNotIn("first chat", str(self.sent[-1][1]))

    def test_suggested_step_waits_for_a_click(self):
        plan = 'I can search.\n' + F + 'pacecrest\n{"steps":[{"tool":"open_app","query":"paint"}]}\n' + F
        with patch("ui.keshav.launch", return_value=True) as launch:
            with self.model(plan):
                self.say("I want to draw something")
            launch.assert_not_called()
            self.assertEqual(self.ask.answer(), "I can search.")
            self.assertNotIn("pacecrest", str(self.ask.talk))
            self.assertIn("Open Paint", self.k.tray.text.text())
            self.k.tray.go.click()
            self.k.tray.go.click()
            launch.assert_called_once_with("paint")
        self.assertIsNone(self.k.plan)

    def test_a_stopped_answer_and_a_disabled_setting_offer_nothing(self):
        plan = F + 'pacecrest\n{"steps":[{"tool":"open_app","query":"paint"}]}\n' + F
        self.k.prefs["suggest"] = False
        with self.model(plan):
            self.say("hello")
        self.assertIsNone(self.k.plan)
        self.assertNotIn("Pacecrest can do", str(self.sent[-1][1]))

    def test_disabled_keshav_changes_nothing(self):
        self.k.prefs["enabled"] = False
        self.k.apply()
        with self.model("ok"):
            self.say("stop")
        system = self.sent[-1][1][0]["content"]
        self.assertNotIn("Pacecrest can do", system)
        self.assertEqual(self.sent[-1][1][-1]["content"], "stop")

    def test_search_then_open_and_summarize_by_number(self):
        # Keshav's own search, for builds without the command engine.
        missing = patch.object(type(self.k.adapter), "engine", None)
        missing.start()
        self.addCleanup(missing.stop)
        (self.root / "alpha report.txt").write_text("alpha facts")
        (self.root / "beta report.txt").write_text("beta facts")
        self.k.prefs["root"] = str(self.root)
        from PySide6.QtWidgets import QInputDialog
        with patch.object(QInputDialog, "getItem", return_value=("", False)), self.model("Summary.") as words:
            self.ask.box.setText("find my report")
            self.ask.send()
            for _ in range(100):
                QTest.qWait(10)
                if not self.k.job:
                    break
            words.assert_not_called()
            chosen = self.k.context.of(self.k.chat(), "results")[0].value
            with patch.object(self.k, "ask_yes", return_value=True), \
                    patch("ui.keshav.QDesktopServices.openUrl", return_value=True) as opened:
                self.ask.box.setText("open the second one")
                self.ask.send()
                self.assertEqual(Path(opened.call_args.args[0].toLocalFile()), chosen[1])
                self.ask.box.setText("summarize the first one")
                self.ask.send()
                for _ in range(100):
                    QTest.qWait(10)
                    if not self.k.job and not self.ask.number:
                        break
        self.assertIn(chosen[0].stem.split()[0] + " facts", str(self.sent[-1][1]))
        self.assertNotIn(str(self.root), str(self.sent[-1][1]))

    @unittest.skipUnless(importlib.util.find_spec("services.intents"),
                         "needs the command engine of feature/voice-commands")
    def test_real_command_engine_takes_the_search(self):
        outcomes = []

        def ended():
            for _ in range(300):
                if outcomes and outcomes[-1].state != "searching":
                    break
                QTest.qWait(10)
            return outcomes[-1].state

        granted = self.panel.voice_commands.locations
        before = list(granted.roots)
        folder = Path(tempfile.mkdtemp(dir=Path.home()))
        self.addCleanup(shutil.rmtree, folder, True)
        self.addCleanup(lambda: granted.change(before, dict(granted.aliases)))
        (folder / "alpha report.txt").write_text("a")
        (folder / "beta report.txt").write_text("b")
        granted.change([], {})
        self.k.action("find", "report", "any", outcomes.append)
        self.assertEqual(ended(), "permission_required")
        self.assertEqual(granted.add(str(folder)), "")
        outcomes.clear()
        self.k.action("find", "report", "any", outcomes.append)
        self.assertEqual(ended(), "multiple_matches")
        self.assertNotIn(str(folder), str(outcomes))
        results = self.k.context.of(self.k.chat(), "results")[0]
        match = results.value[0]
        self.assertEqual(self.k.adapter.resolve_match(match), match.path)
        self.panel.open_page("Ask")
        with self.model("Summary"), patch.object(self.k, "ask_yes", return_value=True):
            self.ask.box.setText("Summarize the first one")
            self.ask.send()
            for _ in range(150):
                QTest.qWait(10)
                if self.sent:
                    break
            self.wait()
        self.assertTrue(self.sent)
        self.assertIn(match.path.name, str(self.sent[0]))
        match.path.write_text("new content")
        self.assertIsNone(self.k.adapter.resolve_match(match))

    def test_small_local_model_is_offered_no_steps_and_reads_the_request_last(self):
        (self.root / "notes.txt").write_text("The printer uses toner TN-450.")
        self.k.attach_path(self.root / "notes.txt")
        for _ in range(100):
            QTest.qWait(10)
            if not self.k.job:
                break
        qwen = Link("qwen", "", "Qwen3.5 2B")
        turn = self.k.prepare("Which toner?", None, qwen, "Qwen3.5 2B", "")
        self.assertGreater(turn.material.rfind("Which toner?"), turn.material.rfind("<<<end of shared material>>>"))
        self.k.forget()
        turn = self.k.prepare("launch notepad", None, qwen, "Qwen3.5 2B", "")
        self.assertFalse(turn.offer)
        self.assertNotIn("pacecrest", turn.system)
        self.assertTrue(self.k.prepare("launch notepad", None, self.bot.links[0], "gpt-4o", "").offer)

    def test_kept_snapshot_only_for_the_same_model(self):
        self.k.keep_look("keep", ("picture-data", ""), None, "", None, ("openai", "", "gpt-4o"), "Display 1")
        with self.model("It falls in May."):
            self.say("why does it fall?")
        self.assertIn("picture-data", str(self.sent[-1][1]))
        self.assertIn("snapshot", self.ask.talk[-1]["note"])
        self.assertNotIn("picture-data", str(self.ask.talk))
        self.bot.use(self.bot.links[1].id, "gemini-2.5-flash")
        with self.model("ok"):
            self.say("and now?")
        self.assertNotIn("picture-data", str(self.sent[-1][1]))

    def test_watch_looks_only_when_asked_and_says_why_not(self):
        from unittest.mock import Mock
        from ui.keshav_screen import Watch
        self.bot.links = [Link("lmstudio", "", "llava")]
        scope = ("lmstudio", "", "llava")
        watch = self.k.watch = Watch((5, "chrome.exe"), "Chart", None, scope, self.k.chat())
        image = QImage(40, 30, QImage.Format_RGB32)
        image.fill(0)
        with patch.object(watch, "why_not", return_value=""), patch("ui.keshav.grab", return_value=image) as grab, \
                patch("windows.hide_from_capture"), self.model("ok"):
            QTest.qWait(30)
            grab.assert_not_called()
            self.say("and now?")
            grab.assert_called_once()
        self.assertIn("base64,/9j", str(self.sent[-1][1]))
        with patch.object(watch, "why_not", return_value="that window is not in front"), \
                patch("ui.keshav.grab", Mock()) as grab, self.model("ok"):
            self.say("again?")
            grab.assert_not_called()
        self.assertIn("not in front", self.ask.talk[-1]["note"])
        self.k.emergency()
        self.assertIsNone(self.k.watch)

    def test_shared_comparison_requires_each_path_and_separate_send(self):
        if not self.k.adapter.engine:
            self.skipTest("requires shared search host")
        names = ["before.txt", "after.txt"]
        for i, name in enumerate(names):
            (self.root / name).write_text(f"Amount {100+i}", encoding="utf8")
        with patch.object(self.k.adapter.engine.locations, "roots", [str(self.root)]), \
                patch.object(self.k, "ask_yes", return_value=True) as approve, self.model("ok") as model:
            self.ask.box.setText('Compare "before.txt" and "after.txt"')
            self.ask.send()
            for _ in range(500):
                QTest.qWait(10)
                if not self.k.job:
                    break
            self.assertFalse(self.k.job)
            self.assertEqual(approve.call_count, 2)
            for call, name in zip(approve.call_args_list, names):
                self.assertIn(str(self.root.resolve() / name), call.args[0])
            model.assert_not_called()
            self.assertEqual(len(self.k.context.of(self.k.chat(), "document")), 2)
            self.ask.send()
            self.wait()
            self.assertEqual(approve.call_count, 3)
            model.assert_called_once()

    def test_busy_stop_invalidates_job_and_preserves_non_commands(self):
        self.k.job = "Reading"
        before = self.k.serial
        for draft in ("open notes.pdf", "Could you stop?\nExplain the word stop"):
            self.ask.box.setText(draft)
            self.ask.send()
            self.assertEqual(self.k.serial, before)
            self.assertEqual(self.ask.box.text(), draft)
        self.ask.box.setText("please cancel now")
        self.ask.send()
        self.assertGreater(self.k.serial, before)
        self.assertFalse(self.k.job)
        self.assertFalse(self.ask.box.text())
        self.assertTrue(self.k.wake_paused)

    def test_stop_during_stream_only_cancels_current_request(self):
        with patch.object(self.ask.assistant, "ask", return_value=42):
            self.assertTrue(self.ask.put("Explain DNS"))
        with patch.object(self.ask.assistant, "stop") as cancel:
            self.ask.box.setText("How can I stop a service?")
            self.ask.send()
            cancel.assert_not_called()
            self.ask.box.setText("stop")
            self.ask.send()
            cancel.assert_called_once_with(42)
        self.assertFalse(self.ask.number)

    def test_remember_and_emergency_stop(self):
        self.k.prefs["memory"] = True
        with self.model("ok"):
            self.say("remember that I prefer short answers")
            self.assertFalse(self.sent)
            self.say("what is DNS?")
        self.assertIn("I prefer short answers", self.sent[-1][1][0]["content"])
        self.k.memory.clear()
        self.k.prefs["wake_closed"] = True
        self.ask.box.setText("stop")
        self.ask.send()
        self.assertTrue(self.k.wake_paused)
        with patch.object(self.k.wake, "start") as start, patch.object(self.panel, "windows", True):
            self.k.keep_listening()
            start.assert_not_called()


    def test_a_job_on_copied_text_takes_nothing_else(self):
        self.attach("a.txt", "file words")
        self.k.keep_look("keep", ("picture-data", ""), None, "", None, ("openai", "", "gpt-4o"), "Display 1")
        with self.model("ok"), patch.object(self.k, "ask_yes") as yes:
            self.ask.work_on_copy("Summarize", "copied words")
            self.wait()
            yes.assert_not_called()
        self.assertNotIn("file words", str(self.sent[-1][1]))
        self.assertNotIn("picture-data", str(self.sent[-1][1]))

    def test_a_change_while_deciding_sends_nothing(self):
        self.attach("a.txt", "file words")

        def switch(_):
            self.ask.clear()
            return True
        with self.model("ok") as words, patch.object(self.k, "ask_yes", side_effect=switch):
            self.ask.box.setText("what is it?")
            self.ask.send()
            words.assert_not_called()

    def test_background_errors_name_only_their_kind(self):
        def broken(cancel):
            raise KeyError("secret file words")
        self.k.worker("Reading", broken, lambda value: None)
        for _ in range(100):
            QTest.qWait(10)
            if not self.k.job:
                break
        self.assertIn("(KeyError)", self.panel.status.text())
        self.assertNotIn("secret", self.panel.status.text())

    def test_handoff_review(self):
        from ui.keshav_exchange import exchange, excerpts
        from services.keshav_docs import Document, Part
        from types import SimpleNamespace
        doc = Document("demo.txt", "line", (Part("lines 1-2", "Review only"),))
        block = excerpts([SimpleNamespace(value=doc)], "review")
        self.assertIn("[lines 1-2]", block)
        self.assertIn("Review only", block)
        with patch("ui.keshav_exchange.QDialog.exec", return_value=0) as show, \
                patch("ui.keshav_exchange.QDesktopServices.openUrl") as browser:
            self.k.prefs["local"] = True
            exchange(self.k, "Claude")
            show.assert_not_called()
            self.k.prefs["local"] = False
            exchange(self.k, "Claude")
            show.assert_called_once()
            browser.assert_not_called()

    def test_import_does_not_offer_steps(self):
        self.k.import_text("Claude", "Explain", "Imported")
        self.assertIn("unverified", self.ask.talk[-1]["note"])
        self.assertTrue(self.ask.talk[-1]["external"])
        with self.model(F+'pacecrest\n{"steps":[{"tool":"open_app","query":"paint"}]}\n'+F):
            self.say("continue")
        self.assertIsNone(self.k.plan)

    def test_cloud_watch_cannot_auto_share(self):
        from ui.keshav_screen import Watch
        self.k.watch = Watch((5, "chrome.exe"), "Chart", None, ("openai", "", "gpt-4o"), self.k.chat())
        with patch("ui.keshav.grab") as grab, self.model("no picture"):
            self.say("and now?")
            grab.assert_not_called()
        self.assertIsNone(self.k.watch)

    def test_wake_never_auto_sends(self):
        self.k.wake_draft = True
        with patch.object(self.ask, "send") as submit:
            self.ask.hear_words("private", True)
            submit.assert_not_called()
            self.assertEqual(self.ask.box.text(), "private")

    def test_runaway(self):
        with self.model("repeated phrase " * 90):
            self.say("test")
        self.assertIn("repeating", self.ask.trouble)
        self.assertIsNone(self.k.plan)


class Budgets(unittest.TestCase):
    def test_limits(self):
        from services.keshav_limits import StreamBudget
        self.assertTrue(StreamBudget(0).check(60))
        budget = StreamBudget(0)
        self.assertFalse(budget.check(1, "| table | " * 100))
        self.assertTrue(budget.check(31))
        self.assertTrue(budget.check(151))
        self.assertTrue(StreamBudget(0).check(1, "a"*32001))

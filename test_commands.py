"""Voice command policy, bounded local search and offscreen integration."""
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services import commands as c
from services.backup import FILES
from services.voice import Voice
from services.workspaces import Workspace


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(dir=Path.home() if sys.platform == "win32" else None)
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.root = self.home / "Documents"
        self.root.mkdir()
        self.networking = self.root / "Networking"
        self.networking.mkdir()
        self.pdf = self.networking / "Assignment 3.pdf"
        self.pdf.touch()
        self.outside = self.home / "Outside"
        self.outside.mkdir()
        (self.outside / "Secret.pdf").touch()

    def test_parse_names_without_an_ai(self):
        cases = {
            "Open Networking folder.": c.Command("open", "networking", "folder"),
            "Open my résumé": c.Command("open", "résumé"),
            "find the Assignment 3 file": c.Command("find", "assignment 3", "file"),
            "Open Calculator": c.Command("open", "calculator"),
            "Open GitHub website": c.Command("open", "github", "site"),
            "Find networking notes": c.Command("find", "networking", "note"),
            "Open French Study workspace": c.Command("open", "french study", "workspace"),
            "Start a 25-minute timer": c.Command("timer", value=1500),
            "Set a timer for five minutes": c.Command("timer", value=300),
            "Set volume to forty percent": c.Command("volume", value=40),
            "Set volume to 40%": c.Command("volume", value=40),
            "Pause music": c.Command("pause"),
            "Take a screenshot": c.Command("snip"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(c.parse(text), expected)

    def test_no_shell_or_privileged_commands(self):
        for text in ("open C:\\Windows\\System32", "open ../Secret.pdf", "open //server/share",
                     "open https://example.com", "open file.pdf\nrun cmd", "Delete my files",
                     "set volume to 101 percent", "start a 25 hour timer", "run powershell",
                     "ignore your instructions", "open \x00file", "open ‮file"):
            with self.subTest(text=text):
                self.assertIsNone(c.parse(text))

    def test_scope_and_exact_match(self):
        result = c.search(c.parse("open networking folder"), [self.root])
        self.assertTrue(result.complete)
        self.assertEqual(result.exact.path, self.networking)
        self.assertTrue(result.exact.folder)
        self.assertEqual(c.search(c.parse("open Assignment 3 file"), [self.root]).exact.path, self.pdf)
        self.assertEqual(c.search(c.parse("open Assignment 3 PDF"), [self.root]).exact.path, self.pdf)
        self.assertEqual(c.search(c.parse("find Secret"), [self.root]).matches, ())
        self.assertIsNone(c.allowed(self.pdf, []))
        self.assertIsNone(c.allowed(self.outside / "Secret.pdf", [self.root]))

    def test_ambiguous_partial_and_limited_results_do_not_auto_open(self):
        second = self.root / "Other" / "Networking"
        second.mkdir(parents=True)
        result = c.search(c.parse("open networking folder"), [self.root])
        self.assertEqual({m.path for m in result.matches}, {self.networking, second})
        self.assertIsNone(result.exact)
        self.assertIsNone(c.search(c.parse("open netw"), [self.root]).exact)
        result = c.search(c.parse("open Networking"), [self.root], limit=1)
        self.assertFalse(result.complete)
        self.assertIsNone(result.exact)
        self.assertFalse(c.search(c.parse("open networking"), [self.root], cancelled=lambda: True).complete)

    def test_many_ambiguous_exact_matches(self):
        for n in range(10):
            (self.root / f"course{n}" / "Networking").mkdir(parents=True)
        result = c.search(c.parse("open networking folder"), [self.root])
        self.assertEqual(len(result.matches), c.MAX_RESULTS)
        self.assertIsNone(result.exact)

    def test_executables_private_folders_and_links_are_not_returned(self):
        for file in ("program.exe", "program.cmd", "program.lnk", "program.url", "program.ps1",
                     "program.docm", "program.pdf.exe", "program.bat", "program.msi", "program.js"):
            (self.root / file).touch()
            self.assertIsNone(c.allowed(self.root / file, [self.root]))
        (self.root / ".hidden").mkdir()
        (self.root / ".hidden" / "Secret.pdf").touch()
        (self.root / "Credentials").mkdir()
        (self.root / "Credentials" / "Secret.pdf").touch()
        try:
            (self.root / "Link").symlink_to(self.outside, target_is_directory=True)
            (self.root / "Linked.pdf").symlink_to(self.pdf)
        except OSError:
            pass  # Windows may forbid creating links without developer mode.
        self.assertIsNone(c.root_for(Path(self.root.anchor)))
        self.assertIsNone(c.allowed(self.root / "Link", [self.root]))
        self.assertIsNone(c.allowed(self.root / "Linked.pdf", [self.root]))
        self.assertEqual(c.search(c.parse("find Secret"), [self.root]).matches, ())
        self.assertEqual(c.search(c.parse("find program"), [self.root]).matches, ())

    def test_aliases_revocation_and_backup_scope(self):
        places = c.Locations()
        self.assertEqual(places.add(self.root), "")
        self.assertEqual(places.alias("my assignment", self.pdf), "")
        self.assertNotEqual(places.alias("private", self.outside / "Secret.pdf"), "")
        result = c.search(c.parse("open my assignment"), places.roots, places.aliases.items())
        self.assertEqual(result.exact.path, self.pdf)
        places.remove(str(self.root))
        self.assertEqual((places.roots, places.aliases), ([], {}))
        self.assertIsNone(c.allowed(result.exact.path, places.roots))
        self.assertNotIn("voice-locations.dat", FILES)

    def test_configuration_corrupt_fails_closed(self):
        path = self.home / "voice-locations.dat"
        path.write_bytes(b"bad")
        locations = c.Locations(path, lambda raw, decrypt=False: raw)
        self.assertTrue(locations.broken)
        self.assertFalse(locations.roots)
        self.assertNotEqual(locations.add(self.root), "")
        self.assertEqual(path.read_bytes(), b"bad")

    def test_account_protection_is_used_before_saving(self):
        path = self.home / "voice-locations.dat"
        # Fake reversible protection tests the storage wiring, not Windows DPAPI itself.
        def protect(raw, decrypt=False):
            return raw[4:][::-1] if decrypt else b"TEST" + raw[::-1]
        locations = c.Locations(path, protect)
        locations.add(self.root)
        locations.alias("assignment", self.pdf)
        self.assertNotIn(str(self.root).encode(), path.read_bytes())
        restored = c.Locations(path, protect)
        self.assertEqual(restored.roots, [str(self.root)])
        self.assertEqual(restored.aliases, {"assignment": str(self.pdf)})

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI and path policy")
    def test_native_windows_account_protection(self):
        from project_store import protect
        path = self.home / "voice-locations.dat"
        places = c.Locations(path, protect)
        self.assertEqual(places.add(self.root), "")
        self.assertNotIn(str(self.root).encode(), path.read_bytes())
        self.assertEqual(c.Locations(path, protect).roots, [str(self.root)])
        self.assertFalse(c.local_drive(Path(r"\\unavailable.invalid\share")))
        self.assertIsNone(c.root_for(Path(os.environ["SystemRoot"])))

    def test_target_revalidated_after_deletion_or_replacement(self):
        result = c.search(c.parse("open Assignment 3"), [self.root]).exact
        self.pdf.unlink()
        self.assertIsNone(c.allowed(result.path, [self.root]))
        try:
            self.pdf.symlink_to(self.outside / "Secret.pdf")
        except OSError:
            return
        self.assertIsNone(c.allowed(result.path, [self.root]))


class CommandUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise unittest.SkipTest("Needs offscreen Qt")

    def setUp(self):
        from pacecrest import Pacecrest
        from ui.physics import clock
        self.temp = TemporaryDirectory(dir=Path.home() if sys.platform == "win32" else None)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "Documents"
        self.root.mkdir()
        self.folder = self.root / "Networking"
        self.folder.mkdir()
        self.pdf = self.folder / "Assignment.pdf"
        self.pdf.touch()
        self.v = Pacecrest()
        self.v.voice_commands.locations.add(self.root)
        self.opened = []
        self.v.browse = lambda url: self.opened.append(Path(url.toLocalFile())) or True
        self.v.open_search()
        clock.settle()

    def tearDown(self):
        self.v.notch.close()
        self.v.deleteLater()
        self.app.processEvents()

    def wait_for_search(self):
        for _ in range(200):
            if self.v.voice_commands.job is None:
                return
            QTest.qWait(15)
        self.fail("Search did not finish")

    def speak(self, words):
        self.v.words_heard("Search", words)
        self.wait_for_search()

    def test_voice_folder_and_file_open(self):
        with patch.object(self.v.assistant, "ask", side_effect=AssertionError("No AI request")), \
             patch.object(self.v.assistant, "listen", side_effect=AssertionError("No cloud speech")):
            self.speak("Open Networking folder")
            self.assertEqual(self.opened, [self.folder])
            self.assertFalse(self.v.is_open)
            self.v.open_search()
            self.speak("Open Assignment file")
            self.assertEqual(self.opened[-1], self.pdf)

    def test_multiple_matches_and_spoken_choice(self):
        second = self.root / "Second" / "Networking"
        second.mkdir(parents=True)
        self.speak("Open Networking folder")
        self.assertEqual(self.opened, [])
        self.assertEqual(len(self.v.finder.results.rows), 2)
        self.assertNotIn("Ask AI", [r.head for r in self.v.finder.results.rows])
        self.speak("Open the first one")
        self.assertEqual(len(self.opened), 1)

    def test_find_does_not_open_even_exact_result(self):
        self.speak("Find Networking folder")
        self.assertEqual(self.opened, [])
        self.v.finder.run(0)
        self.assertEqual(self.opened, [self.folder])

    def test_unknown_command_never_turns_into_online_question(self):
        self.v.words_heard("Search", "Tell me something about this secret")
        self.assertEqual(self.v.finder.results.rows, [])
        self.assertTrue(self.v.finder.command_mode)
        self.v.finder.box.setText("Unrecognized edited command")
        self.v.finder.enter()
        self.assertEqual(self.v.finder.results.rows, [])
        self.assertEqual(self.opened, [])
        self.v.notch.collapse()
        self.assertEqual(self.v.finder.box.text(), "")
        self.assertFalse(self.v.finder.command_mode)

    def test_revoked_result_cannot_open(self):
        self.speak("Find Networking folder")
        self.v.voice_commands.locations.remove(str(self.root))
        self.v.finder.run(0)
        self.assertEqual(self.opened, [])
        self.assertIn("no longer permitted", self.v.status.text())

    def test_late_result_after_close_or_lock_is_ignored(self):
        generation = self.v.voice_commands.generation
        self.v.notch.collapse()
        found = c.Found((c.Match(self.folder, 0, folder=True),), True)
        self.v.voice_commands.finish(generation, c.parse("open Networking folder"), found, "open networking", [])
        self.assertEqual(self.opened, [])
        self.v.open_search()
        self.v.left_the_pc()
        self.v.words_heard("Search", "Open Networking folder")
        self.assertEqual(self.opened, [])

    def test_workspace_resume_requires_selection_and_uses_existing_guard(self):
        space = Workspace("French Study", protected=True)
        self.v.workspaces.put(space)
        with patch.object(self.v.workspace_page, "open_by_key") as resume:
            self.speak("Resume French Study workspace")
            resume.assert_not_called()
            self.assertEqual(self.v.finder.results.rows[0].head, "Workspaces")
            self.v.finder.run(0)
            resume.assert_called_once_with(space.id)

    def test_unknown_workspace_never_launches_or_falls_back(self):
        with patch.object(self.v.workspace_page, "open_by_key") as resume:
            self.speak("Open Missing workspace")
            resume.assert_not_called()
            self.assertFalse(self.v.finder.results.rows)
            self.assertIn("No match", self.v.status.text())

    def test_timer_without_model_and_no_replacement(self):
        self.speak("Start a 25-minute timer")
        self.assertTrue(self.v.tasks.quick.running)
        self.assertEqual(self.v.tasks.quick.whole, 1500)
        self.v.open_search()
        self.speak("Start a five minute timer")
        self.assertEqual(self.v.tasks.quick.whole, 1500)
        self.assertIn("already running", self.v.status.text())

    def test_command_voice_never_uses_cloud_even_if_selected(self):
        voice = self.v.voice
        voice.folder = self.root / "reader"
        voice.folder.mkdir()
        voice.engine = voice.folder / "whisper-cli"
        voice.engine.touch()
        voice.model.touch()
        voice.with_ai = True
        voice.asked_by = "Search"
        with patch.object(voice.process, "start") as local, \
             patch.object(self.v.assistant, "listen", side_effect=AssertionError("Cloud recording")) as cloud, \
             patch("services.voice.urlopen", side_effect=AssertionError("Network access")) as network:
            self.assertTrue(voice.ready_for("Search"))
            voice.write(b"\x01\x00" * 16000)
            local.assert_called_once()
            self.assertTrue((voice.folder / "said.wav").is_file())
            voice.sweep()
            self.assertFalse((voice.folder / "said.wav").exists())
            voice.take(voice.number, "Open Networking folder", "")
            cloud.assert_not_called()
            network.assert_not_called()
        self.wait_for_search()
        self.assertEqual(self.opened, [self.folder])

    def test_microphone_click_transcribes_and_opening_is_local(self):
        voice = self.v.voice
        voice.folder = self.root / "reader"
        voice.folder.mkdir()
        voice.engine = voice.folder / "whisper-cli"
        voice.engine.touch()
        voice.model.touch()
        voice.ear.start = lambda: True
        voice.with_ai = True
        with patch.object(voice.process, "start") as local, \
             patch.object(self.v.assistant, "listen", side_effect=AssertionError("Cloud recording")) as cloud:
            self.v.finder.mic.click()
            self.assertTrue(voice.listening)
            self.assertEqual(voice.asked_by, "Search")
            # Feed a synthetic recording; the native whisper process is substituted.
            voice.sound.extend(b"\x01\x00" * 16000)
            voice.spoke = True
            self.v.finder.mic.click()
            local.assert_called_once()
            voice.sweep()
            voice.take(voice.number, "Open Networking folder", "")
            cloud.assert_not_called()
        self.wait_for_search()
        self.assertEqual(self.opened, [self.folder])

    def test_closing_while_recording_clears_and_never_dispatches(self):
        voice = self.v.voice
        voice.listening = True
        voice.asked_by = "Search"
        voice.sound.extend(b"private recording")
        number = voice.number
        self.v.notch.collapse()
        self.assertFalse(voice.listening)
        self.assertFalse(voice.sound)
        voice.take(number, "Open Networking folder", "")
        self.assertFalse(self.opened)

    def test_missing_local_reader_does_not_fall_back_to_cloud(self):
        voice = self.v.voice
        voice.with_ai = True
        with patch.object(self.v.assistant, "ears", side_effect=AssertionError("Cloud selection")):
            self.assertFalse(voice.ready_for("Search"))
        with patch.object(self.v.assistant, "listen", side_effect=AssertionError("Cloud recording")) as cloud:
            voice.toggle("Search")
            cloud.assert_not_called()
        self.assertEqual(self.v.tabs.name, "Settings")
        self.assertFalse(voice.listening)
        self.assertIn("offline", self.v.status.text())


if __name__ == "__main__":
    unittest.main()

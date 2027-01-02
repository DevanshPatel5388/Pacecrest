import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog

from pacecrest import Pacecrest
from services import restore as resume
from services.hello import AVAILABLE, NONE
from services.restore import FAILED, READY, SKIPPED, Restore
from services.window_layout import Monitor, Window, arrange, normalize, target_box
from services.workspaces import App, Workspace, Workspaces, check, file_problem, link_problem, program_problem

LEFT = Monitor("one", (0, 0, 1920, 1080), (0, 0, 1920, 1040), True)
RIGHT = Monitor("two", (1920, 0, 2560, 1440), (1920, 0, 2560, 1400))


def scramble(raw, decrypt=False):
    """Stands in for DPAPI, which only Windows has."""
    if decrypt:
        if not raw.startswith(b"LOCKED"):
            raise OSError("not protected")
        return bytes(b ^ 90 for b in raw[6:])
    return b"LOCKED" + bytes(b ^ 90 for b in raw)


class Desk:
    """A pretend PC."""

    def __init__(self, folder):
        self.folder, self.shut, self.screens = folder, False, [LEFT, RIGHT]
        self.open, self.started, self.placed, self.files, self.fails = [], [], [], [], {}

    def locked(self):
        return self.shut

    def monitors(self):
        return self.screens

    def windows(self, private=()):
        return [w for w in self.open if w.exe not in private]

    def launch(self, app):
        if app.exe in self.fails:
            raise self.fails[app.exe]
        self.started.append(app.exe)

    def place(self, hwnd, box, state):
        self.placed.append((hwnd, box, state))
        return True

    def open_file(self, path):
        self.files.append(path)


def program(folder, name):
    path = Path(folder) / name
    path.write_bytes(b"MZ")
    return str(path)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        # The test folder is a temporary one, from which programs are normally refused.
        patcher = patch("services.workspaces.tempfile.gettempdir", return_value="/nowhere")
        patcher.start()
        self.addCleanup(patcher.stop)


class Rules(Base):
    def test_programs_that_run_commands_are_refused(self):
        for name in ("cmd.exe", "PowerShell.exe", "wscript.exe", "python.exe"):
            self.assertTrue(program_problem(f"C:\\Windows\\{name}"), name)
        for target in ("\\\\server\\share\\a.exe", "a.exe", "C:\\tools\\run.bat", "app:cmd /c del",
                       "C:\\x\\..\\y.exe"):
            self.assertTrue(program_problem(target), target)
        self.assertEqual(program_problem("C:\\Program Files\\Editor\\editor.exe"), "")
        self.assertEqual(program_problem("app:Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"), "")

    def test_only_documents_are_opened(self):
        self.assertEqual(file_problem(str(self.folder / "report.pdf")), "")
        self.assertEqual(file_problem(str(self.folder)), "")
        for name in ("run.bat", "setup.exe", "link.lnk", "script.ps1", "page.url", "macro.docm"):
            self.assertTrue(file_problem(str(self.folder / name)), name)
        self.assertTrue(file_problem("\\\\server\\share\\report.pdf"))

    def test_links_with_secrets_are_refused(self):
        self.assertEqual(link_problem("example.com/page?tab=2"), "")
        for link in ("https://user:pw@example.com", "https://example.com/?token=abc", "https://example.com/#access_token=abc",
                     "https://example.com/?api_key=abc", "file:///c:/x", "javascript:alert(1)"):
            self.assertTrue(link_problem(link), link)

    def test_commands_and_unknown_parts_do_not_load(self):
        good = {"version": 1, "items": [{"name": "A"}]}
        for change in ({"command": "del"}, {"apps": [{"target": "C:\\a.exe", "name": "a", "args": "/c"}]},
                       {"apps": [{"target": "C:\\Windows\\cmd.exe", "name": "a"}]}, {"links": ["javascript:x"]},
                       {"files": ["C:\\a\x00.pdf"]}, {"icon": "evil"}, {"pinned": "yes"}):
            path = self.folder / "w.dat"
            path.write_bytes(scramble(json.dumps({**good, "items": [{"name": "A", **change}]}).encode()))
            store = Workspaces(path, scramble)
            self.assertEqual(store.items, [], change)
            self.assertTrue(store.lost, change)


class Store(Base):
    def space(self):
        return Workspace("Secret plans", apps=[App(program(self.folder, "edit.exe"), "Editor")],
                         links=["example.com"])

    def test_saved_encrypted_and_read_back(self):
        path = self.folder / "w.dat"
        store = Workspaces(path, scramble)
        self.assertEqual(store.put(self.space()), "")
        raw = path.read_bytes()
        for plain in (b"Secret plans", b"example.com", b"edit.exe"):
            self.assertNotIn(plain, raw)
        self.assertEqual(Workspaces(path, scramble).items, store.items)
        self.assertEqual([p.name for p in self.folder.glob("w*")], ["w.dat"])

    def test_damaged_file_is_set_aside(self):
        path = self.folder / "w.dat"
        path.write_bytes(b"rubbish")
        store = Workspaces(path, scramble)
        self.assertTrue(store.lost)
        self.assertTrue(path.with_suffix(".unreadable").exists())

    def test_newer_file_is_not_touched(self):
        path = self.folder / "w.dat"
        path.write_bytes(scramble(json.dumps({"version": 9, "items": []}).encode()))
        before = path.read_bytes()
        store = Workspaces(path, scramble)
        store.put(self.space())
        self.assertEqual(path.read_bytes(), before)

    def test_duplicate_pin_delete_undo(self):
        store = Workspaces()
        first = self.space()
        store.put(first)
        twin = store.duplicate(first.id)
        twin.pinned = True
        store.put(twin)
        self.assertEqual([s.name for s in store.ordered()], ["Secret plans copy", "Secret plans"])
        back = store.remove(first.id)
        self.assertEqual(len(store.items), 1)
        self.assertTrue(back())
        self.assertEqual(len(store.items), 2)


class Layout(Base):
    def test_round_trip(self):
        window = Window(1, "C:\\a\\a.exe", "A", (2020, 100, 800, 600))
        saved = normalize(window, [LEFT, RIGHT])
        self.assertEqual((saved.monitor, saved.index), ("two", 1))
        self.assertEqual(target_box(saved, [LEFT, RIGHT]), window.box)

    def test_unplugged_display_and_smaller_screen_stay_visible(self):
        saved = normalize(Window(1, "C:\\a\\a.exe", "A", (3600, 700, 900, 700)), [LEFT, RIGHT])
        small = Monitor("other", (0, 0, 1280, 720), (0, 0, 1280, 680), True)
        x, y, w, h = target_box(saved, [small])
        self.assertTrue(x >= 0 and y >= 0 and x + w <= 1280 and y + h <= 680)

    def test_display_left_of_the_main_one_and_portrait(self):
        tall = Monitor("left", (-1080, 0, 1080, 1920), (-1080, 0, 1080, 1880))
        box = (-1000, 200, 700, 900)
        self.assertEqual(target_box(normalize(Window(1, "C:\\a.exe", "A", box), [LEFT, tall]), [LEFT, tall]), box)

    def test_ready_made_layouts(self):
        apps = arrange([App(f"C:\\{n}.exe", str(n)) for n in range(3)], "Grid")
        self.assertEqual([a.box for a in apps], [[0, 0, .5, .5], [.5, 0, .5, .5], [0, .5, .5, .5]])


class Resume(Base):
    def make(self, **parts):
        self.desk = Desk(self.folder)
        self.opened = []
        self.now = 0.0
        self.run = Restore(self.desk, lambda url: self.opened.append(url) or True, clock=lambda: self.now)
        self.words = []
        self.run.finished.connect(self.words.append)
        return Workspace("W", **parts)

    def program(self, name):
        return App(program(self.folder, name), name)

    def test_launches_missing_reuses_running_and_opens_the_rest(self):
        report = self.folder / "r.pdf"
        report.write_bytes(b"x")
        space = self.make(apps=[self.program("a.exe"), self.program("b.exe")], files=[str(report)], links=["example.com"])
        self.desk.open = [Window(1, space.apps[0].target, "a", (0, 0, 500, 500))]
        self.assertEqual(self.run.start(space), "")
        self.assertEqual(self.desk.started, ["b.exe"])
        self.assertEqual(self.desk.files, [])           # Files wait for the programs.
        self.desk.open.append(Window(2, space.apps[1].target, "b", (0, 0, 500, 500)))
        self.run.tick()
        self.run.tick()
        self.assertEqual([p[0] for p in self.desk.placed], [1, 2])
        self.assertEqual((self.desk.files, self.opened), ([str(report)], ["example.com"]))
        self.assertEqual(self.words, ["W is ready"])
        self.assertFalse(self.run.running)

    def test_several_windows_are_left_alone(self):
        space = self.make(apps=[self.program("a.exe")])
        self.desk.open = [Window(n, space.apps[0].target, "a", (0, 0, 500, 500)) for n in (1, 2)]
        self.run.start(space)
        self.run.tick()
        self.assertEqual((self.desk.started, self.desk.placed), ([], []))

    def test_missing_document_and_uninstalled_program(self):
        space = self.make(apps=[App(str(self.folder / "gone.exe"), "Gone")], files=[str(self.folder / "gone.pdf")])
        self.desk.fails["gone.exe"] = FileNotFoundError()
        self.run.start(space)
        self.run.tick()
        self.assertEqual([s.state for s in self.run.steps], [FAILED, FAILED])
        self.assertIn("2 of 2", self.words[0])

    def test_one_missing_document_is_said_plainly(self):
        space = self.make(files=[str(self.folder / "gone.pdf")])
        self.run.start(space)
        self.run.tick()
        self.assertEqual(self.words, ["Workspace resumed. One document could not be found."])

    def test_slow_program_times_out(self):
        space = self.make(apps=[self.program("a.exe")])
        self.run.start(space)
        self.now = resume.WAIT + 1
        self.run.tick()
        self.run.tick()
        self.assertEqual(self.run.steps[0].state, FAILED)
        self.assertEqual(self.desk.started, ["a.exe"])  # No second try.

    def test_cancel_closes_nothing_and_opens_nothing_more(self):
        space = self.make(apps=[self.program("a.exe")], links=["example.com"])
        self.run.start(space)
        self.run.cancel()
        self.assertEqual([s.state for s in self.run.steps], [SKIPPED, SKIPPED])
        self.assertEqual(self.opened, [])

    def test_locked_windows_starts_nothing_and_stops(self):
        space = self.make(apps=[self.program("a.exe")], links=["example.com"])
        self.desk.shut = True
        self.assertEqual(self.run.start(space), "Windows is locked")
        self.assertEqual(self.desk.started, [])
        self.desk.shut = False
        self.run.start(space)
        self.desk.shut = True
        self.run.tick()
        self.assertFalse(self.run.running)
        self.assertEqual(self.opened, [])

    def test_private_apps_are_not_touched(self):
        space = self.make(apps=[self.program("keepass.exe")])
        self.run.private = lambda: {"keepass.exe"}
        self.run.start(space)
        self.run.tick()
        self.assertEqual((self.desk.started, self.desk.placed), ([], []))

    def test_changed_workspace_with_a_shell_does_not_start(self):
        space = self.make()
        space.apps = [App("C:\\Windows\\cmd.exe", "x")]
        self.assertTrue(self.run.start(space))
        self.assertEqual(self.desk.started, [])


class Screens(Base):
    def setUp(self):
        super().setUp()
        self.panel = Pacecrest()
        self.addCleanup(self.panel.close)
        self.page = self.panel.workspace_page
        self.desk = self.page.restore.desk = self.page.desk = Desk(self.folder)
        self.store = self.panel.workspaces

    def add(self, **parts):
        space = Workspace(parts.pop("name", "Report"), **parts)
        self.assertEqual(self.store.put(space), "")
        return space

    def test_selecting_shows_and_does_not_start(self):
        space = self.add(apps=[App(program(self.folder, "a.exe"), "Editor")])
        self.panel.open_page("Workspaces")
        self.page.select(space.id)
        self.assertEqual(self.page.what.item(0).text(), "Editor")
        self.assertEqual(self.desk.started, [])
        self.assertEqual(self.page.resume.text(), "Resume")

    def test_home_strip_appears_and_can_be_hidden(self):
        home = self.panel.home
        low = home.tall()
        self.assertTrue(home.recent.isHidden())
        self.add(name="Monday")
        self.assertEqual(home.tall(), low + home.STRIP)
        self.assertIn("Monday", home.chips[0].text())
        self.panel.options.recent.setChecked(False)
        self.assertEqual(home.tall(), low)

    def test_search_finds_and_resumes_only_when_chosen(self):
        self.add(name="Quarter close", links=["example.com"])
        opened = []
        self.panel.browse = lambda url: opened.append(url.toString()) or True
        row = next(r for r in self.panel.look_up("quarter") if r.head == "Workspaces")
        self.assertEqual(opened, [])
        row.act()
        self.page.restore.tick()
        self.assertEqual(opened, ["https://example.com"])

    def test_protected_needs_windows_hello(self):
        space = self.add(protected=True, links=["example.com"])
        self.panel.open_page("Workspaces")
        self.page.select(space.id)
        self.assertEqual(self.page.what.count(), 0)
        self.panel.hello.available = lambda answer: answer(NONE)
        self.page.press()
        self.assertFalse(self.page.restore.running)
        self.panel.hello.available = lambda answer: answer(AVAILABLE)
        self.panel.hello.verify = lambda hwnd, words, answer: answer(False)
        self.page.press()
        self.assertFalse(self.page.restore.running)
        self.panel.hello.verify = lambda hwnd, words, answer: answer(True)
        self.page.press()
        self.assertTrue(self.page.restore.running)
        self.panel.left_the_pc()
        self.assertFalse(self.page.restore.running)
        self.assertEqual(self.page.unlocked, "")

    def test_capture_ticks_nothing_and_keeps_only_the_chosen(self):
        a, b = program(self.folder, "a.exe"), program(self.folder, "b.exe")
        secret = program(self.folder, "keepass.exe")
        self.desk.open = [Window(1, a, "A", (0, 0, 900, 700)), Window(2, b, "B", (950, 0, 900, 700)),
                          Window(3, secret, "KeePass", (0, 0, 500, 500))]
        seen = []

        def choose(editor):
            seen.extend(editor.items.item(i).text() for i in range(editor.items.count()))
            editor.name.setText("Mine")
            editor.items.item(1).setCheckState(editor.items.item(1).checkState().Checked)
            editor.save()
            return editor.result()

        with patch.object(QDialog, "exec", choose):
            self.page.capture()
        self.assertEqual(len(seen), 2)                  # The private app is not even listed.
        self.assertEqual([a.name for a in self.store.items[0].apps], ["B"])

    def test_timer_of_another_task_is_left_alone(self):
        todo = self.panel.tasks.todo
        with patch.object(type(todo), "entry", lambda s, key: None):
            todo.running, todo.current = True, "other"
            space = self.add(task="mine", timer=True)
            self.assertIn("left alone", self.page.extras(space))
        todo.running = False

    def test_delete_can_be_undone(self):
        space = self.add()
        self.page.delete(space)
        self.assertEqual(self.store.items, [])
        self.panel.undo_clear()
        self.assertEqual(len(self.store.items), 1)

    def test_tabs_keep_working(self):
        self.panel.open_page("Workspaces")
        self.assertEqual(self.panel.tabs.name, "Workspaces")
        self.panel.tabs.step(1)
        self.panel.tabs.step(-1)
        self.assertEqual(self.panel.tabs.name, "Workspaces")


if __name__ == "__main__":
    unittest.main()

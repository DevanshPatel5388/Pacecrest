"""Run Pacecrest on a real Windows desktop, walk through it and save screen pictures.

For the build server only: it changes the clipboard. Exits with an error if a step fails.
"""
import faulthandler
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

import windows
from services import volume
from services.media import Track
from ui.style import style
from pacecrest import Pacecrest

OUT = Path("pictures")


class Wall(QWidget):
    """A colourful window to see through the glass, with a box to paste into."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint)
        self.box = QLineEdit(self)
        self.box.setGeometry(40, 640, 400, 34)

    def paintEvent(self, event):
        p = QPainter(self)
        sky = QLinearGradient(0, 0, 0, self.height())
        for at, color in ((0, "#4aa3df"), (.5, "#f2c6a0"), (.7, "#d9825b"), (1, "#6b2f1f")):
            sky.setColorAt(at, QColor(color))
        p.fillRect(self.rect(), sky)
        for i, color in enumerate(("#e8453c", "#2f7fd0", "#f5b70a", "#22a565", "#b13c9c")):
            p.fillRect(QRect(120 + i * 190, 90 + 60 * (i % 3), 130, 150), QColor(color))


OTHER = """
import sys
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication([])
window = QWidget()
window.setWindowTitle("Other program")
window.setGeometry(0, 31, app.primaryScreen().size().width(), 300)
window.show()
app.exec()
"""


def check_hud(pacecrest, check, out):
    """The System HUD against the real Windows: power news, a lock key and, with a sound device, the volume."""
    from services import system
    screen, shown = QApplication.primaryScreen(), pacecrest.notch.hud
    check("Windows sends brightness, battery saver and charger news", len(pacecrest.system_watch.registered) == 3)
    full, shown.full = shown.full, lambda: False        # The window behind the walk fills the screen.

    def tap(code):
        for flags in (0, 2):
            windows.user.keybd_event(code, 0, flags, 0)

    before = system.lock_state()
    shown.clear()
    tap(0x14)                   # Caps Lock
    QTest.qWait(700)
    check("a lock key reaches the notch", bool(shown.current) and shown.current.text.startswith("Caps Lock"))
    QTest.qWait(500)
    screen.grabWindow(0).save(str(out / "9-hud-lock.png"))
    tap(0x14)
    QTest.qWait(700)
    check("the lock key is back as it was", system.lock_state() == before)
    check("Windows accepts the listener for sound devices", bool(pacecrest.sound_watch.devices))
    start = volume.level()
    if start is None:
        print("no sound device here: volume, mute and output changes are not tried")
    else:
        check("Windows tells about the volume", bool(pacecrest.sound_watch.controls))
        shown.clear()
        volume.set_level(.3 if abs(start - .3) > .05 else .6)
        QTest.qWait(900)
        check("a volume change reaches the notch",
              bool(shown.current) and shown.current.mark in ("louder", "quieter", "muted"))
        screen.grabWindow(0).save(str(out / "9-hud-volume.png"))
        volume.set_level(start)
        QTest.qWait(500)
    pacecrest.notch.say("")
    shown.full = full

    # What the watching costs: the same quiet seconds with and without the look at the lock keys.
    began = time.perf_counter()
    for _ in range(1000):
        system.lock_state()
    print("one look at the lock keys, microseconds", round((time.perf_counter() - began) * 1000, 1))
    for on in (True, False, True, False):
        pacecrest.system_watch.watch_locks(on)
        used = time.process_time()
        QTest.qWait(10000)
        print("processor ms in 10 quiet seconds,", "watching" if on else "not watching", "the lock keys:",
              round((time.process_time() - used) * 1000))
    pacecrest.system_watch.watch_locks(True)


def check_workspaces(pacecrest, check, shoot):
    """Smart Workspaces against the real Windows: look at a window, place it, save, close it and resume."""
    from project_store import protect
    from services.window_layout import arrange, normalize, target_box
    from services.workspaces import Workspace, Workspaces
    desk = pacecrest.workspace_page.restore.desk
    screens = desk.monitors()
    check("workspaces: Windows tells the displays", bool(screens) and screens[0].primary
          and screens[0].work[2] <= screens[0].area[2])
    note = Path(os.environ["SYSTEMROOT"]) / "System32" / "notepad.exe"

    def seen(private=()):
        return [window for window in desk.windows(private) if window.exe == "notepad.exe"]

    def wait(ready, seconds=20):
        until = time.monotonic() + seconds
        while time.monotonic() < until and not ready():
            QTest.qWait(200)
        return ready()

    def close(process):
        process.kill()
        process.wait(10)
        wait(lambda: not seen())

    running = subprocess.Popen([str(note)])
    check("workspaces: an open program is found", wait(lambda: bool(seen())))
    if not seen():
        return
    window = seen()[0]
    check("workspaces: a private app is not looked at", not seen({"notepad.exe"}))
    began = time.perf_counter()
    desk.windows()
    print(f"workspaces: capture took {(time.perf_counter() - began) * 1000:.0f} ms")
    app = arrange([normalize(window, screens)], "Side by side")[0]
    app.box = [0.5, 0.25, 0.4, 0.5]
    wanted = target_box(app, screens)
    check("workspaces: a window is placed", desk.place(window.hwnd, wanted, "normal"))
    QTest.qWait(500)
    saved = normalize(seen()[0], screens)
    check("workspaces: its place is read back", max(abs(a - b) for a, b in zip(saved.box, app.box)) < 0.05)

    file = OUT / "workspaces-check.dat"
    store = Workspaces(file, protect)
    space = Workspace("Quarter close", apps=[saved])
    check("workspaces: saved with DPAPI", not store.put(space) and b"Quarter" not in file.read_bytes()
          and b"notepad" not in file.read_bytes().lower())
    check("workspaces: read back", Workspaces(file, protect).items == store.items)
    file.unlink()
    close(running)

    restore = pacecrest.workspace_page.restore
    ended = []
    restore.finished.connect(ended.append)
    began = time.perf_counter()
    check("workspaces: resume begins", restore.start(space) == "")
    wait(lambda: bool(ended), 30)
    print(f"workspaces: resume took {time.perf_counter() - began:.1f} s \u2022 {ended}")
    back = seen()
    check("workspaces: the program is started again", len(back) == 1)
    check("workspaces: and put back", bool(back) and max(
        abs(a - b) for a, b in zip(normalize(back[0], screens).box, saved.box)) < 0.05)
    restore.start(space)
    wait(lambda: not restore.running, 30)
    check("workspaces: resuming again starts no second copy", len(seen()) == 1)
    for window in seen():
        pid = windows.w.DWORD()
        windows.user.GetWindowThreadProcessId(windows.w.HWND(window.hwnd), windows.c.byref(pid))
        subprocess.run(["taskkill", "/F", "/PID", str(pid.value)], capture_output=True)
    wait(lambda: not seen())
    check("workspaces: nothing runs afterwards", not restore.timer.isActive())

    pacecrest.workspaces.put(space.copy("Quarter close"))
    pacecrest.open_page("Workspaces")
    pacecrest.notch.expand()
    QTest.qWait(900)
    shoot("10-workspaces")
    for item in list(pacecrest.workspaces.items):
        pacecrest.workspaces.remove(item.id)
    pacecrest.notch.collapse()
    QTest.qWait(600)


def describe(hwnd):
    title = windows.c.create_unicode_buffer(80)
    windows.user.GetWindowTextW(windows.w.HWND(hwnd), title, 80)
    box = windows.frame_of(hwnd)
    return (windows.class_of(hwnd), title.value, windows.executable(hwnd), (box.left, box.top, box.right, box.bottom),
            hex(windows.user.GetWindowLongW(windows.w.HWND(hwnd), -20) & 0xffffffff))


def top_window(x, y):
    """The window that a click at a screen point would reach."""
    windows.user.WindowFromPoint.restype = windows.user.GetAncestor.restype = windows.w.HWND
    return windows.user.GetAncestor(windows.w.HWND(windows.user.WindowFromPoint(windows.w.POINT(x, y))), 2)


def check_tuck(pacecrest, check, screen):
    """Put another program under the notch, then rest the pointer on the line."""
    notch = pacecrest.notch
    middle = screen.geometry().center().x()
    windows.user.SetCursorPos(40, 600)
    QTest.qWait(1200)
    check("notch rests while nothing is under it", not notch.tucked)
    other = subprocess.Popen([sys.executable, "-c", OTHER])
    QTest.qWait(5000)
    check("notch tucks above another program", notch.tucked and notch.h.value == 5)
    check("clicks go through the line", top_window(middle, 2) != int(notch.winId()))
    windows.user.SetCursorPos(middle, 2)
    QTest.qWait(250)
    check("a quick pass leaves it tucked", notch.tucked)
    QTest.qWait(1300)
    check("resting on the line brings it back", not notch.tucked)
    check("it takes clicks again", top_window(middle, 6) == int(notch.winId()))
    windows.user.SetCursorPos(40, 600)
    QTest.qWait(1500)
    check("it tucks again after the pointer leaves", notch.tucked)
    pacecrest.tell("Battery low", "low", 1)
    QTest.qWait(700)
    screen.grabWindow(0).save(str(OUT / "8-message-over-window.png"))
    check("a message comes out over a window", not notch.tucked)
    check("clicks still reach the window below it", top_window(middle, 10) != int(notch.winId()))
    QTest.qWait(4500)       # A warning stays longer than ordinary news.
    check("the notch goes back after the message", notch.tucked)
    pacecrest.desktop.hide_notch()
    QTest.qWait(1000)
    check("the shortcut action hides it", not notch.isVisible())
    pacecrest.desktop.hide_notch()
    # The virtual environment starts Python through a launcher, so end the whole tree.
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(other.pid)], capture_output=True)
    QTest.qWait(1500)
    check("it rests again when the program closes", notch.isVisible() and not notch.tucked)


def check_hover(pacecrest, check, screen):
    """Rest the real pointer on the closed notch, then take it away."""
    notch = pacecrest.notch
    middle, ratio = screen.geometry().center().x(), screen.devicePixelRatio()
    before = windows.foreground()
    windows.user.SetCursorPos(40, 600)
    QTest.qWait(900)
    windows.user.SetCursorPos(int((middle - 100) * ratio), int(20 * ratio))
    QTest.qWait(1100)
    check("a resting pointer opens the notch", pacecrest.is_open)
    check("it leaves the keyboard where it was", windows.foreground() == before)
    windows.user.SetCursorPos(40, 600)
    QTest.qWait(1500)
    check("it closes when the pointer leaves", not pacecrest.is_open)


def check_search(pacecrest, check, shoot):
    """Press the real shortcut, type, and close with the shortcut again."""
    def press(*keys):
        for key in keys:
            windows.user.keybd_event(key, 0, 0, 0)
        for key in reversed(keys):
            windows.user.keybd_event(key, 0, 2, 0)
        QTest.qWait(900)
    press(0x11, 0x12, 0x20)
    check("the shortcut opens the search", pacecrest.is_open and pacecrest.tabs.name == "Search")
    check("the search box has the keyboard", pacecrest.finder.box.hasFocus())
    for key in "2", "0", "1":
        press(ord(key))
    check("typing goes into the box", pacecrest.finder.box.text() == "201")
    shoot("2-search")
    press(0x11, 0x12, 0x20)
    check("the shortcut closes the search", not pacecrest.is_open)


def check_daily(pacecrest, check, shoot):
    """Notes with the real keys, other keys, the device list of Windows, and the light look."""
    def press(*keys):
        for key in keys:
            windows.user.keybd_event(key, 0, 0, 0)
        for key in reversed(keys):
            windows.user.keybd_event(key, 0, 2, 0)
        QTest.qWait(900)
    page = pacecrest.options
    press(0x11, 0x12, ord("N"))
    check("the note shortcut opens an empty note", pacecrest.is_open and pacecrest.tabs.name == "Notes")
    for key in "TEA":
        press(ord(key))
    check("typing goes into the note", pacecrest.note_page.paper.toPlainText().lower() == "tea")
    pacecrest.notes.stop()
    check("notes are saved encrypted", b"tea" not in pacecrest.notes.path.read_bytes().lower())
    pacecrest.snippets.put("", "Harbour street 12")
    pacecrest.shelf.addItem(str(Path(__file__).resolve()))
    pacecrest.snippets.stop()
    raw = pacecrest.library.path.read_bytes()
    check("snippets and shelf are saved encrypted", b"harbour" not in raw.lower() and b"windows_check" not in raw)
    from services.library import Library
    again = Library(pacecrest.library.path, pacecrest.library.protect)
    check("snippets and shelf come back", again.texts[0] == "Harbour street 12"
          and again.folders["Inbox"] == [str(Path(__file__).resolve())])
    pacecrest.shelf.clear()
    shoot("2-notes")
    press(0x11, 0x12, ord("N"))
    check("the note shortcut closes it", not pacecrest.is_open)
    page.keys["note"].chosen.emit("Ctrl+Shift+F9")
    press(0x11, 0x12, ord("N"))
    check("the old keys do nothing", not pacecrest.is_open)
    press(0x11, 0x10, 0x78)
    check("the new keys work", pacecrest.is_open and pacecrest.tabs.name == "Notes")
    pacecrest.open_page("Settings")
    page.show_group("Shortcuts")
    QTest.qWait(900)
    page.keys["note"].click()
    press(0x11, 0x12, ord("J"))
    check("pressed keys become the shortcut", pacecrest.key.keys["note"] == "Ctrl+Alt+J")
    shoot("2-shortcuts")
    windows.user.RegisterHotKey(None, 99, 0x4003, ord("K"))
    page.keys["note"].chosen.emit("Ctrl+Alt+K")
    check("taken keys are reported", not page.keys["note"].free and "used by" in pacecrest.status.text())
    windows.user.UnregisterHotKey(None, 99)
    page.keys["note"].chosen.emit("Ctrl+Alt+N")

    page.mode.setCurrentText("Light")
    QTest.qWait(500)
    for name in ("Home", "Today", "Notes"):
        pacecrest.open_page(name)
        QTest.qWait(800)
        shoot(f"2-light-{name.lower()}")
    page.mode.setCurrentText("Dark")
    pacecrest.notes.remove(pacecrest.notes.rows[0].id)
    pacecrest.notch.collapse()
    QTest.qWait(900)

    check_hud(pacecrest, check, OUT)
    from services.power import Nodes, battery, devices
    began = time.perf_counter()
    print("battery", battery(), "bluetooth", devices(), "ms", round((time.perf_counter() - began) * 1000, 1))
    nodes = Nodes()
    names = nodes.ids("ROOT")
    titles = [nodes.title(name) for name in names]
    print("devices:", len(names), titles[:4])
    check("device names can be read", any(titles))

    from services.again import wait_for
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
    began = time.perf_counter()
    wait_for(other.pid)
    check("a restart waits for the old program", 1 < time.perf_counter() - began < 10)

    settings = pacecrest.desktop.settings
    for size, scale in (("Larger", 1.15), ("Normal size", 1.0)):
        settings.setValue("size", size)
        settings.sync()
        code = ("import pacecrest; pacecrest.begin(); app = pacecrest.QApplication([]);"
                "print(app.primaryScreen().devicePixelRatio())")
        ran = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        print(size, ran.stdout.strip(), ran.stderr.strip()[-300:])
        check(f"{size} draws at that size", ran.stdout.strip() == str(scale))
    settings.remove("size")


def check_scan(bot, folder, trouble, check):
    """Photograph text, let Windows read it, and look for the words in the new files."""
    from PySide6.QtGui import QFont, QPainter
    from services import convert
    paper = QImage(1700, 2200, QImage.Format_RGB32)
    paper.fill(QColor("#ffffff"))
    p = QPainter(paper)
    letters = QFont("Segoe UI")
    letters.setPixelSize(56)
    p.setFont(letters)
    p.setPen(QColor("#111111"))
    p.drawText(200, 300, "Garden meeting on Tuesday")
    p.drawText(200, 420, "Bring seven chairs")
    p.end()
    paper.save(str(folder / "Letter.png"))

    def work(paths, kind):
        bot.add(paths, kind)
        end = time.monotonic() + 120
        while bot.busy and time.monotonic() < end:
            QTest.qWait(100)
        print(kind, "trouble:", trouble)
    work([folder / "Letter.png"], "pictures")
    check("a picture becomes a PDF", (folder / "Letter.pdf").exists())
    began = time.perf_counter()
    work([folder / "Letter.pdf"], "scan")
    print("read in", round(time.perf_counter() - began, 1), "s")
    made = folder / "Letter (searchable).pdf"
    words = " ".join(sum(convert.pdf_text(made), [])) if made.exists() else ""
    print("words:", words)
    check("Windows reads the scan", "Tuesday" in words and "seven chairs" in words)
    work([folder / "Letter.pdf"], "convert")
    check("a scan becomes a Word file", (folder / "Letter.docx").exists() and not trouble)
    trouble.clear()


def check_phone(pacecrest, check, shoot):
    """Start the link on the real network address and send a file as a phone would."""
    from urllib.request import ProxyHandler, Request, build_opener
    from services import firewall
    from services.phone import networks, way_out
    print("networks:", networks(), "way out:", way_out())
    check("the network that leads out comes first", networks()[0][0] == way_out())
    clear, add = firewall.commands(sys.executable)
    subprocess.run(f'cmd.exe /d /c "{clear} & {add}"', capture_output=True)
    rule = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={firewall.RULE}", "verbose"],
                          capture_output=True, text=True).stdout
    print(rule)
    check("the firewall lets the own network in", "LocalSubnet" in rule and "Allow" in rule)
    subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={firewall.RULE}"], capture_output=True)
    pacecrest.open_page("Phone")
    pacecrest.notch.expand()
    if not pacecrest.phone.start():
        print("no network for the phone link")
        return
    print("phone link:", pacecrest.phone.url.rsplit("/", 2)[0])
    QTest.qWait(1500)
    check("the self-test of the phone link works", pacecrest.phone.answers is True)
    shoot("2-phone-waiting")
    web = build_opener(ProxyHandler({}))
    head = {"User-Agent": "Mozilla/5.0 (iPhone)"}
    page = web.open(Request(pacecrest.phone.url, headers=head), timeout=10).read()
    check("the phone gets its page", b"Photos and videos" in page)
    QTest.qWait(1500)
    check("the PC asks before a device connects", pacecrest.phone_page.stack.currentIndex() == 2 and pacecrest.notch.is_open)
    shoot("2-phone-ask")
    pacecrest.phone_page.yes.click()
    pacecrest.phone_page.copy_address()
    formats = QApplication.clipboard().mimeData().formats()
    check("a copied address stays out of the clipboard history",
          any("CanIncludeInClipboardHistory" in name for name in formats))
    QApplication.clipboard().clear()
    web.open(Request(pacecrest.phone.url + "upload?name=Beach.exe", b"MZ" * 5000, head), timeout=10).read()
    QTest.qWait(1300)
    made = pacecrest.phone.folder / "Beach.exe"
    check("a file from the phone is saved", made.exists() and made.stat().st_size == 10000)
    check("Windows knows a program came from elsewhere", "ZoneId=3" in open(f"{made}:Zone.Identifier").read())
    web.open(Request(pacecrest.phone.url + "text", b"from the phone", head), timeout=10).read()
    QTest.qWait(500)
    check("text from the phone is on the clipboard", QApplication.clipboard().text() == "from the phone")
    pacecrest.phone_page.offer([str(Path(__file__).with_name("README.md"))])
    QTest.qWait(500)
    shoot("2-phone")
    made.unlink()
    pacecrest.phone.stop()
    pacecrest.phone_page.came.clear()
    pacecrest.phone_page.results.clear()
    pacecrest.notch.collapse()
    QTest.qWait(700)


def check_words(pacecrest, check):
    """Read the words in a picture with the text recognition of Windows, and write the time as Windows does."""
    from datetime import datetime
    from PySide6.QtGui import QColor, QFont, QImage, QPainter
    from services.moments import clock_text
    image = QImage(700, 160, QImage.Format_RGB32)
    image.fill(QColor("white"))
    p = QPainter(image)
    p.setPen(QColor("black"))
    p.setFont(QFont("Segoe UI", 40))
    p.drawText(image.rect(), 0x84, "Platform four")
    p.end()
    pacecrest.read_words(image)
    end = time.monotonic() + 60
    while pacecrest.reader.process.state() != pacecrest.reader.process.ProcessState.NotRunning and time.monotonic() < end:
        QTest.qWait(100)
    QTest.qWait(300)
    said = QApplication.clipboard().text()
    print("read:", repr(said), "time:", repr(clock_text(datetime(2026, 1, 2, 20, 5))))
    check("words in a picture are copied", "platform" in said.lower())


def check_voice(pacecrest, check, shoot):
    """Let Windows speak a sentence, and let the speech reader of this PC write it down."""
    import tempfile
    import wave
    from services.voice import RATE
    voice, page = pacecrest.voice, pacecrest.options
    check("the speech reader is here", voice.engine.is_file())
    pacecrest.mic.click()
    QTest.qWait(700)
    check("a microphone asks for a choice first", pacecrest.tabs.name == "Settings" and page.get_voice.isVisible())
    shoot("2-voice-settings")
    page.get_voice.click()
    end = time.monotonic() + 240
    while voice.loading and time.monotonic() < end:
        QTest.qWait(200)
    check("the speech model is downloaded", voice.ready)
    file = Path(tempfile.mkdtemp()) / "speech.wav"
    say = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
           "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono'); "
           f"$s.SetOutputToWaveFile('{file}', $f); $s.Speak('Please buy fresh bread and call the doctor on Monday.'); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", say])
    with wave.open(str(file)) as sound:
        raw = sound.readframes(sound.getnframes())
    voice.ear.start = lambda: True      # The build server has no microphone.
    pacecrest.speak_note()
    check("the notch listens", voice.listening and pacecrest.tabs.name == "Notes")
    for at in range(0, len(raw), RATE // 5):
        voice.hear(raw[at:at + RATE // 5])
    QTest.qWait(300)
    shoot("2-voice-listening")
    began = time.monotonic()
    pacecrest.speak_note()
    while voice.writing and time.monotonic() < began + 90:
        QTest.qWait(50)
    said = pacecrest.note_page.paper.toPlainText()
    print("spoken note:", repr(said), "seconds", round(time.monotonic() - began, 1), "sound", round(len(raw) / 2 / RATE, 1))
    check("speech becomes a note", "bread" in said.lower() and "monday" in said.lower())
    check("no recording is left", not (voice.folder / "said.wav").exists())
    del voice.ear.start
    print("microphone on this PC:", voice.ear.start())
    voice.ear.stop()
    voice.forget_model()
    check("the model can be deleted", not voice.has_model and not voice.ready)


def check_documents(pacecrest, check, shoot):
    """Convert real files, and edit the result in the real window."""
    import tempfile
    from services import convert
    folder = Path(tempfile.mkdtemp())
    for command in ("convert.ps1", "ocr.ps1"):
        look = ("$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile("
                f"(Resolve-Path '{command}'), [ref]$null, [ref]$e); exit $e.Count")
        check(f"{command} can be read", subprocess.run(["powershell", "-NoProfile", "-Command", look]).returncode == 0)
    print("converter:", convert.helper() or "none", "office", repr(convert.office_app("a.docx")))
    convert.write_docx(folder / "Plan & notes.docx", [["Quarterly plan"], ["Page two"]])
    (folder / "Notes.txt").write_text("Call the printer", encoding="utf-8")
    bot, trouble = pacecrest.converter, []
    bot.failed.connect(trouble.append)
    pacecrest.open_page("Documents")
    pacecrest.notch.expand()
    files = [folder / "Notes.txt"] + ([folder / "Plan & notes.docx"] if convert.helper() else [])
    bot.add(files)
    end = time.monotonic() + 200
    while bot.busy and time.monotonic() < end:
        QTest.qWait(100)
    print("made:", sorted(path.name for path in folder.iterdir()), "trouble:", trouble)
    check("documents become PDFs", all(path.with_suffix(".pdf").exists() for path in files) and not trouble)
    check("a text PDF holds its words", convert.pdf_text(folder / "Notes.pdf") == [["Call the printer"]])
    check_scan(bot, folder, trouble, check)
    if convert.helper():
        bot.add([folder / "Plan & notes.pdf"])
        while bot.busy and time.monotonic() < end + 200:
            QTest.qWait(100)
        check("a PDF becomes a Word file", (folder / "Plan & notes (2).docx").exists())
    check_words(pacecrest, check)
    check_voice(pacecrest, check, shoot)
    pacecrest.open_page("Documents")
    pacecrest.notch.expand()
    QTest.qWait(700)
    shoot("2-documents")
    pacecrest.edit_pdf([str(path.with_suffix(".pdf")) for path in files])
    QTest.qWait(1200)
    editor = pacecrest.editor
    check("the PDF editor opens", editor.isVisible() and editor.list.count() == len(editor.plan.sheets) > 0)
    editor.words.setText("Approved")
    editor.write(.4, .1)
    QTest.qWait(300)
    shoot("2-pdf-editor")
    editor.ask_where = lambda suggestion: suggestion      # The save window would wait for a person.
    editor.save(None)
    edited = folder / "Notes (edited).pdf"
    check("the edited PDF holds the added text", edited.exists() and "Approved" in str(convert.pdf_text(edited)))
    editor.close()
    check_locked_pdf(pacecrest, folder, check)
    bot.forget()
    pacecrest.open_page("Home")
    pacecrest.notch.collapse()
    QTest.qWait(700)


def check_locked_pdf(pacecrest, folder, check):
    """A protected PDF that is edited stays protected."""
    from pypdf import PdfReader, PdfWriter
    locked = folder / "Locked.pdf"
    writer = PdfWriter(clone_from=str(folder / "Notes.pdf"))
    writer.encrypt("made-up p\u00e4ss", algorithm="AES-256")
    writer.write(str(locked))
    editor = pacecrest.editor
    editor.plan.add(locked, "made-up p\u00e4ss")     # The window would stop to ask.
    editor.plan.save(folder / "Locked (edited).pdf")
    made = PdfReader(str(folder / "Locked (edited).pdf"))
    check("an edited protected PDF keeps its password",
          made.is_encrypted and not made.decrypt("") and bool(made.decrypt("made-up p\u00e4ss")))
    editor.close()


def check_online(pacecrest):
    """Ask the real services. Printed only: their being away must not stop a build."""
    from services.lyrics import ask
    from services.places import find, forecast, sky
    try:
        found = ask("Bohemian Rhapsody", "Queen", 354)
        print("online lyrics:", len(found.lines) if found else None, "lines, synced", bool(found and found.synced))
    except Exception as error:
        print("online lyrics failed:", repr(error))
    try:
        city = find("Toronto")[0].saved()
        report = forecast([city, find("Lyon")[0].saved()])[0]
        print("online weather:", city["name"], city["zone"], report["now"], sky(report["code"])[1], len(report["days"]))
        pacecrest.places.path = None
        pacecrest.places.keep("clock", city)
        pacecrest.places.homes = [city]
        pacecrest.places.take([city], [report])
    except Exception as error:
        print("online weather failed:", repr(error))
    from services.assistant import SERVICES, Trouble, models
    for kind, service in SERVICES.items():
        if not service.base:        # Its address is typed by the person, or made when Qwen starts.
            continue
        try:
            print("online AI:", kind, models(service, "not-a-real-key", kind))
        except Trouble as error:  # A refused key proves that the address and the reply are understood.
            print("online AI:", kind, "says:", error)


def check_todo(pacecrest, wall, check, shoot, screen):
    """Run a task on the desktop, with windows above it and after Show desktop."""
    from services.todo import Task
    tasks = pacecrest.tasks
    todo, widget = tasks.todo, tasks.widget
    handle = int(widget.winId())

    def middle():
        box = windows.w.RECT()
        windows.user.GetWindowRect(windows.w.HWND(handle), windows.c.byref(box))
        return (box.left + box.right) // 2, (box.top + box.bottom) // 2

    check("the session is not seen as locked", windows.locked() is False)
    print("wallpaper", windows.wallpaper())
    check("list is shown", widget.isVisible())
    first, second = Task("French", 120), Task("Networking", 60)
    todo.put(first)
    todo.put(second)
    todo.start(first.id)
    QTest.qWait(2600)
    check("timer counts", 1.5 < todo.entry(first.id).spent < 4)
    check("notch shows the countdown", pacecrest.notch.face.timer.time.text().startswith("1:59:5"))
    check("list is behind other windows", top_window(*middle()) != handle)
    wall.hide()
    windows.user.EnumWindows(MINIMIZE, 0)
    QTest.qWait(1200)
    check("list is on the desktop", top_window(*middle()) == handle)
    check("list glass saw the wallpaper", widget.glass.backdrop is not None)
    shoot("9-todo")
    before = windows.foreground()
    QTest.mouseClick(widget.large.rows[second.id].play, Qt.LeftButton)
    check("starting another task pauses the first", todo.current == second.id)
    check("list never takes the keyboard", windows.foreground() == before)

    def show_desktop():
        for key, flags in ((0x5B, 0), (0x44, 0), (0x44, 2), (0x5B, 2)):
            windows.user.keybd_event(key, 0, flags, 0)
        QTest.qWait(2500)

    wall.show()
    wall.activateWindow()
    QTest.qWait(800)
    show_desktop()
    print("after Show desktop:", windows.class_of(windows.foreground() or 0))
    check("list stays after Show desktop", top_window(*middle()) == handle)
    shoot("10-show-desktop")
    wall.showNormal()
    wall.setGeometry(screen.geometry())
    wall.raise_()
    wall.activateWindow()
    windows.give_back(int(wall.winId()))
    QTest.qWait(1500)
    check("list goes behind windows again", top_window(*middle()) != handle)
    todo.entry(second.id).spent = 3599
    QTest.qWait(2600)
    check("time is up: checked off and told", bool(todo.entry(second.id).done) and tasks.alert.isVisible())
    shoot("11-time-is-up")
    tasks.alert.close()
    tasks.reports.open()
    QTest.qWait(900)
    shoot("12-reports")
    check("reports open", tasks.reports.isVisible())
    tasks.reports.close()
    todo.stop()
    from project_store import protect
    from services.todo import Todo
    again = Todo(todo.path, protect)
    check("list survives a restart", [t.name for t in again.tasks] == ["French", "Networking"]
          and bool(again.entry(second.id).done))
    check("file is not readable text", b"French" not in Path(todo.path).read_bytes())


def check_together(pacecrest, check):
    """Copy text and an image as one, and paste them once into a Windows rich text box."""
    c, w, user = windows.c, windows.w, windows.user
    for clip in reversed(pacecrest.history.items):
        pacecrest.history.toggle(clip)
    pacecrest.refresh()
    pacecrest.copy_together()
    QTest.qWait(700)
    for name in ("Rich Text Format", "HTML Format"):
        check(f"one copy offers {name}", bool(user.IsClipboardFormatAvailable(user.RegisterClipboardFormatW(name))))
    c.windll.kernel32.LoadLibraryW("Msftedit.dll")
    user.CreateWindowExW.restype = w.HWND
    user.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    box = user.CreateWindowExW(0, "RICHEDIT50W", None, 0x4, 0, 0, 400, 400, None, None, None, None)
    user.SendMessageW(box, 0x302, 0, 0)
    text = c.create_unicode_buffer(500)
    user.SendMessageW(box, 0xD, 500, c.addressof(text))
    print("pasted once:", repr(text.value))
    places = [text.value.find(part) for part in ("First sample", "https://example.com", "Second sample")]
    check("one paste inserts every text in order", places == sorted(places) and places[0] >= 0)

    class Stream(c.Structure):
        _pack_ = 4
        _fields_ = [("cookie", c.c_size_t), ("error", w.DWORD), ("call", c.c_void_p)]
    parts = []

    @c.WINFUNCTYPE(w.DWORD, c.c_size_t, c.c_void_p, w.LONG, c.POINTER(w.LONG))
    def take(_, data, size, done):
        parts.append(c.string_at(data, size))
        done[0] = size
        return 0
    stream = Stream(0, 0, c.cast(take, c.c_void_p).value)
    user.SendMessageW(box, 0x44A, 2, c.addressof(stream))   # read the box back as RTF
    check("one paste inserts the image", b"\\pict" in b"".join(parts))
    user.DestroyWindow(w.HWND(box))
    pacecrest.notch.expand()
    QTest.qWait(700)


def check_privacy(app, pacecrest, check, shoot):
    """Secrets on a real Windows clipboard, the calls to Windows Hello, and leaving the PC."""
    from services.hello import AVAILABLE, NONE
    secret = "sk-proj-" + "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z" * 2      # Made up; opens nothing.
    pacecrest.open_page("Clipboard")
    kept = len(pacecrest.history.items)
    app.clipboard().setText(secret)
    QTest.qWait(600)
    check("a secret is not kept in the history", len(pacecrest.history.items) == kept)
    check("the secret can still be pasted", app.clipboard().text() == secret)
    shoot("5-clipboard-held-back")
    stamp = windows.clipboard_sequence()
    check("Windows numbers the clipboard", stamp > 0)
    check("an old number empties nothing", not windows.empty_clipboard(stamp - 1) and app.clipboard().text() == secret)
    check("the secret is removed when its time is up", pacecrest.guard.expire() and not app.clipboard().text())
    app.clipboard().setText(secret)
    QTest.qWait(400)
    app.clipboard().setText("something newer")
    QTest.qWait(400)
    check("the old timer leaves newer text alone",
          not pacecrest.guard.expire() and app.clipboard().text() == "something newer")

    said = []

    def answers(ask):
        said.clear()
        ask(said.append)
        end = time.monotonic() + 20
        while not said and time.monotonic() < end:
            QTest.qWait(100)
        return said[0] if said else None

    state = answers(pacecrest.hello.available)
    print("Windows Hello:", state)
    check("Windows says whether Hello is set up", state in (NONE, AVAILABLE))
    if state == NONE:       # With Hello set up, a prompt would wait for a person.
        started = []

        def verify(answer):
            pacecrest.hello.verify(int(pacecrest.notch.winId()), "Test", answer)
            started.append(pacecrest.hello.operation is not None)
        check("without Hello nobody is verified", answers(verify) is False)
        check("Windows accepts the request for a prompt", started == [True])

    pacecrest.clear()
    check("Clear history keeps an Undo", pacecrest.guard.recovery.waiting)
    shoot("5-clipboard-cleared")
    windows.user.PostMessageW(windows.w.HWND(int(pacecrest.notch.winId())), 0x2B1, 7, 0)      # the PC locks
    QTest.qWait(600)
    check("locking the PC ends the Undo", not pacecrest.guard.recovery.waiting)


def check_launch(app, check, shoot):
    """Add a real site, wait for its icon, and open it from Home."""
    launch = app.launch
    check("site is added", launch.add("www.python.org") == "")
    end = time.monotonic() + 25
    while time.monotonic() < end and not launch.sites[0].icon:
        QTest.qWait(200)
    check("its icon arrives", bool(launch.sites[0].icon))
    app.open_page("Home")
    app.notch.expand()
    QTest.qWait(900)
    shoot("15-quick-launch")
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\https\UserChoice") as key:
            print("default browser:", winreg.QueryValueEx(key, "ProgId")[0])
    except OSError:
        print("default browser: none chosen on this server")
    browse = app.browse
    app.browse = lambda url: print("Windows accepted the address:", good := browse(url)) or good
    app.open_site(launch.sites[0].url)
    QTest.qWait(5000)

    def processes():
        """Command lines of every running browser process that is not a helper."""
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | "
                              "Where-Object { $_.Name -in 'msedge.exe','chrome.exe','firefox.exe' -and "
                              "$_.CommandLine -notmatch '--type=' } | ForEach-Object { $_.CommandLine }"],
                             capture_output=True, text=True).stdout
        return [line for line in out.splitlines() if line.strip()]
    started = processes()
    print("browser processes:", started)
    # A fresh Edge profile shows no window on the build server, not even from the start command.
    check("the default browser starts with the address", any("https://www.python.org" in line for line in started))
    check("the notch closes", not app.is_open)
    from project_store import protect
    from services.launch import Launch
    check("sites survive a restart", [s.name for s in Launch(launch.path, protect).sites] == ["Python"])
    for _, exe in BROWSERS.values():
        subprocess.run(["taskkill", "/F", "/T", "/IM", exe], capture_output=True)


BROWSERS = {
    "Edge": (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "msedge.exe"),
    "Chrome": (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "chrome.exe"),
    "Firefox": (r"C:\Program Files\Mozilla Firefox\firefox.exe", "firefox.exe")}


def outline(hwnd):
    """Print the controls a window offers, to see where its address bar is."""
    from services import browser
    reader = browser.Reader()
    count = [0]

    def walk(part, depth):
        child = reader.walker.part(4, (windows.c.c_void_p,), part.address)
        while child and count[0] < 300:
            count[0] += 1
            print("    ", "  " * depth, *(child.read(key) for key in (
                browser.CONTROL_TYPE, browser.CLASS_NAME, browser.AUTOMATION_ID)), repr(child.read(30005))[:50])
            if depth < 9 and child.read(browser.CONTROL_TYPE) not in browser.CLOSED:
                walk(child, depth + 1)
            child = reader.walker.part(6, (windows.c.c_void_p,), child.address)

    start = reader.root.part(6, (windows.w.HWND,), hwnd)
    if start:
        print("     window", start.read(browser.CONTROL_TYPE), start.read(browser.CLASS_NAME))
        walk(start, 0)


def check_focus(pacecrest, wall, check, shoot):
    """Open sites in real browsers, and another program, while a task is in focus."""
    import tempfile
    from services.todo import Task
    tasks = pacecrest.tasks
    todo, cover = tasks.todo, tasks.cover
    wall.hide()
    task = Task("Learn French", 60, focus=True)
    todo.put(task)
    todo.start(task.id)
    seen = []
    tasks.focus.watcher.seen.connect(seen.append)

    def wait(good, seconds=12):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QTest.qWait(150)
            if good():
                return True
        print("     last seen", seen[-1:], "cover", cover.isVisible(), cover.about)
        return False

    def bring(exe):
        """Give a program the keyboard, as a click on it would."""
        found = []

        @windows.c.WINFUNCTYPE(windows.w.BOOL, windows.w.HWND, windows.w.LPARAM)
        def look(hwnd, _):
            if windows.user.IsWindowVisible(windows.w.HWND(hwnd)) and windows.executable(hwnd) == exe \
                    and windows.user.GetWindowTextLengthW(windows.w.HWND(hwnd)):
                found.append(hwnd)
            return True
        windows.user.EnumWindows(look, 0)
        if found and windows.foreground() != found[0]:
            windows.user.keybd_event(0x12, 0, 0, 0)  # Windows only lets the active input change focus.
            windows.user.SetForegroundWindow(windows.w.HWND(found[0]))
            windows.user.keybd_event(0x12, 0, 2, 0)
        return bool(found)

    for name, (path, exe) in BROWSERS.items():
        if not Path(path).exists():
            print("no", name)
            continue
        profile = tempfile.mkdtemp()
        if name == "Firefox":  # A new profile starts with a welcome box over everything.
            (Path(profile) / "user.js").write_text("".join(f'user_pref("{key}", {value});\n' for key, value in (
                ("browser.preonboarding.enabled", "false"), ("termsofuse.bypassNotification", "true"),
                ("browser.aboutwelcome.enabled", "false"), ("browser.shell.checkDefaultBrowser", "false"),
                ("datareporting.policy.dataSubmissionPolicyBypassNotification", "true"))))
        flags = ["-no-remote", "-profile", profile] if name == "Firefox" else [
            f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check"]
        subprocess.Popen([path, *flags, "http://example.com/"])
        for _ in range(40):
            QTest.qWait(500)
            if bring(exe):
                break
        good = wait(lambda: cover.isVisible() and cover.about[1] == "example.com", 30)
        check(f"{name}: a site that is not listed is covered", good)
        shoot(f"13-focus-{name.lower()}")
        if not good:
            outline(windows.foreground())
            subprocess.run(["taskkill", "/F", "/T", "/IM", exe], capture_output=True)
            continue
        front = cover.about[3]
        check(f"{name}: tabs stay usable", front.box[1] > windows.frame_of(front.hwnd).top + 50)
        cover.buttons["add"].click()
        check(f"{name}: adding it opens it", wait(lambda: not cover.isVisible() and seen[-1].exe == exe
                                                  and "example.com" in (seen[-1].address or "")))
        QTest.qWait(1500)
        check(f"{name}: it stays open", not cover.isVisible() and "example.com" in todo.task(task.id).sites)
        if name != "Firefox":  # A second start opens a tab in the same window.
            subprocess.Popen([path, *flags, "http://www.iana.org/"])
            check(f"{name}: another site asks again", wait(lambda: cover.isVisible() and cover.about[1] == "iana.org"))
            cover.buttons["pass"].click()
            QTest.qWait(1200)
            check(f"{name}: five minutes pass", not cover.isVisible())
            tasks.focus.passes.clear()
        subprocess.run(["taskkill", "/F", "/T", "/IM", exe], capture_output=True)
        QTest.qWait(1000)
        todo.task(task.id).sites = []
    gaps = Path(tempfile.mkdtemp()) / "other.py"
    gaps.write_text(OTHER)
    other = subprocess.Popen([sys.executable, str(gaps)])
    QTest.qWait(4000)
    bring("python.exe")
    check("a program that is not listed is covered", wait(lambda: cover.isVisible() and cover.about[1] == "python.exe"))
    print("open programs", windows.open_programs(), "asked about", cover.about[:3] if cover.about else None)
    shoot("14-focus-program")
    cover.buttons["add"].click()
    QTest.qWait(1200)
    check("adding the program opens it", not cover.isVisible() and todo.task(task.id).apps[0][0] == "python.exe")
    todo.task(task.id).apps = []
    check("removing it covers it again", wait(cover.isVisible))
    todo.pause()
    check("pausing the timer ends focus", not cover.isVisible() and tasks.focus.watcher is None)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(other.pid)], capture_output=True)


@windows.c.WINFUNCTYPE(windows.w.BOOL, windows.w.HWND, windows.w.LPARAM)
def MINIMIZE(hwnd, _):
    """Clear the desktop of every other program."""
    user, pid = windows.user, windows.w.DWORD()
    user.GetWindowThreadProcessId(windows.w.HWND(hwnd), windows.c.byref(pid))
    if pid.value != os.getpid() and user.IsWindowVisible(windows.w.HWND(hwnd)) \
            and windows.class_of(hwnd) not in windows.SHELL and user.GetWindowTextLengthW(windows.w.HWND(hwnd)):
        user.ShowWindow(windows.w.HWND(hwnd), 7)
    return True


def main():
    faulthandler.enable()
    OUT.mkdir(exist_ok=True)
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(style())
    screen = app.primaryScreen()
    print("screen", screen.size().toTuple(), "scale", screen.devicePixelRatio(), "platform", app.platformName())
    wall = Wall()
    wall.setGeometry(screen.geometry())
    wall.show()
    wall.activateWindow()
    wall.box.setFocus()
    QTest.qWait(500)
    windows.user.EnumWindows(MINIMIZE, 0)  # The build server may have a terminal under the notch.
    QTest.qWait(600)
    pacecrest = Pacecrest()
    notch = pacecrest.notch
    QTest.qWait(2600)
    welcomed = pacecrest.is_open and pacecrest.tabs.name == "Welcome"
    for step in range(4):
        QTest.qWait(1500)
        screen.grabWindow(0).save(str(OUT / f"0-tour-{step + 1}.png"))
        pacecrest.welcome.next.click()
    QTest.qWait(900)
    pacecrest.updates.timer.stop()
    failed = []
    pacecrest.desktop.auto.setChecked(False)  # The wall fills the screen, which would hide the notch.
    pacecrest.desktop.tick()
    look = windows.window_under
    named = set()

    def spy(*area):
        """Name every window that makes the notch tuck."""
        there = look(*area)
        if there and there not in named:
            named.add(there)
            print("under the notch:", describe(there))
        return there
    windows.window_under = spy

    def check(name, good):
        print("ok  " if good else "FAIL", name)
        if not good:
            failed.append(name)
            print("     visible", notch.isVisible(), "tucked", notch.tucked, "shape", notch.w.value, notch.h.value)

    def shoot(name):
        app.processEvents()
        QTest.qWait(80)
        screen.grabWindow(0).save(str(OUT / f"{name}.png"))

    check("the tour opens on the first start", welcomed)
    check("the tour ends on Home", pacecrest.tabs.name == "Home")
    check("the tour is not shown again", pacecrest.desktop.settings.value("tour") == "seen")
    notch.collapse()
    wall.activateWindow()
    wall.box.setFocus()
    from services.updates import ask, newer
    try:
        print("latest release:", ask(), "newer:", repr(newer(ask())))
    except Exception as error:
        print("latest release could not be asked:", error)
    QTest.qWait(1200)
    shoot("1-resting")

    def pixel(x, y):
        """Screen colour at a point measured from the top centre."""
        area = screen.geometry()
        return screen.grabWindow(0, area.center().x() + x, y, 1, 1).toImage().pixelColor(0, 0)

    def owner(x, y):
        """Whether a click at that point would reach the notch."""
        point = windows.w.POINT(screen.geometry().center().x() + x, y)
        windows.user.WindowFromPoint.restype = windows.w.HWND
        return windows.user.WindowFromPoint(point) == int(notch.winId())

    check("resting notch is solid black", pixel(0, 4).lightness() < 8)
    check("desktop shows beside it", pixel(110, 24).lightness() > 60)
    check("clicks beside it pass through", owner(0, 10) and not owner(106, 28))
    print("status:", pacecrest.status.text())
    corner = notch.mapToGlobal(QPoint(2, notch.height() - 2))
    check("resting window covers little", notch.width() < 260)
    cover = QImage(300, 300, QImage.Format_RGB32)
    cover.fill(QColor("#7b2ff7"))
    from PySide6.QtCore import QBuffer, QIODevice
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    cover.save(data, "PNG")
    pacecrest.set_player(False)
    notch.show_track(Track("Spotify", "Sample song", "Sample artist", True, True, True, bytes(data.data()), 72, 141))
    QTest.qWait(900)
    shoot("2-playing")
    art = pixel(-215 + 14 + 17, 25)
    check("cover art shows on the closed notch", art.blue() > 150 and art.red() > 70)

    check_hover(pacecrest, check, screen)
    check_search(pacecrest, check, shoot)
    check_daily(pacecrest, check, shoot)
    check_phone(pacecrest, check, shoot)
    check_documents(pacecrest, check, shoot)
    check_online(pacecrest)
    before = windows.foreground()
    began = time.perf_counter()
    frames = []
    original = notch.on_frame
    notch.on_frame = lambda: (frames.append(time.perf_counter()), original())
    notch.expand()
    print("open call ms", round((time.perf_counter() - began) * 1000))
    for i in range(3):
        QTest.qWait(60)
        screen.grabWindow(0).save(str(OUT / f"3-opening-{i}.png"))
    QTest.qWait(1000)
    notch.on_frame = original
    gaps = sorted(b - a for a, b in zip(frames, frames[1:]))
    if gaps:
        print("frame gap ms, middle", round(gaps[len(gaps) // 2] * 1000, 1), "frames", len(frames))
    check("glass saw the desktop", pacecrest.glass.backdrop is not None and pacecrest.glass.light > .1)
    check("content is live", pacecrest.isVisible())
    check("notch has the keyboard", notch.isActiveWindow())
    shoot("4-home")
    low = pixel(0, 224)
    print("glass colour", low.name(), "desktop there was", wall.grab().toImage().pixelColor(512, 224).name())
    check("glass is see-through, not solid", 12 < low.lightness() < 120)
    check("shadow falls below", pixel(0, 240).lightness() < wall.grab().toImage().pixelColor(512, 240).lightness())
    check("top edge is black", pixel(0, 0).lightness() < 12)
    print("volume", volume.level())
    pacecrest.capture.setChecked(True)
    for text in ("First sample note", "https://example.com/a-page", "Second sample note"):
        app.clipboard().setText(text)
        QTest.qWait(120)
    app.clipboard().setImage(cover)
    QTest.qWait(200)
    check("clipboard capture", len(pacecrest.history.items) == 4)
    check_together(pacecrest, check)
    for name in list(pacecrest.tabs.items)[1:]:
        pacecrest.open_page(name)
        QTest.qWait(800)
        shoot(f"5-{name.lower()}")
        check(f"{name} page", pacecrest.tabs.page(name).isVisible())
    check_privacy(app, pacecrest, check, shoot)
    pacecrest.capture.setChecked(False)

    pacecrest.write("pasted text")
    QTest.qWait(900)
    windows.keep_clipboard()
    check("copied text outlives Pacecrest", app.clipboard().text() == "pasted text" and not app.clipboard().ownsClipboard())
    check("copying closes the notch", not pacecrest.is_open)
    check("keyboard returns to the last window", windows.foreground() == before)
    shoot("6-closed")

    notch.expand()
    QTest.qWait(700)
    notch.set_live(True)
    QTest.qWait(900)
    picture = screen.grabWindow(0, 0, 0, 900, 200).toImage()
    print("live glass running:", notch.scenery.isActive(), "corner", corner.toTuple(), picture.size().toTuple())
    shoot("7-live-glass-hidden")
    notch.set_live(False)
    wall.activateWindow()
    QTest.qWait(900)
    check("clicking elsewhere closes", not pacecrest.is_open)

    from datetime import date
    from services.agenda import parse
    from test_agenda import ICS
    check("calendar on Windows", len(parse(ICS.replace(b"\n", b"\r\n"), date(2026, 12, 28))) > 3)
    check("mirror without a camera does not crash", pacecrest.camera.start() in (True, False))
    pacecrest.camera.stop()

    check_tuck(pacecrest, check, screen)
    check_todo(pacecrest, wall, check, shoot, screen)
    check_focus(pacecrest, wall, check, shoot)

    check_launch(pacecrest, check, shoot)
    check_workspaces(pacecrest, check, shoot)
    program = Path("dist/Pacecrest/Pacecrest.exe")
    if program.exists():
        report = OUT / "self-check.txt"
        subprocess.run([str(program), "--self-check", str(report.resolve())], timeout=120)
        said = report.read_text(encoding="utf-8") if report.exists() else "no answer"
        print("packaged self-check:", said)
        check("the packaged app has every part", said == "ok")
        run = subprocess.Popen([str(program)])
        notch.hide()
        QTest.qWait(9000)
        check("packaged app keeps running", run.poll() is None)
        shoot("8-packaged")
        run.kill()
    print("failed:", failed or "none")
    app.quit()
    sys.stdout.flush()
    os._exit(1 if failed else 0)


if __name__ == "__main__":
    main()

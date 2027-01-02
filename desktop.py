"""Windows shell integration. Only preferences are persisted."""
import ctypes as c
from ctypes import wintypes as w
import json
import sys
from PySide6.QtCore import QSettings, QTimer
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QHBoxLayout, QVBoxLayout
from services import store
from services.former import bring_startup
from services.shortcuts import ACTIONS
from ui.elements import Choice, Switch


def fullscreen(screen):
    if sys.platform != "win32":
        return False
    u = c.windll.user32
    u.GetForegroundWindow.restype = w.HWND
    hwnd = w.HWND(u.GetForegroundWindow())
    name = c.create_unicode_buffer(256)
    u.GetClassNameW(hwnd, name, 256)
    if not hwnd or name.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
        return False
    bounds = w.RECT()
    if not u.GetClientRect(hwnd, c.byref(bounds)):
        return False
    origin = w.POINT()
    u.ClientToScreen(hwnd, c.byref(origin))
    geo = screen.geometry()
    return (abs(origin.x-geo.x()) <= 2 and abs(origin.y-geo.y()) <= 2
            and bounds.right >= geo.width()*screen.devicePixelRatio()-2
            and bounds.bottom >= geo.height()*screen.devicePixelRatio()-2)


def light_theme(name):
    """@param name AppsUseLightTheme for windows, SystemUsesLightTheme for the taskbar."""
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return True


def art(name):
    return QIcon(str(Path(__file__).resolve().with_name("assets") / f"{name}.ico"))


def app_icon():
    return art("Pacecrest" if light_theme("AppsUseLightTheme") else "Pacecrest-Dark")


class Desktop:
    def __init__(self, panel, form):
        """@param form the Settings page."""
        self.panel = panel
        self.hidden = False    # hidden by the person until asked for again
        app = QApplication.instance()
        self.settings = QSettings("Pacecrest", "Desktop") if app.platformName() != "offscreen" else None
        self.display = Choice()
        self.anchor = Choice()
        self.anchor.addItems(["Top center", "Top left", "Top right"])
        row = QHBoxLayout()
        row.addWidget(self.display, 1)
        row.addWidget(self.anchor)
        form.above.addLayout(row)
        self.auto = Switch("Hide notch in full screen")
        self.auto.setChecked(True)
        options = QVBoxLayout()
        options.setSpacing(7)
        options.addWidget(self.auto)
        form.above.addLayout(options)
        if sys.platform == "win32" and self.settings:
            self.startup(options)
        self.refresh()
        app.screenAdded.connect(self.refresh)
        app.screenRemoved.connect(self.refresh)
        app.primaryScreenChanged.connect(self.refresh)
        self.display.currentIndexChanged.connect(panel.place)
        self.anchor.currentIndexChanged.connect(panel.place)
        self.fresh = bool(self.settings) and not self.settings.allKeys()    # Pacecrest was never used here.
        if self.settings:
            for key, box in [('theme', form.themes), ('look', form.mode), ('size', form.scale), ('position', self.anchor), ('screen', self.display),
                             ('translate', panel.translate.language),
                             ('voice', form.writer), ('tongue', form.tongue),
                             ('expiry', form.expiry), ('undo', form.undo_for),
                             ('hudhold', form.hud_hold)]:
                index = box.findText(self.settings.value(key, ''))
                if index >= 0:
                    box.setCurrentIndex(index)
                box.currentTextChanged.connect(lambda value, k=key: self.settings.setValue(k, value))
            for key, box in [('acrylic', panel.blur), ('reduce', panel.reduce), ('fullscreen', self.auto),
                             ('player', panel.player), ('live', panel.live),
                             ('tuck', panel.tuck), ('todo', panel.todo), ('hover', panel.hover),
                             ('lyrics', panel.find_lyrics), ('strip', panel.strip),
                             ('tint', form.tint), ('contrast', form.strong), ('battery', form.battery),
                             ('bluetooth', form.bluetooth), ('updates', form.updates), ('over', form.over),
                             ('remind', form.remind), ('wshome', form.recent), ('capture', form.always), ('speaksend', form.speak_send),
                             ('protect', form.protect), ('hello', form.hello),
                             ('hud', form.hud), ('hudsound', form.hud_kinds['sound']),
                             ('hudscreen', form.hud_kinds['screen']), ('hudkeys', form.hud_kinds['keys']),
                             ('hudprogress', form.hud_kinds['progress']), ('hudfull', form.hud_full)]:
                box.setChecked(self.settings.value(key, box.isChecked(), type=bool))
                box.toggled.connect(lambda value, k=key: self.settings.setValue(k, value))
            form.hello_chosen = self.settings.contains('hello')
            panel.tasks.restore(self.settings)
            if self.settings.contains("tabs"):
                panel.restore_tabs(self.settings.value("tabs", type=str))
            panel.keep_tabs = lambda names: self.settings.setValue("tabs", json.dumps(names))
            form.opacity.setValue(self.settings.value("opacity", form.opacity.value(), type=int))
            form.opacity.valueChanged.connect(lambda v: self.settings.setValue("opacity", v))
            panel.exclusions.setText(self.settings.value("excluded", panel.exclusions.text()))
            panel.exclusions.editingFinished.connect(lambda: self.settings.setValue("excluded", panel.exclusions.text()))
        for name, (_, keys) in ACTIONS.items():
            key = f"keys/{name}"
            panel.use_keys(name, self.settings.value(key, keys, type=str) if self.settings else keys)
            form.keys[name].chosen.connect(lambda text, n=name: self.choose_keys(n, text))
        self.light_windows = light_theme("AppsUseLightTheme")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_light = None
            self.tray = QSystemTrayIcon(panel)
            self.match_theme()
            self.menu = QMenu(panel)
            self.menu.addAction("Open Pacecrest", panel.open_panel)
            self.entries = {"search": self.menu.addAction("Search or ask", panel.open_search),
                            "note": self.menu.addAction("Quick note", panel.open_note),
                            "hide": self.menu.addAction("Hide or show the notch", self.hide_notch)}
            self.entries["speak"] = self.menu.addAction("Speak a note", panel.speak_note)
            self.show_keys()
            self.menu.addSeparator()
            self.menu.addAction("Add a task", panel.tasks.add)
            self.menu.addAction("To-do reports", panel.tasks.reports.open)
            self.menu.addSeparator()
            self.menu.addAction("Pause capture", lambda: panel.capture.setChecked(False))
            self.menu.addAction("Clear history", panel.clear)
            self.menu.addSeparator()
            self.menu.addAction("Exit Pacecrest", app.quit)
            self.tray.setContextMenu(self.menu)
            self.tray.setToolTip("Pacecrest")
            self.tray.activated.connect(lambda why: panel.open_panel() if why == QSystemTrayIcon.Trigger else None)
            self.tray.show()
        if self.settings and (self.fresh or self.settings.value("tour", "", type=str) == "waiting"):
            self.settings.setValue("tour", "waiting")
            QTimer.singleShot(1500, panel.show_tour)
        elif self.settings:
            panel.updates.set_enabled(form.updates.isChecked())
        self.timer = QTimer(panel)
        self.timer.timeout.connect(self.tick)
        if sys.platform == "win32" and self.settings:
            self.timer.start(750)

    def tour_seen(self):
        """From now on Pacecrest starts quietly, and may ask for new versions."""
        if self.settings:
            self.settings.setValue("tour", "seen")
        self.panel.updates.set_enabled(bool(self.settings) and self.panel.options.updates.isChecked())

    def choose_keys(self, name, text):
        """The person chose other keys for an action. The same keys never do two things."""
        for other, keys in list(self.panel.key.keys.items()):
            if text and other != name and keys == text:
                self.choose_keys(other, "")
                self.panel.status.setText(f"{ACTIONS[other][0]} has no shortcut now")
        self.panel.use_keys(name, text)
        if self.settings:
            self.settings.setValue(f"keys/{name}", text)
        self.show_keys()

    def show_keys(self):
        """Write the chosen keys into the tray menu."""
        for name, entry in getattr(self, "entries", {}).items():
            keys = self.panel.key.keys.get(name, "")
            entry.setText(entry.text().split("\t")[0] + (f"\t{keys}" if keys else ""))

    def startup(self, options):
        """Configure sign-in launch for this user only."""
        if store.packaged():
            self.startup_from_store(options)
            return
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        exe = Path(sys.executable)
        script = Path(__file__).resolve().with_name("pacecrest.py")
        command = (f'"{exe}"' if getattr(sys, "frozen", False)
                   else f'"{exe.with_name("pythonw.exe")}" "{script}"')
        bring_startup(command)
        box = Switch("Start with Windows")
        options.addWidget(box)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "Pacecrest")
                box.setChecked(value == command)
        except FileNotFoundError:
            pass
        except OSError:
            box.setEnabled(False)
            box.setToolTip("Unable to read startup settings")

        def update(on):
            try:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as handle:
                    if on:
                        winreg.SetValueEx(handle, "Pacecrest", 0, winreg.REG_SZ, command)
                    else:
                        winreg.DeleteValue(handle, "Pacecrest")
            except OSError as error:
                box.setChecked(not on)
                self.panel.status.setText(str(error))

        box.clicked.connect(update)

    def startup_from_store(self, options):
        """The same switch for the Store app, which has a startup task in place of a Run key."""
        box = Switch("Start with Windows")
        options.addWidget(box)

        def show(on=None):
            try:
                starts, free = store.ask(on)
            except OSError as error:
                box.setEnabled(False)
                box.setToolTip(f"Unable to read startup settings: {error}")
                return
            box.setChecked(starts)
            box.setToolTip("" if free else "Windows decides this one. Change it in Task Manager, under Startup apps.")
            if on is not None and starts != on:
                self.panel.status.setText("Turn Pacecrest on in Task Manager, under Startup apps")

        show()
        box.clicked.connect(show)

    def refresh(self, *_):
        old = self.display.currentText()
        self.display.blockSignals(True)
        self.display.clear()
        self.display.addItem("Primary display")
        for screen in QApplication.screens():
            self.display.addItem(screen.name() or "Display")
        if old:
            self.display.setCurrentText(old)
        self.display.blockSignals(False)
        self.panel.place()

    def screen(self):
        return next((s for s in QApplication.screens() if self.display.currentIndex()
                     and s.name() == self.display.currentText()), QApplication.primaryScreen())

    def hide_notch(self):
        """Hide the notch until this is used again, or Pacecrest is opened."""
        self.hidden = not self.hidden
        if self.hidden:
            self.panel.notch.collapse()
        self.panel.notch.setVisible(not self.hidden)

    def match_theme(self):
        """Keep the tray icon visible on a light and on a dark taskbar."""
        light = light_theme("SystemUsesLightTheme")
        if light != self.tray_light:
            self.tray_light = light
            self.tray.setIcon(art("Pacecrest-tray-light" if light else "Pacecrest-tray-dark"))
            QApplication.setWindowIcon(app_icon())

    def tick(self):
        light = light_theme("AppsUseLightTheme")
        if light != self.light_windows:
            self.light_windows = light
            self.panel.wear_look()
        if hasattr(self, "tray"):
            self.match_theme()
        region = getattr(self.panel, "region", None)
        if region and (region.isVisible() or not hasattr(region, "source")):
            return
        hide = self.hidden or (self.auto.isChecked() and not self.panel.is_open and fullscreen(self.screen()))
        self.panel.notch.setVisible(not hide)

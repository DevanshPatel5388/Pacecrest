"""Windows shell integration. Only preferences are persisted."""
import ctypes as c
from ctypes import wintypes as w
import sys
from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QHBoxLayout, QVBoxLayout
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


class Desktop:
    def __init__(self, panel, form, themes, opacity):
        self.panel = panel
        self.hidden = False    # hidden by the person until asked for again
        app = QApplication.instance()
        self.settings = QSettings("Vela", "Desktop") if app.platformName() != "offscreen" else None
        self.display = Choice()
        self.anchor = Choice()
        self.anchor.addItems(["Top center", "Top left", "Top right"])
        row = QHBoxLayout()
        row.addWidget(self.display, 1)
        row.addWidget(self.anchor)
        form.addLayout(row)
        self.auto = Switch("Hide notch in full screen")
        self.auto.setChecked(True)
        options = QVBoxLayout()
        options.addWidget(self.auto)
        form.addLayout(options)
        if sys.platform == "win32" and self.settings:
            self.startup(options)
        self.refresh()
        app.screenAdded.connect(self.refresh)
        app.screenRemoved.connect(self.refresh)
        app.primaryScreenChanged.connect(self.refresh)
        self.display.currentIndexChanged.connect(panel.place)
        self.anchor.currentIndexChanged.connect(panel.place)
        if self.settings:
            for key, box in [('theme', themes), ('position', self.anchor), ('screen', self.display)]:
                index = box.findText(self.settings.value(key, ''))
                if index >= 0:
                    box.setCurrentIndex(index)
                box.currentTextChanged.connect(lambda value, k=key: self.settings.setValue(k, value))
            for key, box in [('acrylic', panel.blur), ('reduce', panel.reduce), ('fullscreen', self.auto),
                             ('player', panel.player), ('live', panel.live),
                             ('tuck', panel.tuck), ('todo', panel.todo)]:
                box.setChecked(self.settings.value(key, box.isChecked(), type=bool))
                box.toggled.connect(lambda value, k=key: self.settings.setValue(k, value))
            panel.tasks.restore(self.settings)
            opacity.setValue(self.settings.value("opacity", opacity.value(), type=int))
            opacity.valueChanged.connect(lambda v: self.settings.setValue("opacity", v))
            panel.exclusions.setText(self.settings.value("excluded", panel.exclusions.text()))
            panel.exclusions.editingFinished.connect(lambda: self.settings.setValue("excluded", panel.exclusions.text()))
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(app.windowIcon(), panel)
            self.menu = QMenu(panel)
            self.menu.addAction("Open Vela", panel.open_panel)
            self.menu.addAction("Hide or show the notch\tCtrl+Alt+H", self.hide_notch)
            self.menu.addSeparator()
            self.menu.addAction("Add a task", panel.tasks.add)
            self.menu.addAction("To-do reports", panel.tasks.reports.open)
            self.menu.addSeparator()
            self.menu.addAction("Pause capture", lambda: panel.capture.setChecked(False))
            self.menu.addAction("Clear history (undo in Vela)", panel.clear)
            self.menu.addSeparator()
            self.menu.addAction("Exit Vela", app.quit)
            self.tray.setContextMenu(self.menu)
            self.tray.setToolTip("Vela")
            self.tray.activated.connect(lambda why: panel.open_panel() if why == QSystemTrayIcon.Trigger else None)
            self.tray.show()
        self.timer = QTimer(panel)
        self.timer.timeout.connect(self.tick)
        if sys.platform == "win32" and self.settings:
            self.timer.start(750)

    def startup(self, options):
        """Configure sign-in launch for this user only."""
        import winreg
        from pathlib import Path
        key = r"Software\Microsoft\Windows\CurrentVersion\Run"
        exe = Path(sys.executable)
        script = Path(__file__).resolve().with_name("vela.py")
        command = (f'"{exe}"' if getattr(sys, "frozen", False)
                   else f'"{exe.with_name("pythonw.exe")}" "{script}"')
        box = Switch("Start with Windows")
        options.addWidget(box)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "Vela")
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
                        winreg.SetValueEx(handle, "Vela", 0, winreg.REG_SZ, command)
                    else:
                        winreg.DeleteValue(handle, "Vela")
            except OSError as error:
                box.setChecked(not on)
                self.panel.status.setText(str(error))

        box.clicked.connect(update)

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
        """Hide the notch until this is used again, or Vela is opened."""
        self.hidden = not self.hidden
        if self.hidden:
            self.panel.notch.collapse()
        self.panel.notch.setVisible(not self.hidden)

    def tick(self):
        region = getattr(self.panel, "region", None)
        if region and (region.isVisible() or not hasattr(region, "source")):
            return
        hide = self.hidden or (self.auto.isChecked() and not self.panel.is_open and fullscreen(self.screen()))
        self.panel.notch.setVisible(not hide)

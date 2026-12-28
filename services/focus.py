"""Focus mode: while a task's timer runs, only the programs and sites on its list stay open to view."""
import re
import threading
import time
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QGuiApplication

from services.browser import BROWSERS, Front, Reader

PASS = 5 * 60       # seconds of a short pass
LOOK = 0.3          # seconds between looks at the window in front

# Parts of Windows that must always work, so focus mode can never lock anyone out.
SYSTEM = {"", "explorer.exe", "searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe",
          "shellexperiencehost.exe", "applicationframehost.exe", "lockapp.exe", "logonui.exe", "consent.exe",
          "credentialuibroker.exe", "taskmgr.exe", "systemsettings.exe", "textinputhost.exe", "pickerhost.exe",
          "snippingtool.exe", "screenclippinghost.exe", "narrator.exe", "magnify.exe", "osk.exe", "pacecrest.exe", "vela.exe"}
SIGN_IN = ("accounts.google.com", "login.microsoftonline.com", "login.live.com", "appleid.apple.com")
HOST = re.compile(r"^(?=.{1,253}$)[\w-]+(\.[\w-]+)+$")


def host_of(address):
    """The site in an address, without www. Empty for blank tabs, local pages and search words."""
    text = (address or "").strip()
    if not text or " " in text.split("/")[0]:
        return ""
    if "://" not in text:
        if re.match(r"^(about|chrome|edge|file|data|view-source|blob|javascript):", text, re.I):
            return ""
        text = "http://" + text
    try:
        parts = urlsplit(text)
        host = (parts.hostname or "").rstrip(".").lower()
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not HOST.match(host):
        return ""
    if re.fullmatch(r"[\d.]+", host) or host.endswith(".local"):
        return ""
    return host.removeprefix("www.")


def site_allowed(host, sites):
    """An allowed site includes everything below it: google.com opens docs.google.com."""
    return any(host == site or host.endswith("." + site) for site in (*sites, *SIGN_IN))


class Watcher(QThread):
    """Reports the window in front. A slow browser must never hold up Pacecrest."""
    seen = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.ending = threading.Event()

    def run(self):
        reader = Reader()
        try:
            while not self.ending.is_set():
                try:
                    front = reader.front()
                except (OSError, ValueError):  # The window closed while it was being read.
                    front = Front()
                self.seen.emit(front)
                self.ending.wait(LOOK)
        finally:
            reader.close()

    def stop(self):
        """End soon, without holding up the caller."""
        self.seen.disconnect()
        self.ending.set()


class Focus(QObject):
    """Decides what the running task lets through, and remembers short passes."""
    asked = Signal(str, str, str, object)   # "app" or "site", its key, its name, the Front
    cleared = Signal()                      # nothing to cover

    def __init__(self, todo, parent=None, seconds=time.monotonic):
        super().__init__(parent)
        self.todo, self.seconds = todo, seconds
        self.passes = {}
        self.hosts = {}         # window -> last site, used while an address is being typed
        self.key = ""           # task in focus
        self.skipped = ""       # task whose focus was ended by hand, until its timer stops
        self.watcher = None
        self.leaving = []       # watchers that are ending but may still run for a moment
        todo.changed.connect(self.follow)

    def task(self):
        return self.todo.task(self.key)

    def follow(self):
        """Focus begins and ends with the timer of a task that wants it."""
        todo = self.todo
        task = todo.task(todo.current) if todo.running else None
        if not task or task.id != self.skipped:
            self.skipped = ""
        key = task.id if task and task.focus and not self.skipped else ""
        if key == self.key:
            return
        self.key = key
        self.passes.clear()
        self.hosts.clear()
        self.cleared.emit()
        if key and not self.watcher and QGuiApplication.platformName() == "windows":
            self.watcher = Watcher(self)
            self.watcher.seen.connect(self.judge)
            self.watcher.start()
        elif not key:
            self.stop()

    def skip(self):
        """End focus for now. The timer keeps running."""
        self.skipped = self.key
        self.follow()

    def stop(self, wait=False):
        watcher, self.watcher = self.watcher, None
        if watcher:
            watcher.stop()
            self.leaving.append(watcher)
        if wait:  # A thread must have ended before its object goes away.
            for old in self.leaving:
                old.wait(5000)
        self.leaving = [old for old in self.leaving if not old.isFinished()]

    def judge(self, front):
        """Compare the window in front with the list."""
        task = self.task()
        if not task:
            return
        kind, key, name = self.subject(front)
        if not key or self.passes.get((kind, key), 0) > self.seconds():
            self.cleared.emit()
        elif site_allowed(key, task.sites) if kind == "site" else key in dict(task.apps):
            self.cleared.emit()
        else:
            self.asked.emit(kind, key, name, front)

    def subject(self, front):
        """@return (kind, key, name) to look up. An empty key is always fine."""
        if front.exe not in BROWSERS:
            return "app", "" if front.exe in SYSTEM else front.exe, front.name
        host = host_of(front.address)
        last = self.hosts.get(front.hwnd, "")
        if front.typing and host != last:
            return "site", "", ""  # Half an address is not a visit.
        self.hosts[front.hwnd] = host
        return "site", host, host

    def allow(self, kind, key, name):
        """Put something on the task's list for good."""
        task = self.task()
        if not task:
            return
        if kind == "site" and key not in task.sites:
            task.sites = sorted([*task.sites, key])
        elif kind == "app" and key not in dict(task.apps):
            task.apps = sorted([*task.apps, [key, name]], key=lambda row: row[1].casefold())
        self.todo.commit()
        self.cleared.emit()

    def let_through(self, kind, key):
        """Allow something for five minutes without listing it."""
        self.passes[kind, key] = self.seconds() + PASS
        self.cleared.emit()

"""Voice command presentation and dispatch: only explicitly supported local actions."""
import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Qt
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QVBoxLayout)

from services import commands, volume
from services.finder import Row
from services.launch import clean
from ui.elements import Button
from windows import locked


class PlacesDialog(QDialog):
    """Explicit location grants and aliases. No background file indexing."""

    def __init__(self, locations, parent=None):
        super().__init__(parent)
        self.locations = locations
        self.setWindowTitle("Voice command locations")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(570, 420)
        column = QVBoxLayout(self)
        note = QLabel("Choose folders Pacecrest may search when you speak a command. "
                      "Files stay on this PC. Linked, network and system folders are excluded.")
        note.setWordWrap(True)
        column.addWidget(note)
        self.roots = QListWidget()
        self.roots.setAccessibleName("Approved search folders")
        column.addWidget(self.roots)
        self.buttons(column, ("Add folder…", self.add), ("Remove folder", self.remove))
        column.addWidget(QLabel("Personal names for files and folders"))
        self.names = QListWidget()
        self.names.setAccessibleName("Voice aliases")
        column.addWidget(self.names)
        self.buttons(column, ("Name a file…", lambda: self.alias(False)),
                     ("Name a folder…", lambda: self.alias(True)), ("Remove name", self.unalias))
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setObjectName("hint")
        column.addWidget(self.message)
        self.buttons(column, ("Done", self.accept))
        self.refresh()

    def buttons(self, column, *actions):
        row = QHBoxLayout()
        for title, action in actions:
            button = Button(title)
            button.clicked.connect(action)
            row.addWidget(button)
        row.addStretch()
        column.addLayout(row)

    def refresh(self):
        self.roots.clear()
        self.roots.addItems(self.locations.roots)
        self.names.clear()
        for name, path in sorted(self.locations.aliases.items()):
            self.names.addItem(f"{name} — {path}")
            self.names.item(self.names.count() - 1).setData(Qt.UserRole, name)
        if self.locations.broken:
            self.message.setText("Saved permissions could not be read. No access has been granted.")

    def apply(self, trouble):
        self.message.setText(trouble or "Saved on this PC")
        self.refresh()

    def add(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a searchable folder", str(Path.home()))
        if folder:
            self.apply(self.locations.add(folder))

    def remove(self):
        item = self.roots.currentItem()
        if item:
            self.apply(self.locations.remove(item.text()))

    def alias(self, folder):
        start = self.locations.roots[0] if self.locations.roots else str(Path.home())
        path = (QFileDialog.getExistingDirectory(self, "Choose a folder", start) if folder else
                QFileDialog.getOpenFileName(self, "Choose a file", start)[0])
        if not path:
            return
        if not commands.allowed(path, self.locations.roots):
            self.message.setText("Choose a supported file or folder inside an approved location first.")
            return
        name, ok = QInputDialog.getText(self, "Personal name", "Say “Open” followed by this name",
                                        text=Path(path).stem if not folder else Path(path).name)
        if ok:
            self.apply(self.locations.alias(name, path))

    def unalias(self):
        item = self.names.currentItem()
        if item:
            self.apply(self.locations.unalias(item.data(Qt.UserRole)))


class Commands(QObject):
    """No command transcript is forwarded to Ask, even on recognition failure."""
    arrived = Signal(int, object, object, str, object)

    def __init__(self, panel, locations):
        super().__init__(panel)
        self.panel, self.locations = panel, locations
        self.search = panel.finder
        self.voice = panel.voice
        self.generation, self.job, self.choices = 0, None, []
        self.search.command_edited.connect(self.cancel)
        self.search.command_submitted.connect(self.handle)
        self.voice.changed.connect(self.recording)
        self.arrived.connect(self.finish)

    def active(self):
        return (self.panel.is_open and self.panel.tabs.name == "Search" and
                not (self.panel.windows and locked()))

    def recording(self):
        if self.voice.listening and self.voice.asked_by == "Search" and self.active():
            self.invalidate()
            self.search.command("")
            self.search.box.setPlaceholderText("Listening…")
        elif self.voice.asked_by == "Search" and self.search.command_mode:
            self.search.box.setPlaceholderText("Writing it down…" if self.voice.writing else "Speak a command or type one")

    def invalidate(self):
        self.generation += 1
        if self.job:
            self.job.set()

    def cancel(self):
        self.invalidate()
        self.choices = []
        if self.voice.asked_by == "Search" and (self.voice.listening or self.voice.writing):
            self.voice.cancel()
        self.search.box.setPlaceholderText("Find a clip, site or action, type a sum, or ask")

    def leave(self):
        self.cancel()
        self.search.clear_command()

    def manage(self):
        self.leave()
        self.panel.notch.collapse()
        dialog = PlacesDialog(self.locations, self.panel.notch)
        dialog.exec()
        dialog.deleteLater()

    def spoken(self, text):
        if self.active():
            self.handle(text)

    def handle(self, text):
        if not self.active():
            return
        self.invalidate()
        self.search.box.setPlaceholderText("Speak a command or type one")
        self.search.command(text)
        self.panel.status.setText("")
        words = commands.normalize(text).strip(" .!")
        # The previous list is available only in the same open search session.
        if words in ("open first one", "open the first one", "open second one", "open the second one",
                     "open third one", "open the third one"):
            at = 0 if "first" in words else 1 if "second" in words else 2
            if at < len(self.choices):
                self.choices[at].act()
                return
            self.panel.status.setText("No matching choice. Speak the name again.")
            return
        self.choices = []
        command = commands.parse(text)
        if not command:
            self.panel.status.setText("Try “Open Networking folder”, “Find résumé”, or “Start a 25-minute timer”.")
            return
        if command.action not in ("open", "find"):
            self.action(command)
            return
        rows = self.named(command)
        if command.kind == "app" or (command.target in commands.APPS and not command.kind):
            self.present(command, text, rows, commands.Found((), True))
            return
        if command.kind not in ("", "folder", "file") or not self.locations.roots:
            self.present(command, text, rows, commands.Found((), True))
            return
        if self.job:
            self.panel.status.setText("The previous search is stopping. Try again in a moment.")
            return
        number = self.generation
        cancel = self.job = threading.Event()
        roots, aliases = tuple(self.locations.roots), tuple(self.locations.aliases.items())
        self.panel.status.setText("Finding on this PC…")

        def run():
            try:
                found = commands.search(command, roots, aliases, cancel.is_set)
            except Exception:
                found = commands.Found((), False)
            # A cancelled search cannot open or display anything.
            try:
                self.arrived.emit(number, command, found, text, rows)
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True).start()

    def finish(self, number, command, found, text, rows):
        self.job = None
        if number == self.generation and self.active():
            self.present(command, text, rows, found)

    def named(self, command):
        """Only known saved resources; never reuse a generic search's AI or action rows."""
        p, target = self.panel, command.target
        result = []

        def add(kind, name, fn, mark, does="Open"):
            rank = commands.score(name, target)
            if rank is not None:
                result.append((rank, Row(kind, name, does, mark, "#23774a", fn)))

        if command.kind in ("", "app"):
            for name in commands.APPS:
                add("Windows apps", name.capitalize(), lambda n=name: self.launch_app(n), "bolt")
        if command.kind in ("", "site"):
            for site in p.launch.sites:
                add("Saved sites", site.name, lambda u=site.url: self.site(u), "globe", "Open in browser")
        if command.kind in ("", "note"):
            for note in p.notes.rows:
                add("Notes", note.title, lambda k=note.id: self.note(k), "pencil")
        if command.kind in ("", "project"):
            for name in p.projects.groups:
                add("Projects", name, lambda n=name: self.project(n), "folder")
        if command.kind in ("", "workspace"):
            for space in p.workspaces.ordered():
                add("Workspaces", space.name, lambda k=space.id: self.workspace(k), "folder", "Resume")
        return result

    def present(self, command, text, rows, found):
        if not self.active():
            return
        combined = list(rows)
        for item in found.matches:
            path = item.path
            row = Row("Folders" if item.folder else "Files",
                      f"{item.alias} — {path.name}" if item.alias else path.name,
                      str(path.parent), "folder" if item.folder else "file", "#23774a",
                      lambda selected=path: self.open_path(selected, command.kind))
            combined.append((item.score, row))
        combined.sort(key=lambda item: item[0])
        exact = [r for rank, r in combined if rank == 0]
        if command.action == "open" and len(exact) == 1 and found.complete and exact[0].head != "Workspaces":
            exact[0].act()
            return
        # Every row remains a deliberate user selection, not an inferred action.
        self.choices = []
        for _, row in combined[:commands.MAX_RESULTS]:
            fn = row.act
            self.choices.append(replace(row, act=lambda f=fn: self.selected(f)))
        self.search.command(text, self.choices)
        if self.choices:
            self.panel.status.setText(("Choose a workspace to resume its saved apps, files and sites"
                                       if all(r.head == "Workspaces" for r in self.choices) else "Choose a match")
                                      if found.complete else
                                      "Search limit reached • choose a match or use a more specific name")
        elif not self.locations.roots and command.kind in ("", "file", "folder"):
            row = Row("Search locations", "Choose folders to search", "Settings", "folder", "#23774a", self.manage)
            self.search.command(text, [row])
            self.panel.status.setText("Choose the folders voice commands may search.")
        else:
            self.panel.status.setText("No match found" if found.complete else "Search limit reached. Try a smaller folder.")

    def selected(self, fn):
        if not self.active():
            return
        self.cancel()
        fn()

    def open_path(self, path, kind):
        if not self.active():
            return
        permitted = commands.allowed(path, self.locations.roots, kind)
        if permitted is None:
            self.panel.status.setText("That file or folder is missing or no longer permitted.")
            return
        if self.panel.browse(QUrl.fromLocalFile(str(permitted))):
            self.finished("Opening on this PC")
        else:
            self.panel.status.setText("Windows could not open that file or folder.")

    def launch_app(self, name):
        if self.active() and commands.open_app(name):
            self.finished(f"Opened {name.capitalize()}")
        else:
            self.panel.status.setText("That Windows app could not be opened.")

    def site(self, url):
        # Only previously saved HTTP(S) sites; never arbitrary spoken URLs.
        if self.active() and any(s.url == url for s in self.panel.launch.sites) and clean(url) == url:
            self.cancel()
            self.panel.open_site(url)

    def note(self, key):
        if self.active() and self.panel.notes.get(key):
            self.cancel()
            self.panel.show_paper(key)

    def project(self, name):
        if self.active() and name in self.panel.projects.groups:
            self.cancel()
            self.panel.projects.combo.setCurrentText(name)
            self.panel.open_page("Projects")

    def workspace(self, key):
        if self.active() and self.panel.workspaces.get(key):
            self.cancel()
            # Multi-resource restoration always requires an explicit choice. Keep
            # the existing protected-workspace Windows Hello and restore checks.
            self.panel.workspace_page.open_by_key(key)

    def finished(self, text):
        self.cancel()
        self.panel.notch.collapse(give_back=False)
        self.panel.tell(text, "mic", 0)

    def action(self, command):
        p = self.panel
        if not self.active():
            return
        if command.action == "timer":
            if p.tasks.quick.running:
                p.status.setText("A timer is already running. Stop it before starting another.")
            else:
                p.start_timer(command.value, "")
        elif command.action == "stop_timer":
            p.tasks.quick.stop()
            self.finished("Timer stopped")
        elif command.action == "volume":
            if volume.set_level(command.value / 100):
                self.finished(f"Volume {command.value}%")
            else:
                p.status.setText("Windows volume is unavailable.")
        elif command.action == "snip":
            self.cancel()
            p.notch.collapse()
            p.snip()
        elif command.action in ("pause", "play", "next", "previous"):
            track = p.notch.track
            if not track or not track.live or not p.media:
                p.status.setText("No active media player.")
                return
            if command.action in ("pause", "play"):
                # Do not reopen a remembered song or search the web.
                if track.playing != (command.action == "play"):
                    p.notch.request("toggle")
            elif (track.can_next if command.action == "next" else track.can_previous):
                p.notch.request(command.action)
            else:
                p.status.setText("The player does not support that action.")
                return
            self.finished("Media command sent")

"""Voice command presentation and dispatch: only explicitly supported local actions."""
import threading
import sys
from datetime import datetime
from time import monotonic
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Qt, QTimer
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QListWidget, QVBoxLayout, QMessageBox)

from services import commands, discovery, intent_actions, intents, volume
from services.sensitive import ORDINARY, classify
from ui.phone import secret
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
        self.buttons(column, ("Add folder…", self.add), ("Known folders…", self.known), ("Remove folder", self.remove))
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

    def known(self):
        folders = discovery.known_folders()
        name, ok = QInputDialog.getItem(self, "Common folders", "Allow searching one folder:",
                                        [n.capitalize() for n in folders], 0, False)
        if ok and folders.get(name.casefold()):
            self.apply(self.locations.add(folders[name.casefold()]))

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
    interpreted = Signal(int, object, str)
    incremental = Signal(int, object, object, str, object)
    resolved = Signal(object)  # Result; contains no filesystem path or transcript.
    PAGE = 5

    def __init__(self, panel, locations):
        super().__init__(panel)
        self.panel, self.locations = panel, locations
        self.search = panel.finder
        self.voice = panel.voice
        self.generation, self.job, self.choices = 0, None, []
        self.query, self.matches, self.page, self.selected_match = None, (), 0, None
        self.previous_match, self.combined, self.context_until = None, [], 0
        self.result = intents.Result("cancelled", "No active command")
        self.context_timer = QTimer(self)
        self.context_timer.setSingleShot(True)
        self.context_timer.timeout.connect(self.expire_context)
        self.search.command_edited.connect(self.cancel)
        self.search.command_submitted.connect(self.handle)
        self.voice.changed.connect(self.recording)
        self.arrived.connect(self.finish)
        self.interpreted.connect(self.provider_finished)
        self.incremental.connect(self.preview)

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

    def reset_context(self):
        self.query, self.matches, self.page, self.selected_match = None, (), 0, None
        self.previous_match, self.combined, self.choices = None, [], []
        self.context_until = 0
        self.context_timer.stop()

    def expire_context(self):
        self.invalidate()
        self.reset_context()
        if self.active() and self.search.command_mode:
            self.search.command("")
            self.panel.status.setText("Command context cleared for privacy")

    def remember(self):
        self.context_until = monotonic() + 120
        self.context_timer.start(120000)

    def publish(self, state, message, count=0, complete=True, completed=()):
        summary = "File details displayed on this PC" if "metadata" in completed else message
        self.result = intents.Result(state, summary, count, complete, completed)
        self.panel.status.setText(message)
        self.resolved.emit(self.result)

    def leave(self):
        self.cancel()
        self.reset_context()
        self.result = intents.Result("cancelled", "Command session closed")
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
        # Never display or submit detected secrets to a provider.
        if classify(text) != ORDINARY:
            self.reset_context()
            self.search.command("")
            self.publish("permission_required", "That instruction may contain sensitive information. Use a file name instead.")
            return
        self.search.command(text)
        command = intents.parse(text)
        if command is None:
            self.choices = []
            self.publish("clarification_required", "Try a file name, type, date or location; or choose a simpler action.")
            chosen = self.panel.assistant.chosen()
            if chosen and len(text) <= 200 and commands.safe_words(text):
                self.search.command(text, [Row("Optional AI", "Interpret this instruction…",
                    "Review before sending", "bolt", "#23774a", lambda: self.interpret(text))])
            return
        self._submit_intent(command, text)

    def submit_intent(self, command, text=""):
        """External adapter submits an untrusted suggestion, not direct authority."""
        if not intents.valid(command) or classify(command.target) != ORDINARY:
            if self.active():
                self.publish("unsupported", "This action is not supported.")
            return intents.Result("unsupported", "Invalid intent.")
        if command.action not in ("open", "find", "switch"):
            return intents.Result("permission_required", "Speak this action directly or use the command view.")
        # Adapter can propose a search, never a clipboard or file operation.
        if command.steps or command.criteria.content:
            return intents.Result("permission_required", "Use the command view to approve this workflow.")
        return self._submit_intent(replace(command, source="adapter", confidence="suggested"), "")

    def _submit_intent(self, command, text=""):
        """Keshav adapter: validate typed Intent; emit path-free Result on resolved.
        No model-supplied raw paths. Non-local sources never auto-execute.
        """
        if not self.active():
            return intents.Result("permission_required", "Open the command view on an unlocked PC.")
        self.invalidate()
        if not intents.valid(command):
            self.publish("unsupported", "This action is not supported.")
            return self.result
        if self.context_until and monotonic() > self.context_until:
            self.reset_context()
        self.search.command(text)
        if command.action in ("cancel", "clear"):
            self.reset_context()
            self.search.command("")
            self.publish("cancelled", "Command cancelled" if command.action == "cancel" else "Command context cleared")
            return self.result
        if command.action in ("next_page", "previous_page"):
            page = self.page + (1 if command.action == "next_page" else -1)
            if not self.combined or not 0 <= page * self.PAGE < len(self.combined):
                self.publish("clarification_required", "No more results on that page.")
            else:
                self.page = page
                self.show_page(text)
            return self.result
        if command.action == "reference":
            self.reference(command, text)
            return self.result
        if command.action == "refine":
            if self.query is None:
                self.publish("clarification_required", "Find something first, then refine the results.")
                return self.result
            old, new = self.query.criteria, command.criteria
            values = {k: v for k, v in vars(new).items() if v != getattr(intents.Criteria(), k)}
            if new.after is not None:
                values.update(after=new.after, before=new.before, created=new.created)
            target, kind = self.query.target, self.query.kind
            if new.extensions:
                kind = "file"
                suffix = Path(target).suffix.casefold()
                if suffix in commands.DOCUMENTS and suffix not in new.extensions:
                    target = target[:-len(suffix)]
            command = replace(self.query, action="find", target=target, kind=kind, steps=(), criteria=replace(old, **values))
        if command.action in intents.CONTROLS:
            self.reset_context()
            if command.source != "local":
                self.publish("permission_required", "Speak this device action directly.")
            else:
                self.action(command)
            return self.result
        self.reset_context()
        self.query = command
        self.remember()
        rows = self.named(command)
        if command.action == "switch":
            self.switch_rows(command, text)
            return self.result
        if command.kind == "app" or (command.target in commands.APPS and not command.kind):
            roots = ()
        elif command.kind in ("", "folder", "file"):
            scope = command.criteria.scope
            roots = discovery.scoped_roots(scope, self.locations.roots)
            # A known folder must still be granted. No default grant.
            if command.target in intents.SCOPES and command.kind == "folder" and not scope:
                known = discovery.scoped_roots(command.target, self.locations.roots)
                if known:
                    roots = known
            if scope and not roots:
                self.permission(text)
                return self.result
        else:
            roots = ()
        discover = (sys.platform == "win32" and command.kind in ("app", "") and bool(command.target)
                    and command.criteria == intents.Criteria() and not command.steps and command.target not in commands.APPS)
        if not roots and not discover:
            self.present(command, text, rows, commands.Found((), True))
            return self.result
        if self.job:
            self.publish("cancelled", "The previous search is stopping. Try again in a moment.")
            return self.result
        number = self.generation
        cancel = self.job = threading.Event()
        aliases = tuple(self.locations.aliases.items())
        if command.kind == "folder" and command.target in intents.SCOPES:
            known = discovery.known_folders().get(command.target)
            if known and commands.allowed(known, self.locations.roots, "folder"):
                aliases += ((command.target, known),)
        self.publish("searching", "Finding on this PC…")

        def run():
            try:
                found = commands.search(command, roots, aliases, cancel.is_set,
                                        progress=lambda partial: self.incremental.emit(number, command, partial, text, rows),
                                        authorized=lambda: all(any(Path(r).is_relative_to(g) for g, _ in commands.grant_snapshot(self.locations.roots)) for r in roots),
                                        source=command.source == "local" and command.action == "find" and
                                               bool(set(command.criteria.extensions) & commands.SOURCE_TYPES)) if roots else commands.Found((), True)
                apps = discovery.programs(command.target, cancel.is_set, include_packaged=command.kind == "app") if discover else ()
            except Exception:
                found, apps = commands.Found((), False), ()
            try:
                self.arrived.emit(number, command, found, text, (rows, apps))
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True).start()
        return self.result

    def preview(self, number, command, found, text, rows):
        if number == self.generation and self.active() and self.job and not self.job.is_set():
            if found.matches:
                preview = [Row("Searching (preview only)", m.path.name, "Checking…", "folder" if m.folder else "file",
                               "#23774a", lambda: None) for m in found.matches[:self.PAGE]]
                self.search.command(text, preview)
            self.publish("searching", f"Finding on this PC… {found.scanned:,} entries checked · results may change",
                         len(found.matches), False)

    def finish(self, number, command, found, text, rows):
        self.job = None
        if number == self.generation and self.active():
            if isinstance(rows, tuple):
                rows, apps = rows
                for app in apps:
                    rank = commands.advanced_score(app.name, command.target)
                    rows.append((3 if rank is None else rank, Row("Installed apps", app.name, "Choose to launch", "bolt", "#23774a",
                                         lambda a=app: self.launch_registered(a))))
            self.present(command, text, rows, found)

    def permission(self, text):
        self.search.command(text, [Row("Search locations", "Choose folders to search", "Settings",
                                      "folder", "#23774a", self.manage)])
        self.publish("permission_required", "Choose the folders voice commands may search.")

    def interpret(self, text):
        chosen = self.panel.assistant.chosen()
        if not self.active() or self.job or not chosen or classify(text) != ORDINARY or not commands.safe_words(text):
            return
        link, model = chosen
        if len(text) > 200:
            return
        if QMessageBox.question(self.panel.notch, "Interpret with selected AI?",
                f"Send only the instruction below to {link.service.name} ({model})? "
                "Your provider may charge for usage. No file contents, search results or conversation will be attached. "
                "Review the suggested search before opening anything.\n\n" + text,
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes or not self.active():
            return
        current = self.panel.assistant.chosen()
        if current != chosen:
            self.publish("cancelled", "The selected provider changed. Try again.")
            return
        self.invalidate()
        number = self.generation
        cancel = self.job = threading.Event()
        self.publish("searching", "Interpreting with the chosen AI…")
        messages = [{"role": "system", "content": 'Return only JSON with keys "target" (short name, not a path) and "kind" (file, folder, app, note, project, workspace, site, or empty). Suggest a search only. No instructions, code, URLs or credentials.'},
                    {"role": "user", "content": text}]
        def run():
            result = None
            try:
                raw = ""
                for part in self.panel.assistant.words(link, model, messages, timeout=20):
                    if cancel.is_set():
                        break
                    raw += part
                    if len(raw) > 1200:
                        break
                if not cancel.is_set():
                    result = intents.from_provider(raw)
            except Exception:
                pass
            try:
                self.interpreted.emit(number, result, text)
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True).start()

    def provider_finished(self, number, intent, text):
        self.job = None
        if number != self.generation or not self.active():
            return
        if not intent or classify(intent.target) != ORDINARY:
            self.publish("clarification_required", "The AI did not return a supported search. Try a simpler instruction.")
            return
        self.search.command(text, [Row("Suggested search", intent.target, "Search only", "file", "#23774a",
                                     lambda: self._submit_intent(intent, text))])
        self.publish("clarification_required", "Review and choose the suggested search. Nothing has been opened.")

    def launch_registered(self, program):
        if not self.active():
            return
        generation = self.generation
        if QMessageBox.question(self.panel.notch, "Launch application?", f"Open this registered program?\n{program.path}",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            self.publish("cancelled", "Launch cancelled")
            return
        def current():
            return self.active() and generation == self.generation
        if not current():
            return
        launched = discovery.launch(program, current)
        if not current():
            return
        if launched:
            self.finished("Launch requested")
        else:
            self.publish("execution_failure", "The application is unavailable or changed.")

    def switch_rows(self, command, text):
        from services.window_layout import Desk
        desk = Desk()
        choices = []
        for window in desk.windows(self.panel.blocked()):
            if commands.advanced_score(window.name, command.target) is not None:
                choices.append(Row("Open applications", window.name, "Switch", "bolt", "#23774a",
                                   lambda w=window: self.resource("switch", w)))
        self.search.command(text, choices[:self.PAGE])
        self.publish("multiple_matches" if choices else "not_found",
                     "Choose an open application" if choices else "No supported open application found.", len(choices))

    def switch_window(self, window):
        from services.window_layout import Desk
        import ctypes
        if not self.active() or not self.panel.windows:
            return
        # No title inspection, no input injection or focus-forcing bypass.
        if not any(w.hwnd == window.hwnd and w.target == window.target for w in Desk().windows(self.panel.blocked())):
            self.publish("not_found", "That window is no longer available.")
            return
        handle = ctypes.wintypes.HWND(window.hwnd)
        if ctypes.windll.user32.IsIconic(handle):
            ctypes.windll.user32.ShowWindow(handle, 9)
        if ctypes.windll.user32.SetForegroundWindow(handle):
            self.finished("Switched application")
        else:
            self.publish("execution_failure", "Windows did not allow switching to that window.")

    def resource(self, kind, value):
        """Dispatch only the application's registered resource handler."""
        spec = intent_actions.RESOURCE_REGISTRY.get(kind)
        if spec and self.active():
            getattr(self, spec.handler)(value)

    def named(self, command):
        """Only known saved resources; never reuse a generic search's AI or action rows."""
        p, target = self.panel, command.target
        result = []
        if getattr(command, "criteria", intents.Criteria()) != intents.Criteria() or getattr(command, "steps", ()):
            return result

        def add(kind, name, fn, mark, does="Open"):
            rank = commands.advanced_score(name, target)
            if rank is not None:
                result.append((rank, Row(kind, name, does, mark, "#23774a", fn)))

        if command.kind == "setting":
            for name in intents.SETTINGS:
                add("Windows settings", name.capitalize(), lambda n=name: self.resource("setting", n), "bolt")
        if command.kind == "utility":
            for name, page in intents.UTILITIES.items():
                add("Pacecrest", name.capitalize(), lambda n=page: self.resource("utility", n), "bolt")
        if command.kind in ("", "app"):
            for name in commands.APPS:
                add("Windows apps", name.capitalize(), lambda n=name: self.resource("app", n), "bolt")
        if command.kind in ("", "site"):
            for site in p.launch.sites:
                add("Saved sites", site.name, lambda u=site.url: self.resource("site", u), "globe", "Open in browser")
        if command.kind in ("", "note"):
            for note in p.notes.rows:
                add("Notes", note.title, lambda k=note.id: self.resource("note", k), "pencil")
        if command.kind in ("", "project"):
            for name in p.projects.groups:
                add("Projects", name, lambda n=name: self.resource("project", n), "folder")
        if command.kind in ("", "workspace"):
            for space in p.workspaces.ordered():
                add("Workspaces", space.name, lambda k=space.id: self.resource("workspace", k), "folder", "Resume")
        return result

    def present(self, command, text, rows, found):
        if not self.active():
            return
        self.query, self.matches, self.page = command, found.matches, 0
        combined = [(rank, row, None) for rank, row in rows]
        for item in found.matches:
            path = item.path
            stamp = datetime.fromtimestamp(item.modified).strftime("%b %d") if item.modified else ""
            explanation = f"{item.reason} · {stamp} · {path.parent}"
            if item.source == "index":
                explanation = "Windows index · " + explanation
            row = Row("Folders" if item.folder else "Files",
                      f"{item.alias} — {path.name}" if item.alias else path.name,
                      explanation, "folder" if item.folder else "file", "#23774a",
                      lambda m=item: self.execute_match(m, getattr(command, "steps", ()) or ("open",)))
            combined.append((item.score, row, item))
        c = getattr(command, "criteria", intents.Criteria())
        if c.order == "relevance":
            combined.sort(key=lambda item: item[0])
        self.combined = combined
        self.remember()
        exact = [(r, m) for rank, r, m in combined if rank == 0]
        # Only plain explicit unique exact names may open immediately. Other
        # requests get a preview, including every date/content/workflow match.
        if (command.action == "open" and len(exact) == 1 and found.complete and
                c == intents.Criteria() and not getattr(command, "steps", ()) and
                getattr(command, "source", "local") == "local" and
                getattr(command, "confidence", "explicit") == "explicit" and
                exact[0][0].head not in ("Workspaces", "Installed apps")):
            exact[0][0].act()
            return
        self.complete, self.total = found.complete, found.total or len(combined)
        self.content_limited = found.content_limited
        self.index_status = found.index_status
        if self.combined:
            self.show_page(text)
        elif not self.locations.roots and command.kind in ("", "file", "folder"):
            self.permission(text)
        else:
            note = "No match found" if found.complete else "Search incomplete. Try a smaller folder or supported documents."
            if found.index_status == "unavailable":
                note += " Windows index unavailable."
            elif found.index_status == "supplemented":
                note += " Windows index checked; coverage is incomplete."
            self.publish("not_found" if found.complete else "partial", note, complete=found.complete)

    def show_page(self, text):
        number = self.generation
        self.choices = []
        page = self.combined[self.page*self.PAGE:(self.page+1)*self.PAGE]
        for _, row, match in page:
            def choose(f=row.act, gen=number):
                if gen == self.generation and self.active():
                    f()
            self.choices.append(replace(row, act=choose))
        rows = list(self.choices)
        if self.page:
            rows.append(Row("Results", "Previous page", "Back", "‹", "#23774a",
                            lambda: self._submit_intent(intents.Intent("previous_page"), text)))
        if (self.page+1)*self.PAGE < len(self.combined):
            rows.append(Row("Results", "Next page", "More", "›", "#23774a",
                            lambda: self._submit_intent(intents.Intent("next_page"), text)))
        self.search.command(text, rows)
        self.remember()
        count = len(self.combined)
        note = f"{self.page*self.PAGE+1}–{self.page*self.PAGE+len(page)} of {count} · Choose a match"
        if self.query and self.query.steps:
            note += " · Then " + " → ".join(intent_actions.REGISTRY[s].description for s in self.query.steps)
        if self.query and self.query.criteria.date_label:
            note += " · " + self.query.criteria.date_label
        if self.query and self.query.criteria.scope:
            note += " · " + self.query.criteria.scope.title()
        if not self.complete:
            note += " · Search incomplete"
        if self.index_status == "supplemented":
            note += " · Windows index supplemented"
        elif self.index_status == "unavailable":
            note += " · Windows index unavailable"
        if self.content_limited:
            note += " · Some document content skipped"
        if count == 1 and self.matches:
            self.selected_match = self.matches[0]
        self.publish("multiple_matches" if count > 1 else "clarification_required", note, count, self.complete)

    def reference(self, command, text):
        page = self.combined[self.page*self.PAGE:(self.page+1)*self.PAGE]
        candidate = None
        if command.reference == -3:
            candidate = self.previous_match
        elif command.reference == -2:
            others = [m for m in self.matches if m != self.selected_match]
            candidate = others[0] if self.selected_match and len(others) == 1 else None
        elif command.reference:
            at = len(page)-1 if command.reference == -1 else command.reference-1
            if 0 <= at < len(page):
                _, row, candidate = page[at]
                if candidate is None and command.steps == ("open",):
                    row.act()
                    return
        else:
            candidate = self.selected_match
        if not candidate:
            self.publish("clarification_required", "Choose a result by number, or refine your search.")
            return
        if command.reference == -2:
            self.search.command(text, [Row("Other match", candidate.path.name, "Choose to open", "file", "#23774a",
                                          lambda: self.execute_match(candidate, command.steps))])
            self.publish("clarification_required", "Is this the other match you meant?")
            return
        self.execute_match(candidate, command.steps)

    def execute_match(self, match, steps):
        if not self.active():
            return
        self.invalidate()
        self.previous_match, self.selected_match = self.selected_match, match
        self.remember()
        def copy_path(path):
            # Always exclude command paths from both app and Windows histories.
            self.panel.cb.setMimeData(secret(str(path)))
            current = self.panel.cb.mimeData()
            copied = bool(current and current.text() == str(path))
            if copied and self.panel.guard.on:
                self.panel.guard.watch()
            return copied
        handlers = {
            "open": lambda path: self.panel.browse(QUrl.fromLocalFile(str(path))),
            "parent": lambda path: self.panel.browse(QUrl.fromLocalFile(str(path))),
            "copy_path": copy_path,
            "metadata": lambda path: True,
        }
        def confirm(spec):
            return QMessageBox.question(self.panel.notch, "Copy file path?",
                "Copy the selected path to the clipboard? It will be excluded from clipboard history.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
        generation = self.generation
        result = intent_actions.execute(match, steps, lambda: self.locations.roots,
                                       handlers, lambda: self.active() and generation == self.generation, confirm)
        if generation != self.generation:
            return
        # Publish after collapse to preserve the final structured result.
        if result.state == "success" and steps[-1] in ("open", "parent"):
            self.finished(result.message)
        elif self.active():
            self.show_page(self.search.box.text())
        self.publish(result.state, result.message, completed=result.completed)

    def selected(self, fn):
        if self.active():
            self.cancel()
            fn()

    def open_path(self, path, kind):
        # Compatibility entry point, with the same identity-backed dispatch.
        permitted = commands.allowed(path, self.locations.roots, kind)
        if not permitted:
            self.publish("permission_required", "That file or folder is missing or no longer permitted.")
            return
        info = permitted.lstat()
        self.execute_match(commands.Match(permitted, 0, folder=permitted.is_dir(),
                                          identity=commands.fingerprint(info)), ("open",))

    def open_setting(self, name):
        if self.active() and self.panel.windows and name in intents.SETTINGS and self.panel.browse(QUrl(intents.SETTINGS[name])):
            self.finished("Opening Windows settings")
        else:
            self.publish("execution_failure", "That setting is unavailable.")

    def open_utility(self, name):
        if self.active() and name in intents.UTILITIES.values():
            self.panel.open_page(name)
            self.publish("success", "Opened " + name)

    def launch_app(self, name):
        if self.active() and commands.open_app(name):
            self.finished(f"Opened {name.capitalize()}")
        else:
            self.publish("execution_failure", "That Windows app could not be opened.")

    def site(self, url):
        # Only previously saved HTTP(S) sites; never arbitrary spoken URLs.
        if self.active() and any(s.url == url for s in self.panel.launch.sites) and clean(url) == url:
            self.cancel()
            if self.panel.browse(QUrl(url)):
                self.finished("Opened saved website")
            else:
                self.publish("execution_failure", "Windows could not open the saved website.")

    def note(self, key):
        if self.active() and self.panel.notes.get(key):
            self.cancel()
            self.panel.show_paper(key)
            self.publish("success", "Opened saved note")

    def project(self, name):
        if self.active() and name in self.panel.projects.groups:
            self.cancel()
            self.panel.projects.combo.setCurrentText(name)
            self.panel.open_page("Projects")
            self.publish("success", "Opened saved project")

    def workspace(self, key):
        if self.active() and self.panel.workspaces.get(key):
            self.cancel()
            # Multi-resource restoration always requires an explicit choice. Keep
            # the existing protected-workspace Windows Hello and restore checks.
            self.panel.workspace_page.open_by_key(key)
            self.publish("clarification_required", "Workspace review opened. Confirm its restore actions there.")

    def finished(self, text):
        self.cancel()
        self.panel.notch.collapse(give_back=False)
        self.panel.tell(text, "mic", 0)
        self.publish("success", text)

    def action(self, command):
        p = self.panel
        if not self.active():
            return
        if command.action == "timer":
            if p.tasks.quick.running:
                self.publish("execution_failure", "A timer is already running. Stop it before starting another.")
            else:
                p.start_timer(command.value, "")
                self.publish("success", "Timer started")
        elif command.action == "stop_timer":
            p.tasks.quick.stop()
            self.finished("Timer stopped")
        elif command.action == "volume":
            if volume.set_level(command.value / 100):
                self.finished(f"Volume {command.value}%")
            else:
                self.publish("execution_failure", "Windows volume is unavailable.")
        elif command.action == "snip":
            self.cancel()
            p.notch.collapse()
            p.snip()
            self.publish("success", "Screenshot tool opened")
        elif command.action in ("pause", "play", "next", "previous"):
            track = p.notch.track
            if not track or not track.live or not p.media:
                self.publish("not_found", "No active media player.")
                return
            if command.action in ("pause", "play"):
                # Do not reopen a remembered song or search the web.
                if track.playing != (command.action == "play"):
                    p.notch.request("toggle")
            elif (track.can_next if command.action == "next" else track.can_previous):
                p.notch.request(command.action)
            else:
                self.publish("unsupported", "The player does not support that action.")
                return
            self.finished("Media command sent")

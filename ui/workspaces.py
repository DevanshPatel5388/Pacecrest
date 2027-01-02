"""Smart Workspaces: the list, what is in one, the editor and what happens while one opens."""
from copy import deepcopy
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QVBoxLayout, QWidget)

from project_store import load_project
from services import hud
from services.hello import AVAILABLE
from services.installed import programs
from services.restore import FAILED, Restore
from services.window_layout import arrange, normalize
from services.workspaces import ICONS, LAYOUTS, App, Workspace, file_problem, link_problem, program_problem
from ui.elements import Button, Choice, Switch, font
from ui.ink import BLUE, QUIET, WHITE, dress, veil
from ui.notes import NoteRow, Rows
from ui.programs import ProgramPicker

EDITOR = ("QListWidget::indicator{width:14px;height:14px;border-radius:4px;border:1px solid {quiet};}"
          "QListWidget::indicator:checked{background:#1283ec;border-color:#1283ec;}")


def summary(space):
    """@return a line such as "2 apps · 1 file"."""
    parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in
             ((len(space.apps), "app"), (len(space.files), "file"), (len(space.links), "site")) if n]
    return "  \u00b7  ".join(parts) or "Nothing to open yet"


class Preview(QWidget):
    """A drawing of the displays and where windows go. Made from numbers, never from the screen."""

    def __init__(self):
        super().__init__()
        self.space = None
        self.setFixedSize(250, 120)
        self.setAccessibleName("Window layout")

    def show_space(self, space):
        self.space = space
        self.setVisible(bool(space and space.apps and space.layout != "Leave where they open"))
        self.update()

    def paintEvent(self, event):
        if not self.space:
            return
        screens = self.space.screens or [[0, 0, 1920, 1080]]
        left = min(s[0] for s in screens)
        top = min(s[1] for s in screens)
        wide = max(max(s[0] + s[2] for s in screens) - left, 1)
        tall = max(max(s[1] + s[3] for s in screens) - top, 1)
        scale = min((self.width() - 2) / wide, (self.height() - 2) / tall)
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        boxes = [QRectF((x - left) * scale + 1, (y - top) * scale + 1, w * scale, h * scale) for x, y, w, h in screens]
        for box in boxes:
            p.setPen(veil(90))
            p.setBrush(veil(14))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 6, 6)
        p.setFont(font(9, QFont.DemiBold))
        for app in self.space.apps:
            screen = boxes[app.index] if 0 <= app.index < len(boxes) else boxes[0]
            x, y, w, h = (0, 0, 1, 1) if app.state == "max" else app.box
            spot = QRectF(screen.x() + x * screen.width(), screen.y() + y * screen.height(),
                          w * screen.width(), h * screen.height()).intersected(screen).adjusted(2, 2, -2, -2)
            p.setPen(QColor(BLUE))
            p.setBrush(veil(40))
            p.drawRoundedRect(spot, 4, 4)
            p.setPen(QColor(WHITE))
            p.drawText(spot, Qt.AlignCenter, p.fontMetrics().elidedText(app.name, Qt.ElideRight, int(spot.width()) - 4))


class Editor(QDialog):
    """Everything in one workspace. Only ticked rows are kept."""

    def __init__(self, page, space, captured=False):
        super().__init__()
        self.page, self.panel = page, page.panel
        self.space = deepcopy(space)
        self.setWindowTitle("Capture current setup" if captured else "Workspace")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        dress(self, EDITOR)
        self.resize(520, 640)
        column = QVBoxLayout(self)

        def line(*parts):
            row = QHBoxLayout()
            for part in parts:
                row.addStretch() if part is None else row.addWidget(part)
            column.addLayout(row)

        self.name = QLineEdit(space.name)
        self.name.setPlaceholderText("Name, such as Monday report")
        self.name.setMaxLength(60)
        self.name.setAccessibleName("Workspace name")
        self.icon = Choice()
        self.icon.addItems([name.capitalize() for name in ICONS])
        self.icon.setCurrentIndex(ICONS.index(space.icon))
        self.icon.setAccessibleName("Icon")
        line(self.name, self.icon)
        column.addWidget(QLabel("Tick what this workspace should open." if captured else "What this workspace opens"))
        self.items = QListWidget()
        self.items.setAccessibleName("Apps, files and websites")
        column.addWidget(self.items, 1)
        for app in space.apps:
            self.row("app", app, not captured)
        for path in space.files:
            self.row("file", path, True)
        for url in space.links:
            self.row("link", url, True)
        adds = []
        for words, action in (("Add app", self.add_app), ("Add file", self.add_file), ("Add folder", self.add_folder),
                              ("Add website", self.add_link), ("From Shelf", self.add_shelf)):
            adds.append(self.button(words, action))
        line(*adds, None)
        self.layout_ = Choice()
        self.layout_.addItems(list(LAYOUTS))
        self.layout_.setCurrentText(space.layout)
        self.layout_.setAccessibleName("Window positions")
        line(QLabel("Window positions"), self.layout_, None)

        self.note, self.task, self.snippet = Choice(), Choice(), Choice()
        self.fill(self.note, "No note", [(n.title or "Untitled", n.id) for n in self.panel.notes.rows], space.note)
        self.fill(self.task, "No task", [(entry.name, key) for key, entry in self.panel.tasks.todo.rows()], space.task)
        self.fill(self.snippet, "No snippet", [(s.title, s.id) for s in self.panel.snippets.rows],
                  space.snippets[0] if space.snippets else "")
        line(QLabel("Note"), self.note, QLabel("Snippet"), self.snippet, None)
        self.timer = Switch("Start its timer")
        self.timer.setChecked(space.timer)
        line(QLabel("Task"), self.task, self.timer, None)
        self.project = space.project
        self.project_button = self.button("", self.choose_project)
        self.show_project()
        line(QLabel("Project"), self.project_button, None)
        self.ask = Switch("Open Ask afterwards")
        self.ask.setChecked(space.ask)
        self.protect = Switch("Protected with Windows Hello")
        self.protect.setChecked(space.protected)
        line(self.ask, self.protect, None)
        self.said = QLabel("")
        self.said.setObjectName("hint")
        self.said.setWordWrap(True)
        column.addWidget(self.said)
        line(None, self.button("Cancel", self.reject), self.button("Save", self.save))

    def button(self, words, action):
        made = Button(words)
        made.setAutoDefault(False)
        made.clicked.connect(lambda: action())
        return made

    def fill(self, box, none, choices, chosen):
        box.addItem(none, "")
        for name, key in choices:
            box.addItem(name[:50], key)
        box.setCurrentIndex(max(0, box.findData(chosen)))
        box.setAccessibleName(none.removeprefix("No ").capitalize())

    def row(self, kind, value, ticked):
        words = {"app": lambda: f"App  \u00b7  {value.name}", "file": lambda: f"File  \u00b7  {Path(value).name}",
                 "link": lambda: f"Website  \u00b7  {value}"}[kind]()
        item = QListWidgetItem(words, self.items)
        item.setData(Qt.UserRole, (kind, value))
        item.setToolTip(value.target if kind == "app" else value)
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
        item.setCheckState(Qt.Checked if ticked else Qt.Unchecked)

    def refuse(self, problem):
        self.said.setText(problem)
        return bool(problem)

    def add_app(self, picker=ProgramPicker):
        box = picker(programs(full=True), self, full=True)
        if box.exec():
            for target, name in box.chosen():
                if not self.refuse(program_problem(target)):
                    self.row("app", App(target, name[:80]), True)
                    if not self.space.apps:
                        self.layout_.setCurrentText("Leave where they open")

    def add_path(self, path):
        if path and not self.refuse(file_problem(path)):
            self.row("file", str(Path(path)), True)

    def add_file(self):
        self.add_path(QFileDialog.getOpenFileName(self, "Add a file")[0])

    def add_folder(self):
        self.add_path(QFileDialog.getExistingDirectory(self, "Add a folder"))

    def add_shelf(self):
        paths = self.panel.shelf.paths() or [self.panel.shelf.item(i).text() for i in range(self.panel.shelf.count())]
        if not paths:
            self.said.setText("The Shelf is empty")
        for path in paths:
            self.add_path(path)

    def add_link(self):
        text, ok = QInputDialog.getText(self, "Add a website", "Address")
        if ok and not self.refuse(link_problem(text)):
            self.row("link", text.strip(), True)

    def choose_project(self):
        if self.project:
            self.project = ""
        else:
            self.project = QFileDialog.getOpenFileName(self, "Choose a saved project", "",
                                                       "Pacecrest (*.pacecrest *.vela)")[0]
        self.show_project()

    def show_project(self):
        self.project_button.setText(f"Remove {Path(self.project).stem[:30]}" if self.project else "Choose saved project\u2026")
        self.project_button.updateGeometry()

    def result_space(self):
        space = self.space
        space.name = self.name.text().strip()
        space.icon = ICONS[self.icon.currentIndex()]
        chosen = [self.items.item(i).data(Qt.UserRole) for i in range(self.items.count())
                  if self.items.item(i).checkState() == Qt.Checked]
        space.apps = [deepcopy(value) for kind, value in chosen if kind == "app"]
        space.files = list(dict.fromkeys(value for kind, value in chosen if kind == "file"))
        space.links = list(dict.fromkeys(value for kind, value in chosen if kind == "link"))
        space.layout = self.layout_.currentText()
        arrange(space.apps, space.layout)
        space.note, space.task = self.note.currentData(), self.task.currentData()
        first = self.snippet.currentData()
        space.snippets = [first] if first else []
        space.timer, space.ask = self.timer.isChecked(), self.ask.isChecked()
        space.protected, space.project = self.protect.isChecked(), self.project
        return space

    def save(self):
        space = self.result_space()
        if not space.name:
            self.said.setText("Give the workspace a name")
        elif not self.refuse(self.page.store.put(space)):
            self.accept()


class WorkspacesPage(QWidget):
    """The collection on the left, the chosen workspace on the right."""

    def __init__(self, panel, store, desk=None):
        super().__init__()
        self.panel, self.store = panel, store
        self.restore = Restore(desk, panel.browse_link, panel.blocked, self)
        self.desk = self.restore.desk
        self.unlocked = ""          # the protected workspace that Windows Hello opened
        self.editor = None
        self.shown = ""             # the workspace whose progress is on view
        whole = QHBoxLayout(self)
        whole.setContentsMargins(0, 4, 0, 0)
        whole.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(8)
        top = QHBoxLayout()
        back = Button("Projects")
        back.clicked.connect(lambda: panel.open_page("Projects"))
        self.new = Button("New\u2026")
        self.new.setObjectName("primary")
        self.new.clicked.connect(self.offer_new)
        top.addWidget(back)
        top.addStretch()
        top.addWidget(self.new)
        left.addLayout(top)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search workspaces")
        self.search.textChanged.connect(self.render)
        left.addWidget(self.search)
        self.list = Rows()
        self.list.setItemDelegate(NoteRow(self.list))
        self.list.setAccessibleName("Workspaces")
        self.list.none = ("folder", "No workspaces yet", "Save what you have open\nand bring it back with one click")
        self.list.currentItemChanged.connect(lambda *_: self.show_chosen())
        left.addWidget(self.list, 1)
        side = QWidget()
        side.setFixedWidth(260)
        side.setLayout(left)
        whole.addWidget(side)

        right = QVBoxLayout()
        right.setSpacing(8)
        self.title = QLabel("")
        dress(self.title, "font-size:18px;font-weight:700;")
        self.count = QLabel("")
        self.count.setObjectName("hint")
        right.addWidget(self.title)
        right.addWidget(self.count)
        middle = QHBoxLayout()
        self.what = QListWidget()
        self.what.setAccessibleName("What opens")
        self.what.setSelectionMode(QListWidget.NoSelection)
        middle.addWidget(self.what, 1)
        self.preview = Preview()
        middle.addWidget(self.preview, 0, Qt.AlignTop)
        right.addLayout(middle, 1)
        bottom = QHBoxLayout()
        self.resume = Button("Resume")
        self.resume.setObjectName("primary")
        self.resume.clicked.connect(self.press)
        self.locate = Button("Locate missing file\u2026")
        self.locate.clicked.connect(self.find_missing)
        self.note = Button("Open note")
        self.note.clicked.connect(lambda: self.with_chosen(lambda s: panel.show_paper(s.note)))
        self.snippet = Button("Copy snippet")
        self.snippet.clicked.connect(lambda: self.with_chosen(self.copy_snippet))
        self.more = Button("\u2026")
        self.more.setAccessibleName("More actions")
        self.more.clicked.connect(self.menu)
        for part in (self.resume, self.locate, self.note, self.snippet):
            bottom.addWidget(part)
        bottom.addStretch()
        bottom.addWidget(self.more)
        right.addLayout(bottom)
        whole.addLayout(right, 1)

        self.restore.changed.connect(self.moved)
        self.restore.finished.connect(self.ended)
        store.changed.connect(self.render)
        self.render()

    # List and details

    def chosen(self):
        item = self.list.currentItem()
        return self.store.get(item.data(Qt.UserRole)) if item else None

    def render(self):
        current = self.chosen()
        keep = current.id if current else ""
        self.list.blockSignals(True)
        self.list.clear()
        for space in self.store.ordered(self.search.text().strip()):
            item = QListWidgetItem(("\u2605  " if space.pinned else "") + space.name, self.list)
            item.setData(Qt.UserRole, space.id)
            item.setData(Qt.UserRole + 1, "Protected" if space.protected else summary(space))
            if space.id == keep:
                self.list.setCurrentItem(item)
        if self.list.count() and not self.list.currentItem():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        self.show_chosen()

    def select(self, key):
        self.search.clear()
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.UserRole) == key:
                self.list.setCurrentRow(row)

    def show_chosen(self):
        """Show what is in a workspace. Selecting one never starts anything."""
        space = self.chosen()
        secret = bool(space) and space.protected and space.id != self.unlocked
        open_ = bool(space) and not secret
        self.title.setText(space.name if space else "")
        self.count.setText("Protected. Resume asks Windows Hello." if secret else summary(space) if space else "")
        self.what.clear()
        if open_ and self.shown == space.id and self.restore.space and self.restore.space.id == space.id:
            for step in self.restore.steps:
                self.what.addItem(f"{step.name}   \u2014   {step.state}" + (f" \u00b7 {step.note}" if step.note else ""))
        elif open_:
            for app in space.apps:
                self.what.addItem(app.name)
            for path in space.files:
                self.what.addItem(PureWindowsPath(path).name)
            for url in space.links:
                self.what.addItem(url)
            if space.task:
                entry = self.panel.tasks.todo.entry(space.task)
                if entry:
                    self.what.addItem(f"Task: {entry.name}" + (" (starts its timer)" if space.timer else ""))
            if space.project:
                self.what.addItem(f"Project: {Path(space.project).stem}")
        self.what.setVisible(bool(space))
        self.preview.show_space(space if open_ else None)
        running = self.restore.running
        self.resume.setText("Cancel" if running else "Resume")
        self.resume.setVisible(bool(space) or running)
        self.more.setVisible(bool(space))
        self.locate.setVisible(open_ and not running and bool(self.missing(space)))
        self.note.setVisible(open_ and bool(space.note) and any(n.id == space.note for n in self.panel.notes.rows))
        self.snippet.setVisible(open_ and bool(space.snippets)
                                and any(s.id in space.snippets for s in self.panel.snippets.rows))

    def with_chosen(self, act):
        """Do something with the chosen workspace, after Windows Hello when it is protected."""
        if space := self.chosen():
            self.confirm(space, act)

    def confirm(self, space, act):
        if not space.protected or space.id == self.unlocked:
            act(space)
            return

        def answered(yes):
            if not yes or self.desk.locked():
                self.panel.status.setText("Windows Hello did not confirm it is you")
                return
            self.unlocked = space.id
            if found := self.store.get(space.id):
                self.show_chosen()
                act(found)

        def looked(state):
            if state != AVAILABLE:      # Fail closed.
                self.panel.status.setText("Windows Hello is not available, so this workspace stays closed")
                return
            self.panel.hello.verify(int(self.panel.notch.winId()), f"Open the workspace {space.name}", answered)

        self.panel.status.setText("Confirm with Windows Hello\u2026")
        self.panel.hello.available(looked)

    def lock(self):
        """Lock, sleep or another user."""
        self.unlocked = ""
        self.restore.cancel("Stopped because Windows was locked")
        if self.editor:
            self.editor.reject()
        self.show_chosen()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.unlocked = ""

    def showEvent(self, event):
        self.show_chosen()
        super().showEvent(event)

    # Making and changing

    def offer_new(self):
        menu = QMenu(self)
        menu.addAction("Capture current setup", self.capture)
        menu.addAction("Create manually", self.create)
        menu.exec(self.new.mapToGlobal(self.new.rect().bottomLeft()))

    def capture(self):
        """Look at the open windows, only now that it was asked for."""
        screens = self.desk.monitors()
        found = self.desk.windows(self.panel.blocked()) if screens else []
        if not found:
            self.panel.status.setText("No open windows to capture \u2022 use Create manually")
            return
        space = Workspace("", apps=[normalize(window, screens) for window in found][:20],
                          screens=[list(m.area) for m in screens])
        self.edit_space(space, captured=True)

    def create(self):
        screens = self.desk.monitors()
        self.edit_space(Workspace("", screens=[list(m.area) for m in screens], layout="Leave where they open"))

    def edit_space(self, space, captured=False):
        self.panel.notch.collapse()     # It stays above other windows.
        self.editor = Editor(self, space, captured)
        saved = self.editor.exec()
        key, self.editor = self.editor.space.id, None
        if self.desk.locked():
            return
        self.panel.open_page("Workspaces")
        self.panel.notch.expand()
        if saved:
            self.unlocked = key if self.store.get(key).protected else ""
            self.select(key)

    def menu(self):
        space = self.chosen()
        if not space:
            return
        menu = QMenu(self)
        menu.addAction("Edit\u2026", lambda: self.with_chosen(self.edit_space))
        menu.addAction("Rename\u2026", lambda: self.with_chosen(self.rename))
        menu.addAction("Duplicate", lambda: self.with_chosen(self.duplicate))
        menu.addAction("Unpin" if space.pinned else "Pin", lambda: self.with_chosen(self.pin))
        menu.addAction("Delete", lambda: self.with_chosen(self.delete))
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def rename(self, space):
        name, ok = QInputDialog.getText(self, "Workspace", "Name", QLineEdit.Normal, space.name)
        if ok and name.strip():
            space.name = name.strip()[:60]
            self.store.put(space)

    def duplicate(self, space):
        if twin := self.store.duplicate(space.id):
            self.select(twin.id)

    def pin(self, space):
        space.pinned = not space.pinned
        self.store.put(space)

    def delete(self, space):
        self.panel.offer_undo(self.store.remove(space.id), "Undo delete")
        self.panel.status.setText("Workspace deleted")

    def copy_snippet(self, space):
        """Put the text on the clipboard. It is never pasted by itself."""
        for snippet in self.panel.snippets.rows:
            if snippet.id in space.snippets:
                self.panel.write(snippet.text)
                return

    def missing(self, space):
        return [path for path in space.files if not Path(path).exists()]

    def find_missing(self):
        def choose(space):
            gone = self.missing(space)
            if not gone:
                return
            self.panel.notch.collapse()
            path, _ = QFileDialog.getOpenFileName(None, f"Where is {PureWindowsPath(gone[0]).name}?")
            self.panel.notch.expand()
            if not path:
                return
            if problem := file_problem(path):
                self.panel.status.setText(problem)
                return
            space.files[space.files.index(gone[0])] = str(Path(path))
            self.shown = ""
            self.store.put(space)
        self.with_chosen(choose)

    # Resuming

    def press(self):
        if self.restore.running:
            self.restore.cancel()
        else:
            self.with_chosen(self.start)

    def open_by_key(self, key):
        """Resume from Home or the search, which is an explicit choice of the person."""
        space = self.store.get(key)
        if not space:
            return
        self.panel.open_page("Workspaces")
        self.select(key)
        self.confirm(space, self.start)

    def start(self, space):
        self.shown = space.id
        if problem := self.restore.start(space):
            self.panel.status.setText(problem)
            return
        self.store.used(space.id)

    def moved(self):
        running = self.restore.running
        if running:
            done = sum(step.state not in ("Waiting", "Opening") for step in self.restore.steps)
            self.panel.job("workspace", hud.running(f"Opening {self.restore.space.name}"[:40],
                                                    done / max(1, len(self.restore.steps)), "folder"))
        else:
            self.panel.job("workspace", None)
        self.show_chosen()

    def ended(self, words):
        self.panel.job("workspace", None)
        stopped = words.startswith("Stopped")
        if not stopped and (trouble := self.extras(self.restore.space)):
            words = f"{words} \u2022 {trouble}"
        self.panel.tell(words, "folder", 1 if any(s.state == FAILED for s in self.restore.steps) else 0)
        self.show_chosen()

    def extras(self, space):
        """The project, the task and Ask. Nothing is sent anywhere. @return what went wrong."""
        trouble = ""
        if space.project:
            try:
                title, clips = load_project(Path(space.project))
                if title not in self.panel.projects.groups:
                    self.panel.projects.create(title, [])
                    self.panel.projects.add(clips)
                else:
                    self.panel.projects.combo.setCurrentText(title)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
                trouble = "the project could not be opened"
        todo = self.panel.tasks.todo
        if space.task and space.timer:
            if todo.running and todo.current != space.task:
                trouble = "another timer is running, so it was left alone"
            elif todo.entry(space.task) and not todo.entry(space.task).done and not todo.running:
                todo.start(space.task)
        if space.ask:
            self.panel.open_page("Ask")
        return trouble

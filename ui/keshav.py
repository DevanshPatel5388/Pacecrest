"""@file keshav.py
@brief Keshav on the Ask page: voice, screen, documents, context and the steps it suggests.

All widget changes and permission decisions run on Qt's thread. Threads only read files, list
folders, encode a picture or ask a service what a model can do.
"""
import json
import os
import re
import threading
import time
from services.keshav_limits import StreamBudget
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QShortcut
from PySide6.QtWidgets import (QLabel, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QInputDialog, QLineEdit,
                               QMenu, QMessageBox, QPlainTextEdit, QSpinBox, QVBoxLayout)

import windows
from services import context, hud, keshav_docs as docs
from services.chats import Chats
from services.keshav import Speaker, find, allowed
from services.keshav_actions import OFFER, EngineAdapter, Outcome, Plan, Step, read_plan
from services.keshav_context import STALE, UNTRUSTED, Context, Item, remind, wrap
from services.keshav_memory import Memory
from services.keshav_route import route, strip_name
from services.keshav_vision import by_name, sees
from services.keshav_wake import Wake
from services.names import friendly
from ui.elements import Button
from ui.keshav_screen import Review, Watch, cut, grab, jpeg, safe, sources, title_of
from ui.keshav_tray import Tray
from ui.keshav_ambient import Indicator, activity, customize

DEFAULTS = dict(appearance="Minimal", accent="Violet", glow=95, motion=100, wave=True, reduce=False,
                all_displays=False, temporary=False, enabled=False, name="Keshav", mode=2, brief=False, local=False,
                voice="", speed=0, volume=85, mic="", root="", threshold=60, follow=0,
                suggest=True, memory=False, wake_closed=False, chime=False)
MODES = ["Text only", "Voice · hide transcript", "Voice and text"]
APPS = {"calculator": ("calc.exe", "calculator:"), "notepad": ("notepad.exe", ""),
        "paint": ("mspaint.exe", "ms-paint:")}        # Windows 11 has no Paint in System32.
SETTINGS_NAMES = ("settings", "windows settings")
NEVER_CAPTURE = {"keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe",
                 "credentialuibroker.exe", "consent.exe"}
WEAK_AT_STEPS = ("Qwen3.5 0.8B", "Qwen3.5 2B")
# Characters of a document that go with one question, by where the model runs.
ROOM_LOCAL, ROOM_CLOUD = 9000, 24000
EXTENSIONS = {"document": (".txt", ".md", ".pdf", ".docx", ".doc", ".rtf", ".odt"),
              "presentation": (".pptx", ".ppt"), "spreadsheet": (".xlsx", ".xls", ".csv"), "pdf": (".pdf",),
              "image": (".png", ".jpg", ".jpeg", ".gif", ".webp")}


def launch(name):
    """Start one of the fixed apps. @return whether Windows took it."""
    if name in SETTINGS_NAMES:
        return QDesktopServices.openUrl(QUrl("ms-settings:"))
    program, address = APPS[name]
    path = Path(os.environ["SystemRoot"]) / "System32" / program
    try:
        if path.exists():
            os.startfile(str(path))
            return True
    except OSError:
        pass
    return bool(address) and QDesktopServices.openUrl(QUrl(address))


@dataclass(frozen=True)
class Failed:
    """Background work that ended in an error nobody expected."""
    kind: str


@dataclass
class Turn:
    """What Keshav adds to one request."""
    chat: str
    system: str = ""
    material: str = ""          # appended to the question
    capture: tuple = None       # (jpeg in base64, text) of a kept or new look
    refs: frozenset = frozenset()
    evidence: dict = field(default_factory=dict, repr=False)
    offer: bool = False         # the AI may suggest steps
    note: str = ""              # shown under the answer


class Keshav(QObject):
    result = Signal(int, object)
    read_requested = Signal(object, object, object, object)

    def __init__(self, panel):
        super().__init__(panel)
        self.panel, self.ask, self.voice = panel, panel.ask, panel.voice
        self.settings = panel.desktop.settings
        self.prefs = DEFAULTS.copy()
        if self.settings:
            try:
                data = json.loads(self.settings.value("keshav/options", "{}"))
                self.prefs.update({k: data[k] for k, v in DEFAULTS.items()
                                   if type(data.get(k)) is type(v)})
            except (ValueError, TypeError, AttributeError):
                pass
        self.ask.keshav = self
        self.wake_draft = False
        self.budget = None
        self.deadline = QTimer(self)
        self.deadline.timeout.connect(lambda: self.check_budget(self.ask.number))
        self.saved_chats = self.ask.chats
        self.ask.installEventFilter(self)
        self.holding = False
        self.speaker = Speaker(self)
        self.wake = Wake(self)
        self.context = Context()
        from project_store import protect
        saved = panel.windows and getattr(panel, "folder", None)
        self.memory = Memory(Path(panel.folder) / "keshav_memory.dat" if saved else None, protect)
        self.comparison = None
        self.adapter = EngineAdapter(panel)
        self.audio = self.waiting = self.job = ""
        self.serial = 0
        self.review = self.done = self.turn = None
        self.pending = {}           # request number -> Turn
        self.plan = self.watch = None
        self.consent = set()        # (context ref, link id) the person allowed to go online
        self.reveal = False         # show a hidden transcript because not all of it was said
        self.wake_paused = False
        self.wake_failures = 0

        self.indicator = Indicator(self.ask)
        self.ask.ask_header.insertWidget(self.ask.ask_header.count()-2, self.indicator)
        self.voice.level.connect(self.indicator.level)
        self.button = Button()
        self.button.setFixedHeight(28)
        self.button.setAccessibleName("Keshav assistant menu")
        self.button.setToolTip("Voice, screen, documents and assistant settings")
        self.ask.ask_header.insertWidget(self.ask.ask_header.count()-2, self.button)
        self.button.clicked.connect(self.menu)
        self.hold = Button("Hold")
        self.hold.setFixedHeight(28)
        self.hold.setToolTip("Hold to talk with on-device transcription")
        self.hold.pressed.connect(self.press)
        self.hold.released.connect(self.release)
        self.ask.ask_header.insertWidget(self.ask.ask_header.indexOf(self.button), self.hold)
        self.stopper = Button("Stop")
        self.stopper.setFixedHeight(28)
        self.stopper.clicked.connect(self.emergency)
        self.ask.ask_header.insertWidget(self.ask.ask_header.indexOf(self.button)+1, self.stopper)
        self.tray = Tray()
        column = self.ask.composer.parentWidget().layout()
        column.insertWidget(column.indexOf(self.ask.composer), self.tray)
        self.tray.go.clicked.connect(self.do_step)
        self.tray.skip.clicked.connect(self.dismiss_plan)
        self.escape = QShortcut("Ctrl+Shift+.", self.ask)
        self.escape.activated.connect(self.emergency)
        self.wake.status.connect(self.wake_status)
        self.wake.heard.connect(self.woken)
        self.ask.box.textChanged.connect(self.draft_changed)
        self.speaker.state.connect(self.speech)
        self.voice.changed.connect(self.recording)
        panel.assistant.part.connect(self.speaker.feed)
        panel.assistant.ended.connect(self.ended)
        self.result.connect(self.finish)
        self.read_requested.connect(self.review_read)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.follow)
        self.keeper = QTimer(self)          # Opted in: keeps listening for the name while closed.
        self.keeper.timeout.connect(self.keep_listening)
        self.keeper.start(3000)
        self.clock = QTimer(self)           # Lets chips age and expire in sight.
        self.clock.timeout.connect(self.refresh_tray)
        self.clock.start(15000)
        self.apply()

    # State

    @property
    def hide_answer(self):
        return self.prefs["enabled"] and self.prefs["mode"] == 1 and not self.reveal

    def chat(self):
        return self.ask.chats.current["id"]

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Hide:
            self.closed()
        elif event.type() == QEvent.Show:
            self.refresh_tray()
        return False

    def press(self):
        if not self.voice.listening and not self.voice.writing and not self.voice.with_ai:
            self.listen()
            self.holding = self.voice.listening and self.voice.asked_by == "Ask"
        elif self.voice.with_ai:
            self.notice("Use local transcription for hold-to-talk")

    def release(self):
        if self.holding and self.voice.asked_by == "Ask":
            self.voice.finish()
        self.holding = False

    def apply(self):
        if (self.ask.chats is self.saved_chats) == self.prefs["temporary"]:
            self.ask.chats = Chats() if self.prefs["temporary"] else self.saved_chats
            self.ask.shared.clear()
            self.ask.attach("")
            self.ask.box.clear()
            self.forget()
            self.ask.show_chat()
        if not self.prefs["enabled"]:
            self.forget()
        self.voice.local_only = self.prefs["local"]
        self.voice.ear.device_id = self.prefs["mic"]
        self.display()
        self.ask.draw()

    def display(self):
        v = self.voice
        mic = ("Listening" if v.listening else "Transcribing" if v.writing else "") if v.asked_by == "Ask" else ""
        state = activity(self.prefs["enabled"], mic, self.waiting, self.job, self.audio, self.turn, self.watch)
        self.indicator.sync(state, self.prefs)
        self.button.setAccessibleDescription(state or "Idle")
        self.button.setText(state or self.prefs["name"])
        self.button.setCheckable(True)
        self.button.setChecked(bool(state))
        self.hold.setVisible(self.prefs["enabled"] and not self.job)
        self.stopper.setVisible(bool(state or self.timer.isActive()))

    def notice(self, text):
        self.panel.status.setText(text)

    def permits(self):
        chosen = self.panel.assistant.chosen()
        if self.prefs["local"] and (not chosen or chosen[0].kind not in ("qwen", "lmstudio", "ollama")
                                    or chosen[0].base or not context.here(*chosen)):
            self.notice("Local only · choose an on-device model in Ask")
            return False
        return True

    def ask_yes(self, question):
        self.waiting = "Waiting for permission"
        self.display()
        try:
            return QMessageBox.question(self.panel, "Keshav", question) == QMessageBox.Yes and not windows.locked()
        finally:
            self.waiting = ""
            self.display()

    # Menu and settings

    def menu(self):
        menu = QMenu(self.button)
        menu.addAction("Assistant settings…", self.configure)
        menu.addAction("Appearance…", lambda: customize(self))
        if self.prefs["enabled"]:
            menu.addAction("Talk now", self.listen)
            from ui.keshav_exchange import exchange, SITES
            if not self.prefs["local"]:
                for site in SITES:
                    menu.addAction("Manual handoff · " + site, lambda checked=False, name=site: exchange(self, name))
            menu.addAction("Attach a document…", self.attach_dialog)
            menu.addAction("Review my screen…", self.screen)
            menu.addAction("Read last answer", self.replay)
            if self.audio in ("Speaking", "Paused"):
                menu.addAction("Resume reading" if self.speaker.paused else "Pause reading", self.speaker.pause)
            menu.addAction("Mute" if self.prefs["mode"] else "Speak answers", self.mute)
            if self.context.items or self.watch or self.plan:
                menu.addAction("Forget context", self.forget)
            if self.prefs["memory"]:
                menu.addAction("Saved preferences…", self.show_memory)
            if self.wake_paused and self.prefs["wake_closed"]:
                menu.addAction("Resume listening for “Hey Keshav”", self.resume_listening)
            menu.addAction("Listen for “Hey Keshav” once · 5 min", self.arm)
            menu.addAction("Stop all", self.emergency)
        menu.exec(self.button.mapToGlobal(self.button.rect().bottomLeft()))
        menu.deleteLater()
        self.display()

    def import_text(self, site, question, reply):
        """Imported replies are unverified and never enter the action parser."""
        self.stop()
        self.forget()
        self.ask.talk.extend([
            dict(role="user", content=question, shown=question, here=True, external=True),
            dict(role="assistant", content=reply, here=True, external=True, by=site,
                 note="Manually imported · unverified", model="Manual import")])
        self.ask.chats.keep()
        self.ask.box.clear()
        self.ask.draw(True)

    def save(self):
        if self.settings:
            self.settings.setValue("keshav/options", json.dumps(self.prefs))
        self.apply()

    def configure(self):
        from PySide6.QtMultimedia import QMediaDevices
        dlg = QDialog(self.panel)
        dlg.setWindowTitle("Keshav · voice and screen")
        form = QFormLayout(dlg)
        controls = {}

        def add(key, label, box):
            controls[key] = box
            form.addRow(label, box)
            return box

        for key, title in [("enabled", "Enable assistant"), ("local", "Restrict Ask to on-device AI"),
                           ("temporary", "Temporary Ask history · reset on exit"),
                           ("suggest", "Let the AI suggest steps I can click"),
                           ("memory", "Saved preferences (“remember …”), sent with each question"),
                           ("brief", "Speak first two sentences only"),
                           ("wake_closed", "Keep listening for “Hey Keshav” while closed (microphone on)"),
                           ("chime", "Sound when it starts listening")]:
            add(key, title, QCheckBox()).setChecked(self.prefs[key])
        add("name", "Display name", QLineEdit(self.prefs["name"])).setMaxLength(14)
        mode = add("mode", "Response", QComboBox())
        mode.addItems(MODES)
        mode.setCurrentIndex(self.prefs["mode"])
        mic = add("mic", "Dictation input", QComboBox())
        mic.addItem("System default", "")
        for device in QMediaDevices.audioInputs():
            mic.addItem(device.description(), bytes(device.id()).hex())
        if self.prefs["mic"] and mic.findData(self.prefs["mic"]) < 0:
            mic.addItem("Disconnected", self.prefs["mic"])
        mic.setCurrentIndex(mic.findData(self.prefs["mic"]))
        voice = add("voice", "Speech · system output", QComboBox())
        voice.addItem("System default", "")
        if self.speaker.ready():
            for item in self.speaker.engine.availableVoices():
                voice.addItem(item.name(), item.name())
        voice.setCurrentIndex(max(0, voice.findData(self.prefs["voice"])))
        for key, label, lo, hi in [("speed", "Speed", -90, 90), ("volume", "Volume", 0, 100),
                                   ("threshold", "Wake confidence %", 50, 99),
                                   ("follow", "Reopen local mic after speech (seconds, 0 off)", 0, 8)]:
            spin = add(key, label, QSpinBox())
            spin.setRange(lo, hi)
            spin.setValue(self.prefs[key])
        root = add("root", "Search folder", QLineEdit(self.prefs["root"]))
        root.setReadOnly(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        browse = buttons.addButton("Choose folder", QDialogButtonBox.ActionRole)
        browse.clicked.connect(lambda: root.setText(QFileDialog.getExistingDirectory(dlg) or root.text()))
        buttons.addButton("Forget folder", QDialogButtonBox.ActionRole).clicked.connect(root.clear)
        form.addRow(QLabel("Voice recognition and auto-send are in Settings → Voice."))
        form.addRow(QLabel("Hidden transcripts still use Ask history. Wake uses the default mic."))
        form.addRow(buttons)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        accepted = dlg.exec()
        dlg.deleteLater()
        if accepted:
            self.stop()
            for key, box in controls.items():
                if isinstance(box, QCheckBox):
                    value = box.isChecked()
                elif isinstance(box, QComboBox):
                    value = box.currentIndex() if key == "mode" else box.currentData()
                elif isinstance(box, QSpinBox):
                    value = box.value()
                else:
                    value = box.text().strip()
                self.prefs[key] = value
            self.prefs["name"] = self.prefs["name"] or "Keshav"
            self.resume_listening()
            self.save()

    def show_memory(self):
        """Every saved line can be read, changed and removed here."""
        dlg = QDialog(self.panel)
        dlg.setWindowTitle("Keshav · saved preferences")
        column = QVBoxLayout(dlg)
        column.addWidget(QLabel("One per line. Saved encrypted on this PC and sent with each question."))
        words = QPlainTextEdit("\n".join(item["text"] for item in self.memory.items))
        column.addWidget(words)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.addButton("Clear all", QDialogButtonBox.ActionRole).clicked.connect(words.clear)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        column.addWidget(buttons)
        if dlg.exec():
            refused = self.memory.replace(words.toPlainText().split("\n"))
            self.notice(refused[0] if refused else "Preferences saved")
        dlg.deleteLater()

    def mute(self):
        self.silence()
        self.prefs["mode"] = 0 if self.prefs["mode"] else 2
        self.save()

    # Listening

    def arm(self):
        if (not self.panel.windows or self.voice.with_ai or not self.voice.ready
                or self.voice.listening or self.voice.writing or self.ask.number):
            self.notice("Wake requires Windows and idle, on-device dictation")
            return
        if self.ask.box.text().strip() or self.ask.attached:
            self.notice("Clear the draft and attachments before using wake")
            return
        self.silence()
        self.wake.start(self.prefs["threshold"])

    def keep_listening(self):
        """Start the next listening round, only while the person opted in and nothing else runs.
        The microphone stays off while Keshav speaks, so that it cannot wake itself."""
        if (not self.prefs["enabled"] or not self.prefs["wake_closed"] or self.wake_paused
                or not self.panel.windows or self.wake.process or self.wake_failures >= 3):
            return
        v = self.voice
        if (windows.locked() or self.job or self.turn or self.audio or self.ask.number or v.listening
                or v.writing or v.with_ai or not v.ready or self.ask.box.text().strip() or self.ask.attached):
            return
        self.wake.start(self.prefs["threshold"])

    def resume_listening(self):
        self.wake_paused, self.wake_failures = False, 0

    def wake_status(self, state):
        if state == "Wake unavailable":
            self.wake_failures += 1
        elif state.startswith("Mic on"):
            self.wake_failures = 0
        self.waiting = state
        # A sign in the closed notch for as long as the microphone is open for the name.
        self.panel.job("keshav", hud.running("Say Hey Keshav", mark="mic")
                       if self.prefs["wake_closed"] and state.startswith("Mic on") else None)
        self.display()

    def draft_changed(self):
        if self.ask.box.text():
            self.wake.stop()
            self.timer.stop()

    def woken(self):
        shown = self.ask.isVisible() and self.panel.is_open
        if ((shown or self.prefs["wake_closed"] and not self.wake_paused) and not self.ask.box.text()
                and not self.ask.attached and not self.voice.with_ai):
            self.listen()
            self.wake_draft = self.voice.listening and self.voice.asked_by == "Ask"

    def listen(self):
        if not self.prefs["enabled"] or windows.locked() or self.job:
            return
        if self.voice.asked_by != "Ask" and (self.voice.listening or self.voice.writing):
            return
        self.panel.open_page("Ask")
        self.panel.notch.expand()
        self.ask.halt()
        if self.prefs["chime"]:
            from PySide6.QtWidgets import QApplication
            QApplication.beep()
        self.voice.toggle("Ask")

    def recording(self):
        if self.voice.listening:
            self.wake_draft = False
        if self.voice.listening or self.voice.writing:
            self.silence()
        self.display()

    # One request

    def prepare(self, text, capture, link, model, system, alone=False):
        """Decide what goes along with a question.

        @param capture a newly reviewed look, or None.
        @param system the prompt of the Ask page, to know how much room is left.
        @param alone the request works on its own text only.
        @return a Turn, or None when the person declined to share something.
        """
        turn = Turn(self.chat())
        if not self.prefs["enabled"]:
            return turn
        self.reveal = False
        if alone:
            turn.system += self.memory.guidance() if self.prefs["memory"] else ""
            return turn
        live = self.context.live(turn.chat)
        scope = (link.kind, link.base, model)
        documents = [item for item in live if item.kind == "document"] if capture is None else []
        stays = context.here(link, model)
        if documents and not stays and not self.prefs["local"]:
            ask = [item for item in documents if (item.ref, link.id) not in self.consent]
            if ask:
                names = ", ".join(item.value.name for item in ask)
                who = friendly(link.kind, model)
                if not self.ask_yes(f"Send parts of {names} to {who} ({link.service.name}) online?\n\n"
                                    "Only the parts needed for your questions are sent."):
                    self.notice("Nothing was sent. Choose an on-device AI, or remove the document.")
                    return None
                now = self.panel.assistant.chosen()
                if self.ask.number or self.chat() != turn.chat or not now or (now[0].id, now[1]) != (link.id, model):
                    self.notice("Something changed while you decided. Send the question again.")
                    return None
                self.consent |= {(item.ref, link.id) for item in ask}
        notes, refs = [], set()
        if documents:
            room = ROOM_LOCAL if stays else ROOM_CLOUD
            if link.kind == "qwen":
                # Qwen has a small window: leave room for the prompt, the question and the answer.
                spare = context.LOCAL_ROOM - context.weigh(system) - 2 * context.weigh(text) - 600
                room = min(room, max(0, spare) * 2)
            blocks = []
            for item in documents:
                parts, how = docs.choose(item.value, text, room // len(documents))
                if not parts:
                    self.notice(f"No room left for {item.value.name}. Shorten the question.")
                    continue
                if len(documents) > 1:
                    # Keep equal page and line references distinct across files.
                    parts = [docs.Part(f"D{item.ref} · {part.ref}", part.text, part.number) for part in parts]
                body, sent = docs.render(item.value, parts, how)
                blocks.append(wrap(item.value.name, body))
                docs.index_figures(turn.evidence, parts)
                refs |= sent
                notes.append(f"{item.value.name}: {len(parts)} of {len(item.value.parts)} parts sent")
            if blocks:
                turn.material = "\n\n" + "\n\n".join(blocks) + remind(text)
                example = "[" + sorted(refs)[0] + "]"
                turn.system += "\n\n" + docs.CITE.format(example=example)
        if capture is None:
            self.look_again(turn, scope, notes, stays)
        untrusted = bool(capture or turn.capture or turn.material)
        if turn.material or turn.capture:
            turn.system += "\n" + UNTRUSTED
        if self.prefs["memory"]:
            turn.system += self.memory.guidance()
        # Measured: the two smallest Qwen models name the right step for 2 of 10 requests at
        # best, and the 2B one adds a step to 2 of 10 plain questions. Larger ones are not measured.
        untrusted = untrusted or self.ask.attached or any(m.get("external") for m in self.ask.talk)
        if self.prefs["suggest"] and not untrusted and model not in WEAK_AT_STEPS:
            turn.system += OFFER
            turn.offer = True
        turn.refs = frozenset(refs)
        turn.note = " · ".join(notes)
        return turn

    def look_again(self, turn, scope, notes, stays=False):
        """Add the watched window or the kept snapshot of this chat."""
        watch = self.watch
        if watch and (watch.chat != turn.chat or watch.scope != scope or not watch.left()):
            self.watch = watch = None
        if watch and (not stays or scope[0] not in ("lmstudio", "ollama")):
            self.watch = None
            notes.append("Review a fresh picture before sharing online")
            return
        if watch:
            why = watch.why_not(self.blocked())
            image = None
            if not why:
                try:
                    windows.hide_from_capture(int(self.panel.notch.winId()), True)
                    image = grab(watch.target, self.panel.screen())
                finally:
                    self.panel.notch.follow_scenery()
                if image.isNull() or watch.why_not(self.blocked()):
                    image, why = None, "the window could not be read"
            if image is not None:
                turn.capture = (jpeg(cut(image, watch.fraction)), "")
                notes.append(f"Took a new look at {watch.app}")
                return
            notes.append(f"Did not look at {watch.app}: {why}")
        for item in self.context.of(turn.chat, "snapshot"):
            if item.scope == scope:
                turn.capture = item.value
                age = int(item.age())
                notes.append(f"Used the snapshot from {age} s ago" + (" · may be out of date" if age > STALE else ""))
                turn.system += f"\nThe picture or screen text is a snapshot taken {age} seconds ago."

    def check_budget(self, number, part=""):
        if not self.budget or self.budget[0] != number or not number:
            return False
        reason = self.budget[1].check(time.monotonic(), part)
        if not reason:
            return False
        self.ask.assistant.stop(number)
        self.silence()
        self.ask.end(number, reason)
        return True

    def begin(self, number, extra=None):
        self.silence()
        if self.prefs["enabled"]:
            self.turn = number
            self.budget = number, StreamBudget(time.monotonic())
            self.deadline.start(500)
            if extra:
                self.pending = {number: extra}
            self.plan = None
            self.refresh_tray()
            if self.prefs["mode"] and not (self.voice.listening or self.voice.writing):
                self.speaker.begin(number, self.prefs)
        self.display()

    def finished(self, number, message, trouble):
        """Called by the Ask page before it keeps the chat: read suggestions, check references."""
        self.budget = None
        self.deadline.stop()
        turn = self.pending.pop(number, None)
        if not self.prefs["enabled"] or message is None:
            return
        message["content"], steps = read_plan(message["content"])
        if self.prefs["mode"] == 1 and re.search(r"\x60\x60\x60|^\s*\|.+\|\s*$", message["content"], re.M):
            self.reveal = True                      # Code and tables are not read out, so show them.
        if turn is None:
            return
        notes = [message["note"]] if message.get("note") else []
        if turn.note:
            notes.append(turn.note)
        if turn.refs:
            notes.extend(docs.evidence_notes(message['content'], turn.evidence))
            unknown = docs.unsupported_references(message["content"], turn.refs)
            if unknown:
                notes.append("Check: " + ", ".join(unknown[:3]) + " was not in what was sent")
        if notes:
            message["note"] = " · ".join(notes)
        if steps and turn.offer and not trouble and turn.chat == self.chat():
            self.plan = Plan(steps, turn.chat)
        self.refresh_tray()

    def abandon(self):
        """The request is being stopped: nothing is offered for a part of an answer."""
        self.pending = {}

    def ended(self, number, trouble):
        if self.turn != number:
            return
        self.turn = None
        if trouble:
            self.silence()
        else:
            self.speaker.feed(number, "", True)
        self.display()

    def replay(self):
        if self.ask.answer() and not (self.voice.listening or self.voice.writing or self.ask.number):
            self.silence()
            self.speaker.begin(-1, self.prefs)
            self.speaker.feed(-1, self.ask.answer(), True)

    def speech(self, state):
        was = self.audio
        self.audio = state
        sentences = getattr(self.speaker, "sentences", None)
        if was == "Speaking" and not state and self.prefs["mode"] == 1 and sentences and sentences.cut:
            self.reveal = True                      # Not everything was said: show the writing.
            self.ask.draw()
        if was == "Speaking" and not state and not self.turn and self.prefs["follow"]:
            self.timer.start(self.prefs["follow"] * 1000)
        if state == "Voice unavailable" and self.hide_answer:
            self.prefs["mode"] = 2
            self.ask.draw()
        self.display()

    def follow(self):
        if (self.ask.isVisible() and self.panel.is_open and not self.voice.with_ai
                and not self.ask.box.text() and not self.ask.attached and not self.ask.number and not self.job
                and not self.voice.listening and not self.voice.writing and not self.audio):
            self.listen()
        self.display()

    # Stopping

    def silence(self):
        self.turn = None
        self.wake.stop()
        self.speaker.stop()
        self.timer.stop()
        self.display()

    def closed(self):
        """The page is hidden. Only an opted-in wake word keeps the microphone."""
        if self.comparison:
            self.comparison.cancel()
            self.comparison = None
        if not self.prefs["wake_closed"]:
            self.wake.stop()
        self.timer.stop()
        self.release()
        if self.job:
            self.serial += 1
            self.done = None
            self.job = ""
            if self.review:
                self.review.reject()
            self.display()

    def stop(self):
        """Stop everything that runs now."""
        self.serial += 1
        if self.comparison:
            self.comparison.cancel()
            self.comparison = None
        self.adapter.report = None
        self.holding = False
        self.done = None
        self.job = ""
        if self.review:
            self.review.reject()
        self.watch = None
        self.dismiss_plan()
        self.ask.halt()
        if self.voice.asked_by == "Ask" and (self.voice.listening or self.voice.writing):
            self.voice.cancel()
        self.silence()
        self.refresh_tray()

    def emergency(self):
        """The person said stop: also keep the microphone off until they ask for it again."""
        self.wake_paused = True
        self.stop()
        self.panel.job("keshav", None)
        if self.prefs["enabled"]:
            self.notice("Stopped" + (" · listening is paused" if self.prefs["wake_closed"] else ""))

    def forget(self):
        """Drop all that would go along with a question."""
        if self.comparison:
            self.stop()
        self.context.clear()
        self.consent.clear()
        self.watch = None
        self.dismiss_plan()
        self.refresh_tray()

    # Routing

    def stop_request(self, text):
        """Only an explicit stop can interrupt work. Never dispatch a second action."""
        if not self.prefs["enabled"]:
            return False
        clean = strip_name(text, self.prefs["name"])
        if route(clean, attached=True).kind != "stop":
            return False
        self.emergency()
        self.ask.box.clear()
        return True

    def route(self, text):
        """@return True when Keshav took care of the words, so the Ask page must not send them."""
        if not self.prefs["enabled"]:
            return False
        if self.job:
            if not self.stop_request(text):
                self.notice("Still working · press Stop to cancel")
            return True
        clean = strip_name(text, self.prefs["name"])
        if clean != text:
            self.ask.box.setText(clean)
        chat = self.chat()
        results = self.context.of(chat, "results")
        shared = [item for item in self.context.live(chat) if item.kind != "results"]
        found = route(clean, attached=bool(self.ask.attached), history=bool(self.ask.talk or shared or self.watch),
                      results=len(results[0].value) if results else 0)
        if found.kind == "answer":
            return False
        if found.kind == "stop":
            self.emergency()
        elif found.kind == "reset":
            self.forget()
            self.notice("Context cleared")
        elif found.kind == "remember":
            if not self.prefs["memory"]:
                self.notice("Not saved: saved preferences are off in Keshav settings")
                return False
            why = self.memory.add(found.text)
            self.notice(why or "Saved · see Keshav menu, Saved preferences")
        elif found.kind == "screen":
            self.screen()
            return True                             # The words stay until the look is sent.
        elif found.kind == "compare":
            self.compare_files((found.name, found.text))
            return True
        elif found.kind == "clarify":
            self.notice(f"Result {found.number} · say Read {found.number} or Open {found.number}"
                        if found.number else "Choose a number from the current results")
            return True
        elif found.kind == "pick":
            self.pick(results[0], found, clean)
            return True
        else:
            self.silence()
            try:
                self.action(found.verb, found.name)
            except (OSError, AttributeError, KeyError):
                self.notice("Windows could not open that")
            return True
        self.ask.box.clear()
        return True

    def review_read(self, flow, chat, path, response):
        event, decision = response
        try:
            def live():
                return (self.comparison is flow and self.chat() == chat and self.prefs["enabled"]
                        and not windows.locked() and not event.is_set())
            if live() and self.ask_yes(f"Read this local file for comparison?\n{path}") and live():
                decision.append(True)
        finally:
            event.set()

    def compare_files(self, names):
        from services.keshav_compare import Comparison
        engine = self.adapter.engine
        if engine is None or not hasattr(engine, "locations"):
            self.notice("Voice Commands v1 required · attach the two documents manually")
            return
        chat = self.chat()
        if self.context.live(chat):
            self.notice("Clear shared context first to isolate this comparison")
            return
        if windows.locked():
            return

        def consent(path):
            # Marshal the exact verified target to Qt. Never wait indefinitely on a closing window.
            event, decision = threading.Event(), []
            self.read_requested.emit(flow, chat, path, (event, decision))
            end = time.monotonic() + 85
            while not event.wait(.1):
                if self.comparison is not flow or windows.locked() or time.monotonic() >= end:
                    event.set()
                    return False
            return bool(decision) and self.comparison is flow and not windows.locked()

        try:
            flow = Comparison(lambda: tuple(engine.locations.roots), names, consent)
        except (ImportError, AttributeError):
            self.notice("Voice Commands v1 unavailable")
            return
        self.comparison = flow

        def ready(documents):
            if chat != self.chat() or self.context.live(chat):
                self.notice("Context changed · start the comparison again")
                return
            for doc in documents:
                self.context.add(Item("document", doc.name, doc, chat, "comparison", sensitivity="private"))
            self.refresh_tray()
            self.ask.box.setText("Compare the two attached documents. Cite each difference by file and location.")
            self.notice("Two files attached · review before sending")

        self.worker("Comparing files", lambda cancel: flow.run(lambda: cancel() or windows.locked()), ready)

    def worker(self, title, work, done):
        self.serial += 1
        token = self.serial
        self.job, self.done = title, done
        self.display()

        def run():
            try:
                value = work(lambda: self.serial != token)
            except docs.Unreadable as error:
                value = error
            except Exception as error:
                value = Failed(type(error).__name__)    # The kind only: the text may quote a file.
            try:
                self.result.emit(token, value)
            except RuntimeError:
                pass  # Qt has shut down
        threading.Thread(target=run, daemon=True).start()

    def finish(self, token, value):
        if token == self.serial and self.done:
            self.comparison = None
            done, self.done = self.done, None
            self.job = ""
            self.display()
            if value is None or isinstance(value, Failed):
                kind = f" ({value.kind})" if value else ""
                self.notice(f"Could not complete this request{kind}")
            elif isinstance(value, docs.Unreadable):
                self.notice(str(value))
            elif not windows.locked():
                done(value)

    # Apps and files

    def action(self, verb, name, kind="any", report=None):
        """@param report called with an Outcome, for a step of a plan."""
        asked = report is None                  # Typed or spoken, not a step the person clicked.
        report = report or (lambda outcome: self.notice(outcome.message) if outcome.state != "success" else None)
        if verb == "open" and (name in APPS or name in SETTINGS_NAMES):
            if asked and not self.ask_yes(f"Open {name}?"):
                return
            if windows.locked() or not launch(name):
                report(Outcome("execution_failure", f"Windows could not open {name}"))
                return
            self.ask.box.clear()
            report(Outcome("success", f"Opened {name}"))
            return
        if self.adapter.engine is not None:
            self.ask.box.clear()
            item = Step("find_files", name, kind)
            chat, ticket = self.chat(), self.serial
            for old in self.context.of(chat, "results"):
                self.context.remove(old.ref)

            def completed(outcome):
                if ticket != self.serial or chat != self.chat() or windows.locked():
                    return
                if outcome.state in ("multiple_matches", "clarification_required"):
                    matches = self.adapter.capture_results(item)
                    if matches:
                        self.context.add(Item("results", "Search", matches, chat, "engine"))
                        self.refresh_tray()
                report(outcome)
            self.adapter.find(item, completed, action="open" if verb == "open" else "find")
            return
        root = Path(self.prefs["root"])
        if not self.prefs["root"] or not root.is_absolute() or str(root).startswith("\\\\"):
            self.notice("Choose a local search folder in assistant settings")
            report(Outcome("permission_required", "Choose a local search folder in assistant settings"))
            return
        chat = self.chat()

        def work(cancel):
            items = find(root, name, cancel)
            if kind == "folder":
                return [item for item in items if item.is_dir()]
            wanted = EXTENSIONS.get(kind)
            return [item for item in items if not wanted or item.suffix.lower() in wanted]

        def pick(items):
            if not items:
                report(Outcome("not_found", "No supported matches in the search folder"))
                return
            self.context.add(Item("results", f"{len(items)} found", list(items), chat, str(root)))
            self.refresh_tray()
            report(Outcome("multiple_matches" if len(items) > 1 else "success", f"{len(items)} found", len(items)))
            paths = {f"{number}. {item.relative_to(root)}": item for number, item in enumerate(items, 1)}
            label, ok = QInputDialog.getItem(self.panel, "Keshav", "Choose an item to open", list(paths), 0, False)
            if ok and not windows.locked() and allowed(paths[label], root):
                if QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths[label]))):
                    self.ask.box.clear()
                else:
                    self.notice("Windows could not open this item")
        self.worker("Searching", work, pick)

    def pick(self, results, found, question):
        """"Open the second one" or "summarize the first one", after a search."""
        entry = results.value[found.number - 1]

        def resolve():
            if windows.locked() or results not in self.context.of(self.chat(), "results"):
                return None
            if results.source == "engine":
                return self.adapter.resolve_match(entry)
            return entry if allowed(entry, Path(results.source)) else None
        path = resolve()
        if path is None:
            self.notice("That item is no longer there")
        elif found.verb == "open":
            if self.ask_yes(f"Open {path.name}?") and resolve() == path:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
                self.ask.box.clear()
        else:
            def ask_about():
                if self.ask.put(question):
                    self.ask.box.clear()
            if results.source == "engine":
                if not self.ask_yes(f"Read {path.name} for this question?") or resolve() != path:
                    return
            self.attach_path(path, ask_about, resolve if results.source == "engine" else None)

    # Documents

    def attach_dialog(self):
        """@return whether a file was chosen."""
        kinds = " ".join("*" + suffix for suffix in sorted(docs.KINDS))
        path, _ = QFileDialog.getOpenFileName(self.panel, "Attach a document", self.prefs["root"],
                                              f"Documents and code ({kinds})")
        if path:
            self.attach_path(Path(path))
        return bool(path)

    def attach_path(self, path, then=None, validate=None):
        """Read a file on this PC. Nothing is sent until a question is."""
        if self.job or self.ask.number:
            self.notice("Wait for the current request, or stop it first")
            return
        chat = self.chat()

        def done(document):
            if validate and validate() != path:
                self.notice("Search result changed. Search again.")
                return
            if chat != self.chat():
                return
            item = Item("document", document.name, document, chat, str(path), sensitivity="private")
            self.context.add(item)
            self.refresh_tray()
            extra = (f" · {document.left_out} parts with secrets left out" if document.left_out else "")
            extra += " · only the first part of this long file" if document.cut else ""
            self.notice(f"Attached {document.name}{extra}")
            if then:
                then()
        self.worker("Reading", lambda cancel: docs.load(path, cancel), done)

    # Plans

    def refresh_tray(self):
        if not self.prefs["enabled"]:
            self.tray.show_items([])
            self.tray.show_step("")
            return
        chat = self.chat()
        items = []
        for item in self.context.live(chat):
            if item.kind == "document":
                unit = item.value.kind + ("s" if len(item.value.parts) != 1 else "")
                count = len({part.number for part in item.value.parts}) if item.value.kind in ("page", "slide") \
                    else len(item.value.parts)
                label = f"{item.label} · {count} {unit if item.value.kind in ('page', 'slide') else 'parts'}"
                tip = "Parts of this file go along with your questions in this chat."
            elif item.kind == "snapshot":
                label, tip = f"Snapshot · {int(item.age() // 60)} min", "Goes along with follow-up questions."
            else:
                label, tip = f"Results · {len(item.value)}", "Say “open the second one”. Names are not sent to AI."
            items.append((label, tip, lambda ref=item.ref: self.remove(ref)))
        if self.watch and (self.watch.chat != chat or not self.watch.left()):
            self.watch = None
        if self.watch:
            left = self.watch.left()
            items.append((f"Watching {self.watch.app} · {left // 60}:{left % 60:02d}",
                          "A new picture of this window is taken only when you send a question.", self.unwatch))
        self.tray.show_items(items)
        step = self.plan.current(chat) if self.plan else None
        if step is None:
            self.plan = None
        more = f"  ({self.plan.at + 1} of {len(self.plan.steps)})" if step and len(self.plan.steps) > 1 else ""
        self.tray.show_step(step.says() + more if step else "", not (step and self.plan.running))
        self.display()

    def remove(self, ref):
        self.context.remove(ref)
        self.refresh_tray()

    def unwatch(self):
        self.watch = None
        self.refresh_tray()

    def dismiss_plan(self):
        if self.plan:
            self.plan.cancel()
        self.plan = None
        self.tray.show_step("")

    def do_step(self):
        """The person clicked "Do it". One step, once."""
        plan = self.plan
        step = plan.start(self.chat()) if plan else None
        if step is None or self.job or windows.locked():
            if plan:
                plan.running = False
            self.refresh_tray()
            return
        self.refresh_tray()

        def report(outcome):
            if self.plan is plan:
                plan.finish(outcome)
                if outcome.state not in ("success", "multiple_matches", "searching"):
                    self.notice(outcome.message)
                self.refresh_tray()
        try:
            if step.tool == "open_app":
                self.action("open", step.query, report=report)
            elif step.tool == "find_files":
                self.action("find", step.query, step.kind, report=report)
            elif step.tool == "look_at_screen":
                sent = self.screen()
                report(Outcome("success" if sent else "cancelled", "Screen not shared"))
            else:
                chosen = self.attach_dialog()
                report(Outcome("success" if chosen else "cancelled", "No document attached"))
        except (OSError, AttributeError, KeyError):
            report(Outcome("execution_failure", "Windows could not do that step"))

    # Screen

    def blocked(self):
        return self.panel.blocked() | NEVER_CAPTURE

    def screen(self):
        """Take one reviewed look. @return whether the review dialog was shown."""
        question = self.ask.box.text().strip()
        chosen = self.panel.assistant.chosen()
        if (self.voice.listening or self.voice.writing or self.ask.number or self.job
                or self.ask.attached or not chosen or not self.permits()):
            self.notice("Choose an AI and finish any pending request or attachment first")
            return False
        if not question:
            question = "What can you see on my screen?"
        self.silence()
        choices = {label: (target, display) for label, target, display in sources()}
        if not choices or not self.panel.windows:
            self.notice("Screen capture requires Windows")
            return False
        label, ok = QInputDialog.getItem(self.panel, "Review screen", "Capture once", list(choices), 0, False)
        if not ok:
            return False
        target, display = choices[label]
        blocked = self.blocked()
        if not safe(target, blocked):
            self.notice("Close excluded or unidentified windows before sharing")
            return False
        try:
            windows.hide_from_capture(int(self.panel.notch.winId()), True)
            image = grab(target, display)
        except (RuntimeError, OSError):
            self.notice("Display disconnected")
            return False
        finally:
            self.panel.notch.follow_scenery()
        if image.isNull() or not safe(target, blocked):
            self.notice("Screen unavailable or window changed")
            return False
        link, model = chosen
        identity = (link.id, model, self.chat(), self.ask.box.text())
        scope = (link.kind, link.base, model)
        title = title_of(target[0]) if target else ""

        def review(vision):
            self.job = "Reviewing screen"
            self.display()
            dialog = self.review = Review(self.panel, image, link, model, context.here(*chosen), vision,
                                          window=bool(target))
            dialog.info.setText(dialog.info.text() + "\nQuestion · " + question[:100]
                                + ("…" if len(question) > 100 else ""))
            accepted = dialog.exec()
            self.review = None
            self.job = ""
            self.display()
            dialog.deleteLater()
            if not accepted or windows.locked():
                return
            after, fraction = dialog.after.currentData(), dialog.fraction

            def send(data):
                now = self.panel.assistant.chosen()
                if (not now or self.ask.number or self.ask.attached
                        or identity != (now[0].id, now[1], self.chat(), self.ask.box.text())):
                    self.notice("Context changed. Review the screen again.")
                    return
                kind = "Snapshot" if data[0] else "OCR text"
                if self.ask.put(question, f"{question}\n{kind} · one turn only", capture=data):
                    self.ask.box.clear()
                    self.keep_look(after, data, target, title, fraction, scope, label)
            picture, words = dialog.result_data
            if picture is None:
                send(("", words))
            else:
                self.worker("Preparing", lambda _: (jpeg(picture), ""), send)

        vision = by_name(link, model)
        if vision is None:              # Only the service knows. Ask it, without any of the picture.
            self.worker("Checking the model", lambda _: sees(link, model)[0], review)
        else:
            review(vision)
        return True

    def keep_look(self, after, data, target, title, fraction, scope, source):
        """Remember what the person chose in the review dialog for follow-up questions."""
        self.watch = None
        if after == "keep":
            if not self.context.add(Item("snapshot", "Snapshot", data, self.chat(), source,
                                         sensitivity="private", scope=scope)):
                self.notice("That text looks like a password or key, so it was not kept")
        elif after == "watch" and target and data[0]:
            self.watch = Watch(target, title, fraction, scope, self.chat())
        self.refresh_tray()

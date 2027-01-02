"""Ask page controls. All widget changes and permission decisions run on Qt's thread."""
import json
import os
import re
import threading
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QShortcut
from PySide6.QtWidgets import (QLabel, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QInputDialog, QLineEdit,
                               QMenu, QMessageBox, QSpinBox)

import windows
from services.chats import Chats
from services import context
from services.keshav import Speaker, command, find, allowed
from services.keshav_wake import Wake
from ui.elements import Button
from ui.keshav_screen import Review, sources, safe, jpeg

DEFAULTS = dict(temporary=False, enabled=False, name="Keshav", mode=2, brief=False, local=False,
                voice="", speed=0, volume=85, mic="", root="", threshold=80, follow=0)
MODES = ["Text only", "Voice · hide transcript", "Voice and text"]
SCREEN = re.compile(r"\b(?:my screen|on (?:the|this) screen|this (?:graph|chart|screen|window|dashboard))\b", re.I)
APPS = {"calculator": "calc.exe", "notepad": "notepad.exe", "paint": "mspaint.exe"}


class Keshav(QObject):
    result = Signal(int, object)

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
        self.saved_chats = self.ask.chats
        self.ask.installEventFilter(self)
        self.holding = False
        self.speaker = Speaker(self)
        self.wake = Wake(self)
        self.audio = self.waiting = self.job = ""
        self.serial = 0
        self.review = self.done = self.turn = None
        self.button = Button()
        self.button.setFixedHeight(28)
        self.button.setAccessibleName("Keshav assistant menu")
        self.button.setToolTip("Voice, screen and assistant settings")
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
        self.stopper.clicked.connect(self.stop)
        self.ask.ask_header.insertWidget(self.ask.ask_header.indexOf(self.button)+1, self.stopper)
        self.escape = QShortcut("Ctrl+Shift+.", self.ask)
        self.escape.activated.connect(self.stop)
        self.wake.status.connect(self.wake_status)
        self.wake.heard.connect(self.woken)
        self.ask.box.textChanged.connect(self.draft_changed)
        self.speaker.state.connect(self.speech)
        self.voice.changed.connect(self.recording)
        panel.assistant.part.connect(self.speaker.feed)
        panel.assistant.ended.connect(self.ended)
        self.result.connect(self.finish)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.follow)
        self.apply()

    @property
    def hide_answer(self):
        return self.prefs["enabled"] and self.prefs["mode"] == 1

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Hide:
            self.closed()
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
            self.ask.show_chat()
        self.voice.local_only = self.prefs["local"]
        self.voice.ear.device_id = self.prefs["mic"]
        self.display()
        self.ask.draw()

    def display(self):
        v = self.voice
        mic = ("Listening" if v.listening else "Transcribing" if v.writing else "") if v.asked_by == "Ask" else ""
        state = mic or self.job or self.waiting or self.audio or ("Thinking" if self.turn else "")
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

    def menu(self):
        menu = QMenu(self.button)
        menu.addAction("Assistant settings…", self.configure)
        if self.prefs["enabled"]:
            menu.addAction("Talk now", self.listen)
            menu.addAction("Review my screen…", self.screen)
            menu.addAction("Read last answer", self.replay)
            menu.addAction("Mute" if self.prefs["mode"] else "Speak answers", self.mute)
            menu.addAction("Listen for “Hey Keshav” once · 5 min", self.arm)
            menu.addAction("Stop all", self.stop)
        menu.exec(self.button.mapToGlobal(self.button.rect().bottomLeft()))
        menu.deleteLater()
        self.display()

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
                           ("brief", "Speak first two sentences only")]:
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
            self.save()

    def mute(self):
        self.silence()
        self.prefs["mode"] = 0 if self.prefs["mode"] else 2
        self.save()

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

    def wake_status(self, state):
        self.waiting = state
        self.display()

    def draft_changed(self):
        if self.ask.box.text():
            self.wake.stop()
            self.timer.stop()

    def woken(self):
        if (self.ask.isVisible() and self.panel.is_open and not self.ask.box.text()
                and not self.ask.attached and not self.voice.with_ai):
            self.listen()

    def listen(self):
        if not self.prefs["enabled"] or windows.locked() or self.job:
            return
        if self.voice.asked_by != "Ask" and (self.voice.listening or self.voice.writing):
            return
        self.panel.open_page("Ask")
        self.panel.notch.expand()
        self.ask.halt()
        self.voice.toggle("Ask")

    def recording(self):
        if self.voice.listening or self.voice.writing:
            self.silence()
        self.display()

    def begin(self, number):
        self.silence()
        if self.prefs["enabled"]:
            self.turn = number
            if self.prefs["mode"] and not (self.voice.listening or self.voice.writing):
                self.speaker.begin(number, self.prefs)
        self.display()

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

    def silence(self):
        self.turn = None
        self.wake.stop()
        self.speaker.stop()
        self.timer.stop()
        self.display()

    def closed(self):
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
        self.serial += 1
        self.holding = False
        self.done = None
        self.job = ""
        if self.review:
            self.review.reject()
        self.ask.halt()
        if self.voice.asked_by == "Ask" and (self.voice.listening or self.voice.writing):
            self.voice.cancel()
        self.silence()

    def route(self, text):
        if not self.prefs["enabled"]:
            return False
        if self.job:
            return True
        prefix = re.match(r"^(?:hey\s+)?keshav[,! ]+(.+)$", text, re.I)
        if prefix:
            text = prefix[1].strip()
            self.ask.box.setText(text)
        if SCREEN.search(text):
            self.screen()
            return True
        task = command(text)
        if task:
            self.silence()
            commands = getattr(self.panel, "voice_commands", None)
            if commands and task[1] not in {"settings", "windows settings"}:
                if QMessageBox.question(self.panel, "Keshav", "Pass this command to local Search?") == QMessageBox.Yes:
                    if not windows.locked():
                        self.ask.box.clear()
                        self.panel.open_search()
                        commands.spoken(re.sub(r"^locate ", "find ", text, flags=re.I))
                return True
            try:
                self.action(*task)
            except (OSError, AttributeError, KeyError):
                self.notice("Windows could not open that app")
            return True
        return False

    def worker(self, title, work, done):
        self.serial += 1
        token = self.serial
        self.job, self.done = title, done
        self.display()

        def run():
            try:
                value = work(lambda: self.serial != token)
            except Exception:
                value = None
            try:
                self.result.emit(token, value)
            except RuntimeError:
                pass  # Qt has shut down
        threading.Thread(target=run, daemon=True).start()

    def finish(self, token, value):
        if token == self.serial and self.done:
            done, self.done = self.done, None
            self.job = ""
            self.display()
            if value is None:
                self.notice("Could not complete this request")
            elif not windows.locked():
                done(value)

    def action(self, verb, name):
        if verb == "open" and name in {*APPS, "settings", "windows settings"}:
            if QMessageBox.question(self.panel, "Keshav", f"Open {name}?") == QMessageBox.Yes and not windows.locked():
                if name in APPS:
                    os.startfile(str(Path(os.environ["SystemRoot"])/"System32"/APPS[name]))
                else:
                    QDesktopServices.openUrl(QUrl("ms-settings:"))
                self.ask.box.clear()
            return
        root = Path(self.prefs["root"])
        if not self.prefs["root"] or not root.is_absolute() or str(root).startswith("\\\\"):
            self.notice("Choose a local search folder in assistant settings")
            return

        def pick(items):
            if not items:
                self.notice("No supported matches in the search folder")
                return
            paths = {str(item.relative_to(root)): item for item in items}
            label, ok = QInputDialog.getItem(self.panel, "Keshav", "Choose an item to open", list(paths), 0, False)
            if ok and not windows.locked() and allowed(paths[label], root):
                if QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths[label]))):
                    self.ask.box.clear()
                else:
                    self.notice("Windows could not open this item")
        self.worker("Searching", lambda cancel: find(root, name, cancel), pick)

    def screen(self):
        question = self.ask.box.text().strip()
        chosen = self.panel.assistant.chosen()
        if (self.voice.listening or self.voice.writing or self.ask.number or self.job
                or self.ask.attached or not chosen or not self.permits()):
            self.notice("Choose an AI and finish any pending request or attachment first")
            return
        if not question:
            question = "What can you see on my screen?"
        self.silence()
        choices = {label: (target, display) for label, target, display in sources()}
        if not choices or not self.panel.windows:
            self.notice("Screen capture requires Windows")
            return
        label, ok = QInputDialog.getItem(self.panel, "Review screen", "Capture once", list(choices), 0, False)
        if not ok:
            return
        target, display = choices[label]
        blocked = self.panel.blocked() | {"keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe",
                                         "credentialuibroker.exe", "consent.exe"}
        if not safe(target, blocked):
            self.notice("Close excluded or unidentified windows before sharing")
            return
        try:
            windows.hide_from_capture(int(self.panel.notch.winId()), True)
            image = display.grabWindow(target[0] if target else 0).toImage()
        except RuntimeError:
            self.notice("Display disconnected")
            return
        finally:
            self.panel.notch.follow_scenery()
        if image.isNull() or not safe(target, blocked):
            self.notice("Screen unavailable or window changed")
            return
        link, model = chosen
        identity = (link.id, model, self.ask.chats.current["id"], self.ask.box.text())
        self.job = "Reviewing"
        self.display()
        dialog = self.review = Review(self.panel, image, link, model, context.here(*chosen))
        dialog.info.setText(dialog.info.text() + "\nQuestion · " + question[:100] + ("…" if len(question) > 100 else ""))
        accepted = dialog.exec()
        self.review = None
        self.job = ""
        self.display()
        dialog.deleteLater()
        if not accepted or windows.locked():
            return

        def send(data):
            now = self.panel.assistant.chosen()
            if (not now or self.ask.number or self.ask.attached
                    or identity != (now[0].id, now[1], self.ask.chats.current["id"], self.ask.box.text())):
                self.notice("Context changed. Review the screen again.")
                return
            kind = "Snapshot" if data[0] else "OCR text"
            if self.ask.put(question, f"{question}\n{kind} · one turn only", capture=data):
                self.ask.box.clear()
        picture, words = dialog.result_data
        if picture is None:
            send(("", words))
        else:
            self.worker("Preparing", lambda _: (jpeg(picture), ""), send)

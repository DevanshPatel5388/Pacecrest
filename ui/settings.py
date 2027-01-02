"""The Settings page: short groups on the left, their options on the right."""
from PySide6.QtCore import QEvent, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QSlider,
                               QStackedLayout, QVBoxLayout, QWidget)

from services.hud import HOLDS
from services.shortcuts import ACTIONS, KEYS, spell
from services.voice import MODEL_SIZE, TONGUES
from services.guard import EXPIRY, UNDO
from services.store import packaged
from ui.elements import QUIET, WHITE, Button, Choice, Element, IconButton, Switch, font
from ui.icons import icon
from ui.ink import veil
from version import VERSION

GROUPS = {"Look": "sun", "Notch": "home", "System HUD": "louder", "Music and calendar": "note", "Voice": "mic", "Shortcuts": "keys",
          "Privacy and backup": "shield"}
SIZES = {"Normal size": 1.0, "Larger": 1.15, "Largest": 1.3}
WRITERS = ("This PC", "My connected AI")
LOOKS = ("Dark", "Light", "Same as Windows")


class GroupButton(Element, QPushButton):
    """One group in the list on the left."""
    squeeze = 0.03

    def __init__(self, name, mark):
        super().__init__()
        self.name, self.mark = name, mark
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setAccessibleName(name)
        self.setFixedSize(186, 38)

    def paintEvent(self, event):
        p = self.begin()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked()
        shade = 40 if on else int(20 * self.lift.value)
        p.setPen(veil(150) if self.hasFocus() else Qt.NoPen)
        p.setBrush(veil(shade))
        p.drawRoundedRect(box, 12, 12)
        color = WHITE if on else QUIET
        p.drawPixmap(12, 11, icon(self.mark, 16, color, 3.0))
        p.setPen(QColor(color))
        p.setFont(font(13, QFont.DemiBold if on else QFont.Medium))
        p.drawText(box.adjusted(38, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, self.name)


class KeyBox(Button):
    """Shows the keys of a shortcut. A click waits for new ones."""
    chosen = Signal(str)
    waiting = Signal(bool)
    refused = Signal(str)

    def __init__(self, name):
        super().__init__("Off")
        self.keys, self.listening, self.free = "", False, True
        self.setAccessibleName(name)
        self.setFixedWidth(224)
        self.clicked.connect(self.listen)

    def show_keys(self, keys, free=True):
        """@param free False when another program holds these keys."""
        self.keys, self.free = keys, free
        self.setText("Press the keys\u2026" if self.listening else keys.replace("+", " + ") + ("" if free else "  \u2022  taken") or "Off")
        self.setToolTip("" if free else "Another app uses these keys. Choose others.")

    def listen(self):
        self.listening = True
        self.setFocus()
        self.waiting.emit(True)
        self.show_keys(self.keys, self.free)

    def end(self):
        if self.listening:
            self.listening = False
            self.waiting.emit(False)
            self.show_keys(self.keys, self.free)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.end()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.end()

    def event(self, event):
        # Tab and Space are ordinary keys here, not a way to move on or to click.
        if self.listening and event.type() == QEvent.ShortcutOverride:
            event.accept()
            return True
        if self.listening and event.type() == QEvent.KeyPress:
            self.take(event)
            event.accept()
            return True
        if self.listening and event.type() == QEvent.KeyRelease:
            event.accept()
            return True
        return super().event(event)

    def take(self, event):
        key = event.key()
        if key in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr):
            return
        if key == Qt.Key_Escape:
            self.end()
            return
        if key in (Qt.Key_Backspace, Qt.Key_Delete):
            self.end()
            self.chosen.emit("")
            return
        held = event.modifiers()
        mods = [name for name, flag in (("Ctrl", Qt.ControlModifier), ("Alt", Qt.AltModifier), ("Shift", Qt.ShiftModifier))
                if held & flag]
        text = spell(mods, event.nativeVirtualKey() or self.code(key))
        if not text:
            self.refused.emit("Use Ctrl or Alt with a letter, a number, Space or an arrow, or a function key")
            return
        self.end()
        self.chosen.emit(text)

    @staticmethod
    def code(key):
        """The Windows code of a Qt key, for keyboards that do not tell it."""
        if Qt.Key_F1 <= key <= Qt.Key_F24:
            return 0x70 + key - Qt.Key_F1
        named = {Qt.Key_PageUp: "PageUp", Qt.Key_PageDown: "PageDown", Qt.Key_End: "End", Qt.Key_Home: "Home",
                 Qt.Key_Left: "Left", Qt.Key_Up: "Up", Qt.Key_Right: "Right", Qt.Key_Down: "Down",
                 Qt.Key_Insert: "Insert"}
        return KEYS[named[key]] if key in named else int(key) if key < 0x100 else 0


class SettingsPage(QWidget):
    """Lays out the options. The panel decides what they do."""
    said = Signal(str)

    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 6, 0, 0)
        row.setSpacing(24)
        side = QVBoxLayout()
        side.setSpacing(4)
        row.addLayout(side)
        room = QWidget()
        room.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.stack = QStackedLayout(room)
        row.addWidget(room, 1)
        self.groups, self.columns = {}, {}
        for name, mark in GROUPS.items():
            button = self.groups[name] = GroupButton(name, mark)
            page = QWidget()
            column = self.columns[name] = QVBoxLayout(page)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(7)
            self.stack.addWidget(page)
            button.clicked.connect(lambda checked=False, n=name: self.show_group(n))
            side.addWidget(button)
        side.addStretch()
        self.tour = Button("Take the tour")
        side.addWidget(self.tour)
        self.quit = Button("Exit Pacecrest")
        side.addWidget(self.quit)

        self.build_look(self.columns["Look"])
        self.build_notch(self.columns["Notch"])
        self.build_hud(self.columns["System HUD"])
        self.build_media(self.columns["Music and calendar"])
        self.build_voice(self.columns["Voice"])
        self.build_keys(self.columns["Shortcuts"])
        self.build_data(self.columns["Privacy and backup"])
        for column in self.columns.values():
            column.addStretch()
        self.show_group("Look")

    def show_group(self, name):
        self.groups[name].setChecked(True)
        self.stack.setCurrentIndex(list(GROUPS).index(name))

    def head(self, column, text):
        label = QLabel(text)
        label.setObjectName("group")
        column.addWidget(label)

    def hint(self, column, text):
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        column.addWidget(label)
        return label

    def switch(self, column, text, on=False, tip=""):
        box = Switch(text)
        box.setChecked(on)
        box.setToolTip(tip)
        column.addWidget(box)
        return box

    def line(self, column, *parts):
        row = QHBoxLayout()
        row.setSpacing(8)
        for part in parts:
            row.addWidget(part) if isinstance(part, QWidget) else row.addStretch() if part is None else \
                row.addWidget(QLabel(part))
        column.addLayout(row)
        return row

    def build_look(self, column):
        self.mode, self.themes, self.scale = Choice(), Choice(), Choice()
        self.mode.addItems(LOOKS)
        self.themes.addItems(["Aurora", "Glacier", "Ember"])
        self.scale.addItems(SIZES)
        for box, name in ((self.mode, "Dark or light"), (self.themes, "Colors"), (self.scale, "Size")):
            box.setAccessibleName(name)
        self.apply = Button("Restart to apply")
        self.apply.setObjectName("primary")
        self.apply.hide()
        self.line(column, self.mode, self.themes, self.scale, self.apply, None)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(175, 255)
        self.opacity.setAccessibleName("Glass opacity")
        self.opacity.setMinimumHeight(24)
        self.line(column, "Glass opacity", self.opacity)
        self.tint = self.switch(column, "Tint the glass with the colors of the album cover", True)
        self.blur = self.switch(column, "See the desktop through the glass", True)
        self.live = self.switch(column, "Live glass (leaves open Pacecrest out of screenshots)")
        self.strong = self.switch(column, "Stronger contrast", tip="Clearer text and edges, less see-through glass.")
        self.reduce = self.switch(column, "Reduce motion")

    def build_notch(self, column):
        self.above = QVBoxLayout()     # Desktop puts the display, the position and its switches here.
        self.above.setSpacing(7)
        column.addLayout(self.above)
        self.tuck = self.switch(column, "Tuck the notch away when a window is under it", True)
        self.hover = self.switch(column, "Open when the pointer rests on the notch", True,
                                 "Over a window, the notch still waits for a click.")
        self.over = self.switch(column, "Show messages over windows", True,
                                "The notch comes out for two seconds. Your clicks still reach the window.")
        self.todo = self.switch(column, "Show the to-do list on the desktop", True)
        self.recent = self.switch(column, "Show workspaces to resume on Home", True)

    def build_hud(self, column):
        """What the closed notch says about Windows: volume, brightness, power and the like."""
        self.hud = self.switch(column, "Show volume, brightness and other changes in the notch", True,
                               "Off leaves only what Windows shows itself.")
        self.hud_kinds = {}
        rows = ((("sound", "Sound", "Volume, mute, microphone mute and the device that plays"),
                 ("screen", "Brightness", "Of the built-in screen"),
                 ("keys", "Lock keys", "Caps Lock, Num Lock and Scroll Lock")),
                (("power", "Battery", "Charger, battery saver, and a warning at 20% and 10%"),
                 ("bluetooth", "Bluetooth", "Devices that connect or leave"),
                 ("progress", "Progress", "Recording, conversions, downloads and phone transfers")))
        for row in rows:
            boxes = []
            for kind, text, tip in row:
                box = self.hud_kinds[kind] = Switch(text)
                box.setChecked(True)
                box.setToolTip(tip)
                boxes.append(box)
            self.line(column, *boxes, None)
        self.battery, self.bluetooth = self.hud_kinds["power"], self.hud_kinds["bluetooth"]
        self.hud_hold = Choice()
        self.hud_hold.addItems(list(HOLDS))
        self.hud_hold.setCurrentIndex(1)
        self.hud_hold.setAccessibleName("How long a change stays")
        self.hud_full = Switch("Not over full screen apps")
        self.hud_full.setChecked(True)
        self.hud_full.setToolTip("Matters when \u201cHide notch in full screen\u201d is off.")
        self.line(column, self.hud_hold, self.hud_full, None)
        self.hint(column, "Windows still shows its own volume and brightness popup; Pacecrest does not change it. "
                          "Animation follows Reduce motion under Look.")

    def build_media(self, column):
        self.head(column, "Music")
        self.player = self.switch(column, "Show media player on the notch", True)
        self.lyrics = self.switch(column, "Find synced lyrics online (LRCLIB)",
                                  tip="Sends the title and artist of what you play to lrclib.net.")
        self.strip = self.switch(column, "Show the current line on the closed notch", True)
        self.forget_timing = Button("Clear saved lyrics timing")
        self.forget_timing.setToolTip("Forget the Earlier and Later corrections made for single songs")
        column.addWidget(self.forget_timing, 0, Qt.AlignLeft)
        column.addSpacing(6)
        self.head(column, "Calendar")
        self.calendar = QLineEdit()
        self.calendar.setPlaceholderText("Private iCal link, or choose an .ics file")
        self.calendar.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        choose = Button("File\u2026")
        choose.clicked.connect(self.choose_calendar)
        self.use = Button("Use")
        self.line(column, self.calendar, choose, self.use)
        self.remind = self.switch(column, "Remind me 5 minutes before an event", True)
        self.hint(column, "The link opens your calendar. Pacecrest stores it encrypted and only reads from it.")

    def build_voice(self, column):
        self.hint(column, "Click a microphone on Ask, Translate or Notes, then speak. Pacecrest listens only then. It stops "
                          "when you click again or close the notch, and after 5 minutes. Recordings are not kept.")
        self.writer, self.tongue = Choice(), Choice()
        self.writer.addItems(WRITERS)
        self.tongue.addItems(TONGUES)
        self.writer.setAccessibleName("Who writes down what you say")
        self.tongue.setAccessibleName("The language you speak")
        self.line(column, "Written down by", self.writer, None)
        self.line(column, "Language", self.tongue, None)
        self.about_voice = self.hint(column, "")
        self.get_voice, self.drop_voice = Button(f"Download ({MODEL_SIZE} MB)"), Button("Delete the download")
        self.get_voice.setObjectName("primary")
        self.connect_ai = Button("Connect an AI")
        self.connect_ai.setObjectName("primary")
        self.mic_access = Button("Microphone access in Windows")
        self.line(column, self.get_voice, self.connect_ai, self.drop_voice, self.mic_access, None)
        self.command_places = Button("Voice command locations and aliases")
        self.line(column, self.command_places, None)
        self.hint(column, "Voice commands in Search always stay on this PC. Choose folders they can find.")
        self.speak_send = self.switch(column, "Send my question as soon as I stop speaking", True,
                                      "When this is off, your words wait in the box until you press Enter.")

    def show_voice(self, voice, names):
        """Say what the voice needs. @param names the connected AIs that can listen."""
        ai = voice.with_ai
        if ai:
            text = (f"{names[0]} writes it down, so your voice is sent there. More accurate, above all in other languages."
                    if names else "Groq, Gemini and Mistral can do this for free, OpenAI for a small price. Connect one first.")
        elif not voice.engine.is_file():
            text = "This copy of Pacecrest has no speech reader. Choose your AI instead."
        elif voice.has_model:
            text = "Ready. Free and private: your voice never leaves this PC."
        else:
            text = ("Free and private: your voice never leaves this PC. It needs one download from huggingface.co. "
                    "Good for clear speech; your AI is more accurate in other languages.")
        self.about_voice.setText(text)
        self.get_voice.setVisible(not voice.has_model and voice.engine.is_file())
        self.drop_voice.setVisible(voice.has_model)
        self.connect_ai.setVisible(ai and not names)
        if not voice.loading:
            self.get_voice.setText(f"Download ({MODEL_SIZE} MB)")
            self.get_voice.updateGeometry()

    def show_load(self, percent, trouble):
        if trouble:
            self.said.emit(trouble)
        elif percent < 100:
            self.get_voice.setText(f"{percent}% \u2022 Stop")
            self.get_voice.updateGeometry()
        else:
            self.said.emit("Ready. Click a microphone and speak.")

    def build_keys(self, column):
        self.hint(column, "These keys work in every app. Click a box, then press the new keys. "
                          "Backspace turns a shortcut off, Esc keeps it as it was.")
        self.keys = {}
        for name, (does, _) in ACTIONS.items():
            box = self.keys[name] = KeyBox(does)
            box.refused.connect(self.said)
            undo = IconButton("undo", "Use the original keys", 30, 15)
            undo.clicked.connect(lambda checked=False, b=box, n=name: b.chosen.emit(ACTIONS[n][1]))
            self.line(column, does, None, box, undo)

    def build_data(self, column):
        self.head(column, "Backup")
        self.hint(column, "One file with your tasks, notes, snippets, pinned clips, sites, calendar link and settings, "
                          "locked with a password. Your AI key stays out. Without the password nobody can open it, "
                          "not even you.")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Password for the backup (8 characters or more)")
        self.password.setAccessibleName("Password for the backup")
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setMaxLength(200)
        self.see = Button("Show")
        self.see.setCheckable(False)
        self.see.clicked.connect(self.show_password)
        self.backup, self.restore = Button("Save\u2026"), Button("Restore\u2026")
        self.line(column, self.password, self.see, self.backup, self.restore)
        self.sure = Button("Replace and restart")
        self.sure.setObjectName("primary")
        self.keep = Button("Cancel")
        self.asking = QWidget()
        inside = QHBoxLayout(self.asking)
        inside.setContentsMargins(0, 0, 0, 0)
        self.question = QLabel()
        inside.addWidget(self.question, 1)
        inside.addWidget(self.sure)
        inside.addWidget(self.keep)
        self.asking.hide()
        self.keep.clicked.connect(self.asking.hide)
        column.addWidget(self.asking)
        column.addSpacing(6)
        self.updates = self.switch(column, f"Tell me about new versions (this is {VERSION})", True,
                                   "Asks GitHub once a day. Nothing is downloaded or installed by itself.")
        if packaged():                  # The Store updates its own apps.
            self.updates.hide()
            column.itemAt(column.count() - 1).widget().hide()
        self.build_privacy(column)

    def build_privacy(self, column):
        self.head(column, "Clipboard privacy")
        self.always = self.switch(column, "Always keep my clipboard history",
                                  tip="Capture starts by itself every time Pacecrest starts.")
        self.hint(column, "Your last 24 copies stay in memory and are gone when you exit. Pinned clips stay.")
        self.protect = self.switch(column, "Keep passwords, keys and card numbers out of the history", True,
                                   "Checked on this PC. No check finds every secret.")
        self.expiry, self.undo_for = Choice(), Choice()
        self.expiry.addItems(list(EXPIRY))
        self.expiry.setCurrentText("Remove it after 60 seconds")
        self.undo_for.addItems(list(UNDO))
        self.expiry.setAccessibleName("What happens to a secret on the Windows clipboard")
        self.undo_for.setAccessibleName("Time to undo Clear history")
        self.line(column, "A copied secret", self.expiry, None)
        self.line(column, "Undo after Clear history", self.undo_for, None)
        self.hello = self.switch(column, "Ask Windows Hello before bringing cleared items back", True,
                                 "Used when Windows Hello is set up on this PC.")
        self.hello_chosen = False       # whether the person ever set it
        self.hello.toggled.connect(lambda _: setattr(self, "hello_chosen", True))
        self.hint(column, "Pacecrest never captures copies from these apps, and never pastes into them.")
        self.exclusions = QLineEdit("keepass.exe, keepassxc.exe, 1password.exe, bitwarden.exe")
        self.exclusions.setAccessibleName("Private apps")
        column.addWidget(self.exclusions)
        self.win_clipboard = Button("Windows clipboard settings")
        self.wipe = Button("Delete all clipboard data\u2026")
        self.line(column, self.win_clipboard, self.wipe, None)
        self.wiping = QWidget()
        inside = QHBoxLayout(self.wiping)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(QLabel("Delete the history and every pinned clip? This cannot be undone."), 1)
        self.wipe_yes, self.wipe_no = Button("Delete"), Button("Cancel")
        self.wipe_yes.setObjectName("primary")
        inside.addWidget(self.wipe_yes)
        inside.addWidget(self.wipe_no)
        self.wiping.hide()
        column.addWidget(self.wiping)
        self.wipe.clicked.connect(self.wiping.show)
        self.wipe_no.clicked.connect(self.wiping.hide)
        self.wipe_yes.clicked.connect(self.wiping.hide)
        self.hint(column, "Windows can keep its own clipboard history and sync it. Pacecrest cannot remove "
                          "what is already there.")

    def show_password(self):
        hidden = self.password.echoMode() == QLineEdit.Password
        self.password.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
        self.see.setText("Hide" if hidden else "Show")

    def hideEvent(self, event):
        super().hideEvent(event)
        self.asking.hide()
        self.wiping.hide()

    def choose_calendar(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a calendar", "", "Calendar (*.ics)")
        if path:
            self.calendar.setText(path)
            self.use.click()

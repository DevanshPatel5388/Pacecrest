"""Pacecrest: starts the app and connects the pages, the services and the notch."""
import json
import os
import sys
import time
import uuid

# PyInstaller child processes must divert before application/Qt initialization.
if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QIODevice, QMimeData, QPoint, QSaveFile, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractScrollArea, QApplication, QFileDialog, QHBoxLayout, QListWidgetItem,
                               QWidget)

from bundle import bundle
from clip_actions import actions_for
from desktop import Desktop, app_icon, fullscreen, light_theme
from history import Clip, History
from project_store import decode, encode, protect
from projects import Projects
from quick import quick_actions
from services import again, backup, hud, smart
from services.agenda import Agenda
from services.assistant import Assistant
from services.chats import Chats
from services.local import Engine
from services.camera import Camera
from services.convert import OFFICE, PDF, Converter, fits
from services.countdown import asked, spell
from services.commands import Locations
from services.finder import Row, find
from services.guard import EXPIRY, HELD, NOTICE, UNDO, Guard
from services.hello import NONE, Hello
from services.sensitive import LONGEST, SENSITIVE, UNCLASSIFIED, classify, redact
from services.former import bring_all, data_folder
from services.lastplayed import LastPlayed
from services.launch import Launch
from services.library import Library, Snippets
from services.workspaces import Workspaces
from services.lyrics import Lyricist, Timing
from services.maths import answer
from services.media import MediaWorker
from services.notes import Notes
from services.phone import PhoneLink
from services.places import Places
from services.power import Power
from services.reader import Reader
from services.reminders import Reminders
from services.single import Only, call_other
from services.soundwatch import SoundWatch
from services import store
from services.system import SystemWatch
from services.updates import PAGE, Updates
from services.voice import TONGUES, Voice
from tasks import Tasks
from ui.ask import AskPage, TranslatePage
from ui.clipboard import ClipboardPage
from ui.commands import Commands
from ui.documents import DocumentsPage
from ui.elements import BLUE, Button, Glide, IconButton
from ui.home import HomePage
from ui.launch import LaunchBar, LaunchEditor
from ui.lyrics import LyricsPage
from ui.ink import AMBER, LEAF, PAPER, look
from ui.material import cover_colors
from ui.notch import OPEN_WIDTH, Notch
from ui.notes import NotesPage
from ui.pages import Pages
from ui.pdfeditor import PdfEditor
from ui.phone import PhonePage, secret
from ui.physics import clock
from ui.search import SearchPage
from ui.settings import LOOKS, SIZES, SettingsPage
from ui.shelf import ShelfPage
from ui.snippets import SnippetsPage
from ui.workspaces import WorkspacesPage
from ui.status import Gauges, StatusLine
from ui.style import style
from ui.tabs import MORE, MorePage, SearchDoor, TabBar
from ui.today import TodayPage
from ui.voice import MicButton
from ui.welcome import WelcomePage
from windows import Hotkeys, SessionWatch, excluded, keep_clipboard, locked, zoom

HEADER, FOOTER, SIDE = 46, 30, 24
HEIGHTS = {"Clipboard": 372, "Documents": 420, "Shelf": 372, "Snippets": 372, "Projects": 420, "Workspaces": 420,
           "More": 334, "Phone": 432, "Settings": 436, "Notes": 372, "Welcome": 404, "Lyrics": 324, "Today": 334,
           "Ask": 432, "Translate": 372}
TABS = ["Home", "Today", "Ask", "Clipboard", "Shelf"]     # always there. The person may pin those of MORE.
TALL_ASK = 640      # the Ask page when the person wants more room
SEARCH_WIDTH = 640
UNDER_RICH = LONGEST * 4         # bytes of rich text that are checked
INSIDE = {"Lyrics": "Home", "Translate": "Ask", "Workspaces": "Projects"}   # pages without a tab, and the tab they belong to
BARE = ("Search", "Welcome")       # pages without the row of tabs
SWIPE = 120                 # wheel units sideways that count as one page


class Pacecrest(QWidget):
    """The open content of the notch, and the place where features meet."""

    def __init__(self):
        super().__init__()
        self.history = History()
        self.pins = self.history.pins
        self.cb = QApplication.clipboard()
        self.guard = Guard(self.cb, self)       # Before anything else listens to the clipboard.
        self.guard.emptied.connect(lambda: self.tell("Sensitive item removed from the clipboard", "shield", 0))
        self.guard.gone.connect(self.recovery_gone)
        self.hello = Hello(self)
        self.held_stamp = None                  # the clipboard state that was held back
        self.restore_clear = None
        self.visible_clips = []
        self.windows = QApplication.platformName() == "windows"
        if self.windows:
            bring_all()  # Before anything reads its file.
        folder = data_folder()
        QApplication.setWindowIcon(app_icon())
        self.folder = folder
        self.media = None
        self.power = Power(self)
        self.memory = LastPlayed(folder / "lastplayed.dat", protect) if self.windows else None
        self.agenda = Agenda(folder / "agenda.dat" if self.windows else None, protect, self)
        self.reminders = Reminders(self.agenda, self)
        self.camera = Camera(self)
        self.region = None
        self.reader = Reader(self)
        self.reader.done.connect(self.words_read)
        self.reader.failed.connect(lambda why: self.tell(why, "text", 1))
        self.browse = QDesktopServices.openUrl

        self.tabs = Pages()
        self.build_frame()
        self.home = HomePage(self.agenda, self.camera)
        self.tabs.addTab(self.home, "Home")
        self.lyricist = Lyricist(self, timing=Timing(folder / "lyrics_timing.dat" if self.windows else None, protect))
        self.lyrics = LyricsPage(self.lyricist)
        self.tabs.addTab(self.lyrics, "Lyrics")
        self.notch = Notch(self)
        self.glass = self.notch.glass
        self.launch = Launch(folder / "launch.dat" if self.windows else None, protect, self)
        self.launch.failed.connect(self.status.setText)
        self.sites = LaunchBar(self.launch)
        self.site_editor = LaunchEditor(self.launch, self.glass)
        self.sites.opened.connect(self.open_site)
        self.sites.edit.connect(self.site_editor.open)
        self.build_clipboard()
        self.library = Library(folder / "library.dat" if self.windows else None, protect, self)
        self.library.failed.connect(self.status.setText)
        self.shelf_page = ShelfPage(self.library, self.cb)
        self.shelf_page.copy.connect(self.write)
        self.shelf_page.said.connect(self.status.setText)
        self.shelf_page.removed.connect(self.offer_undo)
        self.shelf = self.shelf_page.files
        self.tabs.addTab(self.shelf_page, "Shelf")
        self.snippets = Snippets(self.library, self)
        self.snippet_page = SnippetsPage(self.snippets)
        self.snippet_page.copy.connect(self.write)
        self.snippet_page.removed.connect(lambda back: self.offer_undo(back, "Undo delete"))
        self.tabs.addTab(self.snippet_page, "Snippets")
        if self.library.broken:
            QTimer.singleShot(0, lambda: self.status.setText("Shelf and snippets cannot be read \u2022 changes are not saved this time"))
        self.projects = Projects(self)
        self.tabs.addTab(self.projects, "Projects")
        self.workspaces = Workspaces(folder / "workspaces.dat" if self.windows else None, protect, self)
        self.workspaces.failed.connect(self.status.setText)
        self.workspace_page = WorkspacesPage(self, self.workspaces)
        self.tabs.addTab(self.workspace_page, "Workspaces")
        self.notes = Notes(folder / "notes.dat" if self.windows else None, protect, self)
        self.notes.failed.connect(self.status.setText)
        self.note_page = NotesPage(self.notes)
        self.note_page.copy.connect(self.copy_text)
        self.note_page.removed.connect(self.note_gone)
        self.tabs.addTab(self.note_page, "Notes")
        self.tasks = Tasks(folder / "todo.dat" if self.windows else None, protect, self.notch, self.status.setText)
        self.home.add_below(self.sites, self.tasks.todo, self.notes)
        self.home.add_workspaces(self.workspaces)
        self.home.resume.connect(self.workspace_page.open_by_key)
        self.home.add_task.connect(self.tasks.add)
        self.home.open_today.connect(lambda: self.open_page("Today"))
        self.home.open_note.connect(self.show_paper)
        self.home.resized.connect(self.notch.grow)
        self.reminders.due.connect(self.tasks.event_soon)
        self.tasks.join.connect(self.open_site)
        self.tasks.later.connect(self.reminders.at_start)
        self.places = Places(folder / "places.dat" if self.windows else None, protect, self)
        self.today = TodayPage(self.places, self.tasks.todo)
        self.tabs.addTab(self.today, "Today")
        self.places.failed.connect(self.status.setText)
        self.places.changed.connect(lambda: self.status.setText(""))
        self.today.said.connect(self.status.setText)
        self.today.tasks.add.clicked.connect(self.tasks.add)
        self.engine = Engine(folder / "models" if self.windows else None, parent=self)
        self.assistant = Assistant(folder / "assistant.dat" if self.windows else None, protect, self, self.engine)
        QApplication.instance().aboutToQuit.connect(self.engine.stop)
        self.assistant.failed.connect(self.status.setText)
        chats = Chats(folder / "chats.dat" if self.windows else None, protect)
        QTimer.singleShot(1500, lambda: self.warn_lost(chats.lost, self.places.lost))
        self.ask, self.translate = AskPage(self.assistant, chats), TranslatePage(self.assistant)
        for page, name in ((self.ask, "Ask"), (self.translate, "Translate")):
            self.tabs.addTab(page, name)
            page.go.connect(self.open_page)
            page.copy.connect(self.copy_text)
        self.voice = Voice(folder if self.windows else None, self.assistant, self)
        self.ask.line.insertWidget(self.ask.line.indexOf(self.ask.act), MicButton(self.voice, "Ask", "Ask with your voice"))
        self.ask.resized.connect(self.notch.grow)
        self.translate.line.insertWidget(1, MicButton(self.voice, "Translate", "Translate your voice"))
        self.mic = MicButton(self.voice, "Notes", "Speak your note", patient=True)
        self.note_page.line.insertWidget(1, self.mic)
        self.voice.said.connect(self.voice_said)
        self.voice.heard.connect(self.words_heard)
        self.voice.unready.connect(self.choose_voice)
        self.voice.changed.connect(self.voice_moved)
        self.converter = Converter(folder / "documents.dat" if self.windows else None, protect, self)
        self.documents = DocumentsPage(self.converter)
        self.tabs.addTab(self.documents, "Documents")
        self.editor = PdfEditor(self.glass)
        self.documents.said.connect(self.status.setText)
        self.documents.edit.connect(self.edit_pdf)
        self.converter.finished.connect(self.converted)
        self.editor.saved.connect(self.converter.remember)
        self.phone = PhoneLink(self)
        self.phone_page = PhonePage(self.phone)
        self.tabs.addTab(self.phone_page, "Phone")
        self.phone_page.said.connect(self.status.setText)
        self.phone.changed.connect(self.phone_moved)
        self.phone.asks.connect(self.phone_asks)
        self.phone.left.connect(self.phone_left)
        self.phone.file_came.connect(self.phone_file)
        self.phone.text_came.connect(self.phone_text)
        self.phone_here, self.arrived = False, 0
        self.settled = QTimer(self)     # Several files arrive as one message.
        self.settled.setSingleShot(True)
        self.settled.setInterval(900)
        self.settled.timeout.connect(self.tell_arrived)
        self.more = MorePage()
        self.more.opened.connect(self.open_page)
        self.more.pinned.connect(self.set_pin)
        self.tabs.addTab(self.more, "More")
        self.finder = SearchPage(self.look_up, self.voice)
        self.voice_commands = Commands(self, Locations(folder / "voice-locations.dat" if self.windows else None, protect))
        self.finder.resized.connect(self.notch.grow)
        self.finder.leave.connect(lambda: self.open_page("Home"))
        self.tabs.addTab(self.finder, "Search")
        self.welcome = WelcomePage()
        self.welcome.done.connect(self.welcomed)
        self.tabs.addTab(self.welcome, "Welcome")
        self.updates = Updates(self)
        self.updates.found.connect(self.show_update)
        self.keep_tabs = lambda names: None     # Desktop replaces this to remember them.
        self.bar.moved.connect(self.set_tabs)
        self.set_tabs(TABS)
        self.build_settings()
        self.actions = quick_actions(self)
        self.swiped = self.swiped_at = 0
        for keys, way in (("Ctrl+Tab", 1), ("Ctrl+Shift+Tab", -1)):
            QShortcut(QKeySequence(keys), self, lambda w=way: self.tabs.step(w), context=Qt.WindowShortcut)
        self.tabs.currentChanged.connect(self.page_changed)
        self.tabs.settled.connect(self.page_settled)
        QApplication.instance().focusChanged.connect(self.keep_focus)
        self.page_changed("Home")
        self.bar.chosen.connect(self.open_page)
        for area in self.findChildren(QAbstractScrollArea):
            if area is not self.cards:
                area.glide = Glide(area)

        for player in (self.home.player, self.lyrics.player):
            player.command.connect(self.notch.request)
        self.home.player.words.clicked.connect(lambda: self.open_page("Lyrics"))
        self.lyrics.enable.connect(lambda: self.find_lyrics.setChecked(True))
        self.lyricist.changed.connect(self.show_line)
        self.lyricist.line.connect(self.show_line)
        self.home.snip.clicked.connect(self.snip)
        self.home.read_text.clicked.connect(self.read_screen)
        self.home.add_calendar.connect(lambda: self.open_page("Settings"))
        self.camera.failed.connect(self.status.setText)
        self.agenda.failed.connect(self.status.setText)
        if self.windows:
            self.agenda.restore()
            self.calendar.setText(self.agenda.source)
        app = QApplication.instance()
        app.aboutToQuit.connect(self.shut_down)
        self.set_player(self.player.isChecked())
        self.cb.dataChanged.connect(self.read)
        self.pinned_file = folder / "pinned.dat" if self.windows else None
        self.kept = []          # the pinned clips as they were saved last
        self.load_pins()
        self.mode(False)
        self.options.always.toggled.connect(self.capture.setChecked)
        self.capture.setChecked(self.options.always.isChecked())
        self.place()
        app.primaryScreen().availableGeometryChanged.connect(self.place)
        self.session = SessionWatch(self.left_the_pc)
        if self.windows:
            app.installNativeEventFilter(self.session)
            self.session.start(int(self.notch.winId()))
        self.notch.show()
        self.notch.tuck.start()
        if self.windows:
            if not self.sound_watch.start():
                self.notch.ear.start()      # Look for the volume instead.
            self.system_watch.start(int(self.notch.winId()))
            self.system_watch.source.connect(self.power.look)
            self.power.start()
            self.reminders.timer.start()
        self.tasks.set_shown(self.windows and self.todo.isChecked())
        self.todo.toggled.connect(self.tasks.set_shown)

    # Building

    def build_frame(self):
        """Header with tabs, search and settings, footer with the status line."""
        self.head = QWidget(self)
        row = QHBoxLayout(self.head)
        row.setContentsMargins(0, 10, 0, 4)
        row.setSpacing(4)
        self.bar = TabBar()
        row.addWidget(self.bar)
        row.addStretch()
        self.door = SearchDoor()
        self.door.clicked.connect(self.open_search)
        row.addWidget(self.door)
        row.addSpacing(4)
        gear = IconButton("settings", "Settings")
        gear.clicked.connect(lambda: self.open_page("Settings"))
        row.addWidget(gear)
        self.tabs.setParent(self)
        self.foot = QWidget(self)
        line = QHBoxLayout(self.foot)
        line.setContentsMargins(0, 0, 0, 6)
        self.status = StatusLine()
        line.addWidget(self.status, 1)
        line.addWidget(Gauges(self.power))
        self.update_ = Button("Update")
        self.update_.setObjectName("primary")
        self.update_.setFixedHeight(24)
        self.update_.hide()
        self.update_.clicked.connect(lambda: self.open_site(PAGE))
        line.addWidget(self.update_)
        self.undo = Button("Undo clear")
        self.undo.setFixedHeight(24)
        self.undo.hide()
        self.undo.clicked.connect(self.undo_clear)
        line.addWidget(self.undo)

    def build_clipboard(self):
        page = self.clip_page = ClipboardPage(
            lambda row: self.visible_clips[row] if row < len(self.visible_clips) else None,
            lambda clip: (self.history.selected.index(clip) + 1 if clip in self.history.selected else 0,
                          clip in self.pins))
        self.tabs.addTab(page, "Clipboard")
        self.search, self.kind, self.cards = page.search, page.kind, page.cards
        self.capture, self.enqueue, self.next, self.empty = page.capture, page.enqueue, page.next, page.empty
        self.together = page.together
        self.search.textChanged.connect(self.refresh)
        self.search.step.connect(self.pick)
        self.search.returnPressed.connect(self.copy_picked)
        page.snippet.clicked.connect(self.new_snippet)
        page.keep.clicked.connect(self.keep_redacted)
        page.result.copy.connect(self.write)
        self.kind.currentIndexChanged.connect(self.change_filter)
        self.cards.itemClicked.connect(self.toggle)
        for button, action in ((page.capture.toggled, self.mode), (page.delete.clicked, self.remove_clips),
                               (page.enqueue.clicked, self.prepare), (page.together.clicked, self.copy_together), (page.next.clicked, self.advance),
                               (page.clear.clicked, self.clear), (page.pin.clicked, self.pin),
                               (page.read.clicked, lambda: self.read_words(self.history.selected[0].value)),
                               (page.save.clicked, lambda: self.save_picture(self.history.selected[0].value))):
            button.connect(action)

    def build_settings(self):
        page = self.options = SettingsPage()
        self.tabs.addTab(page, "Settings")
        self.blur, self.reduce, self.player = page.blur, page.reduce, page.player
        self.todo, self.tuck = page.todo, page.tuck
        page.recent.toggled.connect(self.home.show_recent)
        self.hover, self.find_lyrics, self.strip = page.hover, page.lyrics, page.strip
        self.live, self.exclusions, self.calendar = page.live, page.exclusions, page.calendar
        page.said.connect(self.status.setText)
        page.protect.toggled.connect(self.set_protection)
        page.expiry.currentTextChanged.connect(lambda name: setattr(self.guard, "expire_after", EXPIRY[name]))
        page.undo_for.currentTextChanged.connect(self.set_undo_time)
        page.win_clipboard.clicked.connect(lambda: self.browse(QUrl("ms-settings:clipboard")))
        page.wipe_yes.clicked.connect(self.delete_clipboard_data)
        page.opacity.setValue(self.glass.alpha)
        page.themes.currentIndexChanged.connect(self.set_theme)
        page.mode.currentIndexChanged.connect(self.wear_look)
        page.strong.toggled.connect(self.wear_look)
        page.scale.currentTextChanged.connect(lambda name: page.apply.setVisible(SIZES[name] != zoom()))
        page.apply.clicked.connect(self.start_again)
        page.opacity.valueChanged.connect(self.set_alpha)
        page.tint.toggled.connect(self.tint_glass)
        page.reduce.toggled.connect(lambda on: setattr(clock, "reduced", on))
        page.blur.toggled.connect(self.set_glass)
        page.live.toggled.connect(self.notch.set_live)
        page.tuck.toggled.connect(self.notch.tuck.set_enabled)
        page.hover.toggled.connect(lambda on: setattr(self.notch, "hover_opens", on))
        page.lyrics.toggled.connect(self.lyricist.set_enabled)
        page.forget_timing.clicked.connect(lambda: (self.lyricist.forget_timing(), self.lyrics.refresh(),
                                                    self.status.setText("Saved lyrics timing cleared")))
        page.strip.toggled.connect(self.show_line)
        page.player.toggled.connect(self.set_player)
        page.tour.clicked.connect(self.show_tour)
        page.updates.toggled.connect(self.updates.set_enabled)
        page.over.toggled.connect(lambda on: setattr(self.notch, "talk_over", on))
        page.remind.toggled.connect(lambda on: setattr(self.reminders, "enabled", on))
        page.battery.toggled.connect(lambda on: setattr(self.power, "about_battery", on))
        page.bluetooth.toggled.connect(self.set_bluetooth)
        self.power.said.connect(self.tell)
        page.quit.clicked.connect(QApplication.quit)
        page.writer.currentIndexChanged.connect(lambda i: self.voice.set_with_ai(i == 1))
        page.tongue.currentTextChanged.connect(lambda name: setattr(self.voice, "tongue", TONGUES[name]))
        page.get_voice.clicked.connect(self.load_voice)
        page.command_places.clicked.connect(self.voice_commands.manage)
        page.drop_voice.clicked.connect(self.voice.forget_model)
        page.connect_ai.clicked.connect(lambda: (self.open_page("Ask"), self.ask.open_panel(self.ask.form)))
        page.mic_access.clicked.connect(lambda: self.browse(QUrl("ms-settings:privacy-microphone")))
        self.voice.loaded.connect(page.show_load)
        for signal in (self.voice.changed, self.assistant.changed):
            signal.connect(self.show_voice)
        self.show_voice()
        page.use.clicked.connect(self.use_calendar)
        page.backup.clicked.connect(self.save_backup)
        page.restore.clicked.connect(self.choose_backup)
        page.password.textEdited.connect(page.asking.hide)
        page.sure.clicked.connect(self.bring_backup)
        self.found = None       # a backup that was opened and waits for a yes
        self.key = Hotkeys(self, {"search": self.open_search, "note": self.open_note, "speak": self.speak_note,
                                  "hide": lambda: self.desktop.hide_notch(), "commands": self.speak_command})
        for box in page.keys.values():
            box.waiting.connect(self.key.pause)
        QApplication.instance().installNativeEventFilter(self.key)
        QApplication.instance().aboutToQuit.connect(self.key.stop)
        self.desktop = Desktop(self, page)
        self.build_hud()

    # System HUD

    def build_hud(self):
        """Let Windows tell the notch what changes, and say how far things are that take a while."""
        page, say = self.options, self.notch.hud.post
        self.sound_watch, self.system_watch = SoundWatch(self), SystemWatch(self)
        self.sound_watch.volume.connect(lambda level, muted: say(hud.volume(level, muted)))
        self.sound_watch.microphone.connect(lambda muted: say(hud.microphone(muted)))
        self.sound_watch.output.connect(lambda name, headphones: say(hud.output(name, headphones)))
        self.system_watch.brightness.connect(lambda percent: say(hud.brightness(percent)))
        self.system_watch.saver.connect(lambda on: say(hud.saver(on, self.power.battery)))
        self.system_watch.lock.connect(lambda name, on: say(hud.lock(name, on)))
        self.system_watch.resumed.connect(self.woke_up)
        self.jobs = {}          # what runs now: {key: Note}, the newest last
        self.recording = QTimer(self)
        self.recording.setInterval(1000)
        self.recording.timeout.connect(self.show_recording)
        self.voice.changed.connect(self.follow_recording)
        self.voice.loaded.connect(lambda percent, trouble: self.download("voice", "Voice model", percent))
        self.engine.progress.connect(lambda model, percent, trouble: self.download("model", "AI model", percent))
        self.converter.changed.connect(self.follow_converter)
        self.phone.moving.connect(self.follow_transfer)
        for box in (page.hud, *page.hud_kinds.values()):
            box.toggled.connect(self.set_hud)
        page.hud_hold.currentTextChanged.connect(self.set_hud)
        self.notch.hud.full = lambda: self.windows and page.hud_full.isChecked() and fullscreen(self.notch.screen())
        self.set_hud()

    def set_hud(self, *_):
        page = self.options
        on = page.hud.isChecked()
        kinds = {kind for kind, box in page.hud_kinds.items() if box.isChecked()}
        self.notch.hud.configure(on, kinds, hud.HOLDS.get(page.hud_hold.currentText(), 2000))
        self.system_watch.watch_locks(self.windows and on and "keys" in kinds)

    def woke_up(self):
        """After sleep, what is connected now is not news."""
        self.power.devices = None
        self.notch.say("")

    def job(self, key, note):
        """Start, move on or end something that runs. The newest one shows."""
        if note:
            self.jobs[key] = note
        else:
            self.jobs.pop(key, None)
        self.notch.hud.progress(next(reversed(self.jobs.values()), None))

    def download(self, key, what, percent):
        self.job(key, hud.running(what, percent / 100) if 0 <= percent < 100 else None)

    def follow_transfer(self, name, way, percent):
        self.job(f"phone {way} {name}", hud.running(way, percent / 100, "phone") if 0 <= percent < 100 else None)

    def follow_converter(self):
        work = self.converter
        many = f" {min(work.done + 1, work.total)} of {work.total}" if work.total > 1 else ""
        self.job("convert", hud.running(f"Converting{many}", work.done / work.total if many else None, "file")
                 if work.busy else None)

    def follow_recording(self):
        if not self.voice.listening:
            self.recording.stop()
            self.job("recording", None)
        elif not self.recording.isActive():
            self.recorded_since = time.monotonic()
            self.recording.start()
            self.show_recording()

    def show_recording(self):
        minutes, seconds = divmod(int(time.monotonic() - self.recorded_since), 60)
        self.job("recording", hud.running(f"Recording {minutes}:{seconds:02d}", mark="mic"))

    # Voice

    def show_voice(self):
        self.options.show_voice(self.voice, [link.service.name for link in self.assistant.ears()])

    def load_voice(self):
        if self.voice.loading:
            self.voice.stop_loading = True
        else:
            self.voice.load()

    def choose_voice(self):
        """A microphone was clicked, but nobody can write yet."""
        self.open_page("Settings")
        self.options.show_group("Voice")
        self.notch.expand()
        self.status.setText("Download the offline voice model for commands. Nothing is sent online."
                            if self.voice.asked_by == "Search" else
                            "Choose who writes down what you say, then click the microphone again")

    def voice_moved(self):
        if self.voice.listening:
            self.note_page.expect_words()

    def voice_said(self, text):
        if self.is_open:
            self.status.setText(text)
        elif text and not self.voice.writing:
            self.tell(text, "mic", 1)

    def words_heard(self, who, text):
        """Put spoken words where they belong, also when the notch has closed meanwhile."""
        if who == "Search":
            self.voice_commands.spoken(text)
        elif who == "Notes":
            self.note_page.hear_words(text)
            if not self.is_open:
                self.tell("Note written", "mic", 0)
        elif who == "Ask":
            self.ask.hear_words(text, self.options.speak_send.isChecked() and self.is_open)
        elif who == "Translate":
            self.translate.hear_words(text)

    def speak_command(self):
        """The dedicated shortcut is deliberate; no always-listening microphone."""
        if self.windows and locked():
            return
        if not (self.is_open and self.tabs.name == "Search"):
            self.open_search()
        self.voice.toggle("Search")

    def speak_note(self):
        """Start an empty note and listen, or stop and write it down."""
        if self.voice.listening:
            self.voice.finish()
            return
        self.desktop.hidden = False
        self.open_page("Notes")
        self.notch.expand()
        if not self.voice.writing:
            self.note_page.start()
        self.voice.toggle("Notes", True)

    def speak_to(self, page):
        self.open_page(page)
        self.notch.expand()
        if self.assistant.ready or (page == "Ask" and self.assistant.claude):
            self.voice.toggle(page)
        elif page == "Translate":
            self.open_page("Ask")

    # Documents

    def edit_pdf(self, paths):
        self.notch.collapse()       # It stays above other windows and would cover the editor's questions.
        self.editor.open(paths)
        if self.editor.failure:
            self.status.setText(self.editor.failure)
        else:
            self.notch.collapse(give_back=False)

    def converted(self, path, note):
        name = Path(path).name
        if self.is_open:
            self.status.setText(f"{name} is ready" + (f" \u2022 {note}" if note else " \u2022 drag it from the list"))
        else:
            self.notch.say("Document ready", loud=True)

    # Phone

    def phone_moved(self):
        """The phone came or left."""
        if self.phone.here and not self.phone_here:
            self.tell(f"{self.phone.device} connected", "phone", 0)
        self.phone_here = self.phone.here

    def phone_asks(self):
        """A device waits for a yes, so the question comes to the person."""
        if not self.phone.asking:
            return
        self.open_page("Phone")
        self.notch.expand(focus=False)
        self.notch.watch.stop()             # The question stays, although the pointer is somewhere else.

    def phone_left(self, device):
        self.tell(f"{device} disconnected", "phone", 0)

    def phone_file(self, _):
        self.arrived += 1
        self.settled.start()

    def tell_arrived(self):
        count, self.arrived = self.arrived, 0
        self.tell("File received" if count == 1 else f"{count} files received", "phone", 0)

    def phone_text(self, text):
        """Text that was sent from the phone goes where it can be pasted."""
        if self.guard.on and self.guard.secret(text):
            self.cb.setMimeData(secret(text))   # Stays out of every clipboard history.
            self.guard.watch()
        else:
            self.cb.setText(text)
        self.tell("Text copied \u2022 Ctrl+V", "phone", 0)

    # Notch hooks

    @property
    def is_open(self):
        return self.notch.is_open

    def open_height(self):
        if self.tabs.name == "Search":
            return self.finder.tall() + FOOTER + 6
        if self.tabs.name == "Ask" and self.ask.tall:
            return TALL_ASK
        return self.home.tall() if self.tabs.name == "Home" else HEIGHTS[self.tabs.name]

    def open_width(self):
        return SEARCH_WIDTH if self.tabs.name == "Search" else OPEN_WIDTH

    def resizeEvent(self, event):
        width, height = self.width() - 2 * SIDE, self.height()
        top = 0 if self.tabs.name in BARE else HEADER
        self.head.setVisible(bool(top))
        self.head.setGeometry(SIDE, 0, width, HEADER)
        self.tabs.setGeometry(SIDE, top, width, height - top - FOOTER)
        self.foot.setGeometry(SIDE, height - FOOTER, width, FOOTER)

    def woke(self):
        """The notch is opening."""
        self.home.wake()
        self.note_page.refresh()    # Yesterday's notes no longer say Today.

    def take_focus(self):
        """The notch is open and has the keyboard. Give it to the box people came to type in."""
        box = {"Search": self.finder.box, "Ask": self.ask.box, "Translate": self.translate.source,
               "Notes": self.note_page.paper, "Snippets": self.snippet_page.paper}.get(self.tabs.name)
        (box if box and box.isVisible() else self).setFocus()

    def keep_focus(self, old, new):
        """Take the keyboard from a part that is hidden. Qt would give it to the next one, which then shows a ring."""
        if not new or not self.isAncestorOf(new):
            return
        inside = old and (old is self or self.isAncestorOf(old))
        if not inside and self.head.isAncestorOf(new):      # The window came to the front, and Qt chose for itself.
            self.take_focus()
        elif inside and old is not self and not old.isVisible():
            self.setFocus()

    def page_settled(self):
        """A page has slid in. Give it the keyboard, unless something else is being used."""
        if self.is_open and self.hasFocus():
            self.take_focus()

    def rested(self):
        """The notch is closing. The camera must be off by the time it has closed."""
        self.voice_commands.leave()  # A command cannot execute after closing the notch.
        self.voice.finish()         # Ordinary dictation keeps what was said.
        self.home.rest()
        if self.tabs.name == "Search":  # Next time the notch is clicked, it opens on Home.
            self.tabs.open("Home")

    def page_for(self, paths):
        """@return the page that suits files which are being dragged to the notch."""
        if self.phone.here and paths:
            return "Phone"
        return "Documents" if paths and all(fits(path, OFFICE | PDF) for path in paths) else "Shelf"

    def dropped(self, data):
        if self.tabs.name == "Phone" and self.phone.on:
            self.phone_page.offers.collect(data)
            return
        shelf = self.shelf
        shelf.collect(data)
        self.open_page("Shelf")
        self.status.setText(f"{shelf.count()} files in this shelf collection")

    def tint_glass(self, *_):
        """Light the glass with the colours of the cover that is shown, or with the theme."""
        track = self.notch.track if self.options.tint.isChecked() else None
        colors = cover_colors(track.art) if track else None
        if colors != self.glass.colors:
            self.glass.colors = colors
            self.notch.update()
            self.tasks.look_again()

    def show_track(self, track):
        self.tint_glass()
        self.home.player.show_track(track)
        self.lyrics.show_track(track)
        self.lyricist.show_track(track)
        if self.notch.face.sung != self.sings():  # Paused, or playing again.
            self.show_line()

    def sings(self):
        """Tell if the closed notch should carry a lyric line now."""
        return self.strip.isChecked() and self.lyricist.singing()

    def show_line(self, *_):
        self.notch.show_line(self.lyricist.text() if self.sings() else None)

    def wheelEvent(self, event):
        """Swipe sideways to go to the next page. One swipe moves one page."""
        across, down = event.angleDelta().x(), event.angleDelta().y()
        now = time.monotonic()
        if abs(across) > abs(down) and now - self.swiped_at > .45:
            self.swiped += across
            if abs(self.swiped) >= SWIPE:
                self.tabs.step(-1 if self.swiped > 0 else 1)
                self.swiped, self.swiped_at = 0, now
        elif abs(across) <= abs(down):
            self.swiped = 0
        event.accept()

    def open_site(self, url):
        """Open a site in the default browser and get out of the way."""
        if self.browse(QUrl(url)):
            self.notch.collapse(give_back=False)
        else:
            self.status.setText("Windows could not open your default browser")

    def browse_link(self, url):
        """Open a link of a workspace in the default browser. @return success."""
        return self.browse(QUrl(url if "://" in url else "https://" + url))

    def copy_text(self, text):
        """Copy an answer and stay open, so the conversation can go on."""
        if text:
            self.cb.setText(text)
            self.status.setText("Copied")

    def ask_about(self, text):
        """Open the Ask page with a question."""
        self.open_page("Ask")
        if self.assistant.helps and not self.ask.number:
            self.ask.put(text)
        else:
            self.ask.box.setText(text)

    def show_tour(self):
        """Start the welcome tour from its first step."""
        self.welcome.lyrics.setChecked(self.find_lyrics.isChecked())
        self.welcome.always.setChecked(self.options.always.isChecked())
        self.welcome.updates.setChecked(self.options.updates.isChecked())
        self.welcome.start(self.key.keys)
        self.open_page("Welcome")
        self.notch.expand()

    def welcomed(self, page):
        """The tour has ended, or was skipped. Do what was chosen."""
        self.find_lyrics.setChecked(self.welcome.lyrics.isChecked())
        self.options.always.setChecked(self.welcome.always.isChecked())
        self.options.updates.setChecked(self.welcome.updates.isChecked())
        self.desktop.tour_seen()
        self.open_page(page)

    def show_update(self, version):
        """Offer a newer version. An empty text takes the offer back."""
        self.update_.setText(f"Get {version}")
        self.update_.updateGeometry()
        self.update_.setToolTip("Opens the download page in your browser")
        self.update_.setVisible(bool(version))
        if version:
            self.notch.say("Update available", loud=True)

    def show_again(self):
        """The person started Pacecrest although it runs already."""
        self.desktop.hidden = False
        self.notch.expand()

    def open_note(self):
        """Open an empty note, or close the notes when they are already there."""
        self.desktop.hidden = False
        if self.is_open and self.tabs.name == "Notes" and self.isActiveWindow():
            self.notch.collapse()
            return
        self.open_page("Notes")
        self.notch.expand()
        self.note_page.start()

    def show_paper(self, key):
        """Open a note. An empty key gives an empty one."""
        self.open_page("Notes")
        self.note_page.open(key)

    def note_gone(self, back):
        self.status.setText("Note deleted")
        self.offer_undo(back, "Undo delete")

    def warn_lost(self, chats, cities):
        """Say once what could not be brought back at this start."""
        lost = [name for name, gone in (("chats", chats), ("cities", cities)) if gone]
        settings = self.desktop.settings        # None where nothing is saved.
        if settings and settings.value("restore_failed"):
            settings.remove("restore_failed")
            self.tell("The backup could not be restored. Your data is unchanged.", "message", 2)
        elif lost:
            self.tell(f"Saved {' and '.join(lost)} could not be read. The file was kept.", "message", 2)

    def tell(self, text, mark, level):
        """Something about the battery or a Bluetooth device. @param level 0 is news, 2 is urgent."""
        if self.is_open:
            self.status.setText(text)
            return
        kind = {"charge": "power", "low": "power", "bluetooth": "bluetooth",
                "headphones": "bluetooth"}.get(mark, "message")
        color = (LEAF if mark == "charge" else PAPER, AMBER, "#ff7b72")[level]
        rank = hud.URGENT if mark == "low" else hud.ROUTINE
        self.notch.hud.post(hud.Note(kind, text, mark, rank=rank, color=color, loud=True))

    def open_page(self, name):
        if name == "Reports":           # A window of its own.
            self.show_tab(self.tabs.name)
            self.notch.collapse(give_back=False)
            self.tasks.reports.open()
            return
        self.tabs.open(name)

    def page_changed(self, name):
        if name != "Search":
            self.voice_commands.leave()
        self.show_tab(name)
        self.home.rest()
        self.show_note()
        self.notch.grow()

    def show_tab(self, name):
        """Light the tab a page belongs to."""
        name = INSIDE.get(name, name)
        self.bar.select("More" if name in MORE and name not in self.bar.names else name)

    def show_note(self):
        """What the bottom line says while there is no message."""
        on, always = self.capture.isChecked(), self.options.always.isChecked()
        self.status.set_rest({
            "Projects": "Projects last until you exit, unless you save them",
            "Phone": "Files from your phone go to Downloads \u2192 From phone",
            "Documents": "Drop files on a tile. Anywhere else keeps them on the Shelf.",
            "Clipboard": ("Capturing new text and images \u2022 passwords and keys are held back" if self.guard.on
                          else "Capturing new text and images \u2022 pause before copying secrets") if on
            else "Paused \u2022 starts again with Pacecrest" if always
            else "Capture is off \u2022 Settings, Privacy and backup can keep it on",
            "Search": "\u2191 \u2193 choose  \u2022  Enter do it  \u2022  Tab see all pages  \u2022  Esc close"}.get(self.tabs.name, ""))

    def open_panel(self):
        self.desktop.hidden = False
        if self.tabs.name == "Search":
            self.tabs.open("Home")
        self.notch.expand()

    # Tabs and search

    def set_tabs(self, names):
        """Show and remember these tabs. Pages that are always there cannot get lost."""
        names = [name for name in dict.fromkeys(names) if name in TABS or name in MORE]
        names += [name for name in TABS if name not in names]
        for icons, wide, pad, words in ((True, True, 11, True), (False, True, 11, True), (False, False, 11, True),
                                        (False, False, 6, True), (True, False, 11, False)):
            # Words matter more than pictures, and are given up last.
            self.bar.set_names(names, icons, pad, words)
            self.door.fit(wide)
            if self.bar.width() + self.door.width() + 56 <= OPEN_WIDTH - 2 * SIDE:
                break
        self.more.show_pins(names)
        inside = {page: [page] for page in names}
        inside["Home"], inside["Ask"] = ["Home", "Lyrics"], ["Ask", "Translate"]
        self.tabs.order = [page for name in names if name != "Reports" for page in inside[name]]
        self.tabs.order += ["More", *(name for name in MORE if name not in names and name != "Reports"), "Settings"]
        self.show_tab(self.tabs.name)
        self.keep_tabs(names)

    def set_pin(self, name, on):
        names = [n for n in self.bar.names[:-1] if n != name]
        self.set_tabs([*names, name] if on else names)

    def restore_tabs(self, saved):
        """@param saved JSON written by keep_tabs."""
        try:
            names = json.loads(saved)
            self.set_tabs([name for name in names if isinstance(name, str)])
        except (ValueError, TypeError):
            pass

    def open_search(self):
        """Open the search, or close it when it is already there."""
        self.desktop.hidden = False
        if self.is_open and self.tabs.name == "Search":
            self.notch.collapse()
            return
        self.finder.start()
        self.open_page("Search")
        self.notch.expand()

    def rows(self):
        """Everything that can be found, the most personal first."""
        def open_file(path):
            if not Path(path).exists():
                self.status.setText("Missing file \u2022 remove it from the Shelf or restore it")
            elif self.browse(QUrl.fromLocalFile(path)):
                self.notch.collapse(give_back=False)

        def open_project(name):
            self.projects.combo.setCurrentText(name)
            self.open_page("Projects")

        def begin(key):
            self.tasks.todo.start(key)
            self.notch.collapse()

        shelf = self.shelf
        found = [Row("Clipboard", clip.label, "Copy", "clipboard", BLUE, lambda c=clip: self.write(c.value))
                 for clip in self.history.items if not self.guard.holds_secret(clip)]
        found += [Row("Snippets", text, "Copy", "lines", "#6a43a8", lambda t=text: self.write(t))
                  for text in (row.text for row in self.snippets.rows)]
        found += [Row("Notes", note.title, "Open", "pencil", "#8a6a10", lambda k=note.id: self.show_paper(k), note.text)
                  for note in self.notes.rows]
        found += [Row("Tasks", entry.name, "Start the timer", "timer", "#a85a18", lambda k=key: begin(k))
                  for key, entry in self.tasks.todo.rows() if not entry.done]
        found += [Row("Projects", name, "Open", "folder", "#a85a18", lambda n=name: open_project(n),
                      " ".join(clip.label[:200] for clip in clips if not self.guard.holds_secret(clip)))
                  for name, clips in self.projects.groups.items()]
        found += [Row("Workspaces", space.name, "Resume", "folder", "#a85a18",
                      lambda k=space.id: self.workspace_page.open_by_key(k), "workspace resume")
                  for space in self.workspaces.ordered()]
        found += [Row("Shelf", Path(path).name, "Open", "file", "#23774a", lambda p=path: open_file(p))
                  for path in (shelf.item(i).text() for i in range(shelf.count()))]
        found += [Row("Sites", site.name, "Open in browser", "globe", "#1f7f7a", lambda u=site.url: self.open_site(u), site.url)
                  for site in self.launch.sites]
        found += [Row("Documents", Path(path).name, "Open", "file", "#23774a", lambda p=path: open_file(p))
                  for path in self.converter.recent if Path(path).exists()]
        found += [Row("Pages", name, "Open", "right", "#4a5168", lambda n=name: self.open_page(n))
                  for name in (*TABS, *MORE)]
        found += [Row("Actions", name, "Run", "bolt", "#4a5168", act) for name, act in self.actions.items()]
        return found

    def start_timer(self, seconds, name):
        self.tasks.quick.start(seconds, name)
        self.notch.collapse()

    def look_up(self, text):
        """@return the rows for the search. Nothing typed gives a few suggestions."""
        rows = self.rows()
        if not text:
            first = {}
            for row in rows:
                if row.head in ("Clipboard", "Tasks", "Sites"):
                    first.setdefault(row.head, row)
            named = [row for row in rows if row.name in ("Snip the screen", "Read text from the screen", "Add a task")]
            return [replace(row, head="Suggestions") for row in [*first.values(), *named]][:5]
        found = find(rows, text)
        timer = asked(text)
        if timer:
            found.insert(0, Row("Timer", f"{spell(timer[0])}" + (f" \u2022 {timer[1]}" if timer[1] else ""), "Start", "timer",
                                "#a85a18", lambda: self.start_timer(*timer)))
        elif self.tasks.quick.running and "timer" in text.casefold():
            found.insert(0, Row("Timer", f"Stop {self.tasks.quick.name}", "Stop", "timer", "#a85a18", self.tasks.quick.stop))
        total = answer(text)
        if total:
            found.insert(0, Row("Sum", total, "Copy the answer", "=", "#23774a", lambda: self.write(total)))
        does = "Ask" if self.assistant.ready else "Open in Claude" if self.assistant.claude else "Connect an AI first"
        return found[:7] + [Row("Ask AI", text, does, "ask", BLUE,
                                lambda: self.ask_about(text))]

    def place(self, *_):
        """Put the notch at the chosen edge position of the chosen display."""
        desktop = getattr(self, "desktop", None)
        screen = desktop.screen() if desktop else QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        anchor = desktop.anchor.currentIndex() if desktop else 0
        x = [area.center().x(), area.left() + 70, area.right() - 70][anchor]
        self.notch.place(QPoint(x, area.top()), area)
        self.tasks.place()

    # Screen tools

    def snip(self):
        from capture import Region
        self.region = Region(self)

    def read_screen(self):
        """Snip, then read the text in the picture."""
        self.snip()
        self.region.saved = self.read_picture

    def read_picture(self):
        self.read_words(self.cb.image())

    def read_words(self, image):
        """Copy the words that are in a picture."""
        if image.isNull():
            self.status.setText("Copy a picture first")
        elif self.reader.read(image):
            self.tell("Reading the text\u2026", "text", 0)
        else:
            self.tell("Still reading the last picture", "text", 0)

    def words_read(self, text):
        if not text:
            self.tell("No text found", "text", 0)
        elif self.write(text):
            if self.capture.isChecked() and self.guard.level(text) == "ordinary":
                self.history.add(Clip(text, text, len(text.encode("utf-8"))))
                self.refresh()
                self.tell("Text copied \u2022 Ctrl+V", "text", 0)
            elif self.guard.on and self.guard.secret(text):
                self.tell(NOTICE, "shield", 1)
            else:
                self.tell("Text copied \u2022 Ctrl+V", "text", 0)

    def save_picture(self, image):
        if image.isNull():
            self.status.setText("Copy a picture first")
            return
        target, _ = QFileDialog.getSaveFileName(self, "Save the picture", str(Path.home() / "Pictures" / "Picture.png"),
                                                "PNG (*.png);;JPEG (*.jpg);;WebP (*.webp)")
        if target:
            self.status.setText(f"{Path(target).name} is saved" if image.save(target) else "This kind of picture cannot be saved")

    def save_capture(self, image):
        if self.write(image) and self.capture.isChecked():
            self.history.add(Clip(f"Image {image.width()}×{image.height()}", image, image.sizeInBytes()))
            self.refresh()

    # Settings

    def set_theme(self, index):
        self.glass.theme = index
        self.notch.update()
        self.tasks.look_again()

    def wear_look(self, *_):
        """Dress everything in the dark or the light look."""
        mode = LOOKS[self.options.mode.currentIndex()]
        desktop = getattr(self, "desktop", None)
        light = mode == "Light" or (mode == LOOKS[2] and (desktop.light_windows if hasattr(desktop, "light_windows")
                                                          else light_theme("AppsUseLightTheme")))
        look.set(light, self.options.strong.isChecked())
        app = QApplication.instance()
        if app.styleSheet() and app.styleSheet() != style():
            app.setStyleSheet(style())
        for widget in app.allWidgets():
            widget.update()
        self.tasks.look_again()

    def use_keys(self, name, text):
        """Use these keys for an action and show them where people look for them."""
        free = self.key.use(name, text)
        self.options.keys[name].show_keys(text, free)
        if name == "search":
            self.door.show_keys(text)
        if name == "hide":
            self.tuck.setToolTip("Rest the pointer on the thin line to bring it back."
                                 + (f" {text} hides it completely." if text else ""))
        if not free:
            self.status.setText(f"{text} is used by another app \u2022 choose other keys in Settings")

    def set_bluetooth(self, on):
        self.power.about_devices = on
        self.power.devices = None       # The next look only takes stock.

    def start_again(self):
        self.notes.stop()
        self.snippets.stop()
        if not again.restart():
            self.status.setText("Close Pacecrest and start it again to finish")

    # Backup

    def save_backup(self):
        page, name = self.options, f"Pacecrest backup {date.today()}.pacecrest"
        if len(page.password.text()) < backup.SHORTEST:
            self.status.setText(f"Type a password of at least {backup.SHORTEST} characters first")
            page.password.setFocus()
            return
        target, _ = QFileDialog.getSaveFileName(page, "Save a backup", str(Path.home() / "Documents" / name),
                                                "Pacecrest backup (*.pacecrest)")
        if target:
            self.notes.stop()
            self.snippets.stop()
            try:
                backup.save(target, page.password.text(), self.folder, protect, self.desktop.settings)
                self.status.setText(f"{Path(target).name} is saved \u2022 keep the password safe")
                page.password.clear()
            except backup.Trouble as error:
                self.status.setText(str(error))

    def choose_backup(self):
        """Open a backup and ask before it replaces anything."""
        page = self.options
        if not page.password.text():
            self.status.setText("Type the password of the backup first")
            page.password.setFocus()
            return
        source, _ = QFileDialog.getOpenFileName(page, "Choose a backup", "", "Pacecrest backup (*.pacecrest)")
        if source:
            try:
                self.found = backup.read(Path(source), page.password.text())
                page.question.setText(f"Replace what is here with the backup of {self.found['made'].replace('T', ' ')}?")
                page.asking.show()
            except backup.Trouble as error:
                self.status.setText(str(error))

    def bring_backup(self):
        try:
            backup.prepare(self.found, self.folder, protect)
        except backup.Trouble as error:
            self.status.setText(str(error))
            return
        self.options.password.clear()
        self.start_again()

    def set_alpha(self, value):
        self.glass.alpha = value
        self.notch.update()
        self.tasks.look_again()

    def set_glass(self, on):
        """Show the desktop through the notch, or keep it solid."""
        self.glass.enabled = on
        if self.is_open:
            self.notch.see(covered=True)
        self.notch.follow_scenery()
        self.notch.update()
        self.tasks.look_again()

    def use_calendar(self):
        self.agenda.set_source(self.calendar.text())
        self.status.setText("Calendar added" if self.agenda.source else "Calendar removed")

    def blocked(self):
        return {part.strip().casefold() for part in self.exclusions.text().split(",") if part.strip()}

    # Media

    def stop_media(self):
        """Stop the worker and keep the last track for the next start."""
        if self.media:
            self.media.changed.disconnect()
            self.media.stop()
            self.media.wait(4000)
            self.media = None
            self.notch.send = lambda name, value=0.0: None
        if self.memory:
            self.memory.save()

    def set_player(self, on):
        """Start or stop watching for media. Windows only."""
        self.stop_media()
        if not on:
            self.notch.forget()
            if self.memory:
                self.memory.forget()
        elif self.windows:
            self.notch.show_track(self.memory.load())
            self.media = MediaWorker(self)
            self.media.changed.connect(self.notch.show_track)
            self.media.changed.connect(self.memory.update)
            self.media.failed.connect(self.status.setText)
            self.notch.send = self.media.send
            self.media.start()

    def shut_down(self):
        self.workspace_page.restore.timer.stop()
        self.sound_watch.stop()
        self.system_watch.stop()
        self.recording.stop()
        self.notch.hud.timer.stop()
        self.power.timer.stop()
        self.updates.timer.stop()
        self.reminders.timer.stop()
        self.phone.stop()
        self.reader.stop()
        self.voice_commands.leave()
        self.voice.stop()
        clock.active.clear()
        self.notes.stop()
        self.snippets.stop()
        self.converter.stop()
        self.editor.close()
        self.guard.forget()
        self.hello.cancel()
        self.guard.expire(0)        # A secret that was due to go does not outlive the timer.
        if self.windows and self.cb.ownsClipboard():
            keep_clipboard()
        self.site_editor.close()
        self.tasks.stop()
        self.camera.stop()
        self.stop_media()
        self.agenda.stop()

    # Clipboard

    def change_filter(self):
        self.clip_page.close_result()
        self.history.selected.clear()
        self.refresh()

    def remove_clips(self):
        h = self.history
        groups = [h.queue] if self.kind.currentText() == "Queue" else [h.items, h.queue]
        for group in groups:
            group[:] = [clip for clip in group if clip not in h.selected]
        h.selected.clear()
        self.refresh()

    def pin(self):
        chosen = set(self.history.selected)
        if chosen <= self.pins:
            self.pins -= chosen
        else:
            self.pins |= chosen
        self.history.selected.clear()
        self.refresh()

    def mode(self, enabled):
        self.refresh()
        self.notch.set_capturing(enabled)
        self.bar.tabs["Clipboard"].light = enabled
        self.bar.tabs["Clipboard"].update()
        self.capture.setText("Pause capture" if enabled else "Enable capture")
        self.show_note()
        if self.tabs.name != "Clipboard" and self.is_open:
            self.status.setText("Capture is on" if enabled else "Capture is off")

    def read(self):
        if not self.capture.isChecked() or excluded(self.blocked()):
            return
        data = self.cb.mimeData()
        if data is None or data.hasFormat("application/x-pacecrest-local"):
            return
        prefix = 'application/x-qt-windows-mime;value="'
        if any(data.hasFormat(f'{prefix}{name}"') for name in ("ExcludeClipboardContentFromMonitorProcessing",
                                                               "Clipboard Viewer Ignore")):
            return
        flag = prefix + 'CanIncludeInClipboardHistory"'
        if data.hasFormat(flag) and not int.from_bytes(bytes(data.data(flag)), "little"):
            return
        self.held_stamp = None
        # Everything that came with the copy is checked: a page can hide a key in its markup.
        text = data.text() if data.hasText() else ""
        markup = data.html() if data.hasHtml() else ""
        rich = prefix + 'Rich Text Format"'
        if data.hasFormat(rich):
            markup += bytes(data.data(rich)[:UNDER_RICH]).decode("latin-1")
        level = self.guard.level(text, markup)
        if level in HELD:
            self.hold_back(text)
            return
        if level == UNCLASSIFIED:
            self.tell("Too large to check for secrets, so it was not kept", "shield", 0)
            return
        if data.hasImage():
            value = self.cb.image()
            if value.isNull():
                return
            label = f"Image {value.width()}\u00d7{value.height()}"
            size = value.sizeInBytes()
        elif data.hasText() and not data.hasUrls():
            value = text
            label = value
            size = len(value.encode("utf-8"))
        else:
            return
        clip = Clip(label, value, size)
        if self.guard.on:
            clip.privacy = level            # Checked just now, so it is not checked again.
        if not self.history.add(clip):
            self.status.setText("History full \u2022 unpin older clips or copy a smaller item")
            return
        self.refresh()
        self.notch.say("Copied")

    def hold_back(self, text):
        """A secret was copied: Windows can still paste it, Pacecrest keeps nothing of it."""
        self.guard.watch()
        self.held_stamp = self.guard.secret_stamp if redact(text) else None     # Only when it can be cleaned.
        self.tell(NOTICE, "shield", 1)
        self.refresh()

    def keep_redacted(self):
        """Keep the copied text with its secrets cut out, if it is still on the clipboard."""
        text = self.cb.text() if self.held_stamp is not None and self.held_stamp == self.guard.stamp() else ""
        clean = redact(text)
        self.held_stamp = None
        if clean and self.history.add(Clip(clean, clean, len(clean.encode("utf-8")))):
            self.status.setText("Kept without the sensitive parts")
        else:
            self.status.setText("It cannot be cleaned safely, so nothing was kept")
        self.refresh()

    def set_protection(self, on):
        self.guard.on = on
        if not on:
            self.guard.forget()     # Without the checks nothing may come back.
        self.refresh()
        self.show_note()

    def set_undo_time(self, name):
        self.guard.undo_for = UNDO[name]
        if not self.guard.undo_for:
            self.guard.forget()

    def refresh(self):
        h = self.history
        scroll = self.cards.horizontalScrollBar()
        position = scroll.value()
        self.pins.intersection_update(h.items)
        mode = self.kind.currentText()
        self.visible_clips = []
        for clip in (h.queue if mode == "Queue" else h.items):
            if mode == "Pinned" and clip not in self.pins:
                continue
            if mode in ("Text", "Links", "Colors", "Images") and clip.kind() != mode:
                continue
            if self.search.text().casefold() in clip.label.casefold():
                self.visible_clips.append(clip)
        counts = Counter(clip.kind() for clip in h.items)
        self.kind.show_counts({**counts, "All": len(h.items), "Pinned": len(self.pins), "Queue": len(h.queue)})
        self.save_pins()
        self.cards.clear()
        for clip in self.visible_clips:
            if isinstance(clip.value, str) and not hasattr(clip, "smart"):
                clip.smart = smart.kind_of(clip.value)
            order = h.selected.index(clip) + 1 if clip in h.selected else 0
            item = QListWidgetItem()
            item.setData(Qt.AccessibleTextRole, (f"Selected {order}. " if order else "") + clip.label[:80])
            if isinstance(clip.value, QImage):
                if not hasattr(clip, "thumbnail"):
                    thumb = clip.value.scaled(340, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    clip.thumbnail = QIcon(QPixmap.fromImage(thumb))
            else:
                item.setToolTip("Text • " + clip.label[:300])
            self.cards.addItem(item)
        fresh = not h.items and mode == "All"
        self.empty.setText("Enable capture, then copy text or an image" if fresh and not self.capture.isChecked()
                           else "Copy text or an image to get started" if fresh else "No matching clips")
        self.empty.setVisible(not self.visible_clips)
        self.cards.itemDelegate().picking = bool(self.search.text() and self.visible_clips)
        if self.cards.itemDelegate().picking:
            self.cards.setCurrentRow(0)
        scroll.setValue(position)
        chosen = h.selected
        primary, more = actions_for(self, chosen)
        self.clip_page.offer(chosen, len(h.queue), bool(chosen) and all(clip in self.pins for clip in chosen),
                             bool(h.items), primary, more)
        self.clip_page.keep.setVisible(self.held_stamp is not None and self.held_stamp == self.guard.stamp())
        self.clip_page.show_protection(self.capture.isChecked(), self.guard.on, len(h.items), len(chosen))

    def pick(self, way):
        """Choose the next or previous card with the keyboard."""
        count = self.cards.count()
        if count:
            delegate = self.cards.itemDelegate()
            row = (self.cards.currentRow() + way) % count if delegate.picking else 0
            delegate.picking = True
            self.cards.setCurrentRow(row)
            self.cards.scrollToItem(self.cards.item(row))
            self.cards.viewport().update()

    def copy_picked(self):
        if self.cards.itemDelegate().picking and 0 <= self.cards.currentRow() < len(self.visible_clips):
            self.write(self.visible_clips[self.cards.currentRow()].value)

    def new_snippet(self):
        self.open_page("Snippets")
        self.snippet_page.start()

    def load_pins(self):
        """Bring back the pinned clips of last time."""
        if not self.pinned_file:
            return
        self.scrub_replaced_pins()
        if not self.pinned_file.exists():
            return
        try:
            clips = [decode(row) for row in json.loads(protect(self.pinned_file.read_bytes(), True))]
        except (OSError, ValueError, TypeError):
            try:                # Keep the unreadable file instead of writing over it.
                self.pinned_file.replace(self.pinned_file.with_suffix(".unreadable"))
            except OSError:
                self.pinned_file = None
            return
        # Older versions could save a secret with a pin. Those are taken out, here and on disk.
        safe = [clip for clip in clips if not self.guard.on or classify(clip.value if isinstance(clip.value, str) else "")
                != SENSITIVE]
        self.history.items = safe + self.history.items
        self.pins.update(safe)
        self.kept = clips
        if len(safe) < len(clips):
            self.save_pins()
            self.status.setText("Removed pinned clips that hold a password or key")

    def scrub_replaced_pins(self):
        """The copy that a restored backup set aside can hold a secret of an older version too."""
        if not self.guard.on:
            return
        for path in self.folder.glob(backup.BEFORE + "*/" + self.pinned_file.name):
            self.scrub_pins_in(path)

    def scrub_pins_in(self, path):
        try:
            rows = json.loads(protect(path.read_bytes(), True))
            safe = [row for row in rows if row[0] != "text" or classify(row[1]) != SENSITIVE]
            if len(safe) < len(rows):
                backup.write(path, protect(json.dumps(safe).encode()))
        except (OSError, ValueError, TypeError, IndexError):
            pass

    def save_pins(self):
        """Save the pinned clips, encrypted. Nothing else of the history is ever written."""
        now = [clip for clip in self.history.items if clip in self.pins]
        if now == self.kept or not self.pinned_file:
            return
        self.kept = now
        try:
            if not now:
                self.pinned_file.unlink(missing_ok=True)
                return
            self.pinned_file.parent.mkdir(parents=True, exist_ok=True)
            raw, out = protect(json.dumps([encode(clip) for clip in now]).encode()), QSaveFile(str(self.pinned_file))
            if not out.open(QIODevice.WriteOnly) or out.write(raw) != len(raw) or not out.commit():
                raise OSError("disk error")
        except (OSError, ValueError) as error:
            self.status.setText(f"Pinned clips not saved: {error}")

    def toggle(self, item):
        clip = self.visible_clips[self.cards.row(item)]
        mark = self.cards.itemDelegate().on_mark
        if mark == "pin":
            self.pins.symmetric_difference_update([clip])
            self.refresh()
            return
        if mark == "drop":
            for group in (self.history.items, self.history.queue, self.history.selected):
                group[:] = [other for other in group if other is not clip]
            self.refresh()
            return
        # Once something is selected, every click selects, so a miss cannot copy and close.
        if (self.history.selected or self.cards.itemDelegate().on_circle
                or QApplication.keyboardModifiers() & Qt.ControlModifier):
            self.history.toggle(clip)
            self.refresh()
        else:
            self.write(clip.value)

    def prepare(self):
        self.history.enqueue()
        self.status.setText("Choose Copy next, then press Ctrl+V in your destination")
        self.refresh()

    def copy_together(self):
        """Copy every selected clip at once, in the order they were selected."""
        chosen = self.history.selected
        if not chosen:
            return
        count = len(chosen)
        if self.write(bundle([clip.value for clip in chosen])):
            chosen.clear()
            self.refresh()
            self.status.setText(f"Copied {count} together \u2022 press Ctrl+V once")

    def write(self, value):
        data = value if isinstance(value, QMimeData) else QMimeData()
        if isinstance(value, Path):
            if not value.exists():
                self.status.setText("Missing file • remove it or restore its original path")
                return False
            data.setUrls([QUrl.fromLocalFile(str(value))])
        elif isinstance(value, QImage):
            data.setImageData(value)
        elif isinstance(value, str):
            data.setText(value)

        hidden = isinstance(value, str) and self.guard.on and self.guard.secret(value)
        if hidden:
            data = secret(value)                    # Stays out of the histories of Windows.
        token = uuid.uuid4().bytes
        data.setData("application/x-pacecrest-local", token)
        self.cb.setMimeData(data)
        current = self.cb.mimeData()
        if current is None or bytes(current.data("application/x-pacecrest-local")) != token:
            self.status.setText("Clipboard busy • please retry")
            return False
        self.status.setText("Copied • Ctrl+V in the destination")
        if hidden:
            self.guard.watch()
        self.notch.collapse()
        self.notch.say("Copied")
        return True

    def advance(self):
        if not self.history.queue:
            return False
        if not self.write(self.history.queue[0].value):
            return False
        used = self.history.queue.pop(0)
        if used in self.history.selected:
            self.history.selected.remove(used)
        self.refresh()
        return True

    def offer_undo(self, restore, words="Undo clear"):
        if restore != self.restore_history:
            self.guard.recovery.discard()       # The button now belongs to something else.
        self.restore_clear = restore
        self.undo.setText(words)
        self.undo.updateGeometry()
        self.undo.show()

    def undo_clear(self):
        restore = self.restore_clear
        self.restore_clear = None
        self.undo.hide()
        if restore and restore() is not False:
            self.status.setText("Brought back")

    def recovery_gone(self):
        """Take the button away when what Clear history removed can no longer come back."""
        if self.restore_clear == self.restore_history:
            self.restore_clear = None
            self.undo.hide()

    def left_the_pc(self):
        """Lock, sleep or another user: nothing that was cleared comes back after this."""
        self.workspace_page.lock()
        self.guard.forget()
        self.hello.cancel()
        self.voice_commands.leave()
        if self.tabs.name == "Search":
            self.notch.collapse()

    def clear(self):
        """Forget the history. Pins stay, and ordinary text can come back for a few seconds."""
        h = self.history
        self.held_stamp = None
        for clip in [clip for clip in h.pins if self.guard.on and self.guard.level_of(clip) == SENSITIVE]:
            h.pins.discard(clip)
        before = h.items[:]
        back = [clip for clip in before if clip not in h.pins and self.guard.eligible(clip)]
        queue = [clip for clip in h.queue if clip in back or clip in h.pins]
        self.guard.clear_active()
        h.clear()
        seconds = self.guard.hold((before, back, queue) if back else None)
        if seconds:
            self.offer_undo(self.restore_history)
        else:
            self.recovery_gone()
        self.search.clear()
        self.refresh()
        self.status.setText(f"Clipboard cleared. Ordinary items may be restored for {seconds} seconds." if seconds
                            else "Clipboard cleared. Nothing can be brought back.")

    def restore_history(self):
        """@return False while Windows Hello is still asking."""
        if not self.guard.recovery.waiting:
            self.status.setText("It is too late to bring that back")
            return False
        if not self.options.hello.isChecked():
            self.finish_restore()
            return False

        def looked(state):
            if state == NONE and not self.options.hello_chosen:
                self.finish_restore()       # This PC has no Windows Hello and nobody asked for it.
            elif state == NONE:
                self.refuse_restore("Windows Hello is not set up, so nothing was brought back")
            elif self.guard.recovery.waiting:
                self.hello.verify(int(self.notch.winId()), "Bring back the cleared clipboard history", answered)

        def answered(verified):
            if verified:
                self.finish_restore()
            else:
                self.refuse_restore("Windows Hello did not confirm it is you, so nothing was brought back")

        self.status.setText("Confirm with Windows Hello\u2026")
        self.hello.available(looked)
        return False

    def refuse_restore(self, why):
        self.guard.forget()
        self.status.setText(why)

    def finish_restore(self):
        held = self.guard.recovery.take()           # None when the time ran out or the PC was locked.
        if not held or (self.windows and locked()):
            self.status.setText("It is too late to bring that back")
            return
        h = self.history
        before, back, queue = held
        # Checked again, so that a rule that changed since is applied too.
        back = [clip for clip in back if self.guard.eligible(clip)]
        newer = [clip for clip in h.items if clip not in before]
        h.items = [clip for clip in before if clip in back or clip in h.pins]
        for clip in reversed(newer):
            h.add(clip)
        h.queue = [clip for clip in queue if clip in h.items]
        self.refresh()
        self.status.setText("Brought back")

    def delete_clipboard_data(self):
        """Every clip goes, the pinned ones too, with every copy Pacecrest saved. There is no undo."""
        self.guard.forget()
        self.guard.clear_active()
        self.pins.clear()
        self.history.clear()
        self.refresh()
        if self.pinned_file:
            for path in (self.pinned_file, self.pinned_file.with_suffix(".unreadable"),
                         *self.folder.glob(backup.BEFORE + "*/" + self.pinned_file.name)):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    self.status.setText("A saved clipboard file could not be deleted")
                    return
        self.status.setText("All clipboard data of Pacecrest is deleted")


def self_check(report):
    """Prove that the packaged program holds every part it needs. Used by the build server.

    @param report file that gets "ok" or what went wrong.
    """
    try:
        import tempfile
        from project_store import protect as same_user
        from cryptography.hazmat.primitives.ciphers import Cipher  # noqa: F401  Fails with the real reason.
        from services.convert import SCRIPT, text_to_pdf
        from services.pdfedit import Note, PdfPlan
        from services.phone import PAGE as phone_page
        import segno
        import zxingcpp  # noqa: F401
        from services.pdfview import PdfView
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            text, plain, locked = (Path(folder) / name for name in ("a.txt", "a.pdf", "b.pdf"))
            text.write_text("Pacecrest", encoding="utf-8")
            text_to_pdf(text, plain)
            plan = PdfPlan()
            plan.add(plain)
            plan.write_on(0, Note("Added", .5, .5))
            plan.save(locked, password="key")
            view = PdfView(locked.read_bytes(), "key")
            drawn = not view.draw(0, 200, 200).isNull()
            view.close()
            home = Path(folder) / "home"
            home.mkdir()
            (home / "notes.dat").write_bytes(same_user(b"[]"))
            backup.save(Path(folder) / "all.pacecrest", "a password", home, same_user, None)
            kept = backup.read(Path(folder) / "all.pacecrest", "a password")["files"] == {"notes.dat": "W10="}
        said = "ok" if drawn and kept and segno.make("a").matrix and phone_page.is_file() and SCRIPT.is_file() else "a part is missing"
        if said == "ok" and store.packaged():
            said = f"ok packaged, startup task read: {store.ask()}"
        Path(report).write_text(said, encoding="utf-8")
    except Exception as error:
        Path(report).write_text(repr(error), encoding="utf-8")


def begin():
    """What must happen before Qt starts: bring back a backup and choose the size."""
    settings = QSettings("Pacecrest", "Desktop")
    if sys.platform == "win32":
        if backup.finish(data_folder(), protect, settings) is False:
            settings.setValue("restore_failed", True)
    size = SIZES.get(settings.value("size", ""), 1.0)
    if size == 1.0:
        os.environ.pop("QT_SCALE_FACTOR", None)
    else:
        os.environ["QT_SCALE_FACTOR"] = str(size)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == again.FLAG:
        again.wait_for(sys.argv[2])
    if "--self-check" not in sys.argv:
        begin()
    app = QApplication([])
    if len(sys.argv) == 3 and sys.argv[1] == "--self-check":
        self_check(sys.argv[2])
        sys.exit()
    if call_other():
        sys.exit()
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(style())
    only = Only(app)
    pacecrest = Pacecrest()
    only.called.connect(pacecrest.show_again)
    app.exec()

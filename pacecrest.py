"""Pacecrest: starts the app and connects the pages, the services and the notch."""
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractScrollArea, QApplication, QHBoxLayout, QLabel, QListWidgetItem,
                               QWidget)

from bundle import bundle
from desktop import Desktop, app_icon
from extras import extras
from history import Clip, History
from project_store import protect
from projects import Projects
from quick import quick_actions
from services.agenda import Agenda
from services.assistant import Assistant
from services.camera import Camera
from services.former import bring_all, data_folder
from services.lastplayed import LastPlayed
from services.launch import Launch
from services.lyrics import Lyricist
from services.media import MediaWorker
from services.places import Places
from tasks import Tasks
from ui.ask import AskPage, TranslatePage
from ui.clipboard import ClipboardPage
from ui.elements import GREEN, WHITE, Button, Glide, IconButton, TabBar
from ui.home import HomePage
from ui.launch import LaunchBar, LaunchEditor
from ui.lyrics import LyricsPage
from ui.notch import Notch
from ui.pages import Pages
from ui.physics import clock
from ui.settings import SettingsPage
from ui.style import STYLE
from ui.today import TodayPage
from utilities import Shelf
from windows import PasteKey, excluded

HEADER, FOOTER, SIDE = 46, 30, 24
HEIGHTS = {"Home": 304, "Clipboard": 292, "Shelf": 372, "Snippets": 372, "Projects": 440,
           "Tools": 412, "Actions": 372, "Settings": 468, "Lyrics": 324, "Today": 326,
           "Ask": 432, "Translate": 372}
TABS = ("Home", "Today", "Ask", "Clipboard", "Shelf", "Snippets", "Projects", "Tools", "Actions")
INSIDE = {"Lyrics": "Home", "Translate": "Ask"}   # pages without a tab, and the tab they belong to
SWIPE = 120                 # wheel units sideways that count as one page


class Pacecrest(QWidget):
    """The open content of the notch, and the place where features meet."""

    def __init__(self):
        super().__init__()
        self.history = History()
        self.pins = self.history.pins
        self.cb = QApplication.clipboard()
        self.visible_clips = []
        self.windows = QApplication.platformName() == "windows"
        if self.windows:
            bring_all()  # Before anything reads its file.
        folder = data_folder()
        QApplication.setWindowIcon(app_icon())
        self.media = None
        self.memory = LastPlayed(folder / "lastplayed.dat", protect) if self.windows else None
        self.agenda = Agenda(folder / "agenda.dat" if self.windows else None, protect, self)
        self.camera = Camera(self)
        self.region = None
        self.browse = QDesktopServices.openUrl

        self.tabs = Pages()
        self.build_frame()
        self.home = HomePage(self.agenda, self.camera)
        self.tabs.addTab(self.home, "Home")
        self.lyricist = Lyricist(self)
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
        self.home.add_below(self.sites)
        self.build_clipboard()
        extras(self.tabs, self.cb, self.write, self.history, self.status, self.offer_undo)
        self.projects = Projects(self)
        self.tabs.addTab(self.projects, "Projects")
        self.tabs.addTab(quick_actions(self), "Actions")
        self.tasks = Tasks(folder / "todo.dat" if self.windows else None, protect, self.notch, self.status.setText)
        self.places = Places(folder / "places.dat" if self.windows else None, protect, self)
        self.today = TodayPage(self.places, self.tasks.todo)
        self.tabs.addTab(self.today, "Today")
        self.places.failed.connect(self.status.setText)
        self.places.changed.connect(lambda: self.status.setText(""))
        self.today.said.connect(self.status.setText)
        self.today.tasks.add.clicked.connect(self.tasks.add)
        self.assistant = Assistant(folder / "assistant.dat" if self.windows else None, protect, self)
        self.assistant.failed.connect(self.status.setText)
        self.ask, self.translate = AskPage(self.assistant), TranslatePage(self.assistant)
        for page, name in ((self.ask, "Ask"), (self.translate, "Translate")):
            self.tabs.addTab(page, name)
            page.go.connect(self.open_page)
            page.copy.connect(self.copy_text)
        self.build_settings()
        for name in TABS:
            self.bar.add(name)
        self.tabs.order = ["Home", "Lyrics", "Today", "Ask", "Translate", *TABS[3:], "Settings"]
        self.swiped = self.swiped_at = 0
        for keys, way in (("Ctrl+Tab", 1), ("Ctrl+Shift+Tab", -1)):
            QShortcut(QKeySequence(keys), self, lambda w=way: self.tabs.step(w), context=Qt.WindowShortcut)
        self.tabs.currentChanged.connect(self.page_changed)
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
        self.mode(False)
        self.key.register_open()
        self.key.register_hide()
        self.place()
        app.primaryScreen().availableGeometryChanged.connect(self.place)
        self.notch.show()
        self.notch.tuck.start()
        self.tasks.set_shown(self.windows and self.todo.isChecked())
        self.todo.toggled.connect(self.tasks.set_shown)

    # Building

    def build_frame(self):
        """Header with tabs and shortcuts, footer with the status line."""
        self.head = QWidget(self)
        row = QHBoxLayout(self.head)
        row.setContentsMargins(0, 10, 0, 4)
        row.setSpacing(4)
        self.bar = TabBar()
        row.addWidget(self.bar)
        row.addStretch()
        self.time = QLabel()
        self.time.setObjectName("hint")
        row.addWidget(self.time)
        row.addSpacing(6)
        self.dot = IconButton("record", "Clipboard capture")
        self.dot.clicked.connect(lambda: self.capture.toggle())
        cut = IconButton("snip", "Snip")
        cut.clicked.connect(self.snip)
        gear = IconButton("settings", "Settings")
        gear.clicked.connect(lambda: self.open_page("Settings"))
        for button in (self.dot, cut, gear):
            row.addWidget(button)
        self.tabs.setParent(self)
        self.foot = QWidget(self)
        line = QHBoxLayout(self.foot)
        line.setContentsMargins(0, 0, 0, 6)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setObjectName("hint")
        line.addWidget(self.status, 1)
        self.undo = Button("Undo clear")
        self.undo.setFixedHeight(24)
        self.undo.hide()
        self.undo.clicked.connect(self.undo_clear)
        line.addWidget(self.undo)

    def build_clipboard(self):
        page = ClipboardPage(
            lambda row: self.visible_clips[row] if row < len(self.visible_clips) else None,
            lambda clip: (self.history.selected.index(clip) + 1 if clip in self.history.selected else 0,
                          clip in self.pins))
        self.tabs.addTab(page, "Clipboard")
        self.search, self.kind, self.cards = page.search, page.kind, page.cards
        self.capture, self.enqueue, self.next, self.empty = page.capture, page.enqueue, page.next, page.empty
        self.together = page.together
        self.search.textChanged.connect(self.refresh)
        self.kind.currentIndexChanged.connect(self.change_filter)
        self.cards.itemClicked.connect(self.toggle)
        for button, action in ((page.capture.toggled, self.mode), (page.delete.clicked, self.remove_clips),
                               (page.enqueue.clicked, self.prepare), (page.together.clicked, self.copy_together), (page.next.clicked, self.advance),
                               (page.clear.clicked, self.clear), (page.pin.clicked, self.pin)):
            button.connect(action)

    def build_settings(self):
        page = SettingsPage()
        self.tabs.addTab(page, "Settings")
        self.blur, self.reduce, self.player = page.blur, page.reduce, page.player
        self.todo, self.tuck = page.todo, page.tuck
        self.hover, self.find_lyrics, self.strip = page.hover, page.lyrics, page.strip
        self.live, self.shortcut, self.exclusions = page.live, page.shortcut, page.exclusions
        self.calendar = page.calendar
        page.opacity.setValue(self.glass.alpha)
        page.themes.currentIndexChanged.connect(self.set_theme)
        page.opacity.valueChanged.connect(self.set_alpha)
        page.reduce.toggled.connect(lambda on: setattr(clock, "reduced", on))
        page.blur.toggled.connect(self.set_glass)
        page.live.toggled.connect(self.notch.set_live)
        page.tuck.toggled.connect(self.notch.tuck.set_enabled)
        page.hover.toggled.connect(lambda on: setattr(self.notch, "hover_opens", on))
        page.lyrics.toggled.connect(self.lyricist.set_enabled)
        page.strip.toggled.connect(self.show_line)
        page.player.toggled.connect(self.set_player)
        page.shortcut.clicked.connect(self.hotkey)
        page.quit.clicked.connect(QApplication.quit)
        page.use.clicked.connect(self.use_calendar)
        self.key = PasteKey(self)
        QApplication.instance().installNativeEventFilter(self.key)
        self.desktop = Desktop(self, page.look, page.themes, page.opacity)
        page.look.addStretch()

    # Notch hooks

    @property
    def is_open(self):
        return self.notch.is_open

    def open_height(self):
        return HEIGHTS[self.tabs.name]

    def resizeEvent(self, event):
        width, height = self.width() - 2 * SIDE, self.height()
        self.head.setGeometry(SIDE, 0, width, HEADER)
        self.tabs.setGeometry(SIDE, HEADER, width, height - HEADER - FOOTER)
        self.foot.setGeometry(SIDE, height - FOOTER, width, FOOTER)

    def woke(self):
        """The notch is opening."""
        self.time.setText(time.strftime("%I:%M %p").lstrip("0"))
        self.home.wake()

    def rested(self):
        """The notch is closing. The camera must be off by the time it has closed."""
        self.home.rest()

    def dropped(self, data):
        shelf = self.findChild(Shelf)
        shelf.collect(data)
        self.open_page("Shelf")
        self.status.setText(f"{shelf.count()} files in this shelf collection")

    def show_track(self, track):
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

    def copy_text(self, text):
        """Copy an answer and stay open, so the conversation can go on."""
        if text:
            self.cb.setText(text)
            self.status.setText("Copied")

    def ask_about(self, text):
        """Open the Ask page with a question."""
        self.open_page("Ask")
        if self.assistant.ready and not self.ask.number:
            self.ask.put(text)

    def open_page(self, name):
        self.tabs.open(name)

    def page_changed(self, name):
        self.bar.select(INSIDE.get(name, name))
        self.home.rest()
        self.notch.grow()

    def open_panel(self):
        self.desktop.hidden = False
        self.notch.expand()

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
        self.open_page("Tools")
        self.open_panel()
        self.tabs.page("Tools").scan.click()

    def save_capture(self, image):
        if self.write(image) and self.capture.isChecked():
            self.history.add(Clip(f"Image {image.width()}×{image.height()}", image, image.sizeInBytes()))
            self.refresh()

    # Settings

    def set_theme(self, index):
        self.glass.theme = index
        self.notch.update()
        self.tasks.look_again()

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

    def hotkey(self, on):
        if on and not self.key.enable(True):
            self.shortcut.setChecked(False)
            self.status.setText("Shortcut unavailable")
        elif not on:
            self.key.enable(False)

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
        self.site_editor.close()
        self.tasks.stop()
        self.camera.stop()
        self.stop_media()
        self.agenda.stop()

    # Clipboard

    def change_filter(self):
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
        for clip in self.history.selected:
            self.pins.symmetric_difference_update([clip])
        self.history.selected.clear()
        self.refresh()

    def mode(self, enabled):
        self.refresh()
        self.notch.set_capturing(enabled)
        self.dot.show_icon("record", GREEN if enabled else WHITE)
        self.dot.setToolTip("Clipboard capture is on" if enabled else "Clipboard capture is off")
        self.capture.setText("Pause capture" if enabled else "Enable capture")
        self.status.setText("Capturing new text and images • pause before copying secrets"
                            if enabled else "Capture off • enable to collect new copies until exit")

    def read(self):
        if not self.capture.isChecked() or excluded(self.blocked()):
            return
        data = self.cb.mimeData()
        if data is None or data.hasFormat("application/x-pacecrest-local"):
            return
        prefix = 'application/x-qt-windows-mime;value="'
        if data.hasFormat(prefix + 'ExcludeClipboardContentFromMonitorProcessing"'):
            return
        flag = prefix + 'CanIncludeInClipboardHistory"'
        if data.hasFormat(flag) and not int.from_bytes(bytes(data.data(flag)), "little"):
            return
        if data.hasImage():
            value = self.cb.image()
            if value.isNull():
                return
            label = f"Image {value.width()}×{value.height()}"
            size = value.sizeInBytes()
        elif data.hasText() and not data.hasUrls():
            value = data.text()
            label = value
            size = len(value.encode("utf-8"))
        else:
            return
        if not self.history.add(Clip(label, value, size)):
            self.status.setText("History full • unpin older clips or copy a smaller item")
            return
        self.refresh()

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
            if mode in ("Images", "Text") and isinstance(clip.value, QImage) != (mode == "Images"):
                continue
            if self.search.text().casefold() in clip.label.casefold():
                self.visible_clips.append(clip)
        self.cards.clear()
        for clip in self.visible_clips:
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
        scroll.setValue(position)
        self.together.setText(f"Copy {len(h.selected)} together" if h.selected else "Copy together")
        self.together.setEnabled(bool(h.selected))
        self.enqueue.setText(f"Queue {len(h.selected)}")
        self.enqueue.setEnabled(bool(h.selected))
        self.next.setText(f"Copy next ({len(h.queue)})")
        self.next.setEnabled(bool(h.queue))

    def toggle(self, item):
        clip = self.visible_clips[self.cards.row(item)]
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

        token = uuid.uuid4().bytes
        data.setData("application/x-pacecrest-local", token)
        self.cb.setMimeData(data)
        current = self.cb.mimeData()
        if current is None or bytes(current.data("application/x-pacecrest-local")) != token:
            self.status.setText("Clipboard busy • please retry")
            return False
        self.status.setText("Copied • Ctrl+V in the destination")
        self.notch.collapse()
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

    def offer_undo(self, restore):
        self.restore_clear = restore
        self.undo.show()

    def undo_clear(self):
        restore = self.restore_clear
        self.restore_clear = None
        self.undo.hide()
        restore()
        self.status.setText("Clear undone")

    def clear(self):
        h = self.history
        items, queue, selected, pins = h.items[:], h.queue[:], h.selected[:], set(h.pins)

        def restore():
            newer = h.items[:]
            h.clear()
            h.items, h.queue, h.selected = items, queue, selected
            h.pins.update(pins)
            for clip in reversed(newer):
                h.add(clip)
            self.refresh()

        if items or queue:
            self.offer_undo(restore)
        self.history.clear()
        self.search.clear()
        self.refresh()
        self.status.setText("History cleared • projects and Windows clipboard unchanged")


if __name__ == "__main__":
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    pacecrest = Pacecrest()
    app.exec()

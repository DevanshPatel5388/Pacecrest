from pathlib import Path
from projects import Projects
from desktop import Desktop
from quick import quick_actions
from PySide6.QtCore import QStandardPaths, QUrl
import base64
from glass import acrylic, Glass, reveal, fade_page
from windows import PasteKey, excluded
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QCheckBox, QComboBox, QSlider
from PySide6.QtCore import Qt, QMimeData, QSize
from PySide6.QtGui import QIcon, QPixmap, QImage
from PySide6.QtWidgets import (QApplication, QPushButton, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QTabWidget, QLineEdit, QListWidget, QListWidgetItem,
    QListView, QAbstractItemView, QFrame)
from history import History, Clip
from lastplayed import LastPlayed
from media import MediaWorker
from project_store import protect
from notch import Trigger, IDLE_SIZE
from extras import extras

STYLE = """
* {color:#eff4ff; font:14px 'Segoe UI';}
QFrame#panel {background:#0b1229; border:2px solid #687cdb; border-radius:20px;}
QPushButton,QLineEdit,QPlainTextEdit,QListWidget {background:#172341;
 border:1px solid #344877; padding:7px; border-radius:10px;}
QPushButton:hover,QListWidget::item:hover {background:#253960;}
QPushButton:disabled {color:#7987a5;}
QTabWidget::pane {border:0;}
QTabBar::tab {padding:8px 10px; border-radius:13px;}
QTabBar::tab:selected,QPushButton:checked,QPushButton#next:enabled {
 background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #7237be,stop:1 #086ea7);}
QListWidget::item:selected {background:#425693;}
QCheckBox,QComboBox,QComboBox QAbstractItemView {background:#172341;padding:6px;}
QPushButton {padding:7px 11px; border-radius:8px; background:#1c2945; border:1px solid #354362;}
QPushButton:pressed {background:#405084;}
QLineEdit:focus,QPlainTextEdit:focus {border:1px solid #8c9eff;}
QListWidget {background:rgba(7,15,34,140);border:1px solid #2c3856;}
QListWidget::item {padding:5px; border-radius:7px;}
QListWidget#recipes::item {background:#192742; margin:3px; padding:7px;}
QListWidget#recipes::item:selected {background:#324775; border:1px solid #82aaff;}
QTabBar::tab {padding:9px 10px; color:#becbe1;}
QTabBar::tab:selected {color:white; background:#304679; border-radius:9px;}
QTabBar::tab:hover:!selected {background:#23314d;}
QComboBox {border:1px solid #354564; border-radius:8px; padding:7px;}
QPushButton#primary {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #654ac9,stop:1 #146ac3);font-weight:600;}
QPushButton#primary:hover {background:#556bdd;}
QLabel#hint {color:#a7bce1; font-size:13px;}
"""


class Vela(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoMouseReplay)
        self.setFixedSize(604, 506)
        self.history = History()
        self.cb = QApplication.clipboard()
        self.star = Trigger(self)
        icon = QPixmap()
        icon.loadFromData(base64.b64decode(Path(__file__).with_name("icon.b64").read_bytes()), "ICO")
        if not icon.isNull():
            QApplication.setWindowIcon(QIcon(icon))
        self.star.setCursor(Qt.PointingHandCursor)
        self.star.setObjectName("star")
        self.star.setAccessibleName("Open Vela")
        self.star.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.star.setAttribute(Qt.WA_TranslucentBackground)
        self.star.setFixedSize(IDLE_SIZE)
        self.star.clicked.connect(self.open_panel)
        self.place()
        QApplication.primaryScreen().availableGeometryChanged.connect(self.place)
        self.star.show()
        self.star.setToolTip("Vela • click to open or drop files here")

        frame = self.glass = Glass()
        frame.setObjectName("panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        body = QVBoxLayout(frame)
        body.setContentsMargins(18, 12, 18, 12)
        top = QHBoxLayout()
        top.addWidget(QLabel("<span style='font-size:19px;color:#b1bfff'>✦</span>  <b style='font-size:18px'>Vela</b>"))
        top.addStretch()
        self.capture = QPushButton("Enable capture")
        self.capture.setCheckable(True)
        self.capture.toggled.connect(self.mode)
        snip = QPushButton("Snip")
        snip.clicked.connect(self.snip)
        top.addWidget(snip)
        top.addWidget(self.capture)
        quit_button = QPushButton("Exit")
        quit_button.clicked.connect(QApplication.quit)
        self.undo = QPushButton("Undo clear")
        self.undo.hide()
        self.undo.clicked.connect(self.undo_clear)
        top.addWidget(self.undo)
        body.addLayout(top)
        self.tabs = QTabWidget()
        body.addWidget(self.tabs)
        page = QWidget()
        self.tabs.addTab(page, "Clipboard")
        layout = QVBoxLayout(page)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search copied text or type Image")
        self.search.textChanged.connect(self.refresh)
        filters = QHBoxLayout()
        filters.addWidget(self.search)
        self.kind = QComboBox()
        self.kind.addItems(["All", "Images", "Text", "Pinned", "Queue"])
        self.kind.currentIndexChanged.connect(self.change_filter)
        delete = QPushButton("Remove")
        delete.clicked.connect(self.remove_clips)
        filters.addWidget(delete)
        filters.addWidget(self.kind)
        layout.addLayout(filters)
        self.pins = self.history.pins
        self.cards = QListWidget()
        self.cards.setViewMode(QListView.IconMode)
        self.cards.setMovement(QListView.Static)
        self.cards.setResizeMode(QListView.Adjust)
        self.cards.setSelectionMode(QAbstractItemView.NoSelection)
        self.cards.setGridSize(QSize(170, 121))
        self.cards.setIconSize(QSize(148, 90))
        self.cards.itemClicked.connect(self.toggle)
        layout.addWidget(self.cards)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.enqueue = QPushButton()
        self.enqueue.clicked.connect(self.prepare)
        self.next = QPushButton()
        self.next.setObjectName("next")
        self.next.clicked.connect(self.advance)
        clear = QPushButton("Clear history")
        clear.clicked.connect(self.clear)
        pin = QPushButton("Pin / unpin")
        pin.clicked.connect(self.pin)
        for button in (self.enqueue, self.next, pin, clear):
            row.addWidget(button)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setObjectName("hint")
        body.addWidget(self.status)
        extras(self.tabs, self.cb, self.write, self.history, self.status, self.offer_undo)
        self.projects = Projects(self)
        self.tabs.addTab(self.projects, "Projects")
        self.tabs.addTab(quick_actions(self), "Actions")
        settings = QWidget()
        self.tabs.addTab(settings, "Settings")
        form = QVBoxLayout(settings)
        themes = QComboBox()
        themes.addItems(["Aurora", "Glacier", "Ember"])
        themes.currentIndexChanged.connect(self.set_theme)
        form.addWidget(themes)
        form.addWidget(QLabel("Glass opacity"))
        opacity = QSlider(Qt.Horizontal)
        opacity.setRange(175, 255)
        opacity.setValue(frame.alpha)
        opacity.valueChanged.connect(self.set_alpha)
        form.addWidget(opacity)
        self.reduce = QCheckBox("Reduce motion")
        effects = QHBoxLayout()
        effects.addWidget(self.reduce)
        self.blur = QCheckBox("Windows acrylic")
        self.blur.setChecked(True)
        self.blur.toggled.connect(self.apply_blur)
        effects.addWidget(self.blur)
        effects.addWidget(quit_button)
        form.addLayout(effects)
        self.key = PasteKey(self)
        QApplication.instance().installNativeEventFilter(self.key)
        self.shortcut = QCheckBox("Ctrl+Alt+F8 • paste next into the active window")
        self.shortcut.clicked.connect(self.hotkey)
        form.addWidget(self.shortcut)
        form.addWidget(QLabel("Skip these Windows apps during capture and shortcut paste"))
        self.exclusions = QLineEdit("keepass.exe, keepassxc.exe, 1password.exe, bitwarden.exe")
        form.addWidget(self.exclusions)
        self.player = QCheckBox("Show media player on the notch")
        self.player.setChecked(True)
        form.addWidget(self.player)
        self.desktop = Desktop(self, form, themes, opacity)
        self.place()
        self.media = None
        self.memory = None
        if QApplication.platformName() == "windows":
            folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            self.memory = LastPlayed(folder / "Vela" / "lastplayed.dat", protect)
        self.player.toggled.connect(self.set_player)
        self.set_player(self.player.isChecked())
        QApplication.instance().aboutToQuit.connect(self.stop_media)
        form.addStretch()
        self.tabs.currentChanged.connect(lambda i: fade_page(self.tabs.widget(i), not self.reduce.isChecked()))
        self.cb.dataChanged.connect(self.read)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Click to copy • Ctrl+click to queue")
        self.empty = QLabel(self.cards.viewport())
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.empty.setStyleSheet("color:#abbad3;")
        self.mode(False)
        self.key.register_open()
        self.refresh()

    def snip(self):
        from capture import Region
        self.region = Region(self)

    def save_capture(self, image):
        if self.write(image) and self.capture.isChecked():
            self.history.add(Clip(f"Image {image.width()}×{image.height()}", image, image.sizeInBytes()))
            self.refresh()

    def set_theme(self, index):
        self.glass.theme = index
        self.glass.update()

    def set_alpha(self, value):
        self.glass.alpha = value
        self.glass.update()

    def blocked(self):
        return {part.strip().casefold() for part in self.exclusions.text().split(",") if part.strip()}

    def hotkey(self, on):
        if on and not self.key.enable(True):
            self.shortcut.setChecked(False)
            self.status.setText("Shortcut unavailable")
        elif not on:
            self.key.enable(False)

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

    def place(self):
        desktop = getattr(self, "desktop", None)
        screen = desktop.screen() if desktop else QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        anchor = desktop.anchor.currentIndex() if desktop else 0
        center = [area.center().x(), area.left()+70, area.right()-70][anchor]
        self.place_notch()
        x = max(area.left(), min(center-self.width()//2, area.right()-self.width()+1))
        self.move(x, area.top() + self.star.height() + 6)

    def place_notch(self):
        desktop = getattr(self, "desktop", None)
        screen = desktop.screen() if desktop else QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        anchor = desktop.anchor.currentIndex() if desktop else 0
        center = [area.center().x(), area.left()+70, area.right()-70][anchor]
        width = self.star.width()
        x = max(area.left(), min(center - width//2, area.right() - width + 1))
        self.star.move(x, area.top())

    def stop_media(self):
        """Stop the worker and keep the last track for the next start."""
        if self.media:
            self.media.changed.disconnect()
            self.media.stop()
            self.media.wait(4000)
            self.media = None
            self.star.send = lambda name: None
        if self.memory:
            self.memory.save()

    def set_player(self, on):
        """Start or stop watching for media. Windows only."""
        self.stop_media()
        if not on:
            self.star.forget()
            if self.memory:
                self.memory.forget()
        elif QApplication.platformName() == "windows":
            self.star.show_track(self.memory.load())
            self.media = MediaWorker(self)
            self.media.changed.connect(self.star.show_track)
            self.media.changed.connect(self.memory.update)
            self.media.failed.connect(self.status.setText)
            self.star.send = self.media.send
            self.media.start()

    def apply_blur(self):
        active = acrylic(self, self.blur.isChecked())
        self.blur.setToolTip("Desktop acrylic requested" if active else "Using gradient glass")
        if self.isVisible() and self.blur.isChecked() and not active:
            self.status.setText("Using gradient glass • native acrylic unavailable")

    def open_panel(self):
        self.place()
        end = self.pos()
        self.apply_blur()
        self.show()
        reveal(self, end - QPoint(0, 18), end, 0 if self.reduce.isChecked() else 230)
        self.activateWindow()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            reveal(self, self.pos(), self.pos()-QPoint(0, 12), 0 if self.reduce.isChecked() else 125, True)
        else:
            super().keyPressEvent(event)

    def mode(self, enabled):
        self.refresh()
        self.star.set_capturing(enabled)
        self.capture.setText("Pause capture" if enabled else "Enable capture")
        self.status.setText("Capturing new text and images • pause before copying secrets"
                            if enabled else "Capture off • enable to collect new copies until exit")

    def read(self):
        if not self.capture.isChecked() or excluded(self.blocked()):
            return
        data = self.cb.mimeData()
        if data is None or data.hasFormat("application/x-vela-local"):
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
        scroll = self.cards.verticalScrollBar()
        position = scroll.value()
        self.cards.clear()
        self.visible_clips = []
        self.pins.intersection_update(h.items)
        mode = self.kind.currentText()
        for clip in (h.queue if mode == "Queue" else h.items):
            if mode == "Pinned" and clip not in self.pins:
                continue
            if mode in ("Images", "Text") and isinstance(clip.value, QImage) != (mode == "Images"):
                continue
            if self.search.text().casefold() not in clip.label.casefold():
                continue
            self.visible_clips.append(clip)
            prefix = f"✓ {h.selected.index(clip)+1}  " if clip in h.selected else ""
            item = QListWidgetItem(prefix + ("★ " if clip in self.pins else "") + clip.label[:80])
            if isinstance(clip.value, QImage):
                if not hasattr(clip, "thumbnail"):
                    thumb = clip.value.scaled(148, 90, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    clip.thumbnail = QIcon(QPixmap.fromImage(thumb))
                item.setIcon(clip.thumbnail)
            else:
                item.setToolTip("Text • " + clip.label[:300])
            if prefix:
                from PySide6.QtGui import QColor
                item.setBackground(QColor("#443986"))
            self.cards.addItem(item)
        self.empty.setGeometry(0, 10, 516, 92)
        self.empty.setText("Enable capture, then copy text or an image" if not h.items and not self.capture.isChecked() and mode == "All" else "Copy text or an image to get started" if not h.items and mode == "All" else "No matching clips")
        self.empty.setVisible(not self.visible_clips)
        scroll.setValue(position)
        self.enqueue.setText(f"Queue {len(h.selected)}")
        self.enqueue.setEnabled(bool(h.selected))
        self.next.setText(f"Copy next ({len(h.queue)})")
        self.next.setEnabled(bool(h.queue))

    def toggle(self, item):
        clip = self.visible_clips[self.cards.row(item)]
        if QApplication.keyboardModifiers() & Qt.ControlModifier:
            self.history.toggle(clip)
            self.refresh()
        else:
            self.write(clip.value)

    def prepare(self):
        self.history.enqueue()
        self.status.setText("Choose Copy next, then press Ctrl+V in your destination")
        self.refresh()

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

        import uuid
        token = uuid.uuid4().bytes
        data.setData("application/x-vela-local", token)
        self.cb.setMimeData(data)
        current = self.cb.mimeData()
        if current is None or bytes(current.data("application/x-vela-local")) != token:
            self.status.setText("Clipboard busy • please retry")
            return False
        self.status.setText("Copied • Ctrl+V in the destination")
        self.hide()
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
    vela = Vela()
    app.exec()


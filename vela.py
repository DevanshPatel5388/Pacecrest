from PySide6.QtCore import Qt, QMimeData, QSize
from PySide6.QtGui import QIcon, QPixmap, QImage
from PySide6.QtWidgets import (QApplication, QPushButton, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QTabWidget, QLineEdit, QListWidget, QListWidgetItem,
    QListView, QAbstractItemView, QFrame)
from history import History, Clip
from extras import extras

STYLE = """
* {color:#eff4ff; font:14px 'Segoe UI';}
QFrame#panel {background:#0b1229; border:2px solid #687cdb; border-radius:20px;}
QPushButton,QLineEdit,QPlainTextEdit,QListWidget {background:#172341;
 border:1px solid #344877; padding:7px; border-radius:10px;}
QPushButton:hover,QListWidget::item:hover {background:#253960;}
QPushButton:disabled {color:#7987a5;}
QPushButton#star {font-size:18px; background:#080e21; border-radius:14px;
 border:2px solid qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #c085ff,stop:1 #45ddff);}
QTabWidget::pane {border:0;}
QTabBar::tab {padding:8px 20px; border-radius:13px;}
QTabBar::tab:selected,QPushButton:checked,QPushButton#next:enabled {
 background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #7237be,stop:1 #086ea7);}
QListWidget::item:selected {background:#425693;}
QLabel#hint {color:#a7bce1; font-size:13px;}
"""


class Vela(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoMouseReplay)
        self.setFixedSize(552, 420)
        self.history = History()
        self.cb = QApplication.clipboard()
        self.star = QPushButton("✦    ⌄")
        self.star.setObjectName("star")
        self.star.setAccessibleName("Open Vela")
        self.star.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.star.setAttribute(Qt.WA_TranslucentBackground)
        self.star.setFixedSize(92, 32)
        self.star.clicked.connect(self.open_panel)
        self.place()
        QApplication.primaryScreen().availableGeometryChanged.connect(self.place)
        self.star.show()

        frame = QFrame()
        frame.setObjectName("panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        body = QVBoxLayout(frame)
        body.setContentsMargins(18, 12, 18, 12)
        top = QHBoxLayout()
        top.addWidget(QLabel("<b>✦　Vela</b>"))
        top.addStretch()
        self.capture = QPushButton("Enable capture")
        self.capture.setCheckable(True)
        self.capture.toggled.connect(self.mode)
        top.addWidget(self.capture)
        quit_button = QPushButton("Exit")
        quit_button.clicked.connect(QApplication.quit)
        top.addWidget(quit_button)
        body.addLayout(top)
        self.tabs = QTabWidget()
        body.addWidget(self.tabs)
        page = QWidget()
        self.tabs.addTab(page, "Clipboard")
        layout = QVBoxLayout(page)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search copied text or type Image")
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)
        self.cards = QListWidget()
        self.cards.setViewMode(QListView.IconMode)
        self.cards.setMovement(QListView.Static)
        self.cards.setResizeMode(QListView.Adjust)
        self.cards.setSelectionMode(QAbstractItemView.NoSelection)
        self.cards.setGridSize(QSize(150, 120))
        self.cards.setIconSize(QSize(134, 88))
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
        for button in (self.enqueue, self.next, clear):
            row.addWidget(button)
        self.status = QLabel()
        self.status.setObjectName("hint")
        body.addWidget(self.status)
        extras(self.tabs, self.cb, self.write, self.history, self.status)
        self.cb.dataChanged.connect(self.read)
        self.mode(False)
        self.refresh()

    def place(self):
        area = QApplication.primaryScreen().availableGeometry()
        self.star.move(area.center().x() - 46, area.top() + 2)
        self.move(area.center().x() - self.width() // 2, area.top() + 38)

    def open_panel(self):
        self.place()
        self.show()
        self.activateWindow()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def mode(self, enabled):
        self.capture.setText("Pause capture" if enabled else "Enable capture")
        self.status.setText("Capturing new text and images • pause before copying secrets"
                            if enabled else "Capture off • enable to collect new copies until exit")

    def read(self):
        if not self.capture.isChecked():
            return
        data = self.cb.mimeData()
        if data is None or data.hasFormat("application/x-vela-local"):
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
            self.status.setText("Item exceeds the 64 MiB history budget")
            return
        self.refresh()

    def refresh(self):
        h = self.history
        scroll = self.cards.verticalScrollBar()
        position = scroll.value()
        self.cards.clear()
        self.visible_clips = []
        for clip in h.items:
            if self.search.text().casefold() not in clip.label.casefold():
                continue
            self.visible_clips.append(clip)
            prefix = f"✓ {h.selected.index(clip)+1}  " if clip in h.selected else ""
            item = QListWidgetItem(prefix + clip.label[:80])
            if isinstance(clip.value, QImage):
                thumb = clip.value.scaled(134, 88, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                item.setIcon(QIcon(QPixmap.fromImage(thumb)))
            else:
                item.setToolTip("Text • " + clip.label[:300])
            if prefix:
                from PySide6.QtGui import QColor
                item.setBackground(QColor("#443986"))
            self.cards.addItem(item)
        scroll.setValue(position)
        self.enqueue.setText(f"Queue {len(h.selected)}")
        self.enqueue.setEnabled(bool(h.selected))
        self.next.setText(f"Copy next ({len(h.queue)})")
        self.next.setEnabled(bool(h.queue))

    def toggle(self, item):
        self.history.toggle(self.visible_clips[self.cards.row(item)])
        self.refresh()

    def prepare(self):
        self.history.enqueue()
        self.status.setText("Choose Copy next, then press Ctrl+V in your destination")
        self.refresh()

    def write(self, value):
        data = value if isinstance(value, QMimeData) else QMimeData()
        if isinstance(value, QImage):
            data.setImageData(value)
        elif isinstance(value, str):
            data.setText(value)
        data.setData("application/x-vela-local", b"1")
        self.cb.setMimeData(data)
        self.status.setText("Copied • Ctrl+V in the destination")
        self.hide()

    def advance(self):
        self.history.copy_next(self.write)
        self.refresh()

    def clear(self):
        self.history.clear()
        self.search.clear()
        self.refresh()
        self.status.setText("Vela history cleared • Windows clipboard unchanged")


if __name__ == "__main__":
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    vela = Vela()
    app.exec()

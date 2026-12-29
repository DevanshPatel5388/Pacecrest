"""Quick launch: a row of sites on Home, and the window that edits it."""
import base64
import zlib

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from services.launch import MOST
from ui.elements import QUIET, RED, WHITE, Button, IconButton, font
from ui.focus import AllowedRow
from ui.home import QuickTool
from ui.icons import icon
from ui.material import tile
from ui.window import GlassWindow, centred
from ui.ink import PAPER, veil

COLORS = ("#2f7fd0", "#c2453c", "#22875a", "#8d4bbb", "#b8651b", "#2a8c93")


class SiteTile(QuickTool):
    """One site: its icon, or the first letter of its name."""

    def __init__(self, site):
        super().__init__("", site.name, f"Open {site.name}\n{site.url}")
        self.setFixedSize(80, 64)
        self.picture = QPixmap()
        if site.icon:
            self.picture.loadFromData(base64.b64decode(site.icon))
        self.color = COLORS[zlib.crc32(site.url.encode()) % len(COLORS)]

    def paintEvent(self, event):
        p = self.begin()
        face = QRectF(self.width() / 2 - 20, 2, 40, 40)
        tile(p, face, 12, self.lift.value)
        if not self.picture.isNull():
            shape = QPainterPath()
            shape.addRoundedRect(face.adjusted(7, 7, -7, -7), 5, 5)
            p.setClipPath(shape)
            size = self.picture.size().toSizeF()
            size.scale(26, 26, Qt.KeepAspectRatio)
            box = QRectF(QPointF(), size)
            box.moveCenter(face.center())
            p.drawPixmap(box, self.picture, QRectF(self.picture.rect()))
            p.setClipping(False)
        elif self.name:
            p.drawPixmap(QPointF(face.center().x() - 9, face.center().y() - 9), icon(self.name, 18, WHITE, 3.0))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(face.adjusted(6, 6, -6, -6), 8, 8)
            p.setPen(QColor(PAPER))
            p.setFont(font(15, QFont.Bold))
            p.drawText(face, Qt.AlignCenter, self.caption[:1].upper())
        if self.hasFocus():
            p.setPen(QPen(veil(170), 1.5))
            p.drawRoundedRect(face, 12, 12)
        p.setPen(QColor(QUIET))
        p.setFont(font(11))
        p.drawText(QRectF(2, 45, self.width() - 4, 17), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.caption, Qt.ElideRight, self.width() - 6))


class EditTile(SiteTile):
    """The last tile, which opens the editor."""

    def __init__(self, count):
        class Shown:
            name, url, icon = "Edit" if count else "Add sites", "", ""
        super().__init__(Shown)
        self.name = "settings" if count else "plus"
        self.setToolTip("Add, remove or reorder sites")
        self.setAccessibleName("Edit quick launch")


class LaunchBar(QWidget):
    """The row of tiles."""
    opened = Signal(str)
    edit = Signal()

    def __init__(self, launch):
        super().__init__()
        self.launch = launch
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(6)
        self.setFixedHeight(64)
        launch.changed.connect(self.follow)
        self.follow()

    def follow(self):
        while self.row.count():
            old = self.row.takeAt(0).widget()
            if old:
                old.hide()
                old.deleteLater()
        self.row.addStretch()
        for site in self.launch.sites:
            one = SiteTile(site)
            one.clicked.connect(lambda url=site.url: self.opened.emit(url))
            self.row.addWidget(one)
        last = EditTile(len(self.launch.sites))
        last.clicked.connect(self.edit)
        self.row.addWidget(last)
        self.row.addStretch()


class SiteRow(AllowedRow):
    """One site in the editor, with buttons to move and remove it."""

    def __init__(self, site, remove, earlier):
        super().__init__(site.name, "", remove)
        self.url = site.url
        self.move_up = IconButton("left", f"Move {site.name} one place earlier", 26, 11, parent=self)
        self.move_up.setFocusPolicy(Qt.TabFocus)
        self.move_up.clicked.connect(earlier)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.move_up.move(self.width() - 59, 4)

    def paintEvent(self, event):
        p = QPainter(self)
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 11)
        for x, wide, size, color, text in ((12, 120, 13, WHITE, self.text),
                                           (140, self.width() - 206, 12, QUIET, self.url.split("://", 1)[-1])):
            p.setFont(font(size))
            p.setPen(QColor(color))
            p.drawText(QRectF(x, 0, wide, 34), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(text, Qt.ElideRight, int(wide)))


class LaunchEditor(GlassWindow):
    """Adds, removes and orders the sites. Every change is saved at once."""

    def __init__(self, launch, like):
        super().__init__(like)
        self.setWindowTitle("Pacecrest quick launch")
        self.launch = launch
        column = QVBoxLayout(self.body)
        column.setContentsMargins(24, 20, 24, 20)
        column.setSpacing(9)
        head = QLabel("Quick launch")
        head.setStyleSheet("font-size:20px;font-weight:700;")
        column.addWidget(head)
        self.site, self.name = QLineEdit(), QLineEdit()
        self.site.setPlaceholderText("Site, such as example.com")
        self.site.setAccessibleName("Site")
        self.name.setPlaceholderText("Name (optional)")
        self.name.setAccessibleName("Name")
        self.name.setMaxLength(30)
        self.name.setFixedWidth(130)
        self.add = Button("Add")
        self.add.setObjectName("primary")
        self.add.clicked.connect(self.put)
        line = QHBoxLayout()
        line.setSpacing(7)
        line.addWidget(self.site, 1)
        line.addWidget(self.name)
        line.addWidget(self.add)
        column.addLayout(line)
        for box in (self.site, self.name):
            box.returnPressed.connect(self.put)
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        column.addWidget(self.hint)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        column.addLayout(self.rows)
        column.addStretch()
        done = Button("Done")
        done.clicked.connect(self.close)
        column.addWidget(done, 0, Qt.AlignRight)
        launch.changed.connect(self.follow)
        self.follow()

    def open(self):
        self.say("")
        self.hide()
        self.set_card(centred(480, 200 + MOST * 40))
        self.appear()
        self.site.setFocus()

    def say(self, wrong):
        count = len(self.launch.sites)
        self.hint.setText(wrong or f"{count} of {MOST} sites. They open in your default browser.")
        self.hint.setStyleSheet(f"color:{RED.name()};" if wrong else "")

    def put(self):
        wrong = self.launch.add(self.site.text(), self.name.text())
        if not wrong:
            self.site.clear()
            self.name.clear()
            self.site.setFocus()
        self.say(wrong)

    def follow(self):
        while self.rows.count():
            old = self.rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        for site in self.launch.sites:
            self.rows.addWidget(SiteRow(site, lambda checked=False, u=site.url: self.launch.remove(u),
                                        lambda checked=False, u=site.url: self.launch.earlier(u)))
        self.add.setEnabled(len(self.launch.sites) < MOST)
        self.say("")

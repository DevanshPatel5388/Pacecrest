"""Focus mode on screen: the cover that asks first, and the list of what a task allows."""
from PySide6.QtCore import QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout,
                               QWidget)

import windows
from services import installed
from services.browser import BROWSERS
from services.focus import SYSTEM, host_of
from ui.elements import ORANGE, QUIET, Button, Choice, Glide, IconButton, font
from ui.icons import icon
from ui.material import tile
from ui.programs import ProgramPicker
from ui.window import GlassWindow
from ui.ink import WHITE, dress

LEAST = 360, 400    # the cover never gets smaller than its question
BROWSE = "browse"


class Cover(GlassWindow):
    """Lies over a program or page that is not on the list. It never takes the keyboard."""
    flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint
             | Qt.WindowDoesNotAcceptFocus)
    radius = 10
    chosen = Signal(str)

    def __init__(self, like):
        super().__init__(like)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAccessibleName("Focus mode")
        self.glass.least = 0.88     # Enough to read by, too much to be tempted.
        self.about = None
        self.box = None
        outer = QVBoxLayout(self.body)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.addStretch()
        middle = QWidget()
        middle.setFixedWidth(320)
        column = QVBoxLayout(middle)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        sign = QLabel()
        sign.setPixmap(icon("shield", 46, ORANGE, 3.0))
        self.title, self.text = QLabel(), QLabel()
        self.title.setStyleSheet("font-size:19px;font-weight:700;")
        dress(self.text, "color:{quiet};font-size:13px;")
        column.addWidget(sign, 0, Qt.AlignHCenter)
        for label in (self.title, self.text):
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignCenter)
            label.setWordWrap(True)
            column.addWidget(label)
        self.buttons = {}
        for name in ("add", "pass", "minimize", "end"):
            button = Button("")
            button.setFixedHeight(36)
            button.setFocusPolicy(Qt.NoFocus)
            button.clicked.connect(lambda checked=False, n=name: self.chosen.emit(n))
            self.buttons[name] = button
            column.addWidget(button)
        self.buttons["add"].setObjectName("primary")
        outer.addWidget(middle, 0, Qt.AlignHCenter)
        outer.addStretch()

    def ask(self, kind, key, name, task, front):
        """@param front the window to cover. Asking the same again only follows the window."""
        same = self.isVisible() and self.about and self.about[:2] == (kind, key) \
            and self.about[3].hwnd == front.hwnd
        self.about = kind, key, name, front
        if same and front.box == self.box:
            return
        self.box = front.box
        if not same:
            short = self.fontMetrics().elidedText(task, Qt.ElideRight, 150)
            self.title.setText(f"{name} is not on your {short} list")
            self.text.setText("Focus mode is on. Add this site to open it every time you work on this task, "
                              "or switch to another tab." if kind == "site" else
                              "Focus mode is on. Add this program to open it every time you work on this task.")
            self.buttons["add"].setText(f"Add to {short}")
            self.buttons["pass"].setText("Allow for 5 minutes")
            self.buttons["minimize"].setText("Minimize this window")
            self.buttons["end"].setText("End focus for now")
            self.buttons["minimize"].setVisible(kind == "app")
            for label in (self.title, self.text):
                label.ensurePolished()
                label.setFixedHeight(label.heightForWidth(320))
            self.hide()
        self.lie_over(front.box)
        if not same:
            self.see()
            self.rise.jump(0)
            self.on_frame()
            self.show()
            self.lie_over(front.box)
            self.rise.to(1)

    def lie_over(self, box):
        """Match the window, grown around its middle if it is smaller than the question."""
        left, top, right, bottom = box
        scale = windows.scale_of(int(self.winId())) * windows.zoom() if windows.WINDOWS else 1.0
        more_x = max(0, round(LEAST[0] * scale) - (right - left)) // 2
        more_y = max(0, round(LEAST[1] * scale) - (bottom - top)) // 2
        box = left - more_x, top - more_y, right + more_x, bottom + more_y
        if QApplication.platformName() == "windows":
            windows.put_over(int(self.winId()), box)
        else:
            self.setGeometry(QRect(box[0], box[1], box[2] - box[0], box[3] - box[1]))

    def leave(self):
        self.box = None
        if self.isVisible():
            self.hide()

    # The cover is a plain sheet: no shadow around it, no drag, and it only fades.

    def card(self):
        return QRectF(self.rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.body.setGeometry(self.rect())

    def on_frame(self):
        self.setWindowOpacity(min(1.0, max(0.0, self.rise.value)))

    def mousePressEvent(self, event):
        event.accept()

    def keyPressEvent(self, event):
        event.accept()


class AllowedRow(QWidget):
    """One allowed program or site with a button that takes it off."""

    def __init__(self, text, note, remove):
        super().__init__()
        self.text, self.note = text, note
        self.setFixedHeight(34)
        self.setAccessibleName(f"{text}, {note}")
        self.drop = IconButton("close", f"Remove {text}", 26, 11, parent=self)
        self.drop.setFocusPolicy(Qt.TabFocus)
        self.drop.clicked.connect(remove)

    def resizeEvent(self, event):
        self.drop.move(self.width() - 31, 4)

    def paintEvent(self, event):
        p = QPainter(self)
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 11)
        p.setFont(font(12))
        p.setPen(QColor(QUIET))
        wide = p.fontMetrics().horizontalAdvance(self.note)
        p.drawText(QRectF(self.width() - 40 - wide, 0, wide + 2, 34), Qt.AlignVCenter, self.note)
        p.setFont(font(13))
        p.setPen(QColor(WHITE))
        room = self.width() - wide - 62
        p.drawText(QRectF(12, 0, room, 34), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.text, Qt.ElideRight, room))


class AllowedList(QWidget):
    """Chooses the programs and sites that stay open during a task."""

    def __init__(self):
        super().__init__()
        self.programs, self.places = {}, []
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 6, 0, 0)
        column.setSpacing(9)
        head = QLabel("Allowed during focus")
        head.setObjectName("group")
        column.addWidget(head)
        self.app = Choice()
        self.app.setAccessibleName("Add a program")
        self.app.activated.connect(self.add_app)
        column.addWidget(self.app)
        line = QHBoxLayout()
        line.setSpacing(7)
        self.site = QLineEdit()
        self.site.setPlaceholderText("Add a site")
        self.site.setAccessibleName("Site to allow")
        self.site.returnPressed.connect(self.add_site)
        add = Button("Add")
        add.clicked.connect(self.add_site)
        line.addWidget(self.site, 1)
        line.addWidget(add)
        column.addLayout(line)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        self.rows = QVBoxLayout(holder)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(6)
        self.area.setWidget(holder)
        self.glide = Glide(self.area)
        column.addWidget(self.area, 1)
        self.hint = QLabel("Browsers open by themselves. Only their sites are checked.\n"
                           "Anything else is covered, and Pacecrest asks you first.")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        column.addWidget(self.hint)

    def fill(self, apps, sites):
        self.programs, self.places = dict(apps), list(sites)
        self.site.clear()
        self.show_rows()

    def apps(self):
        return sorted(([exe, name] for exe, name in self.programs.items()), key=lambda row: row[1].casefold())

    def sites(self):
        return sorted(self.places)

    def add_app(self, index):
        found = self.app.itemData(index)
        if found == BROWSE:
            self.app.setCurrentIndex(0)
            self.choose_programs()
        elif found:
            self.programs[found[0]] = found[1]
            self.show_rows()

    def offered(self, rows):
        """Leave out programs already allowed and those focus never covers."""
        return [[exe, name] for exe, name in rows
                if exe not in self.programs and exe not in SYSTEM and exe not in BROWSERS]

    def choose_programs(self):
        """Pick from every installed and open program."""
        found = dict(installed.programs())
        found.update(windows.open_programs())
        rows = sorted(found.items(), key=lambda row: row[1].casefold())
        picker = ProgramPicker(self.offered(rows), self.window())
        if picker.exec():
            self.programs.update(dict(picker.chosen()))
            self.show_rows()

    def add_site(self):
        """Take a pasted link or a typed name."""
        host = host_of(self.site.text())
        self.site.setStyleSheet("" if host else "border:1px solid #ff7b72;")
        if not host:
            self.site.setToolTip("Type a site such as example.com")
            return
        if host not in self.places:
            self.places.append(host)
        self.site.clear()
        self.show_rows()

    def remove(self, kind, key):
        self.programs.pop(key, None) if kind == "app" else self.places.remove(key)
        self.show_rows()

    def show_rows(self):
        while self.rows.count():
            old = self.rows.takeAt(0).widget()
            if old:
                old.hide()
                old.deleteLater()
        for exe, name in self.apps():
            self.rows.addWidget(AllowedRow(name, "program", lambda checked=False, k=exe: self.remove("app", k)))
        for host in self.sites():
            self.rows.addWidget(AllowedRow(host, "site", lambda checked=False, k=host: self.remove("site", k)))
        self.rows.addStretch()
        self.app.clear()
        self.app.addItem("Add a program\u2026", None)
        self.app.addItem("Choose from all your programs\u2026", BROWSE)
        for exe, name in self.offered(sorted(windows.open_programs(), key=lambda row: row[1].casefold())):
            self.app.addItem(name, [exe, name])

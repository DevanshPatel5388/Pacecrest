"""The header: tabs that can be dragged and pinned, the door to search, and the More page."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.elements import BLUE, GREEN, QUIET, WHITE, Element, font
from ui.icons import icon
from ui.material import tile
from ui.physics import SLIDE, Value
from ui.ink import PAPER, veil

ICONS = {"Home": "home", "Today": "sun", "Ask": "ask", "Clipboard": "clipboard", "Shelf": "shelf",
         "Snippets": "lines", "Projects": "folder", "Reports": "chart", "Documents": "file",
         "Notes": "pencil", "Phone": "phone", "More": "down"}
MORE = {"Notes": ("Write it down before you forget", "#8a6a10"),
        "Phone": ("Send files to and from your phone", "#2c6e9e"),
        "Documents": ("Convert, scan, edit and shrink files", "#1d5fb0"),
        "Snippets": ("Texts you type often", "#6a43a8"),
        "Projects": ("Clips, notes and files by topic", "#a85a18"),
        "Reports": ("Your week and month at a glance", "#23774a")}
GLYPH = 15
DRAG = 8            # pixels before a press on a tab becomes a drag


class Tab(Element, QPushButton):
    """One page name in the header. The highlight behind it belongs to TabBar."""

    def __init__(self, text, bar):
        super().__init__(text, bar)
        self.bar = bar
        self.light = False      # a green dot, such as while the clipboard is recorded
        self.slot = Value(self, 0, SLIDE)
        self.held = None        # where the pointer took hold, inside the tab
        self.dragged = False
        self.setCheckable(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(text)

    def measure(self, icons, pad, words):
        """@param icons whether there is room for them. More always keeps its arrow.
        @param pad space on each side. @param words False leaves only the icons.
        """
        self.pad, self.words = pad, words
        self.pictured = icons or self.text() == "More"
        self.setToolTip("" if words else self.text())
        if not words:
            self.setFixedSize(GLYPH + 2 * pad, 28)
            return
        wide = QFontMetrics(font(13, QFont.DemiBold)).horizontalAdvance(self.text())
        self.setFixedSize(wide + 2 * pad + (GLYPH + 6 if self.pictured else 0), 28)

    def on_frame(self):
        if not self.dragged:
            self.move(round(self.slot.value), 1)
        self.update()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.held, self.dragged = event.position().x(), False

    def mouseMoveEvent(self, event):
        if self.held is None or not self.bar.movable(self.text()):
            return
        if not self.dragged and abs(event.position().x() - self.held) >= DRAG:
            self.dragged = True
            self.raise_()
        if self.dragged:
            self.bar.drag(self, self.x() + event.position().x() - self.held)

    def mouseReleaseEvent(self, event):
        if self.dragged:
            self.setDown(False)     # The end of a drag is not a click.
        super().mouseReleaseEvent(event)
        self.held = None
        if self.dragged:
            self.dragged = False
            self.bar.drop(self)

    def paintEvent(self, event):
        p = self.begin()
        shade = QColor(WHITE) if self.isChecked() else QColor(QUIET)
        if not self.isChecked():
            shade.setAlpha(int(210 + 45 * self.lift.value))
        if self.dragged:
            tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 13, 1)
        x = float(self.pad)
        after = self.text() == "More"
        if self.pictured and not after:
            p.drawPixmap(QPointF(x, 6.5), icon(ICONS[self.text()], GLYPH, shade.name(), 3.0))
            x += GLYPH + 6
        p.setFont(font(13, QFont.DemiBold))
        p.setPen(shade)
        if self.words:
            p.drawText(QRectF(x, 0, self.width() - x, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        if after:
            p.drawPixmap(QPointF(self.width() - self.pad - GLYPH + 2, 8), icon("down", 12, shade.name(), 3.0))
        if self.light:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(GREEN))
            p.drawEllipse(QRectF(self.width() - 10, 4, 6, 6))
        if self.hasFocus():
            p.setPen(veil(130))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 13, 13)


class TabBar(QWidget):
    """Tabs with one highlight that slides between them and stretches with its speed."""
    chosen = Signal(str)
    moved = Signal(list)        # the new order, without More

    def __init__(self):
        super().__init__()
        self.tabs = {}
        self.names = []
        self.icons = True
        self.x_, self.w_ = Value(self, 0, SLIDE), Value(self, 0, SLIDE)
        self.setFixedHeight(30)

    def on_frame(self):
        self.update()

    @staticmethod
    def movable(name):
        return name != "More"

    def set_names(self, names, icons=True, pad=11, words=True):
        """Show these tabs in this order, followed by More."""
        names = [*names, "More"]
        picked = next((name for name, tab in self.tabs.items() if tab.isChecked()), "")
        for name in [name for name in self.tabs if name not in names]:
            old = self.tabs.pop(name)
            old.hide()
            old.deleteLater()
        fresh = [name for name in names if name not in self.tabs]
        for name in fresh:
            tab = self.tabs[name] = Tab(name, self)
            tab.clicked.connect(lambda checked=False, n=name: self.chosen.emit(n))
            tab.show()
        self.names, self.icons = names, icons
        for tab in self.tabs.values():
            tab.measure(icons, pad, words)
        self.line_up(fresh)
        self.select(picked if picked in self.tabs else "")

    def line_up(self, fresh=()):
        x = 0
        for name in self.names:
            tab = self.tabs[name]
            tab.slot.jump(x) if name in fresh or not self.isVisible() else tab.slot.to(x)
            tab.on_frame()
            x += tab.width() + 2
        self.setFixedWidth(max(1, x))

    def drag(self, tab, x):
        """Follow the pointer and let the others make room."""
        last = self.tabs["More"].slot.target - tab.width()
        tab.move(round(min(max(0, x), last)), 1)
        others = [name for name in self.names if name != tab.text()]
        at = edge = 0
        for name in others[:-1]:    # Places as if the held tab were not there.
            wide = self.tabs[name].width()
            at += edge + wide / 2 < tab.x()
            edge += wide + 2
        order = others[:at] + [tab.text()] + others[at:]
        if order != self.names:
            self.names = order
            self.line_up()
        if tab.isChecked():
            self.x_.jump(tab.x())
            self.update()

    def drop(self, tab):
        tab.slot.jump(tab.x())
        self.line_up()
        if tab.isChecked():
            self.x_.to(tab.slot.target)
        self.moved.emit(self.names[:-1])

    def select(self, name):
        for key, tab in self.tabs.items():
            tab.setChecked(key == name)
        tab = self.tabs.get(name)
        move = Value.to if self.w_.value and tab else Value.jump
        if tab:
            move(self.x_, tab.slot.target)
        move(self.w_, tab.width() if tab else 0)
        self.update()

    def paintEvent(self, event):
        if self.w_.value < 1:
            return
        p = QPainter(self)
        stretch = min(14.0, abs(self.x_.speed) * 0.008)
        tile(p, QRectF(self.x_.value - stretch / 2, 1 + stretch / 8,
                       self.w_.value + stretch, 28 - stretch / 4), 14, .5)


class SearchDoor(Element, QPushButton):
    """Looks like a search box and opens the search."""
    squeeze = 0.03
    WIDE, SMALL = 196, 36

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Search or ask")
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.keys = ""
        self.show_keys("")
        self.fit(True)

    def show_keys(self, keys):
        """@param keys the shortcut that opens the search, or empty."""
        self.keys = keys.replace("+", " ")
        self.setToolTip("Search or ask" + (f"  ({keys})" if keys else ""))
        self.update()

    def fit(self, wide):
        self.setFixedSize(self.WIDE if wide else self.SMALL, 30)

    def paintEvent(self, event):
        p = self.begin()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        tile(p, box, 14, self.lift.value)
        if self.hasFocus():
            p.setPen(QPen(veil(170), 1.2))
            p.drawRoundedRect(box, 14, 14)
        p.drawPixmap(QPointF(11, 8), icon("search", 14, WHITE, 3.0))
        if self.width() < self.WIDE:
            return
        p.setPen(QColor(WHITE))
        p.setFont(font(12))
        p.drawText(box.adjusted(31, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, "Search or ask")
        p.setPen(QColor(QUIET))
        p.setFont(font(10))
        if p.fontMetrics().horizontalAdvance(self.keys) < 84:
            p.drawText(box.adjusted(0, 0, -11, 0), Qt.AlignVCenter | Qt.AlignRight, self.keys)


class PinButton(Element, QPushButton):
    """Gives a page its own tab, or takes it away. It shows while its card is pointed at."""

    def __init__(self, name, parent):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(92, 34)
        self.setAccessibleName(f"Pin {name}")
        self.setToolTip(f"Show {name} as a tab")

    def paintEvent(self, event):
        p = self.begin()
        on, card = self.isChecked(), self.parentWidget()
        shown = 1.0 if self.hasFocus() or card.hasFocus() else min(1.0, card.lift.value)
        if on and shown < 1:            # At rest, a pinned page keeps only a small mark.
            p.setOpacity(1 - shown)
            p.drawPixmap(QPointF(self.width() - 26, 10), icon("pin", 14, QUIET, 3.0))
        if shown <= .01:
            return
        p.setOpacity(shown)
        tile(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, self.lift.value, BLUE if on else None)
        if self.hasFocus():
            p.setPen(veil(170))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), 15, 15)
        p.drawPixmap(QPointF(14, 10), icon("pin", 14, PAPER if on else WHITE, 3.0))
        p.setPen(QColor(PAPER if on else WHITE))
        p.setFont(font(12, QFont.DemiBold))
        p.drawText(QRectF(33, 0, 60, self.height()), Qt.AlignVCenter | Qt.AlignLeft, "Pinned" if on else "Pin")


class PageCard(Element, QPushButton):
    """One page on More. A click opens it."""
    squeeze = 0.02

    def __init__(self, name):
        super().__init__()
        self.name = name
        self.what, self.color = MORE[name]
        self.setAccessibleName(f"{name}. {self.what}")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(66)
        self.pin = PinButton(name, self)

    def sizeHint(self):
        return QSize(380, 66)

    def on_frame(self):
        super().on_frame()
        self.pin.update()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.pin.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.pin.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.pin.move(self.width() - self.pin.width() - 14, (self.height() - self.pin.height()) // 2)

    def paintEvent(self, event):
        p = self.begin()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        tile(p, box, 18, self.lift.value * .6)
        if self.hasFocus():
            p.setPen(veil(150))
            p.drawRoundedRect(box, 18, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(15, 14, 38, 38), 12, 12)
        p.drawPixmap(QPointF(24, 23), icon(ICONS[self.name], 20, PAPER, 3.0))
        room = self.width() - 70 - self.pin.width() - 24
        for text, y, size, shade, weight in ((self.name, 13, 15, WHITE, QFont.Bold), (self.what, 34, 12, QUIET, QFont.Normal)):
            p.setFont(font(size, weight))
            p.setPen(QColor(shade))
            p.drawText(QRectF(70, y, room, 20), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.ElideRight, room))


class MorePage(QWidget):
    """The pages that are not needed every day."""
    opened = Signal(str)
    pinned = Signal(str, bool)

    def __init__(self):
        super().__init__()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 6, 0, 0)
        column.setSpacing(10)
        grid = QGridLayout()
        grid.setSpacing(9)
        self.cards = {}
        for i, name in enumerate(MORE):
            card = self.cards[name] = PageCard(name)
            card.clicked.connect(lambda checked=False, n=name: self.opened.emit(n))
            card.pin.clicked.connect(lambda on, n=name: self.pinned.emit(n, on))
            grid.addWidget(card, i // 2, i % 2)
        column.addLayout(grid)
        note = QLabel("Point at a page to pin it as a tab. Drag tabs to change their order. Everything here is also in search.")
        note.setObjectName("hint")
        column.addWidget(note)
        column.addStretch()

    def show_pins(self, names):
        for name, card in self.cards.items():
            card.pin.setChecked(name in names)
            card.pin.update()

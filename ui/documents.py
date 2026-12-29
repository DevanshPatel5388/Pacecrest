"""The Documents page: places to drop files, and the results ready to drag out."""
import webbrowser
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPen
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from services.convert import OFFICE, PDF, fits, helper
from services.scans import PICTURES
from ui.elements import BLUE, QUIET, WHITE, Button, Element, font
from ui.icons import icon
from ui.material import tile
from ui.physics import SLIDE, Value
from utilities import Shelf


def names(kinds):
    return " ".join(f"*{kind}" for kind in sorted(kinds))


class DropTile(Element, QPushButton):
    """A place for files. It lights up when it can use what is held over it. A click chooses files."""
    squeeze = 0.03
    given = Signal(list)

    def __init__(self, mark, head, note, kinds):
        super().__init__()
        self.mark, self.head, self.note, self.kinds = mark, head, note, kinds
        self.glow = Value(self, 0, SLIDE)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(72)
        self.setAccessibleName(f"{head}. {note}")
        self.clicked.connect(self.choose)

    def sizeHint(self):
        return QSize(250, 72)

    def choose(self):
        paths, _ = QFileDialog.getOpenFileNames(self, self.head, "", f"Files ({names(self.kinds)})")
        if paths:
            self.given.emit(paths)

    def usable(self, data):
        return [url.toLocalFile() for url in data.urls() if url.isLocalFile() and fits(url.toLocalFile(), self.kinds)]

    def dragEnterEvent(self, event):
        if self.usable(event.mimeData()):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.glow.to(1)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        event.setDropAction(Qt.CopyAction)
        event.accept()

    def dragLeaveEvent(self, event):
        self.glow.to(0)

    def dropEvent(self, event):
        self.glow.to(0)
        event.setDropAction(Qt.CopyAction)
        event.accept()
        self.given.emit(self.usable(event.mimeData()))

    def paintEvent(self, event):
        p = self.begin()
        glow = min(1.0, max(0.0, self.glow.value))
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        tile(p, box, 18, self.lift.value * .6 + glow)
        if glow > .01 or self.hasFocus():
            shade = QColor(BLUE if glow > .01 else WHITE)
            shade.setAlphaF(glow if glow > .01 else .6)
            p.setPen(QPen(shade, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 17, 17)
        p.drawPixmap(QPointF(18, 24 - 2 * glow), icon(self.mark, 24, WHITE, 3.0))
        for text, y, size, color, weight in ((self.head, 16, 14, WHITE, QFont.Bold), (self.note, 37, 12, QUIET, QFont.Normal)):
            p.setFont(font(size, weight))
            p.setPen(QColor(color))
            p.drawText(QRectF(56, y, self.width() - 66, 19), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(text, Qt.ElideRight, self.width() - 66))


class Results(Shelf):
    """Finished files. Drag them out, or double-click to open one."""

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(False)
        self.setAccessibleName("Converted and edited files")
        self.itemDoubleClicked.connect(lambda item: QDesktopServices.openUrl(QUrl.fromLocalFile(item.text())))


class DocumentsPage(QWidget):
    """Connects the tiles with the converter and the PDF editor."""
    said = Signal(str)
    edit = Signal(list)

    def __init__(self, converter):
        super().__init__()
        self.converter = converter
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 4, 0, 0)
        column.setSpacing(8)
        self.to_pdf = DropTile("file", "To PDF", "Word, Excel, slides or text", OFFICE)
        self.to_word = DropTile("lines", "To Word", "A PDF becomes editable", PDF)
        self.change = DropTile("pencil", "Edit PDF", "Order, merge, split, add text", PDF)
        self.scan = DropTile("text", "Read a scan", "Makes its text searchable", PDF | PICTURES)
        self.pictures = DropTile("picture", "Pictures to PDF", "Each picture gets a page", PICTURES)
        self.small = DropTile("shrink", "Smaller PDF", "For mail and uploads", PDF)
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, part in enumerate((self.to_pdf, self.to_word, self.change, self.scan, self.pictures, self.small)):
            grid.addWidget(part, i // 3, i % 3)
            grid.setColumnStretch(i % 3, 1)
        column.addLayout(grid)
        self.change.given.connect(self.edit)
        for part, kind in ((self.to_pdf, "convert"), (self.to_word, "convert"), (self.scan, "scan"),
                           (self.pictures, "pictures"), (self.small, "small")):
            part.given.connect(lambda paths, k=kind: converter.add(paths, k))
        line = QHBoxLayout()
        line.setSpacing(7)
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.get = Button("Get LibreOffice (free)")
        self.get.setFixedHeight(26)
        self.get.clicked.connect(lambda: webbrowser.open("https://www.libreoffice.org/download/"))
        self.stop = Button("Stop")
        self.stop.setFixedHeight(26)
        self.stop.clicked.connect(converter.stop)
        self.clear = Button("Clear list")
        self.clear.setFixedHeight(26)
        self.clear.setToolTip("Empties this list. Your files stay where they are.")
        self.clear.clicked.connect(converter.forget)
        line.addWidget(self.note, 1)
        for part in (self.get, self.stop, self.clear):
            line.addWidget(part)
        column.addLayout(line)
        self.results = Results()
        self.empty = QLabel("New files show up here. Drag them anywhere, or double-click to open one.", self.results)
        self.empty.setObjectName("hint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        column.addWidget(self.results, 1)
        self.helper = None
        converter.changed.connect(self.refresh)
        converter.failed.connect(self.said)
        self.refresh()

    def refresh(self):
        busy = self.converter.busy
        if self.helper is None or not busy:
            self.helper = helper()
        self.stop.setVisible(busy)
        self.get.setVisible(not self.helper and not busy)
        self.clear.setVisible(bool(self.converter.recent) and not busy)
        many = f" {min(self.converter.done + 1, self.converter.total)} of {self.converter.total}" if self.converter.total > 1 else ""
        self.note.setText(f"Working{many}\u2026" if busy else
                          f"{self.helper} \u2022 files stay on this PC \u2022 new files go next to the original" if self.helper else
                          "Word, Excel and PowerPoint files need Microsoft Office or LibreOffice")
        there = [path for path in self.converter.recent if Path(path).exists()]
        if there != [self.results.item(i).text() for i in range(self.results.count())]:
            self.results.clear()
            self.results.addItems(there)
        self.empty.setVisible(not there)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(0, 0, self.results.width(), self.results.height())

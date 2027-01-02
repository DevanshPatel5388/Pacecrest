"""A window for changing a PDF: pages on the left, the chosen page on the right."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListView, QListWidget, QListWidgetItem, QMessageBox, QStyle, QStyledItemDelegate,
                               QVBoxLayout, QWidget)

from services.convert import Trouble, free_name
from services.pdfedit import KEEP, NEW, REMOVE, Locked, Note, PdfPlan, draw_note
from services.pdfview import PdfView
from ui.elements import BLUE, WHITE, Button, Choice, Glide, IconButton, font
from ui.material import tile
from ui.window import GlassWindow, centred
from ui.ink import PAPER

SIZES = {"Small": 10, "Normal": 14, "Large": 22, "Title": 36}
KEPT = 160          # page pictures held in memory
CHOICES = {KEEP: "Keep existing password (Recommended)", NEW: "Set a new password", REMOVE: "Remove password protection"}
REMOVING = ("This PDF contains password-protected content. Removing protection will allow anyone with access to the "
            "saved file to open it.")


class PageTile(QStyledItemDelegate):
    """Draws one small page with its number."""
    SIZE = QSize(126, 158)

    def __init__(self, view, picture):
        super().__init__(view)
        self.picture = picture

    def sizeHint(self, option, index):
        return self.SIZE

    def paint(self, p, option, index):
        row = index.data(Qt.UserRole)
        r = QRectF(option.rect).adjusted(4, 4, -4, -4)
        chosen = bool(option.state & QStyle.State_Selected)
        p.save()
        tile(p, r, 12, 1.0 if option.state & QStyle.State_MouseOver else 0.0, BLUE if chosen else None)
        room = r.adjusted(9, 9, -9, -24)
        shot = self.picture(row, room.size())
        if shot:
            size = QSize(round(shot.width() / shot.devicePixelRatio()), round(shot.height() / shot.devicePixelRatio()))
            p.drawPixmap(QPointF(room.center().x() - size.width() / 2, room.center().y() - size.height() / 2), shot)
        p.setFont(font(11, QFont.DemiBold))
        p.setPen(QColor(PAPER if chosen else WHITE))
        p.drawText(r.adjusted(0, 0, 0, -5), Qt.AlignHCenter | Qt.AlignBottom, str(index.row() + 1))
        p.restore()


class PageList(QListWidget):
    """Small pages that can be dragged into another order."""
    moved = Signal(list)

    def __init__(self):
        super().__init__()
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setAccessibleName("Pages")

    def dropEvent(self, event):
        """Work the new order out here. Qt's own move of wrapped rows is not reliable."""
        rows = self.rows()
        at = self.indexAt(event.position().toPoint())
        place = self.count()
        if at.isValid():
            place = at.row() + (event.position().x() > self.visualRect(at).center().x())
        rest = [row for row in range(self.count()) if row not in rows]
        before = sum(row < place for row in rest)
        event.setDropAction(Qt.IgnoreAction)
        event.accept()
        order = rest[:before] + rows + rest[before:]
        QTimer.singleShot(0, lambda: self.moved.emit(order))

    def rows(self):
        return sorted(self.row(item) for item in self.selectedItems())


class PageView(QWidget):
    """The chosen page, large. While text is being placed, a click puts it there."""
    placed = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.sheet = self.shot = None
        self.points = (612, 792)
        self.trial = None           # the note that follows the pointer
        self.setMouseTracking(True)
        self.setMinimumWidth(300)
        self.setAccessibleName("Page preview")

    def show_page(self, sheet, shot, points):
        self.sheet, self.shot, self.points = sheet, shot, points
        self.update()

    def paper(self):
        """Where the page is drawn."""
        room = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        size = min(room.width() / self.points[0], room.height() / self.points[1])
        box = QRectF(0, 0, self.points[0] * size, self.points[1] * size)
        box.moveCenter(room.center())
        return box

    def try_note(self, note):
        self.trial = note
        self.setCursor(Qt.CrossCursor if note else Qt.ArrowCursor)
        self.update()

    def spot(self, event):
        box = self.paper()
        return (event.position().x() - box.x()) / box.width(), (event.position().y() - box.y()) / box.height()

    def mouseMoveEvent(self, event):
        if self.trial:
            x, y = self.spot(event)
            self.trial = Note(self.trial.text, x, y, self.trial.size, self.trial.color)
            self.update()

    def mousePressEvent(self, event):
        event.accept()              # The window is not dragged by its page.

    def mouseReleaseEvent(self, event):
        x, y = self.spot(event)
        if self.trial and event.button() == Qt.LeftButton and 0 <= x <= 1 and 0 <= y <= 1:
            self.placed.emit(x, y)

    def paintEvent(self, event):
        if not self.shot:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        box = self.paper()
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.drawRect(box.adjusted(-1, -1, 1, 1))
        p.drawPixmap(box, self.shot, QRectF(self.shot.rect()))
        p.setClipRect(box)
        p.translate(box.topLeft())
        p.scale(box.width() / self.points[0], box.height() / self.points[1])
        for note in [*self.sheet.notes, *([self.trial] if self.trial else [])]:
            draw_note(p, note, *self.points)


class PdfEditor(GlassWindow):
    """Everything here changes a copy. Saving always makes a new file."""
    saved = Signal(str)

    def __init__(self, like):
        super().__init__(like)
        self.setWindowTitle("Pacecrest PDF editor")
        self.glass.least = 0.88
        self.plan, self.views, self.shots = PdfPlan(), {}, {}
        column = QVBoxLayout(self.body)
        column.setContentsMargins(24, 18, 24, 18)
        column.setSpacing(10)
        top = QHBoxLayout()
        title = QLabel("Edit PDF")
        title.setStyleSheet("font-size:24px;font-weight:700;")
        self.name = QLabel()
        self.name.setObjectName("hint")
        self.name.setTextFormat(Qt.PlainText)
        close = IconButton("close", "Close", 32, 14)
        close.clicked.connect(self.close)
        top.addWidget(title)
        top.addSpacing(12)
        self.badge = IconButton("padlock", "This document is password-protected", 24, 14)
        self.badge.hide()
        top.addWidget(self.badge)
        top.addWidget(self.name, 1)
        top.addWidget(close)
        column.addLayout(top)
        middle = QHBoxLayout()
        middle.setSpacing(16)
        self.list = PageList()
        self.list.setItemDelegate(PageTile(self.list, self.small))
        self.list.setFixedWidth(410)
        self.glide = Glide(self.list)
        self.view = PageView()
        middle.addWidget(self.list)
        middle.addWidget(self.view, 1)
        column.addLayout(middle, 1)

        def row(*parts):
            line = QHBoxLayout()
            line.setSpacing(7)
            for part in parts:
                if part is None:
                    line.addStretch()
                    continue
                if isinstance(part, tuple):
                    label, act, tip = part
                    part = Button(label)
                    part.setToolTip(tip)
                    part.clicked.connect(act)
                line.addWidget(part)
            column.addLayout(line)

        self.back = Button("Undo")
        self.back.clicked.connect(self.undo)
        self.words = QLineEdit()
        self.words.setPlaceholderText("Text to add, then click the page")
        self.words.setAccessibleName("Text to add")
        self.words.textChanged.connect(self.aim)
        self.big = Choice()
        self.big.addItems(list(SIZES))
        self.big.setCurrentText("Normal")
        self.big.setAccessibleName("Text size")
        self.big.currentIndexChanged.connect(self.aim)
        row(("Add PDF", self.more, "Put the pages of another PDF at the end"),
            ("Rotate left", lambda: self.turn(270), "Rotate the selected pages"),
            ("Rotate right", lambda: self.turn(90), "Rotate the selected pages"),
            ("Delete", self.delete, "Delete the selected pages"), self.back, self.words, self.big)
        self.protection = QWidget()
        box = QVBoxLayout(self.protection)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        line = QHBoxLayout()
        line.setSpacing(7)
        heading = QLabel("PDF protection")
        heading.setObjectName("group")
        line.addWidget(heading)
        self.choices, self.group = {}, QButtonGroup(self)
        for key, label in CHOICES.items():
            button = self.choices[key] = Button(label)
            button.setCheckable(True)
            button.setFocusPolicy(Qt.TabFocus)
            self.group.addButton(button)
            button.clicked.connect(self.picked)
            line.addWidget(button)
        line.addStretch()
        box.addLayout(line)
        self.warning = QLabel()
        self.warning.setObjectName("hint")
        self.warning.setWordWrap(True)
        box.addWidget(self.warning)
        self.protection.hide()
        column.addWidget(self.protection)
        self.chose = False          # whether the person picked a choice for this document

        def secret(hint, name):
            field = QLineEdit()
            field.setEchoMode(QLineEdit.Password)
            field.setPlaceholderText(hint)
            field.setAccessibleName(name)
            field.setFixedWidth(190)
            return field

        self.lock = secret("Password (optional)", "Password for the new file")
        self.again = secret("Type it again", "Type the new password again")
        self.lock.textChanged.connect(lambda: self.show_fields())
        self.again.hide()
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.note.setWordWrap(True)
        save = Button("Save new PDF")
        save.setObjectName("primary")
        save.clicked.connect(lambda: self.save(None))
        part = Button("Save selected pages")
        part.setToolTip("Makes a new PDF from the selected pages only")
        part.clicked.connect(lambda: self.save(set(self.list.rows())))
        column_line = QHBoxLayout()
        column_line.setSpacing(7)
        column.addWidget(self.note)
        column_line.addStretch()
        for thing in (self.lock, self.again, part, save):
            column_line.addWidget(thing)
        column.addLayout(column_line)
        self.list.moved.connect(self.reorder)
        self.list.currentRowChanged.connect(lambda row: self.show_page())
        self.view.placed.connect(self.write)

    # Opening

    def open(self, paths):
        """Start with these files, in this order."""
        self.forget()
        if not self.isVisible():
            self.set_card(centred(980, 720))    # Questions open over this place, not at the top under the notch.
        for path in paths:
            self.add(path)
        if not self.plan.sheets:
            return
        self.plan.past = [[]]       # Undo goes back to the files as they were opened.
        first = self.plan.files[0][0]
        more = len(self.plan.files) - 1
        self.name.setText(first.name + (f" and {more} more" if more else ""))
        self.words.clear()
        self.lock.clear()
        self.again.clear()
        self.chose = False
        self.clear_choice()
        self.refresh([0])
        self.appear()

    def add(self, path):
        """Add one file, and ask for its password when it has one."""
        password = ""
        while True:
            try:
                self.plan.add(path, password)
                break
            except Locked as error:
                password, ok = QInputDialog.getText(self, "Password", f"{Path(path).name}: {error}. Type it to open the file.",
                                                    QLineEdit.Password, "", Qt.Dialog | Qt.WindowStaysOnTopHint)
                if not ok:
                    return False
            except (Trouble, OSError) as error:
                self.tell(str(error) if isinstance(error, Trouble) else f"{Path(path).name} could not be opened")
                return False
        self.tell("Form fields and signatures may not work in the new file." if self.plan.forms else
                  "Drag pages to change their order. The original file is never changed.")
        return True

    def tell(self, text):
        self.note.setText(text)
        if not self.isVisible():
            self.failure = text

    def forget(self):
        self.failure = ""
        for view in self.views.values():
            view.close()
        self.plan, self.views, self.shots = PdfPlan(), {}, {}

    def closeEvent(self, event):
        super().closeEvent(event)
        self.list.clear()
        self.view.show_page(None, None, (612, 792))
        self.lock.clear()
        self.again.clear()
        self.forget()               # A document should not linger in memory.

    # Pictures

    def view_of(self, number):
        if number not in self.views:
            _, data, password = self.plan.files[number]
            self.views[number] = PdfView(data, password)
        return self.views[number]

    def picture(self, sheet, size):
        """A page as a pixmap that fits size, without its notes."""
        ratio = self.devicePixelRatioF()
        key = (sheet.file, sheet.index, sheet.turn, round(size.width() * ratio), round(size.height() * ratio))
        if key not in self.shots:
            try:
                shot = QPixmap.fromImage(self.view_of(sheet.file).draw(sheet.index, key[3], key[4], sheet.turn))
            except Exception:       # One broken page must not end the editor.
                shot = QPixmap(max(1, key[3]), max(1, key[4]))
                shot.fill(QColor("#ffffff"))
            shot.setDevicePixelRatio(ratio)
            self.shots[key] = shot
            while len(self.shots) > KEPT:
                self.shots.pop(next(iter(self.shots)))
        return self.shots[key]

    def points(self, sheet):
        wide, tall = self.view_of(sheet.file).size(sheet.index)
        return (tall, wide) if sheet.turn % 180 else (wide, tall)

    def small(self, row, size):
        if not 0 <= row < len(self.plan.sheets):
            return None
        sheet = self.plan.sheets[row]
        shot = self.picture(sheet, size)
        if not sheet.notes:
            return shot
        shot = shot.copy()
        p = QPainter(shot)
        points = self.points(sheet)
        p.scale(shot.width() / shot.devicePixelRatio() / points[0], shot.height() / shot.devicePixelRatio() / points[1])
        for note in sheet.notes:
            draw_note(p, note, *points)
        p.end()
        return shot

    def refresh(self, chosen=()):
        """Show the pages again. @param chosen rows to select."""
        self.list.blockSignals(True)
        self.list.clear()
        for row in range(len(self.plan.sheets)):
            item = QListWidgetItem()
            item.setData(Qt.UserRole, row)
            item.setData(Qt.AccessibleTextRole, f"Page {row + 1}")
            self.list.addItem(item)
        chosen = [row for row in chosen if row < self.list.count()] or [0]
        self.list.setCurrentRow(chosen[0])
        for row in chosen:
            self.list.item(row).setSelected(True)
        self.list.blockSignals(False)
        self.back.setEnabled(len(self.plan.past) > 1)
        self.show_protection()
        self.show_page()

    # Protection

    def choice(self):
        """@return KEEP, NEW, REMOVE or None while nothing is chosen."""
        return next((key for key, button in self.choices.items() if button.isChecked()), None)

    def clear_choice(self):
        self.group.setExclusive(False)
        for button in self.choices.values():
            button.setChecked(False)
        self.group.setExclusive(True)

    def picked(self):
        self.chose = True
        self.lock.clear()
        self.again.clear()
        self.show_fields()

    def show_protection(self):
        """Offer the choices that fit the pages as they are now. A password is never chosen for the person."""
        protected, keep = bool(self.plan.protected()), self.plan.keepable()
        self.protection.setVisible(protected)
        self.badge.setVisible(protected)
        self.choices[KEEP].setEnabled(keep)
        if not protected or (not keep and self.choice() == KEEP):
            self.clear_choice()
            self.chose = False
        if protected and keep and not self.chose:
            self.choices[KEEP].setChecked(True)
        self.show_fields()

    def show_fields(self):
        protected, choice = bool(self.plan.protected()), self.choice()
        fields = not protected or choice == NEW
        self.lock.setVisible(fields)
        self.lock.setPlaceholderText("New password" if protected else "Password (optional)")
        self.again.setVisible(fields and (protected or bool(self.lock.text())))
        if choice == REMOVE:
            text = REMOVING
        elif protected and not self.plan.keepable():
            text = ("The old password cannot be kept: the files have different passwords, or one was opened with its "
                    "owner password. Choose a new password or remove the protection.")
        else:
            text = ""
        self.warning.setText(text)
        self.warning.setVisible(bool(text))

    def confirm_removal(self):
        """@return True when the person agrees to save without protection. Cancel is the default."""
        box = QMessageBox(QMessageBox.Warning, "Remove password protection", REMOVING, parent=self)
        yes = box.addButton("Save without password", QMessageBox.DestructiveRole)
        box.setDefaultButton(box.addButton(QMessageBox.Cancel))
        box.setWindowFlag(Qt.WindowStaysOnTopHint)
        box.exec()
        return box.clickedButton() is yes

    def show_page(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.plan.sheets):
            sheet = self.plan.sheets[row]
            self.view.show_page(sheet, self.picture(sheet, QSize(max(300, self.view.width()), max(300, self.view.height()))),
                                self.points(sheet))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.show_page)

    # Changes

    def reorder(self, order):
        chosen = set(self.list.rows())
        self.plan.order(order)
        self.refresh([new for new, old in enumerate(order) if old in chosen])

    def turn(self, degrees):
        rows = self.list.rows()
        if rows:
            self.plan.turn(set(rows), degrees)
            self.refresh(rows)

    def delete(self):
        rows = self.list.rows()
        try:
            if rows:
                self.plan.delete(set(rows))
                self.refresh([min(rows[0], len(self.plan.sheets) - 1)])
        except Trouble as error:
            self.tell(str(error))

    def undo(self):
        rows = self.list.rows()
        if self.plan.undo():
            self.refresh(rows)

    def more(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Add PDF", "", "PDF (*.pdf)")
        first = len(self.plan.sheets)
        if any([self.add(path) for path in paths]):
            self.refresh([first])
            self.list.scrollToItem(self.list.item(first))

    def aim(self):
        """Hold the typed text above the page until a click places it."""
        text = self.words.text().strip()
        self.view.try_note(Note(text, 2, 2, SIZES[self.big.currentText()]) if text else None)

    def write(self, x, y):
        row = self.list.currentRow()
        self.plan.write_on(row, Note(self.words.text().strip(), x, y, SIZES[self.big.currentText()]))
        self.words.clear()
        self.refresh([row])

    def ask_where(self, suggestion):
        """Ask for the name and folder of the new file. No file is ever replaced.

        @return a path that does not exist yet, or None when the person cancels.
        """
        path, _ = QFileDialog.getSaveFileName(self, "Save the new PDF", str(suggestion), "PDF (*.pdf)",
                                              options=QFileDialog.DontConfirmOverwrite)
        if not path:
            return None
        path = Path(path)
        stem = path.stem if path.suffix.lower() == ".pdf" else path.name
        return free_name(path.parent, stem, ".pdf")

    def save(self, rows):
        if rows is not None and not rows:
            self.tell("Select the pages to save first")
            return
        protected = bool(self.plan.protected(rows))
        choice = self.choice() if protected else KEEP
        if choice is None:
            self.tell("Choose how to protect the new file")
            return
        password = self.lock.text() if not protected or choice == NEW else ""
        if password and password != self.again.text():
            self.tell("The two passwords do not match")
            return
        confirmed = False
        if choice == REMOVE:
            confirmed = self.confirm_removal()
            if not confirmed:
                self.tell("Nothing was saved")
                return
        first = self.plan.files[0][0]
        target = self.ask_where(free_name(first.parent, first.stem + (" (edited)" if rows is None else " (pages)"), ".pdf"))
        if not target:
            self.tell("Nothing was saved")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.plan.save(target, rows, password, choice, confirmed)
        except Trouble as error:
            self.tell(str(error))
            return
        except Exception:
            self.tell("This PDF could not be saved. One of its pages may be damaged.")
            return
        finally:
            QApplication.restoreOverrideCursor()
        if password:
            how = ". Keep the password safe: it cannot be recovered."
        elif protected and choice == KEEP:
            how = ", protected as before."
        elif protected:
            how = ", without a password."
        else:
            how = ""
        self.tell(f"Saved as {target.name}, in {target.parent}{how}")
        self.saved.emit(str(target))

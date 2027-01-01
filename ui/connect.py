"""The panels of the Ask page: the AI selector, menus, connecting and managing AIs.

Each one lies over the conversation, inside the notch, and closes back to it. Nothing leaves the
page, so the chat and what is typed stay as they are.
"""
from PySide6.QtCore import QEvent, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QScrollArea,
                               QVBoxLayout, QWidget)

from services.assistant import SERVICES, has_claude
from services.chatgpt import USAGE
from services.context import here
from services.local import MODELS, memory, suggest
from services.names import friendly
from ui.elements import Button, Choice, IconButton, Switch, font
from ui.ink import LINK, QUIET, dress, look, veil
from ui.material import tile
from ui.physics import SLIDE, Value

GET_CLAUDE = "https://claude.com/download"
SEARCH_FROM = 10        # models from which the selector offers a search box


def usage_link(text):
    """A line with a link to the page where a person sees and limits what Pacecrest used."""
    label = QLabel(f'{text}<a href="{USAGE}" style="color:{LINK.name()};">Manage usage</a>')
    label.setObjectName("hint")
    label.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
    label.setToolTip("Opens your usage in ChatGPT, where you can also set a limit for Pacecrest")
    label.linkActivated.connect(lambda: QDesktopServices.openUrl(QUrl(USAGE)))
    return label


def short(link):
    """The name of a connected AI, as short as it can be."""
    return "Qwen" if link.kind == "qwen" else link.service.name


def status(assistant, link):
    """@return (a few words on how a connection is doing, whether that is good)."""
    why, rest = assistant.state.get(link.id), assistant.rests(link)
    if why == "key":
        return ("Sign in again" if link.kind == "chatgpt" else "Key not accepted"), False
    if rest:
        return f"Limit reached, {max(1, rest // 60)} min left", False
    if why == "offline":
        return "Did not answer last time", False
    if link.kind == "qwen" and not (assistant.engine and assistant.engine.there):
        return "No engine in this copy", False
    return "Connected", True


def kind_of_sign_in(link):
    return ("On this PC, nothing to sign in" if link.kind in ("qwen", "ollama", "lmstudio") else
            "ChatGPT sign-in" if link.kind == "chatgpt" else "API key" if link.key else "No key needed")


class Panel(QWidget):
    """A layer over the page with a card on it. Esc and a click beside the card close it."""
    closed = Signal()
    title = ""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.rise = Value(self, 0, SLIDE)
        self.card = QWidget(self)
        self.card.installEventFilter(self)
        self.column = QVBoxLayout(self.card)
        self.column.setContentsMargins(14, 10, 14, 12)
        self.column.setSpacing(8)
        if self.title:
            top = QHBoxLayout()
            self.head = QLabel(self.title)
            self.head.setStyleSheet("font-size:16px;font-weight:700;")
            top.addWidget(self.head)
            top.addStretch()
            self.top = top
            self.cross = IconButton("close", "Close", 28, 12)
            self.cross.setFocusPolicy(Qt.TabFocus)
            self.cross.clicked.connect(self.shut)
            top.addWidget(self.cross)
            self.column.addLayout(top)
        self.hide()

    def place(self):
        """Where the card lies. By default it fills the page."""
        return self.rect()

    def arrange(self):
        self.setGeometry(self.page.rect())
        self.card.setGeometry(self.place().translated(0, round(8 * (1 - self.rise.value))))
        self.update()

    def on_frame(self):
        self.arrange()

    def open(self):
        self.rise.jump(0)
        self.show()
        self.raise_()
        self.arrange()
        self.rise.to(1)
        self.take_focus()

    def take_focus(self):
        self.card.setFocus()
        self.focusNextPrevChild(True)

    def shut(self):
        if self.isHidden():
            return
        self.hide()
        self.closed.emit()

    def focusNextPrevChild(self, forward):
        """Tab stays inside the open panel."""
        stops = [w for w in self.card.findChildren(QWidget)
                 if w.focusPolicy() & Qt.TabFocus and w.isVisibleTo(self) and w.isEnabled() and not w.focusProxy()]
        if not stops:
            return False
        now = self.focusWidget()
        at = stops.index(now) if now in stops else (-1 if forward else 0)
        stops[(at + (1 if forward else -1)) % len(stops)].setFocus(Qt.TabFocusReason)
        return True

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.shut()
        event.accept()          # No key falls through to what lies behind.

    def mousePressEvent(self, event):
        event.accept()
        if not self.card.geometry().contains(event.position().toPoint()):
            self.shut()

    def eventFilter(self, thing, event):
        """Paint the card below its widgets, and keep presses on it from closing the panel."""
        if thing is self.card and event.type() == QEvent.Paint:
            p = QPainter(self.card)
            p.setRenderHint(QPainter.Antialiasing)
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(self.card.rect()).adjusted(.5, .5, -.5, -.5), 14, 14)
            p.fillPath(shape, QColor("#f3f4f9" if look.light else "#171a26"))
            p.setPen(QPen(veil(60), 1))
            p.drawPath(shape)
        elif thing is self.card and event.type() == QEvent.MouseButtonPress:
            return True
        return False


class Listing(Panel):
    """A card with a list to pick from: arrows move, Enter picks, Esc closes."""
    width = 300

    def __init__(self, page):
        super().__init__(page)
        self.column.setContentsMargins(6, 6, 6, 6)
        self.column.setSpacing(4)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search models")
        self.find.setAccessibleName("Search models")
        self.find.textChanged.connect(self.filter)
        self.find.installEventFilter(self)
        self.column.addWidget(self.find)
        self.find.hide()
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setStyleSheet("QListWidget {background:transparent;border:0;}")
        self.list.itemClicked.connect(self.take)
        self.list.installEventFilter(self)
        self.column.addWidget(self.list)
        self.deeds = []

    def clear(self):
        self.list.clear()
        self.deeds = []

    def head_row(self, text):
        item = QListWidgetItem(text)
        item.setFlags(Qt.NoItemFlags)
        bold = font(11)
        bold.setBold(True)
        item.setFont(bold)
        item.setForeground(QColor(QUIET))
        self.list.addItem(item)
        self.deeds.append(None)

    def row(self, text, deed, tip="", words=""):
        """@param words also found by the search."""
        item = QListWidgetItem(text)
        item.setToolTip(tip or text)
        item.setData(Qt.UserRole, f"{text} {tip} {words}".lower())
        self.list.addItem(item)
        self.deeds.append(deed)
        return item

    def filter(self, text):
        want = text.lower().split()
        head, any_below = None, False
        for i in range(self.list.count()):
            item = self.list.item(i)
            if self.deeds[i] is None:
                if head is not None:
                    head.setHidden(not any_below)
                head, any_below = item, False
                continue
            fits = all(word in item.data(Qt.UserRole) for word in want)
            item.setHidden(not fits)
            any_below |= fits
        if head is not None:
            head.setHidden(not any_below)
        self.step(0)

    def step(self, way):
        """Move the marked row, over headings and hidden rows. @param way 0 keeps it when it can stay."""
        usable = [i for i in range(self.list.count())
                  if self.deeds[i] is not None and not self.list.item(i).isHidden()]
        if not usable:
            return
        now = self.list.currentRow()
        at = usable.index(now) if now in usable else (0 if way >= 0 else len(usable) - 1)
        if now in usable:
            at = (at + way) % len(usable)
        self.list.setCurrentRow(usable[at])

    def take(self, item):
        deed = self.deeds[self.list.row(item)]
        if deed:
            self.shut()
            deed()

    def take_focus(self):
        (self.find if not self.find.isHidden() else self.list).setFocus()
        if self.list.currentRow() < 0 or self.deeds[self.list.currentRow()] is None:
            self.step(1)

    def eventFilter(self, thing, event):
        if thing in (getattr(self, "list", None), getattr(self, "find", None)) and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                self.step(1 if key == Qt.Key_Down else -1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                if self.list.currentItem() and not self.list.currentItem().isHidden():
                    self.take(self.list.currentItem())
                return True
        return super().eventFilter(thing, event)

    def wanted(self):
        """@return the height that shows every row."""
        rows = sum(self.list.sizeHintForRow(i) for i in range(self.list.count()) if not self.list.item(i).isHidden())
        return rows + 20 + (38 if not self.find.isHidden() else 0)


class Picker(Listing):
    """Every connected AI with its models, opened from the composer."""
    connect_new = Signal()
    manage = Signal()

    def __init__(self, page, assistant):
        super().__init__(page)
        self.assistant = assistant

    def place(self):
        wide = min(self.width, self.rect().width())
        tall = min(self.wanted(), self.rect().height() - self.page.below())
        anchor = self.page.anchor()
        left = max(0, min(anchor.left(), self.rect().width() - wide))
        return QRectF(left, max(0, anchor.top() - tall - 4), wide, tall).toRect()

    def fill(self):
        assistant = self.assistant
        self.clear()
        chosen = assistant.chosen()
        now = (*chosen[0].id, chosen[1]) if chosen else None
        links = {link.id: link for link in assistant.links}

        def add(link, model, label):
            mark = "\u2713  " if (*link.id, model) == now else "     "
            item = self.row(mark + label, lambda i=link.id, m=model: self.page.switch(i, m), model,
                            f"{short(link)} {'on this pc local' if here(link, model) else 'cloud'}")
            item.setData(Qt.AccessibleTextRole, f"{short(link)}, {label}{', selected' if mark.strip() else ''}")
            if (*link.id, model) == now:
                self.list.setCurrentItem(item)
        recent = [(links[one[:2]], one[2]) for one in assistant.recent
                  if one[:2] in links and one[2] in links[one[:2]].models]
        total = sum(len(link.models) for link in assistant.links)
        if len(recent) > 1 and total > 4:
            self.head_row("RECENT")
            for link, model in recent:
                add(link, model, f"{friendly(link.kind, model)}  \u00b7  {short(link)}")
        for link in assistant.links:
            words, good = status(assistant, link)
            where = "On this PC" if here(link) else "Cloud"
            self.head_row(f"{short(link).upper()}  \u00b7  {where}" + ("" if good else f"  \u00b7  {words}"))
            for model in link.models:
                add(link, model, friendly(link.kind, model))
        self.head_row("")
        self.row("\uff0b  Connect another AI" if assistant.links else "\uff0b  Connect an AI", self.connect_new.emit)
        if assistant.links:
            self.row("     Manage connections", self.manage.emit)
        self.find.setVisible(total > SEARCH_FROM)
        self.find.clear()


class Menu(Listing):
    """The few things a person needs now and then, opened from the header."""
    width = 270

    def place(self):
        wide = min(self.width, self.rect().width())
        tall = min(self.wanted(), self.rect().height() - 36)
        return QRectF(self.rect().width() - wide, 36, wide, tall).toRect()

    def fill(self, rows):
        """@param rows (label, function) pairs."""
        self.clear()
        for label, deed in rows:
            self.row(label, deed)
        self.list.setCurrentRow(0)


class ConnectPanel(Panel):
    """Adds one AI, in place. When it works the panel closes and the chat is there again."""
    connected = Signal(object)          # id of the link
    title = "Connect an AI"

    def __init__(self, page, assistant):
        super().__init__(page)
        self.assistant = assistant
        column = self.column
        self.service = Choice()
        self.service.setAccessibleName("AI to connect")
        for kind, service in SERVICES.items():
            self.service.addItem(service.name, kind)
        self.service.currentIndexChanged.connect(self.explain)
        self.get = Button("Get a key")
        self.get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.chosen().keys)))
        row = QHBoxLayout()
        row.setSpacing(7)
        row.addWidget(self.service, 1)
        row.addWidget(self.get)
        column.addLayout(row)
        self.ram = memory()
        row = QHBoxLayout()
        row.setSpacing(7)
        self.pick = Choice()
        self.pick.setAccessibleName("Qwen model")
        for name, model in MODELS.items():
            self.pick.addItem(f"{name}  \u2022  {model.gigabytes}" + ("  \u2022  best for this PC"
                                                                    if name == suggest(self.ram) else ""), name)
        self.pick.setCurrentIndex(list(MODELS).index(suggest(self.ram)))
        self.pick.currentIndexChanged.connect(self.explain)
        self.bin = IconButton("trash", "Delete this model from the disk", 28, 13)
        self.bin.setFocusPolicy(Qt.TabFocus)
        self.bin.clicked.connect(lambda: assistant.delete_local(self.pick.currentData()))
        row.addWidget(self.pick, 1)
        row.addWidget(self.bin)
        column.addLayout(row)
        self.base = QLineEdit()
        self.base.setPlaceholderText("https://api.example.com/v1")
        self.base.setAccessibleName("Address of the service")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setAccessibleName("Key of the AI service")
        for box in (self.base, self.key):
            box.returnPressed.connect(self.join)
            column.addWidget(box)
        row = QHBoxLayout()
        row.setSpacing(9)
        self.go = Button("Connect")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.press)
        self.signing = False            # The browser is open for a sign-in.
        self.say = QLabel()
        self.say.setWordWrap(True)
        row.addWidget(self.go)
        row.addWidget(self.say, 1)
        column.addLayout(row)
        self.note = QLabel()
        self.safe = QLabel("Pacecrest sends only what you ask or translate, straight to the AI you chose. Your keys, "
                           "sign-in and chat history are saved encrypted on this PC.")
        for label in (self.note, self.safe):
            label.setWordWrap(True)
            label.setObjectName("hint")
            column.addWidget(label)
        column.addStretch()
        self.other = QLabel("No key? Ask through the Claude app. A free account is enough. Your question opens there, "
                            "you press Enter, and the answer appears there.")
        self.other.setWordWrap(True)
        self.other.setObjectName("hint")
        self.claude = Button("")
        self.claude.clicked.connect(self.use_claude)
        column.addWidget(self.other)
        row = QHBoxLayout()
        row.addWidget(self.claude)
        row.addStretch()
        column.addLayout(row)
        if assistant.engine:
            assistant.engine.progress.connect(self.downloading)
        assistant.checked.connect(self.heard)
        assistant.changed.connect(self.name_go)
        self.explain()

    def chosen(self):
        return SERVICES[self.service.currentData()]

    def open(self, kind=""):
        """@param kind the service to start with, such as one to sign in to again."""
        if kind and not self.signing:
            self.service.setCurrentIndex(self.service.findData(kind))
        if not self.assistant.checking:
            self.say.clear()
        self.name_go()
        super().open()

    def take_focus(self):
        (self.key if not self.key.isHidden() else self.service).setFocus()

    def explain(self):
        service, own = self.chosen(), self.service.currentData() == "own"
        on_pc = self.service.currentData() == "qwen"
        self.note.setText(self.about() if on_pc else service.note)
        self.pick.setVisible(on_pc)
        self.base.setVisible(own)
        self.key.setVisible(bool(service.keys))
        self.get.setVisible(bool(service.keys) and not own)
        self.key.setPlaceholderText("Paste its key" if own else f"Paste your {service.name} key")
        self.key.clear()
        self.say.clear()
        self.name_go()

    def about(self):
        """What the chosen Qwen model is good for, and whether this PC can carry it."""
        model = MODELS[self.pick.currentData()]
        text = f"{model.use} Needs {model.ram} GB of memory"
        text += f", this PC has {self.ram} GB." if self.ram else "."
        if self.ram and self.ram < model.ram:
            text += " It may be very slow or fail to start."
        return text + " Private and offline once downloaded."

    def name_go(self):
        on_pc, engine = self.service.currentData() == "qwen", self.assistant.engine
        self.safe.setVisible(not on_pc)         # Qwen sends nothing, and the space is needed.
        self.show_other()
        have = on_pc and engine is not None and engine.has(self.pick.currentData())
        self.bin.setVisible(have)
        self.go.setText("Cancel" if self.signing else
                        ("Pause" if engine and engine.loading else "Use it" if have else "Download") if on_pc else
                        "Continue with ChatGPT" if self.service.currentData() == "chatgpt" else "Connect")
        self.go.setEnabled(not on_pc or bool(engine and engine.there))
        if on_pc and not (engine and engine.there):
            self.say.setText("This copy of Pacecrest has no engine for models.")
        self.service.setEnabled(not self.signing)

    def show_other(self):
        """Offer the Claude app while no AI helps yet and the models for this PC are not being chosen."""
        shown = not self.assistant.helps and self.service.currentData() != "qwen"
        self.claude.setText("Use the Claude app" if has_claude() else "Get the Claude app")
        for part in (self.claude, self.other):
            part.setVisible(shown)

    def press(self):
        engine = self.assistant.engine
        if self.signing:
            self.assistant.cancel()
        elif self.service.currentData() != "qwen":
            self.join()
        elif engine.loading:
            engine.cancel()
        elif engine.has(self.pick.currentData()):
            self.use_local(self.pick.currentData())
        else:
            engine.download(self.pick.currentData())
            self.say.setText("Starting the download\u2026")
            self.name_go()

    def use_local(self, name):
        self.assistant.use_local(name)
        link = next((link for link in self.assistant.links if link.kind == "qwen"), None)
        if link:
            self.shut()
            self.connected.emit(link.id)

    def downloading(self, name, percent, trouble):
        if percent == 100:
            if self.isVisible():
                self.use_local(name)
            else:                   # The person went on meanwhile.
                self.assistant.use_local(name)
                self.connected.emit(("qwen", ""))
        self.name_go()
        self.say.setText(trouble or (f"{name} is ready" if percent == 100 else f"Downloading {name}: {percent}%"))

    def use_claude(self):
        """Ask through the Claude app, without a connection."""
        if not has_claude():
            QDesktopServices.openUrl(QUrl(GET_CLAUDE))
            return
        self.assistant.use_claude(True)
        self.shut()

    def join(self):
        if not self.assistant.checking:
            self.signing = self.service.currentData() == "chatgpt"
            self.say.setText("Sign in on the page that opened in your browser." if self.signing else "Checking\u2026")
            self.name_go()
            self.assistant.connect_to(self.service.currentData(), self.key.text(), self.base.text())

    def heard(self, link, trouble):
        self.signing = False
        self.name_go()
        self.say.setText(trouble)
        if link.model and not trouble:
            self.key.clear()
            self.base.clear()
            self.shut()
            self.connected.emit(link.id)


class LinkRow(QWidget):
    """One connected AI in compact form, with the rest under Details."""

    def __init__(self, panel, at, link):
        super().__init__()
        self.id, self.panel = link.id, panel
        assistant = panel.assistant
        whole = QVBoxLayout(self)
        whole.setContentsMargins(12, 7, 8, 7)
        whole.setSpacing(6)
        line = QHBoxLayout()
        line.setSpacing(8)
        name = QLabel(short(link))
        name.setStyleSheet("font-size:13px;font-weight:600;")
        line.addWidget(name)
        self.state = QLabel()
        line.addWidget(self.state, 1)
        self.model = Choice()
        self.model.setFixedHeight(28)
        self.model.setFixedWidth(200)
        self.model.setAccessibleName(f"Preferred model of {short(link)}")
        self.model.setToolTip("The model used when you switch to this AI")
        for each in link.models:
            self.model.addItem(friendly(link.kind, each), each)
        self.model.setCurrentIndex(max(0, link.models.index(link.model) if link.model in link.models else 0))
        self.model.activated.connect(lambda i: assistant.choose(self.model.itemData(i), at))
        line.addWidget(self.model)
        if assistant.pass_on and at:
            up = IconButton("up", f"{short(link)} steps in earlier", 26, 13)
            up.setFocusPolicy(Qt.TabFocus)
            up.clicked.connect(lambda: assistant.raise_link(at))
            line.addWidget(up)
        self.more = Button("Details")
        self.more.setFixedHeight(28)
        self.more.setCheckable(True)
        self.more.setChecked(link.id in panel.unfolded)
        self.more.toggled.connect(self.unfold)
        line.addWidget(self.more)
        whole.addLayout(line)
        self.inside = QWidget()
        inside = QHBoxLayout(self.inside)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(6)
        about = f"{kind_of_sign_in(link)}  \u00b7  {len(link.models)} model{'s' if len(link.models) != 1 else ''}"
        if link.base:
            about += f"  \u00b7  {link.base}"
        facts = usage_link(f"{about}  \u00b7  ") if link.kind == "chatgpt" else QLabel(about)
        facts.setObjectName("hint")
        facts.setWordWrap(True)
        inside.addWidget(facts, 1)
        again = Button("Download more" if link.kind == "qwen" else "Reconnect")
        again.setFixedHeight(28)
        again.clicked.connect(lambda: panel.reconnect.emit(link.kind))
        self.away = Button("Disconnect")
        self.away.setFixedHeight(28)
        self.away.setToolTip("Sign out of ChatGPT" if link.kind == "chatgpt" else
                             "Takes Qwen off the list. The downloaded models stay." if link.kind == "qwen" else
                             "Forgets the key. Your chats stay.")
        self.away.clicked.connect(self.disconnect_it)
        self.at = at
        inside.addWidget(again)
        inside.addWidget(self.away)
        whole.addWidget(self.inside)
        self.inside.setVisible(self.more.isChecked())
        words, good = status(assistant, link)
        self.tell(*panel.heard_of.get(link.id, (words, None if good else False)))

    def unfold(self, on):
        (self.panel.unfolded.add if on else self.panel.unfolded.discard)(self.id)
        self.inside.setVisible(on)

    def disconnect_it(self):
        """The first click asks, the second one disconnects."""
        if self.away.text() == "Disconnect":
            self.away.setText("Click again")
            self.away.updateGeometry()
            return
        self.panel.assistant.remove(self.at)

    def tell(self, text, good=None):
        """@param good True, False or None for plain news."""
        self.state.setText(text)
        self.state.setToolTip(text)
        dress(self.state, "color:%s;font-size:12px;" % ("{quiet}" if good is None else "{green}" if good else "{red}"))

    def paintEvent(self, event):
        tile(QPainter(self), QRectF(self.rect()).adjusted(1, 1, -1, -1), 12)


class ManagePanel(Panel):
    """The connected AIs and the optional automatic fallback."""
    reconnect = Signal(str)             # kind of service
    connect_new = Signal()
    title = "Connections"

    def __init__(self, page, assistant):
        super().__init__(page)
        self.assistant = assistant
        self.heard_of, self.unfolded = {}, set()
        self.add = Button("Connect another AI")
        self.add.setFixedHeight(28)
        self.add.clicked.connect(self.connect_new.emit)
        self.test = Button("Test all")
        self.test.setFixedHeight(28)
        self.test.setToolTip("Sends one short word to each AI")
        self.test.clicked.connect(self.try_all)
        at = self.top.indexOf(self.cross)
        self.top.insertWidget(at, self.test)
        self.top.insertWidget(at, self.add)
        inside = QWidget()
        room = QVBoxLayout(inside)
        room.setContentsMargins(0, 0, 4, 0)
        room.setSpacing(7)
        self.rows = QWidget()
        self.room = QVBoxLayout(self.rows)
        self.room.setContentsMargins(0, 0, 0, 0)
        self.room.setSpacing(6)
        room.addWidget(self.rows)
        self.next = Switch("Automatic fallback: let another AI answer when the chosen one cannot")
        self.next.toggled.connect(assistant.set_pass_on)
        self.cloud = Switch("Another cloud AI may step in")
        self.cloud.toggled.connect(assistant.set_cloud)
        self.share = Switch("It also gets the earlier messages of the chat")
        self.share.toggled.connect(assistant.set_share)
        self.rule = QLabel("Only free AIs and AIs on this PC step in, in the order above. A question for an AI on "
                           "this PC never goes online. A line under the answer says who gave it.")
        self.rule.setWordWrap(True)
        self.rule.setObjectName("hint")
        for part in (self.next, self.cloud, self.share, self.rule):
            room.addWidget(part)
        room.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(inside)
        self.column.addWidget(area, 1)
        assistant.tested.connect(self.result)
        assistant.changed.connect(self.refresh)
        self.refresh()

    def open(self):
        self.heard_of.clear()
        self.refresh()
        super().open()

    def refresh(self):
        while self.room.count():
            thing = self.room.takeAt(0).widget()
            if thing:
                thing.hide()
                thing.deleteLater()
        links = self.assistant.links
        for at, link in enumerate(links):
            self.room.addWidget(LinkRow(self, at, link))
        if not links:
            hint = QLabel("No AI is connected yet.")
            hint.setObjectName("hint")
            self.room.addWidget(hint)
        for switch, on in ((self.next, self.assistant.pass_on), (self.cloud, self.assistant.cloud),
                           (self.share, self.assistant.share)):
            switch.blockSignals(True)
            switch.setChecked(on)
            switch.blockSignals(False)
            switch.knob.jump(float(on))
            switch.update()
        self.next.setVisible(bool(links))
        for part in (self.cloud, self.share, self.rule):
            part.setVisible(bool(links) and self.assistant.pass_on)
        self.test.setVisible(bool(links))

    def try_all(self):
        self.test.setEnabled(False)
        self.waiting = len(self.assistant.links)
        self.heard_of = {link.id: ("Testing\u2026", None) for link in self.assistant.links}
        self.show_news()
        self.assistant.test()

    def result(self, key, text, good):
        self.heard_of[key] = (text, good)
        self.waiting -= 1
        self.test.setEnabled(self.waiting <= 0)
        self.show_news()

    def show_news(self):
        for row in self.rows.findChildren(LinkRow):
            if row.id in self.heard_of:
                row.tell(*self.heard_of[row.id])

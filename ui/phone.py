"""The Phone page: a code to scan, files for the phone, and what came from it."""

from datetime import datetime

from PySide6.QtCore import QMimeData, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QStackedLayout, QVBoxLayout, QWidget)

from services.guard import HELD
from services.sensitive import classify
from services import firewall
from services.phone import RESTART, SHORT, TODAY, networks
from ui.documents import Results
from ui.elements import Button, Choice
from ui.ink import dress
from ui.qr import QrCode
from utilities import Shelf

HELP = {
    "iPhone": ("No phone has reached this PC yet. Does the page not open?\n"
               "1.  Choose Allow in firewall above, then Yes. Turn off mobile data and VPN on the iPhone.\n"
               "2.  Open the page in Safari. For Chrome, first turn it on in Settings > Privacy & Security > Local Network.\n"
               "3.  Still nothing? The router may keep devices apart. On the iPhone, open Settings > Personal Hotspot, turn on "
               "Allow Others to Join, and connect this PC to it. A new code appears here."),
    "Android": ("No phone has reached this PC yet. Does the page not open?\n"
                "1.  Choose Allow in firewall above, then Yes. Turn off mobile data and VPN on the phone.\n"
                "2.  Android 17: Settings > Apps > Chrome > Permissions > Nearby devices > Allow.\n"
                "3.  Still nothing? The router may keep devices apart. Turn on the hotspot of your phone and "
                "connect this PC to it. A new code appears here."),
}
SILENT = ("This PC cannot open its own page. A security app may be blocking Pacecrest. Allow Pacecrest there, "
          "then stop the link and start it again.")
OLD = "A device reached this PC, but not with this code. Scan the code on the left again."
KEEPS = {SHORT: "15 minutes unused", TODAY: "24 hours", RESTART: "Until restart"}


def secret(text):
    """@return the text for the clipboard, kept out of every clipboard history, because it holds a key."""
    data = QMimeData()
    data.setText(text)
    data.setData("application/x-pacecrest-local", b"1")
    for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
                 "CanUploadToCloudClipboard"):
        data.setData(f'application/x-qt-windows-mime;value="{name}"', bytes(4))
    return data


class Offers(Shelf):
    """Files for the phone. Drop more here."""
    given = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Files for your phone")

    def collect(self, data):
        self.given.emit([url.toLocalFile() for url in data.urls() if url.isLocalFile()] if data else [])


class PhonePage(QWidget):
    """Shows the link and passes files on. PhoneLink does the work."""
    said = Signal(str)

    def __init__(self, link):
        super().__init__()
        self.link = link
        self.came = []              # files that arrived since Pacecrest started
        self.stack = QStackedLayout(self)
        self.stack.addWidget(self.intro())
        self.stack.addWidget(self.live())
        self.stack.addWidget(self.question())
        link.changed.connect(self.refresh)
        link.asks.connect(self.refresh)
        link.news.connect(self.refresh)
        link.file_came.connect(self.take)
        self.refresh()

    def head(self, text, size=15):
        label = QLabel(text)
        label.setStyleSheet(f"font-size:{size}px;font-weight:700;")
        return label

    def hint(self, text):
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        return label

    def intro(self):
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(12, 0, 120, 10)
        column.setSpacing(10)
        column.addStretch()
        column.addWidget(self.head("Send files between your phone and this PC", 21))
        text = QLabel("Works with iPhone and Android, without an app. Start the link, scan the code with the camera of your "
                      "phone, and send photos, files, text or links both ways.")
        text.setWordWrap(True)
        column.addWidget(text)
        column.addWidget(self.hint("Both must use the same Wi-Fi, and files go straight from one to the other, not over the "
                                   "internet. The link is not encrypted, so use a Wi-Fi you trust, not one in a caf\u00e9. "
                                   "Nothing connects until you say yes here, and you can disconnect at any time."))
        line = QHBoxLayout()
        line.setSpacing(8)
        self.begin = Button("Start the link")
        self.begin.setObjectName("primary")
        self.begin.clicked.connect(self.start)
        line.addWidget(self.begin)
        show = Button("Open received files")
        show.clicked.connect(self.open_folder)
        line.addWidget(show)
        line.addStretch()
        column.addLayout(line)
        column.addStretch()
        return page

    def live(self):
        page = QWidget()
        both = QHBoxLayout(page)
        both.setContentsMargins(0, 4, 0, 0)
        both.setSpacing(22)
        left = QVBoxLayout()
        left.setSpacing(7)
        both.addLayout(left)
        self.code = QrCode(214)
        left.addWidget(self.code)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setFixedWidth(214)
        left.addWidget(self.state)
        self.nets = Choice()
        self.nets.setFixedWidth(214)
        self.nets.setAccessibleName("Network address of this PC")
        self.nets.setToolTip("This PC has several networks. Choose the one your phone is in.")
        self.nets.activated.connect(lambda i: self.start(self.nets.itemData(i)))
        left.addWidget(self.nets)
        left.addStretch()
        line = QHBoxLayout()
        line.setSpacing(7)
        self.end, address = Button("Stop"), Button("Copy address")
        self.end.clicked.connect(self.link.stop)
        address.setToolTip("For a phone that cannot scan the code")
        address.clicked.connect(self.copy_address)
        line.addWidget(self.end)
        line.addWidget(address)
        line.addStretch()
        left.addLayout(line)

        right = QVBoxLayout()
        right.setSpacing(6)
        both.addLayout(right, 1)
        self.offers, self.results = Offers(), Results()
        self.results.setAccessibleName("Files from your phone")
        self.offers.given.connect(self.offer)
        files, text, drop = Button("Add files\u2026"), Button("Send copied text"), Button("Remove")
        files.clicked.connect(self.choose)
        text.clicked.connect(self.send_text)
        drop.setToolTip("Takes the selected files out of the list. Your files stay where they are.")
        drop.clicked.connect(self.withdraw)
        show = Button("Open folder")
        show.clicked.connect(self.open_folder)
        self.allow = Button("Allow in firewall")
        self.allow.setToolTip("Lets devices in your own network reach Pacecrest. Windows asks you first.")
        self.allow.clicked.connect(self.open_firewall)
        self.kinds = {name: Button(name) for name in HELP}      # Whose steps are shown while nothing works yet.
        for name, button in self.kinds.items():
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setFocusPolicy(Qt.TabFocus)
            button.setAccessibleName(f"Help for {name}")
            button.clicked.connect(self.refresh)
        self.kinds["iPhone"].setChecked(True)
        for name, buttons, things, empty in (("To your phone", (files, text, drop), self.offers, "Drop files here"),
                                             ("From your phone", (*self.kinds.values(), self.allow, show), self.results, "Nothing yet")):
            line = QHBoxLayout()
            line.setSpacing(6)
            line.addWidget(self.head(name), 1)
            for button in buttons:
                button.setFixedHeight(27)
                line.addWidget(button)
            right.addLayout(line)
            right.addWidget(things, 1)
            things.note = QLabel(empty, things)
            things.note.setObjectName("hint")
            things.note.setAlignment(Qt.AlignCenter)
            things.note.setWordWrap(True)
            things.note.setContentsMargins(14, 0, 14, 0)
            things.note.setAttribute(Qt.WA_TransparentForMouseEvents)
        return page

    def question(self):
        """Nothing connects without a yes."""
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(12, 0, 120, 10)
        column.setSpacing(12)
        column.addStretch()
        self.who = self.head("", 21)
        self.who.setWordWrap(True)
        column.addWidget(self.who)
        self.why = QLabel()
        self.why.setWordWrap(True)
        column.addWidget(self.why)
        line = QHBoxLayout()
        line.setSpacing(6)
        line.addWidget(self.hint("Keep it for"))
        line.itemAt(0).widget().setWordWrap(False)
        self.keeps = {keep: Button(name) for keep, name in KEEPS.items()}
        for button in self.keeps.values():
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setFocusPolicy(Qt.TabFocus)
            line.addWidget(button)
        self.keeps[SHORT].setChecked(True)
        line.addStretch()
        column.addLayout(line)
        warning = self.hint("The link is not encrypted. Keep it long only on a Wi-Fi you trust.")
        warning.hide()
        column.addWidget(warning)
        self.keeps[SHORT].toggled.connect(lambda short: warning.setVisible(not short))
        line = QHBoxLayout()
        line.setSpacing(8)
        self.yes, no = Button("Connect"), Button("Don't connect")
        self.yes.setObjectName("primary")
        for button in (self.yes, no):
            button.setFocusPolicy(Qt.TabFocus)      # A key that was meant for another program must not answer.
            line.addWidget(button)
        self.yes.clicked.connect(self.connect_device)
        no.clicked.connect(self.link.deny)
        line.addStretch()
        column.addLayout(line)
        column.addStretch()
        return page

    def connect_device(self):
        self.link.allow(next(keep for keep, button in self.keeps.items() if button.isChecked()))

    def copy_address(self):
        QApplication.clipboard().setMimeData(secret(self.link.url))
        self.said.emit("Address copied")

    def until(self):
        """@return how long the connection stays."""
        if self.link.keep == RESTART:
            return "Until Pacecrest closes or the PC restarts."
        if self.link.keep == TODAY:
            return f"Until {datetime.fromtimestamp(self.link.ends[1]):%a %H:%M}, or a restart."
        return "Ends after 15 minutes without use."

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()

    def fit(self):
        for things in (self.offers, self.results):
            things.note.setGeometry(0, 0, things.width(), things.height())

    def start(self, address=""):
        if self.link.start(address if isinstance(address, str) else ""):
            return
        self.said.emit("This PC is not in a network. Connect it to your Wi-Fi first.")

    def open_firewall(self):
        self.said.emit("Allowed. Now scan the code again." if firewall.allow() else "The firewall was not changed")

    def refresh(self):
        link = self.link
        asking = bool(link.on and link.asking)
        if asking and self.stack.currentIndex() != 2:
            self.keeps[SHORT].setChecked(True)          # Every new question starts with the shortest.
        self.stack.setCurrentIndex(2 if asking else int(link.on))
        if asking:
            kind = link.asker.removeprefix("Your ")
            self.who.setText(f"Do you really want to connect with this {kind}?")
            self.why.setText(f"The {kind} at {link.asking[0]} wants to send and get files. "
                             "Say yes only if you have just opened the link yourself.")
        self.code.show_text(link.url)
        self.end.setText("Disconnect" if link.guest else "Stop")
        if link.on:
            there = networks()
            self.nets.setVisible(len(there) > 1 and not link.guest)
            self.nets.clear()
            for address, name in there:
                self.nets.addItem(f"{name}  {address}", address)
            self.nets.setCurrentIndex(self.nets.findData(link.address))
            if link.here:
                self.state.setText(f"{link.device} is connected. {self.until()}")
            elif link.guest:
                self.state.setText(f"{link.device} is away. Open the page on it again. {self.until()}")
            else:
                self.state.setText(f"Scan this with the camera of your phone. It opens {link.address}.")
            dress(self.state, "font-weight:600;color:%s;" % ("{green}" if link.here else "{ink}"))
        rows = [str(path) for path in link.files.values()]
        if rows != [self.offers.item(i).text() for i in range(self.offers.count())]:
            self.offers.clear()
            self.offers.addItems(rows)
        self.offers.note.setText("Text is waiting on your phone" if link.text and not rows else "Drop files here")
        self.offers.note.setVisible(not rows)
        self.allow.setVisible(not link.guest)
        steps = next(HELP[name] for name, button in self.kinds.items() if button.isChecked())
        self.results.note.setText("Nothing yet" if link.guest else SILENT if link.answers is False
                                  else OLD if link.knocked else steps)
        for button in self.kinds.values():
            button.setVisible(self.results.note.text() in HELP.values() and not self.came)
        self.results.note.setAlignment(Qt.AlignCenter if link.guest else Qt.AlignVCenter | Qt.AlignLeft)
        self.results.note.setVisible(not self.came)
        QTimer.singleShot(0, self, self.fit)    # The lists get their size after this.

    def offer(self, paths):
        count = self.link.offer(paths)
        self.said.emit(f"{count} {'file is' if count == 1 else 'files are'} ready on your phone" if count
                       else "Only files can be sent, not folders" if paths else "Copy or choose files first")

    def choose(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Files for your phone")
        if paths:
            self.offer(paths)

    def send_text(self):
        text = QApplication.clipboard().text()
        if text.strip() and classify(text) in HELD:
            self.said.emit("That looks like a password or key, so it was not sent")
        elif text.strip():
            self.link.offer_text(text)
            self.said.emit("The text is ready on your phone")
        else:
            self.said.emit("Copy some text first")

    def withdraw(self):
        for path in self.offers.paths():
            self.link.withdraw(path)

    def take(self, path):
        self.came.insert(0, path)
        self.results.insertItem(0, path)
        self.refresh()

    def open_folder(self):
        folder = self.link.where()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

"""Keeps Pacecrest to one copy. Two copies would write over each other's files."""
import getpass

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def name():
    return f"Pacecrest-{getpass.getuser()}"


def call_other(place=None):
    """Ask a copy that runs already to show itself. @return False when there is none."""
    line = QLocalSocket()
    line.connectToServer(place or name())
    if not line.waitForConnected(500):
        return False
    line.write(b"show")
    line.waitForBytesWritten(500)
    line.disconnectFromServer()
    return True


class Only(QObject):
    """Listens for copies that start later."""
    called = Signal()

    def __init__(self, parent=None, place=None):
        super().__init__(parent)
        place = place or name()
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self.answer)
        if not self.server.listen(place):       # Left behind by a copy that crashed.
            QLocalServer.removeServer(place)
            self.server.listen(place)

    def answer(self):
        line = self.server.nextPendingConnection()
        if line:
            line.disconnected.connect(line.deleteLater)
            self.called.emit()

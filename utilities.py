"""The list that holds files on the Shelf."""
from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget

from ui.elements import Blank, FileTile


class Shelf(Blank, QListWidget):
    def __init__(self):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setMouseTracking(True)
        self.setItemDelegate(FileTile(self))

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        self.collect(event.mimeData())
        event.setDropAction(Qt.CopyAction)
        event.accept()

    def collect(self, data):
        if data:
            for url in data.urls():
                if url.isLocalFile() and not self.findItems(url.toLocalFile(), Qt.MatchExactly):
                    self.addItem(url.toLocalFile())

    def paths(self):
        return [item.text() for item in self.selectedItems()]

    def payload(self):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in self.paths()])
        return data

    def startDrag(self, actions):
        drag = QDrag(self)
        drag.setMimeData(self.payload())
        drag.exec(Qt.CopyAction)

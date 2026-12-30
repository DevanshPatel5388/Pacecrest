from pathlib import Path
from PySide6.QtCore import QMimeData, QUrl, Qt, QProcess, QBuffer, QIODevice
from PySide6.QtGui import QDrag, QImage
from PySide6.QtWidgets import (QListWidget, QListView, QAbstractItemView,
    QPlainTextEdit, QHBoxLayout, QLineEdit, QInputDialog, QFileDialog)
from ui.elements import Blank, Button, FileTile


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


def tools(layout, clipboard, write, status):
    result = QPlainTextEdit()
    result.setPlaceholderText("Extracted text appears here for review")
    proc = QProcess(result)

    def finish(code, *_):
        text = bytes(proc.readAllStandardOutput()).decode('utf8', 'replace').strip()
        result.setPlainText(text if code == 0 else "")
        error = bytes(proc.readAllStandardError()).decode("utf-8", "replace").strip()
        message = (error or proc.errorString() or f"OCR exit code {code}") if code else (
            "Review extracted text" if text else "No text detected")
        status.setText(message.splitlines()[0][:85])
        if code:
            result.setPlainText(message)
        scan.setEnabled(True)

    proc.finished.connect(finish)
    proc.errorOccurred.connect(lambda err: finish(1) if err == QProcess.FailedToStart else None)

    def recognize():
        image = clipboard.image()
        if image.isNull():
            status.setText("Copy an image first")
            return
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        image.save(buffer, "PNG")
        scan.setEnabled(False)
        result.clear()
        status.setText("Reading image locally…")
        proc.start("powershell.exe", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                                    str(Path(__file__).with_name("ocr.ps1"))])
        proc.write(buffer.data().toBase64())
        proc.closeWriteChannel()

    def export():
        image = clipboard.image()
        if image.isNull():
            status.setText("Copy an image first")
            return
        target, _ = QFileDialog.getSaveFileName(result, "Export image", "image.png",
                                               "PNG (*.png);;JPEG (*.jpg);;WebP (*.webp)")
        if target:
            status.setText("Saved" if image.save(target) else "Could not save this format")

    row = QHBoxLayout()
    layout.addLayout(row)
    scan = Button("Extract text")
    scan.clicked.connect(recognize)
    row.addWidget(scan)
    copy = Button("Copy result")
    copy.clicked.connect(lambda: result.toPlainText() and write(result.toPlainText()))
    row.addWidget(copy)
    save = Button("Export image…")
    save.clicked.connect(export)
    row.addWidget(save)
    layout.addWidget(result, 1)
    return scan

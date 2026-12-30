"""Reads the text in a picture with the text recognition of Windows. Nothing leaves this PC."""
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, QProcess, Signal


class Reader(QObject):
    done = Signal(str)          # the text, or empty when there is none
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(
            lambda error: self.failed.emit("Windows could not read the picture") if error == QProcess.FailedToStart else None)

    def read(self, image):
        """@return False while another picture is being read."""
        if self.process.state() != QProcess.NotRunning:
            return False
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        image.save(buffer, "PNG")
        self.process.start("powershell.exe", [
            "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
            str(Path(__file__).resolve().parent.parent / "ocr.ps1")])
        self.process.write(buffer.data().toBase64())
        self.process.closeWriteChannel()
        return True

    def finish(self, code, *_):
        text = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace").strip()
        error = bytes(self.process.readAllStandardError()).decode("utf-8", "replace").strip()
        if code:
            self.failed.emit((error or "Windows could not read the picture").splitlines()[0][:85])
        else:
            self.done.emit(text)

    def stop(self):
        if self.process.state() != QProcess.NotRunning:
            self.process.blockSignals(True)
            self.process.kill()
            self.process.waitForFinished(1000)

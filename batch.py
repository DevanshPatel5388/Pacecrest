from pathlib import Path
from tempfile import mkdtemp
from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QApplication, QFileDialog
from PySide6.QtCore import QObject, QThread, Signal


def convert(paths, destination, kind):
    from pypdf import PdfWriter, PdfReader
    out = Path(mkdtemp(prefix="Pacecrest-", dir=destination))
    if kind == "Merge PDFs":
        writer = PdfWriter()
        for path in paths:
            writer.append(str(path))
        writer.write(str(out / "Combined.pdf"))
        writer.close()
    elif kind == "Split PDF":
        reader = PdfReader(str(paths[0]))
        for i, page in enumerate(reader.pages, 1):
            writer = PdfWriter()
            writer.add_page(page)
            writer.write(str(out / f"Page-{i:03}.pdf"))
            writer.close()
    else:
        for i, path in enumerate(paths, 1):
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            image = reader.read()
            if image.isNull() or not image.save(str(out / f"{i:03}-{Path(path).stem}.png")):
                raise ValueError("Unsupported image")
    return out


class Conversion(QThread):
    result = Signal(str)

    def run(self):
        try:
            out = convert(*self.job)
            self.result.emit("Saved to " + out.name)
        except Exception:
            self.result.emit("Conversion failed • check files and partial output")


class Batch(QObject):
    """Runs one conversion at a time for the files that are selected on the Shelf."""
    busy = Signal(bool)

    def __init__(self, shelf, say):
        super().__init__(shelf)
        self.shelf, self.say = shelf, say
        self.worker = Conversion(shelf)
        self.worker.result.connect(say)
        self.worker.finished.connect(lambda: self.busy.emit(False))
        QApplication.instance().aboutToQuit.connect(lambda: self.worker.wait())

    def start(self, kind):
        """@param kind Merge PDFs, Split PDF or Batch PNG."""
        paths = self.shelf.paths()
        if not paths or self.worker.isRunning():
            return
        target = QFileDialog.getExistingDirectory(self.shelf, "Choose where the new folder goes")
        if target:
            self.worker.job = (paths, target, kind)
            self.say("Processing files\u2026")
            self.busy.emit(True)
            self.worker.start()

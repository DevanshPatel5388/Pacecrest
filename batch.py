from pathlib import Path
from tempfile import mkdtemp
from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QFileDialog, QHBoxLayout
from PySide6.QtCore import QThread, Signal
from ui.elements import Button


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


def add_batch(layout, shelf, status):
    row = QHBoxLayout()
    layout.addLayout(row)

    def run(kind):
        paths = shelf.paths()
        if not paths or (kind == "Split PDF" and len(paths) != 1):
            status.setText("Select one PDF to split or select files to merge or convert")
            return
        if kind != "Batch PNG" and any(Path(p).suffix.lower() != ".pdf" for p in paths):
            status.setText("Select PDF files only")
            return
        target = QFileDialog.getExistingDirectory(shelf, "Choose destination for a new output folder")
        if target:
            worker.job = (paths, target, kind)
            status.setText("Processing files…")
            for button in buttons:
                button.setEnabled(False)
            worker.start()

    worker = Conversion(shelf)
    buttons = []
    worker.result.connect(status.setText)
    from PySide6.QtWidgets import QApplication
    QApplication.instance().aboutToQuit.connect(lambda: worker.wait())
    worker.finished.connect(lambda: [b.setEnabled(True) for b in buttons])
    for name in ("Merge PDFs", "Split PDF", "Batch PNG"):
        button = Button(name)
        button.clicked.connect(lambda checked=False, action=name: run(action))
        buttons.append(button)
        row.addWidget(button)

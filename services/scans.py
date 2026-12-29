"""Scans, pictures and large files: makes a scan searchable, puts pictures in a PDF, shrinks a PDF.

Text is read by Windows itself. Nothing is uploaded, and the originals are never changed.
"""
import io
import json
import tempfile
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPageLayout, QPageSize, QPainter, QPdfWriter

PICTURES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
SHARP = 200 / 72        # pixels per point when a page is read
LONGEST = 4000          # pixels of a page that is read
BATCH = 8               # pages read by one run of the reader
SHEET = 792.0           # long side of a page made from a picture, in points
ENOUGH = 1650           # long side of a picture in a smaller PDF, in pixels
SCRIPT = Path(__file__).resolve().parent.parent / "ocr.ps1"


def trouble(text):
    from services.convert import Trouble
    return Trouble(text)


def open_pdf(path):
    """@return a reader for a PDF without a password."""
    from pypdf import PdfReader
    try:
        reader = PdfReader(str(path))
        locked = reader.is_encrypted and not reader.decrypt("")
        count = 0 if locked else len(reader.pages)
    except Exception:           # A damaged file can fail anywhere in the reader.
        raise trouble("This PDF could not be read") from None
    if locked:
        raise trouble("This PDF has a password. Open it with Edit PDF and save it without one first.")
    if not count:
        raise trouble("This PDF has no pages")
    return reader


def recognize(files, job):
    """Read pictures with Windows. @return for each file its lines as (text, (x, y, width, height)) in pixels."""
    found = []
    with tempfile.TemporaryDirectory(prefix="pacecrest-", ignore_cleanup_errors=True) as folder:
        for start in range(0, len(files), BATCH):
            target = Path(folder) / f"{start}.json"
            order = {"files": [str(file) for file in files[start:start + BATCH]], "target": str(target)}
            job.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                     "-Pages"], json.dumps(order))
            try:
                pages = json.loads(target.read_text(encoding="utf-8"))["pages"]
                found += [[(line["text"], tuple(line["box"])) for line in page["lines"]] for page in pages]
            except (OSError, ValueError, KeyError, TypeError):
                raise trouble("Windows could not read the text. It may lack text recognition for your language: "
                              "add the language in Windows Settings.") from None
    return found


def look_at(path, numbers, folder, job):
    """Draw pages as pictures for the reader. @return their files."""
    from services.pdfview import PdfView
    view, files = PdfView(Path(path).read_bytes()), []
    try:
        for number in numbers:
            if job.stopped:
                raise trouble("Stopped")
            wide, tall = view.size(number)
            scale = min(SHARP, LONGEST / max(wide, tall, 1))
            files.append(Path(folder) / f"page{number}.png")
            view.draw(number, wide * scale, tall * scale).save(str(files[-1]))
    finally:
        view.close()
    return files


def read_pages(path, job, reader=recognize):
    """@return {page number: (lines, width and height of the picture that was read)} of pages without text."""
    pdf = open_pdf(path)
    empty = [i for i, page in enumerate(pdf.pages) if not (page.extract_text() or "").strip()]
    with tempfile.TemporaryDirectory(prefix="pacecrest-", ignore_cleanup_errors=True) as folder:
        files = look_at(path, empty, folder, job)
        sizes = [QImageReader(str(file)).size() for file in files]
        return {number: (lines, (size.width(), size.height()))
                for number, lines, size in zip(empty, reader(files, job) if files else [], sizes)}


def scan_words(path, job, reader=recognize):
    """@return the lines of every page of a scan, for a Word file."""
    pdf, read = open_pdf(path), read_pages(path, job, reader)
    pages = [[text for text, _ in read[i][0]] if i in read else (page.extract_text() or "").splitlines()
             for i, page in enumerate(pdf.pages)]
    if not any(line.strip() for page in pages for line in page):
        raise trouble("No text was found in this scan")
    return pages


def under(wide, tall, lines, size):
    """Write lines in white where they stand on the page. @return PDF bytes of one page.

    The page goes under the picture, so the words are never seen, only found and copied.
    """
    from services.pdfedit import letters
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    paper = QPdfWriter(out)
    paper.setResolution(72)
    paper.setPageLayout(QPageLayout(QPageSize(QSizeF(wide, tall), QPageSize.Point, "", QPageSize.ExactMatch),
                                    QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    p = QPainter(paper)
    p.setPen(QColor("#ffffff"))
    p.setFont(letters(20))
    measure = p.fontMetrics()
    for text, (x, y, w, h) in lines:
        long = measure.horizontalAdvance(text)
        if not text.strip() or not long or w <= 0 or h <= 0:
            continue
        p.save()
        p.translate(x * wide / size[0], y * tall / size[1])
        p.scale(w * wide / size[0] / long, h * tall / size[1] / measure.height())
        p.drawText(QPointF(0, measure.ascent()), text)
        p.restore()
    p.end()
    return bytes(out.data())


def searchable(path, target, job, reader=recognize):
    """Write a copy of a scan, or of a picture, whose text can be searched and copied."""
    from pypdf import PdfReader, PdfWriter, Transformation
    path = Path(path)
    with tempfile.TemporaryDirectory(prefix="pacecrest-", ignore_cleanup_errors=True) as folder:
        if path.suffix.lower() in PICTURES:
            whole = Path(folder) / "picture.pdf"
            pictures([path], whole)
            path = whole
        read = read_pages(path, job, reader)
        if not read:
            raise trouble("This PDF has text already, so it can be searched as it is")
        if not any(lines for lines, _ in read.values()):
            raise trouble("No text was found in this scan")
        writer = PdfWriter(clone_from=open_pdf(path))
        for number, (lines, size) in read.items():
            if not lines:
                continue
            page = writer.pages[number]
            page.transfer_rotation_to_content()
            box = page.cropbox
            layer = PdfReader(io.BytesIO(under(float(box.width), float(box.height), lines, size))).pages[0]
            page.merge_transformed_page(layer, Transformation().translate(float(box.left), float(box.bottom)), over=False)
        save(writer, target)
    return "You can search and copy its text now"


def pictures(paths, target):
    """Put each picture on a page of its own shape."""
    paper = QPdfWriter(str(target))
    paper.setResolution(300)
    paper.setTitle(Path(target).stem)
    p = None
    for path in paths:
        source = QImageReader(str(path))
        source.setAutoTransform(True)
        source.setDecideFormatFromContent(True)
        image = source.read()
        if image.isNull():
            if p:
                p.end()
            raise trouble(f"{Path(path).name} is not a picture that Pacecrest can read")
        if max(image.width(), image.height()) > 3300:
            image = image.scaled(QSize(3300, 3300), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if image.hasAlphaChannel():     # Clear parts become paper, not black.
            flat = QImage(image.size(), QImage.Format_RGB32)
            flat.fill(QColor("#ffffff"))
            brush = QPainter(flat)
            brush.drawImage(0, 0, image)
            brush.end()
            image = flat
        size = QSizeF(image.size()).scaled(QSizeF(SHEET, SHEET), Qt.KeepAspectRatio)
        paper.setPageLayout(QPageLayout(QPageSize(size, QPageSize.Point, "", QPageSize.ExactMatch),
                                        QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
        if p is None:
            p = QPainter(paper)
        else:
            paper.newPage()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, paper.width(), paper.height()), image)
    p.end()
    return ""


def save(writer, target):
    try:
        with open(target, "wb") as out:
            writer.write(out)
    except OSError:
        raise trouble("The new PDF could not be saved") from None


def picture_in(stream):
    """@return the QImage of a picture inside a PDF, or None when it is of a kind that is left alone."""
    kind, colors = stream.get("/Filter"), stream.get("/ColorSpace")
    kind = kind[0] if isinstance(kind, list) and len(kind) == 1 else kind
    if colors is not None:
        colors = colors.get_object()
    if isinstance(colors, list):
        parts = {1: "/DeviceGray", 3: "/DeviceRGB"}
        colors = parts.get(colors[1].get_object().get("/N")) if colors and colors[0] == "/ICCBased" else None
    if (colors not in ("/DeviceGray", "/DeviceRGB") or stream.get("/ImageMask") or "/Decode" in stream or "/Mask" in stream
            or stream.get("/BitsPerComponent") != 8):
        return None
    wide, tall, each = int(stream["/Width"]), int(stream["/Height"]), 1 if colors == "/DeviceGray" else 3
    if kind == "/DCTDecode":
        image = QImage.fromData(stream._data, "JPEG")
    elif kind == "/FlateDecode":
        data = stream.get_data()
        if len(data) < wide * tall * each:
            return None
        image = QImage(data, wide, tall, wide * each, QImage.Format_Grayscale8 if each == 1 else QImage.Format_RGB888).copy()
    else:
        return None
    if image.isNull():
        return None
    return image.convertToFormat(QImage.Format_Grayscale8 if each == 1 else QImage.Format_RGB888)


def megabytes(size):
    return f"{size / 1024 ** 2:.1f} MB" if size >= 100 * 1024 else f"{max(1, round(size / 1024))} KB"


def smaller(path, target, job):
    """Write a copy with smaller pictures. Text and lines stay as sharp as they were."""
    from pypdf import PdfWriter
    from pypdf.generic import NameObject, NumberObject, StreamObject
    writer = PdfWriter(clone_from=open_pdf(path))
    for thing in list(writer._objects):
        if job.stopped:
            raise trouble("Stopped")
        if not isinstance(thing, StreamObject) or thing.get("/Subtype") != "/Image":
            continue
        try:
            image = picture_in(thing)
        except Exception:       # One odd picture stays as it is.
            continue
        if image is None or max(image.width(), image.height()) < 200:
            continue
        if max(image.width(), image.height()) > ENOUGH:
            image = image.scaled(QSize(ENOUGH, ENOUGH), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        out = QBuffer()
        out.open(QIODevice.WriteOnly)
        image.save(out, "JPEG", 72)
        data = bytes(out.data())
        if len(data) > .85 * len(thing._data):
            continue
        thing._data = data
        thing[NameObject("/Width")] = NumberObject(image.width())
        thing[NameObject("/Height")] = NumberObject(image.height())
        thing[NameObject("/Filter")] = NameObject("/DCTDecode")
        thing.pop("/DecodeParms", None)
        thing[NameObject("/ColorSpace")] = NameObject(
            "/DeviceGray" if image.format() == QImage.Format_Grayscale8 else "/DeviceRGB")
    writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    for page in writer.pages:
        page.compress_content_streams()
    save(writer, target)
    before, after = Path(path).stat().st_size, Path(target).stat().st_size
    if after > .95 * before:
        raise trouble("This PDF is about as small as it gets")
    return f"{megabytes(before)} became {megabytes(after)}"

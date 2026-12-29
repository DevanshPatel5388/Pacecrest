"""Turns documents into PDF, and PDF into Word, with programs that are already on this PC.

Microsoft Office gives the closest result, LibreOffice is the free alternative. Without
either, plain text still becomes a PDF, and the text of a PDF still becomes a Word file.
Nothing is uploaded, and no existing file is ever replaced.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from PySide6.QtCore import QIODevice, QMarginsF, QObject, QSaveFile, QSizeF, Signal
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument

from services.scans import pictures, scan_words, searchable, smaller

WORD = {".docx", ".doc", ".odt", ".rtf", ".txt"}
EXCEL = {".xlsx", ".xls", ".ods", ".csv"}
SLIDES = {".pptx", ".ppt", ".odp"}
OFFICE = WORD | EXCEL | SLIDES
PDF = {".pdf"}
LIMIT = 180         # seconds for one file
KEPT = 12           # results remembered
SCRIPT = Path(__file__).resolve().parent.parent / "convert.ps1"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Trouble(Exception):
    """Something to tell the person, in their words."""


def fits(path, kinds):
    return Path(path).suffix.lower() in kinds and Path(path).is_file()


class Scan(Trouble):
    """The PDF holds only pictures of text."""


def free_name(folder, stem, suffix):
    """@return a path that does not exist yet: Report.pdf, then Report (2).pdf."""
    number, path = 1, Path(folder) / f"{stem}{suffix}"
    while path.exists():
        number += 1
        path = Path(folder) / f"{stem} ({number}){suffix}"
    return path


def office_app(path):
    """@return the Office program for a file if it is installed, else ""."""
    suffix = Path(path).suffix.lower()
    name = "Excel" if suffix in EXCEL else "PowerPoint" if suffix in SLIDES else "Word"
    if sys.platform != "win32":
        return ""
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, name + r".Application\CLSID"))
        return name
    except OSError:
        return ""


def libre_office():
    """@return the path of LibreOffice, or ""."""
    places = [shutil.which("soffice") or ""]
    for root in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        folder = os.environ.get(root)
        if folder:
            places += [str(Path(folder) / inner / "LibreOffice" / "program" / "soffice.exe") for inner in ("", "Programs")]
    return next((place for place in places if place and Path(place).is_file()), "")


def helper():
    """@return a line for the page about what will do the work."""
    office = office_app("a.docx")
    if office:
        return "Converts with your Microsoft Office"
    return "Converts with LibreOffice" if libre_office() else ""


class Job:
    """One conversion that can be stopped."""

    def __init__(self):
        self.process = None
        self.stopped = False
        self.started = ""       # process number of an Office program this job opened

    def run(self, command, text=None):
        """@return the exit code. Ends the program when it takes too long."""
        if self.stopped:
            raise Trouble("Stopped")
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, creationflags=HIDDEN)
        out = []
        reader = threading.Thread(target=lambda: [self.note(line, out) for line in self.process.stdout], daemon=True)
        reader.start()
        try:
            self.process.stdin.write((text or "").encode())
            self.process.stdin.close()
        except OSError:
            pass
        try:
            code = self.process.wait(LIMIT)
        except subprocess.TimeoutExpired:
            self.kill()
            raise Trouble("This took too long and was stopped") from None
        reader.join(5)
        self.process.stdout.close()
        if self.stopped:
            raise Trouble("Stopped")
        return code

    def note(self, line, out):
        line = line.decode("utf-8", "replace").strip()
        if line.startswith("pid:") and line[4:].isdigit():
            self.started = line[4:]
        out.append(line)

    def kill(self):
        if self.process and self.process.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], capture_output=True,
                               creationflags=HIDDEN)
                if self.started:    # The hidden Office program, never one the person has open.
                    subprocess.run(["taskkill", "/F", "/PID", self.started], capture_output=True, creationflags=HIDDEN)
            else:
                self.process.kill()

    def stop(self):
        self.stopped = True
        self.kill()


def with_office(job, app, source, target):
    order = json.dumps({"app": app, "source": str(source), "target": str(target)}, ensure_ascii=True)
    job.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT)], order)


def with_libre(job, program, source, target):
    """LibreOffice names the result itself, so it works in a folder of its own."""
    folder = source.parent
    command = [program, f"-env:UserInstallation={(folder / 'profile').as_uri()}", "--headless", "--norestore"]
    if source.suffix == ".pdf":
        command += ["--infilter=writer_pdf_import", "--convert-to", "docx:MS Word 2007 XML"]
    else:
        command += ["--convert-to", "pdf"]
    job.run([*command, "--outdir", str(folder / "out"), str(source)])
    made = folder / "out" / (source.stem + target.suffix)
    if made.is_file():
        made.replace(target)


def text_to_pdf(source, target):
    raw = source.read_bytes()
    try:
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    paper = QPdfWriter(str(target))
    paper.setPageLayout(QPageLayout(QPageSize(QPageSize.Letter), QPageLayout.Portrait, QMarginsF(54, 54, 54, 54)))
    paper.setTitle(target.stem)
    page = QTextDocument()
    page.setDocumentMargin(0)
    letters = QFont()
    letters.setFamilies(["Segoe UI", "Inter", "Noto Sans"])
    letters.setPointSize(11)
    page.setDefaultFont(letters)
    page.setPlainText(text)
    page.documentLayout().setPaintDevice(paper)
    page.setPageSize(QSizeF(paper.pageLayout().paintRectPixels(paper.resolution()).size()))   # Else Qt adds page numbers.
    page.print_(paper)


def write_docx(target, pages):
    """Write paragraphs as a small Word file. @param pages a list of lines for each page."""
    kind = "http://schemas.openxmlformats.org/"
    body = []
    for number, lines in enumerate(pages):
        if number:
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        for line in lines:
            clean = "".join(c for c in line if c in "\t" or ord(c) >= 32)
            body.append(f'<w:p><w:r><w:t xml:space="preserve">{escape(clean)}</w:t></w:r></w:p>')
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        pack.writestr("[Content_Types].xml", f'{head}<Types xmlns="{kind}package/2006/content-types">'
                      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                      '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                      'wordprocessingml.document.main+xml"/></Types>')
        pack.writestr("_rels/.rels", f'{head}<Relationships xmlns="{kind}package/2006/relationships"><Relationship Id="r1" '
                      f'Type="{kind}officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        pack.writestr("word/document.xml", f'{head}<w:document xmlns:w="{kind}wordprocessingml/2006/main"><w:body>'
                      f'{"".join(body)}<w:sectPr/></w:body></w:document>')


def pdf_text(source):
    """@return the lines of every page. Tells when the PDF is locked or holds only pictures."""
    from pypdf import PdfReader
    reader = PdfReader(str(source))
    if reader.is_encrypted and not reader.decrypt(""):
        raise Trouble("This PDF has a password. Open it with Edit PDF and save it without one first.")
    pages = [[" ".join(line.split()) for line in (page.extract_text() or "").splitlines()] for page in reader.pages]
    if not any(line.strip() for page in pages for line in page):
        raise Scan("This PDF holds only pictures of text")
    return pages


def make(path, suffix, work, extra=""):
    """Let work write a file, then put it next to the original under a new name.

    @param work gets the path to write to and returns a note. @return (new file, note).
    """
    with tempfile.TemporaryDirectory(prefix="pacecrest-", ignore_cleanup_errors=True) as folder:
        made = Path(folder) / f"{path.stem}{suffix}"
        note = work(made)
        return deliver(made, path, suffix, extra), note


def deliver(made, path, suffix, extra=""):
    """Copy a finished file next to the original. @return its new place."""
    try:
        target = free_name(path.parent, path.stem + extra, suffix)
        part = target.with_name(target.name + ".part")
        shutil.copyfile(made, part)
        part.rename(target)
        return target
    except OSError:
        raise Trouble("The result could not be saved next to the original") from None


def carry_out(kind, paths, job):
    """Do one job. @param kind convert, scan, small or pictures. Only pictures takes several files at once."""
    path = Path(paths[0])
    if kind == "scan":
        return make(path, ".pdf", lambda target: searchable(path, target, job), " (searchable)")
    if kind == "small":
        return make(path, ".pdf", lambda target: smaller(path, target, job), " (smaller)")
    if kind == "pictures":
        return make(path, ".pdf", lambda target: pictures(paths, target))
    return convert(path, job)


def convert(path, job=None):
    """Convert one file. @return (new file, note about its quality or "")."""
    path, job = Path(path), job or Job()
    back = path.suffix.lower() in PDF
    pages = None
    if back:
        try:
            pages = pdf_text(path)
        except Scan:
            return make(path, ".docx", lambda target: write_docx(target, scan_words(path, job))
                        or "Read from a scan, so check the words")
        except Trouble:
            raise
        except Exception:       # A damaged file can fail anywhere in the reader.
            raise Trouble("This PDF could not be read") from None
    suffix, note = ".docx" if back else ".pdf", ""
    app, libre = office_app(path), libre_office()
    plain = path.suffix.lower() == ".txt"
    if not (app or libre or back or plain):
        raise Trouble("This needs Microsoft Office or the free LibreOffice")
    with tempfile.TemporaryDirectory(prefix="pacecrest-", ignore_cleanup_errors=True) as folder:
        source, made = Path(folder) / f"document{path.suffix.lower()}", Path(folder) / f"result{suffix}"
        shutil.copyfile(path, source)       # The original is only ever read.
        trouble = None
        for go in ([lambda: with_office(job, app, source, made)] if app else []) + (
                [lambda: with_libre(job, libre, source, made)] if libre else []):
            try:
                go()
            except Trouble as error:
                if job.stopped:
                    raise
                trouble = error
            if made.is_file() and made.stat().st_size:
                break
        else:
            if back:
                write_docx(made, pages)
                note = "Text only. Install Word or LibreOffice to keep the layout."
            elif plain:
                text_to_pdf(source, made)
            else:
                raise trouble or Trouble("This file could not be converted. It may be damaged or have a password.")
        target = deliver(made, path, suffix)
    return target, note


class Converter(QObject):
    """Works through files one by one in the background and remembers the results."""
    changed = Signal()                  # progress or the list of results
    finished = Signal(str, str)         # new file, note
    failed = Signal(str)
    step = Signal(object, object, str)

    def __init__(self, path=None, protect=None, parent=None):
        super().__init__(parent)
        self.path, self.protect = path, protect
        self.waiting, self.done, self.total = [], 0, 0
        self.job = None
        self.recent = []
        self.step.connect(self.next)
        if path and path.exists():
            try:
                self.recent = [str(row) for row in json.loads(protect(path.read_bytes(), True))][:KEPT]
            except (OSError, ValueError, TypeError):
                pass

    @property
    def busy(self):
        return self.job is not None

    def add(self, paths, kind="convert"):
        """@param kind see carry_out()."""
        paths = [str(path) for path in paths]
        jobs = [(kind, paths)] if kind == "pictures" else [(kind, [path]) for path in paths]
        self.waiting += jobs
        self.total += len(jobs)
        if not self.busy:
            self.start()
        self.changed.emit()

    def start(self):
        if not self.waiting:
            self.job, self.done, self.total = None, 0, 0
            return
        self.job = Job()
        (kind, paths), job = self.waiting.pop(0), self.job

        def run():
            try:
                (made, note), trouble = carry_out(kind, paths, job), ""
            except Trouble as error:
                made, note, trouble = None, "", str(error)
            except Exception:
                made, note, trouble = None, "", "This file could not be used"
            try:
                self.step.emit(made, note, f"{Path(paths[0]).name}: {trouble}" if trouble and not job.stopped else "")
            except RuntimeError:
                pass                    # Pacecrest is closing.
        threading.Thread(target=run, daemon=True).start()

    def next(self, made, note, trouble):
        self.done += 1
        if made:
            self.remember(made)
            self.finished.emit(str(made), note)
        if trouble:
            self.failed.emit(trouble)
        self.start()
        self.changed.emit()

    def stop(self):
        """Stop the running file and forget the waiting ones."""
        self.waiting.clear()
        if self.job:
            self.job.stop()

    def remember(self, path):
        self.recent = [str(path), *(row for row in self.recent if row != str(path))][:KEPT]
        self.save()

    def forget(self):
        """Empty the list. The files stay where they are."""
        self.recent = []
        self.save()

    def save(self):
        self.changed.emit()
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            raw, out = self.protect(json.dumps(self.recent).encode()), QSaveFile(str(self.path))
            if out.open(QIODevice.WriteOnly) and out.write(raw) == len(raw):
                out.commit()
        except OSError:
            pass                        # Only the list is lost, never a file.

"""Bounded literal document matching, never execute or export document content."""
import io
import multiprocessing
import re
import time
import threading
import zipfile
from xml.etree import ElementTree as ET

FORMATS = frozenset((".pdf", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"))
MAX_FILE = 2 * 1024 * 1024
MAX_XML = 2 * 1024 * 1024
MAX_MEMBERS = 512
MAX_TEXT = 256 * 1024
MAX_PAGES = 16
WORKERS = threading.BoundedSemaphore(8)
STATUSES = ("complete", "partial", "no_text", "password", "parse_error",
            "unsupported", "size_limit", "timeout", "cancelled", "worker_error")


class Outcome(tuple):
    """Compatible (hit, partial) result with a non-sensitive reason code."""
    def __new__(cls, hit, partial, status):
        obj = super().__new__(cls, (bool(hit), bool(partial)))
        obj.status = status
        return obj


WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DRAW = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
ODF = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def text_of_xml(data):
    # Reject DTD/entities before XML parsing, including UTF-16/32 tricks.
    # OOXML/ODF search deliberately supports UTF-8 only.
    raw = data.decode("utf-8-sig", errors="strict")
    if "\0" in raw or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", raw, re.I):
        raise ValueError("Unsafe XML")
    return ET.fromstring(raw)


def office(data, suffix):
    """Only fixed archive members; no extraction to disk, external relationships,
    formulas, embedded objects, macros, rendering or external XML entities."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_MEMBERS or len({e.filename for e in entries}) != len(entries):
            raise ValueError("Archive limit or duplicate entry")
        patterns = {
            ".docx": r"word/document\.xml",
            ".pptx": r"ppt/slides/slide[0-9]+\.xml",
            ".xlsx": r"xl/(?:sharedStrings\.xml|worksheets/sheet[0-9]+\.xml)",
            ".odt": r"content\.xml", ".ods": r"content\.xml", ".odp": r"content\.xml",
        }
        members = [e for e in entries if re.fullmatch(patterns[suffix], e.filename)]
        if not members:
            raise ValueError("Missing supported document content")
        # Resolve only stored text from actual cells, not orphan shared strings.
        members.sort(key=lambda e: (e.filename != "xl/sharedStrings.xml", e.filename))
        shared = []
        total, count, parts = 0, 0, []
        partial = False
        for entry in members:
            if entry.flag_bits & 1:
                raise PermissionError("Encrypted archive member")
            if entry.file_size > MAX_XML - total:
                partial = True
                continue
            with archive.open(entry) as source:
                b = source.read(MAX_XML - total + 1)
            total += len(b)
            if total > MAX_XML:
                partial = True
                break
            root = text_of_xml(b)
            if suffix == ".docx":
                values = ("".join(n.text or "" for n in p.iter(WORD+"t")) for p in root.iter(WORD+"p"))
            elif suffix == ".pptx":
                values = ("".join(n.text or "" for n in p.iter(DRAW+"t")) for p in root.iter(DRAW+"p"))
            elif suffix == ".xlsx":
                if entry.filename == "xl/sharedStrings.xml":
                    shared = ["".join(n.text or "" for n in p.iter(SHEET+"t")) for p in root.iter(SHEET+"si")]
                    continue
                cells = []
                for cell in root.iter(SHEET+"c"):
                    kind = cell.get("t", "")
                    value = cell.findtext(SHEET+"v") or ""
                    if kind == "s":
                        if value.isascii() and value.isdecimal() and len(value) <= 8 and int(value) < len(shared):
                            cells.append(shared[int(value)])
                        else:
                            partial = True
                    elif kind == "inlineStr":
                        cells.append("".join(n.text or "" for n in cell.iter(SHEET+"t")))
                    else:
                        cells.append(value)
                values = cells
            else:
                values = ("".join(p.itertext()) for p in root.iter() if p.tag in (ODF+"p", ODF+"h"))
            for value in values:
                if count + len(value) > MAX_TEXT:
                    return " ".join(parts), True
                parts.append(value)
                count += len(value)+1
        return " ".join(parts), partial


def pdf(data):
    # Existing PDFium dependency; only isolated child process calls this.
    import pypdfium2
    doc = pypdfium2.PdfDocument(data)
    parts, count = [], 0
    partial = len(doc) > MAX_PAGES
    try:
        for n in range(min(len(doc), MAX_PAGES)):
            page = doc[n]
            try:
                textpage = page.get_textpage()
                try:
                    length = textpage.count_chars()
                    remaining = MAX_TEXT-count
                    text = textpage.get_text_range(0, min(length, remaining)) if length else ""
                    parts.append(text)
                    count += len(text)
                    if not length or length > remaining or count >= MAX_TEXT:
                        partial = True
                    if count >= MAX_TEXT:
                        break
                finally:
                    textpage.close()
            finally:
                page.close()
        return " ".join(parts), partial
    finally:
        doc.close()


def worker(conn, data, suffix, needle):
    try:
        from services.commands import folded
        text, partial = pdf(data) if suffix == ".pdf" else office(data, suffix)
        status = "no_text" if not text.strip() else "partial" if partial else "complete"
        conn.send_bytes(bytes((int(folded(needle) in folded(text)), int(partial or status == "no_text"), STATUSES.index(status))))
    except Exception as exc:
        status = "password" if isinstance(exc, PermissionError) or getattr(exc, "err_code", None) == 4 else "parse_error"
        conn.send_bytes(bytes((0, 1, STATUSES.index(status))))
    finally:
        conn.close()


def matches(data, suffix, needle, cancelled=lambda: False, timeout=1.0):
    """A spawned worker sees bytes only; bounded response, terminate on timeout.
    This is process isolation, not an OS sandbox or a hard memory limit."""
    if cancelled():
        return Outcome(False, True, "cancelled")
    if suffix not in FORMATS:
        return Outcome(False, True, "unsupported")
    if len(data) > MAX_FILE:
        return Outcome(False, True, "size_limit")
    end = time.monotonic() + max(0, timeout)
    while not cancelled() and time.monotonic() < end:
        if WORKERS.acquire(timeout=min(.05, max(0, end-time.monotonic()))):
            try:
                return _match(data, suffix, needle, cancelled, end)
            finally:
                WORKERS.release()
    return Outcome(False, True, "cancelled" if cancelled() else "timeout")


def _match(data, suffix, needle, cancelled, end):
    read = write = process = None
    try:
        if cancelled() or time.monotonic() >= end:
            return Outcome(False, True, "cancelled" if cancelled() else "timeout")
        ctx = multiprocessing.get_context("spawn")
        read, write = ctx.Pipe(duplex=False)
        process = ctx.Process(target=worker, args=(write, data, suffix, needle), daemon=True)
        process.start()
        write.close()
        while not cancelled() and time.monotonic() < end:
            if read.poll(min(.05, max(0, end-time.monotonic()))):
                result = read.recv_bytes(3)
                if cancelled() or time.monotonic() >= end:
                    break
                if len(result) in (2, 3) and all(x in (0, 1) for x in result[:2]):
                    status = STATUSES[result[2]] if len(result) == 3 and result[2] < len(STATUSES) else "partial" if result[1] else "complete"
                    return Outcome(*result[:2], status)
                return Outcome(False, True, "worker_error")
            if not process.is_alive() and not read.poll(0):
                return Outcome(False, True, "worker_error")
    except (OSError, EOFError, RuntimeError, ValueError):
        return Outcome(False, True, "worker_error")
    finally:
        for conn in (read, write):
            if conn is not None:
                conn.close()
        if process is not None and process.pid is not None:
            if process.is_alive():
                process.terminate()
            process.join(.2)
            if process.is_alive():
                process.kill()
                process.join(.2)
            if not process.is_alive():
                process.close()
    return Outcome(False, True, "cancelled" if cancelled() else "timeout")

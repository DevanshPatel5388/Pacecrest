"""@file keshav_docs.py
@brief Read an attached document on this PC, and pick the parts a question needs.

Every part keeps where it came from (page, slide, sheet cells, lines), so that an answer can
point there and a reference that was never sent can be noticed. No model, no index on disk and no
new package: pypdf is already used by Pacecrest, and Word, Excel and PowerPoint files are zipped
XML. Only the chosen parts ever go to an AI.
"""
import csv
import io
import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from services.guard import HELD
from services.sensitive import classify

BIGGEST = 25 * 1024 ** 2        # bytes of a file that is read
UNPACKED = 40 * 1024 ** 2       # bytes of one part inside a Word, Excel or PowerPoint file
UNPACKED_ALL = 200 * 1024 ** 2  # bytes of all its XML parts together
MOST_TEXT = 1_500_000           # characters kept of one document
MOST_PAGES = 1500
PART = 1200                     # characters of one part, about

TEXT = {".txt", ".md", ".markdown", ".log", ".json", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".toml", ".py", ".js",
        ".ts", ".tsx", ".jsx", ".c", ".h", ".cpp", ".hpp", ".cs", ".java", ".kt", ".go", ".rs", ".rb", ".php",
        ".swift", ".sql", ".sh", ".ps1", ".bat", ".cmd", ".html", ".css", ".tex", ".srt"}
KINDS = TEXT | {".csv", ".tsv", ".pdf", ".docx", ".xlsx", ".pptx"}

WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SLIDE = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
DRAW = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


class Unreadable(Exception):
    """Why a file cannot be used, in words for the person."""


@dataclass(frozen=True)
class Part:
    ref: str            # "p.3", "slide 2", "Budget!A1:D40", "lines 1-40"
    text: str
    number: int = 0     # page or slide, for "the last three slides"


@dataclass(frozen=True)
class Document:
    name: str
    kind: str           # "page", "slide", "sheet", "line" or "section"
    parts: tuple
    left_out: int = 0   # parts that held a password or key and were dropped
    cut: bool = False   # the file was longer than what is kept


def split(text, ref, number=0):
    """@return one part, or several when the text is long, cut at line ends where possible."""
    text = text.strip()
    found = []
    while len(text) > PART * 1.5:
        at = text.rfind("\n", PART // 2, PART)
        at = at if at > 0 else text.rfind(" ", PART // 2, PART)
        at = at if at > 0 else PART
        found.append(Part(ref, text[:at], number))
        text = text[at:].strip()
    if text:
        found.append(Part(ref, text, number))
    return found


def by_lines(text, label="lines"):
    """@return parts that know their first and last line."""
    lines, found, start, size = text.split("\n"), [], 0, 0
    for at, line in enumerate(lines):
        size += len(line) + 1
        if size >= PART or at == len(lines) - 1:
            block = "\n".join(lines[start:at + 1]).strip("\n")
            if block.strip():
                found.append(Part(f"{label} {start + 1}-{at + 1}", block[:PART * 2], start + 1))
            start, size = at + 1, 0
    return found


def decode(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    if b"\x00" in data[:4096]:
        raise Unreadable("This file is not text")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def tree(pack, name):
    """@return the parsed XML of one member, refusing large members and document type tricks."""
    info = pack.getinfo(name)
    if info.file_size > UNPACKED:
        raise Unreadable("This document is too large to read")
    data = pack.read(info)
    if b"<!DOCTYPE" in data:
        raise Unreadable("This document has an unexpected form")
    return ElementTree.fromstring(data)


def related(pack, owner):
    """@return id -> member name, for the relationships of a member."""
    folder, _, name = owner.rpartition("/")
    found = {}
    for row in tree(pack, f"{folder}/_rels/{name}.rels"):
        target = row.get("Target", "")
        target = target.lstrip("/") if target.startswith("/") else f"{folder}/{target}"
        while "/../" in target:
            target = re.sub(r"[^/]+/\.\./", "", target, count=1)
        found[row.get("Id")] = target
    return found


def word(pack):
    """Parts under their headings. Word files have no fixed pages, so none are claimed."""
    parts, heading, block = [], "start", []

    def close():
        if block:
            parts.extend(split("\n".join(block), f"\u00a7 {heading}"))
            block.clear()
    body = tree(pack, "word/document.xml").find(WORD + "body")
    for node in list(body if body is not None else []):
        if node.tag == WORD + "tbl":
            for row in node.iter(WORD + "tr"):
                cells = ["".join(t.text or "" for t in cell.iter(WORD + "t")) for cell in row.iter(WORD + "tc")]
                block.append(" | ".join(cells))
            continue
        text = "".join(t.text or "" for t in node.iter(WORD + "t")).strip()
        style = node.find(f"{WORD}pPr/{WORD}pStyle")
        if text and style is not None and re.match(r"(?:heading|title)", style.get(WORD + "val", ""), re.I):
            close()
            heading = text[:60]
        if text:
            block.append(text)
    close()
    return parts


def slides(pack, cancelled):
    """Slides in the order they are shown, which is not the order of their file names."""
    links = related(pack, "ppt/presentation.xml")
    order = [row.get(LINK + "id") for row in tree(pack, "ppt/presentation.xml").iter(SLIDE + "sldId")]
    parts = []
    for number, ident in enumerate(order[:MOST_PAGES], 1):
        if cancelled():
            break
        lines = ["".join(t.text or "" for t in paragraph.iter(DRAW + "t"))
                 for paragraph in tree(pack, links[ident]).iter(DRAW + "p")]
        text = "\n".join(line for line in lines if line.strip())
        parts.extend(split(text or "(no text on this slide)", f"slide {number}", number))
    return parts


def cells(pack, cancelled):
    """Rows of every sheet with their cell addresses. Stored values are read, formulas are not run."""
    shared = []
    if "xl/sharedStrings.xml" in pack.namelist():
        shared = ["".join(t.text or "" for t in item.iter(SHEET + "t"))
                  for item in tree(pack, "xl/sharedStrings.xml").iter(SHEET + "si")]
    links = related(pack, "xl/workbook.xml")
    parts, size = [], 0
    for sheet in tree(pack, "xl/workbook.xml").iter(SHEET + "sheet"):
        if cancelled() or size > MOST_TEXT:
            break
        name, block, first, last = sheet.get("name", "Sheet"), [], "", ""

        def close():
            if block:
                parts.append(Part(f"{name}!{first}:{last}", "\n".join(block), len(parts) + 1))
                block.clear()
        for row in tree(pack, links[sheet.get(LINK + "id")]).iter(SHEET + "row"):
            if cancelled() or size > MOST_TEXT:
                break
            values = []
            for cell in row.iter(SHEET + "c"):
                kind, value = cell.get("t", ""), cell.findtext(SHEET + "v") or ""
                if kind == "s" and value.isdigit() and int(value) < len(shared):
                    value = shared[int(value)]
                elif kind == "inlineStr":
                    value = "".join(t.text or "" for t in cell.iter(SHEET + "t"))
                if value:
                    values.append((cell.get("r", ""), value))
            if not values:
                continue
            line = "; ".join(f"{address}={value}" for address, value in values)[:PART]
            if not block:
                first = values[0][0]
            block.append(line)
            last, size = values[-1][0], size + len(line)
            if sum(map(len, block)) >= PART:
                close()
        close()
    return parts


def table(text, mark):
    """CSV rows with the header repeated, so that every part can be read alone."""
    rows = list(csv.reader(io.StringIO(text), delimiter=mark))
    if not rows:
        return []
    header = " | ".join(rows[0])
    parts, block, start = [], [], 2
    for number, row in enumerate(rows[1:], 2):
        block.append(" | ".join(row))
        if sum(map(len, block)) >= PART or number == len(rows):
            parts.append(Part(f"rows {start}-{number}", (header + "\n" + "\n".join(block))[:PART * 2], start))
            block, start = [], number + 1
    return parts or [Part("row 1", header, 1)]


def pages(path, cancelled):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            raise Unreadable("This PDF needs a password")
        parts = []
        for number, page in enumerate(reader.pages, 1):
            if cancelled() or number > MOST_PAGES or sum(len(p.text) for p in parts) > MOST_TEXT:
                break
            parts.extend(split(page.extract_text() or "", f"p.{number}", number))
    except (PyPdfError, ValueError, KeyError, TypeError) as error:
        raise Unreadable("This PDF could not be read") from error
    if not parts:
        raise Unreadable("This PDF holds no text. It may be a scan: use Documents to read scans first.")
    return parts


def load(path, cancelled=lambda: False):
    """@return the Document of a file. @throws Unreadable with words for the person."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in KINDS:
        raise Unreadable(f"{suffix or 'This kind of'} files cannot be read yet")
    try:
        if not path.is_file():
            raise Unreadable("The file is no longer there")
        if path.stat().st_size > BIGGEST:
            raise Unreadable(f"The file is larger than {BIGGEST // 1024 ** 2} MB")
        if suffix == ".pdf":
            kind, parts = "page", pages(path, cancelled)
        elif suffix in (".docx", ".pptx", ".xlsx"):
            with zipfile.ZipFile(path) as pack:
                if sum(one.file_size for one in pack.infolist() if one.filename.endswith((".xml", ".rels"))) \
                        > UNPACKED_ALL:
                    raise Unreadable("This document is too large to read")
                kind, parts = (("section", word(pack)) if suffix == ".docx" else
                               ("slide", slides(pack, cancelled)) if suffix == ".pptx" else
                               ("sheet", cells(pack, cancelled)))
        elif suffix in (".csv", ".tsv"):
            kind, parts = "line", table(decode(path.read_bytes()), "\t" if suffix == ".tsv" else ",")
        else:
            kind, parts = "line", by_lines(decode(path.read_bytes()))
    except Unreadable:
        raise
    except (OSError, zipfile.BadZipFile, ElementTree.ParseError, KeyError, ValueError, csv.Error,
            RecursionError) as error:
        raise Unreadable("The file is damaged or cannot be opened") from error
    if not parts:
        raise Unreadable("There is no text in this file")
    kept, size, left_out, cut = [], 0, 0, False
    for part in parts:
        if classify(part.text) in HELD:
            left_out += 1
        elif size + len(part.text) > MOST_TEXT:
            cut = True
        else:
            kept.append(part)
            size += len(part.text)
    if not kept:
        raise Unreadable("Everything readable in this file looks like passwords or keys, so it was not attached")
    return Document(path.name, kind, tuple(kept), left_out, cut)


# Choosing what to send

def words(text):
    """@return lower-case words. Scripts without spaces are cut into pairs of characters."""
    found = []
    for run in re.findall(r"[^\W_]+", text.casefold()):
        if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0e00-\u0e7f]", run):
            found += [run[i:i + 2] for i in range(max(1, len(run) - 1))]
        else:
            found.append(run)
    return found


NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
UNIT = r"(pages?|slides?)"


def named(document, question):
    """@return the parts the question asks for by number, such as "the last three slides"."""
    if document.kind not in ("page", "slide"):
        return []
    numbers = sorted({p.number for p in document.parts})
    asked = question.casefold()
    wanted = set()
    for which, count, unit in re.findall(r"\b(first|last)(?: (\d+|" + "|".join(NUMBERS) + r"))? " + UNIT, asked):
        if unit.startswith(document.kind):
            many = NUMBERS.get(count) or int(count or 1)
            wanted |= set(numbers[:many] if which == "first" else numbers[-many:])
    for unit, low, high in re.findall(r"\b" + UNIT + r" (\d+)(?:\s*(?:-|\u2013|to)\s*(\d+))?", asked):
        if unit.startswith(document.kind):
            wanted |= {n for n in numbers if int(low) <= n <= int(high or low)}
    return [p for p in document.parts if p.number in wanted]


def search_terms(text):
    """Expand index terms without altering the evidence or converting months into fixed days."""
    equivalents = {"deadline": "due", "cost": "price", "fee": "price", "expires": "expiry",
                   "cancel": "cancellation", "quit": "resign", "resignation": "resign",
                   "pay": "salary", "wages": "salary", "reimburse": "refund",
                   "laptop": "notebook", "arrive": "delivery", "deliveries": "delivery",
                   "delivered": "delivery", "inspect": "inspection", "checked": "inspection",
                   "check": "inspection", "leave": "notice", "notify": "notice",
                   "thirty": "30", "sixty": "60", "ninety": "90"}
    tokens = words(text)
    # Temporal intent and recurring calendar expressions share an index feature.
    if re.search(r"\b(?:when|how often|which days?|frequency|schedule|every|daily|weekly|monthly|annually|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b", text, re.I):
        yield "@schedule"
    for term in tokens:
        if term in {"deliver", "delivers", "delivering", "arrival", "arrives", "arrived"}:
            yield "delivery"
        if term in {"validation", "validate", "validated", "inspection", "verify", "verified", "checks"}:
            yield "inspection"
        yield term
        if term in equivalents:
            yield equivalents[term]
        elif len(term) > 4 and term.endswith("s") and not term.endswith("ss"):
            yield term[:-1]


def ranked(parts, question):
    """@return parts with their BM25 weight for the question."""
    terms = set(search_terms(question))
    counts = [Counter(search_terms(p.ref + " " + p.text)) for p in parts]
    average = sum(sum(c.values()) for c in counts) / max(1, len(counts))
    seen = Counter(term for c in counts for term in terms if term in c)
    found = []
    for part, count in zip(parts, counts):
        length = sum(count.values())
        score = sum(math.log(1 + (len(parts) - seen[t] + .5) / (seen[t] + .5)) * count[t] * 2.2
                    / (count[t] + 1.2 * (.25 + .75 * length / max(1, average))) for t in terms if t in count)
        found.append((score, part))
    return found


def choose(document, question, room):
    """@param room characters that may go along. @return (parts in reading order, how they were chosen)."""
    asked = named(document, question)
    pool = asked or list(document.parts)
    if sum(len(p.text) for p in pool) <= room:
        return pool, "asked" if asked else "all"
    scores = ranked(pool, question)
    picked, size = set(), 0
    if max(score for score, _ in scores) > 0 and not re.search(
            r"\b(?:summar\w*|overview|whole|entire|all of|main points|key points|outline)\b", question, re.I):
        order = [i for i, (score, _) in sorted(enumerate(scores), key=lambda pair: -pair[1][0]) if score > 0]
        how = "matching"
    else:                           # Nothing to search for, or the whole is wanted: spread over the file.
        keep = max(1, room // (PART + 100))
        order = [round(i * (len(pool) - 1) / max(1, keep - 1)) for i in range(keep)]
        order, how = list(dict.fromkeys(order)), "spread"
    for at in order:
        if size + len(pool[at].text) <= room:
            picked.add(at)
            size += len(pool[at].text)
    return [pool[i] for i in sorted(picked)], how


def render(document, parts, how):
    """@return the text that goes to the AI, and the references it may use."""
    about = {"all": "the whole document", "asked": "the parts asked for",
             "matching": "only the parts that match the question",
             "spread": "a sample spread over the document, not all of it"}[how]
    head = f"File: {document.name}. Sent: {about} ({len(parts)} of {len(document.parts)} parts)."
    if document.left_out:
        head += f" {document.left_out} parts with secrets were removed."
    body = "\n\n".join(f"[{p.ref}]\n{p.text}" for p in parts)
    return f"{head}\n\n{body}", {p.ref for p in parts}


CITE = ("Cite where facts come from with the marks in square brackets exactly as given, such as {example}. "
        "Never cite a mark that is not in the material. If the material does not answer, say so.")


def unsupported_references(answer, sent):
    """@return references in an answer that look like ours but were never sent."""
    shape = r"(?:p\.\s?\d+|slide \d+|lines \d+-\d+|rows \d+-\d+|\u00a7 [^\]\n]{1,60}|[^\[\]\n!]{1,40}![A-Z]+\d+:[A-Z]+\d+)"
    shape = r"(?:D\d+ · )?" + shape
    found = []
    for ref in re.findall(r"\[(" + shape + r")\]", answer):
        if ref.replace("p. ", "p.") not in sent and ref not in found:
            found.append(ref)
    return found


def evidence_notes(answer, evidence):
    """Conservative citation diagnostics. Never infer entailment from lexical overlap."""
    notes = []
    cited = False
    number = re.compile(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?(?!\w)")
    for line in answer.splitlines():
        refs = [r.replace("p. ", "p.") for r in re.findall(r"\[([^\]\n]{1,100})\]", line)]
        valid = [r for r in refs if r in evidence]
        if not valid:
            continue
        cited = True
        if any(len(evidence[r]) > 1 for r in valid):
            notes.append("Ambiguous citation · check the source file")
            continue
        available = set().union(*(evidence[r][0] for r in valid))
        claims = number.findall(re.sub(r"\[[^\]]+\]", "", line))
        if any(n.replace(",", "") not in available for n in claims):
            notes.append("Check figures · some values aren't literal in the cited excerpts")
    if not cited:
        notes.append("No citation to the shared excerpts · verify the answer")
    return list(dict.fromkeys(notes))


def index_figures(index, parts):
    """Retain numerical tokens only for this turn, grouped by document and reference."""
    local = {}
    for part in parts:
        values = re.findall(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?(?!\w)", part.text)
        local.setdefault(part.ref, set()).update(v.replace(",", "") for v in values)
    for ref, values in local.items():
        index.setdefault(ref, []).append(values)

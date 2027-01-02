"""@file benchmark_keshav.py
@brief Time and memory of Keshav's own work, without a model or a microphone.

    python tools/benchmark_keshav.py [report.md]

Numbers belong to the PC they were measured on. Model, speech and capture times are measured by
eval_keshav_models.py and check_keshav.py.
"""
import gc
import os
import platform
import statistics
import sys
import tempfile
import time
import tracemalloc
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.platform != "win32":          # Windows has no fonts without a real screen platform.
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from services import keshav_docs as docs
from services.keshav import Sentences
from services.keshav_actions import read_plan
from services.keshav_route import route

rows = []


def timed(name, work, times=200):
    taken = []
    for _ in range(times):
        start = time.perf_counter()
        work()
        taken.append((time.perf_counter() - start) * 1000)
    taken.sort()
    rows.append((name, statistics.median(taken), taken[int(len(taken) * .95) - 1], times))


def main():
    timed("Route one question", lambda: route("Why is the backup link on my network slow today?"), 2000)
    answer = "Here is a long answer. It has sentences, `code` and lists.\n" * 60
    timed("Cut a 3,000 character answer into speech", lambda: list(Sentences().feed(answer, True)))
    timed("Read a suggested step", lambda: read_plan(
        'Ok.\n\x60\x60\x60pacecrest\n{"steps":[{"tool":"open_app","query":"paint"}]}\n\x60\x60\x60'), 2000)
    with tempfile.TemporaryDirectory() as folder:
        text = Path(folder) / "big.txt"
        text.write_text("\n".join(f"line {n}: the router forwards packet {n * 7}" for n in range(20000)))
        timed(f"Load a {text.stat().st_size // 1024} KB text file", lambda: docs.load(text), 10)
        document = docs.load(text)
        timed(f"Choose from {len(document.parts)} parts", lambda: docs.choose(document, "packet 7000", 24000), 20)
        pdf = Path(folder) / "pages.pdf"
        from PySide6.QtGui import QPainter, QPdfWriter
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        writer = QPdfWriter(str(pdf))
        painter = QPainter(writer)
        for page in range(100):
            if page:
                writer.newPage()
            for line in range(30):
                painter.drawText(400, 400 + line * 300, f"Page {page} line {line} about switching and routing")
        painter.end()
        timed("Load a 100 page PDF", lambda: docs.load(pdf), 3)
        sheet = Path(folder) / "rows.xlsx"
        ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        link = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        with zipfile.ZipFile(sheet, "w") as pack:
            pack.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}" xmlns:r="{link}"><sheets>'
                                             '<sheet name="S" r:id="a"/></sheets></workbook>')
            pack.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/'
                          'package/2006/relationships"><Relationship Id="a" Target="worksheets/s.xml"/></Relationships>')
            pack.writestr("xl/worksheets/s.xml", f'<worksheet xmlns="{ns}"><sheetData>' + "".join(
                f'<row><c r="A{n}"><v>{n}</v></c><c r="B{n}"><v>{n * 3}</v></c></row>' for n in range(1, 20001))
                + "</sheetData></worksheet>")
        timed("Load a 20,000 row sheet", lambda: docs.load(sheet), 5)
        gc.collect()
        tracemalloc.start()
        held = docs.load(text)
        size = tracemalloc.get_traced_memory()[0]
        del held
        for _ in range(20):
            docs.load(text)
        gc.collect()
        after = tracemalloc.get_traced_memory()[0]
        tracemalloc.stop()
        memory = (size / 1024 ** 2, after / 1024 ** 2)
    out = [f"# Keshav benchmarks\n\n{platform.platform()}, Python {platform.python_version()}, "
           f"{os.cpu_count()} processors. No model, microphone or screen.\n",
           "| Work | Median ms | 95th percentile ms | Runs |", "|---|---|---|---|"]
    out += [f"| {name} | {median:.2f} | {high:.2f} | {runs} |" for name, median, high, runs in rows]
    out.append(f"\nPython memory for one loaded text document: {memory[0]:.1f} MB. Still held after loading it "
               f"20 more times and letting go: {memory[1]:.2f} MB.")
    text = "\n".join(out) + "\n"
    print(text)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

"""Frozen transfer corpus, literal top-1 retrieval; misses are not suppressed."""
import argparse
import csv
import sys
import tempfile
from datetime import datetime
from pathlib import Path

here = Path(__file__).resolve().parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--source", type=Path, default=here.parent)
args = p.parse_args()
sys.path.insert(0, str(args.source.resolve()))
from services import commands, intents

fixed = datetime(2027, 1, 2, 14)
rows = list(csv.reader((here / "voice_eval/heldout.tsv").read_text().splitlines()[1:], delimiter="\t"))
counts = dict(action=0, strict=0, negative=0, rejected=0)
for text, action, target, kind, ext, scope, date, content, ref in rows:
    i = intents.parse(text, fixed)
    if action == "~":
        counts["negative"] += 1
        counts["rejected"] += i is None
        match = strict = i is None
    else:
        match = i is not None and i.action == action
        strict = (match and i.target == target and (not kind or i.kind == kind)
                  and (not ext or ext in i.criteria.extensions)
                  and (not scope or i.criteria.scope == scope)
                  and (not date or i.criteria.date_label == date)
                  and (not content or i.criteria.content == content)
                  and (not ref or i.reference == int(ref)))
    counts["action"] += bool(match)
    counts["strict"] += bool(strict)
    if not strict:
        print("intent miss", repr(text), "=>", i)
print("intent", len(rows), counts)
# Distinct synthetic names; no files or text from a user's machine.
pairs = [
    ("bearing fatigue", "fatigue-bearing-analysis.pdf"),
    ("café menu", "cafe-menu.docx"),
    ("rail alignment", "alignment_rail.xlsx"),
    ("acounting ledger", "accounting-ledger.csv"),
    ("invoice 425", "425-invoice-final.pdf"),
    ("測量", "測量図.pdf"),
    ("hydraulic pressure", "pressure-hydraulic.md"),
    ("reception layout", "Reception Layout.pptx"),
    ("solar module", "solar-module.odt"),
    ("façade detail", "facade_detail.pdf"),
    ("oxygen purity", "oxygen-purity.xlsx"),
    ("circuit board", "board-circuit.pdf"),
    ("permitt", "permit.docx"),
    ("delivery manifest", "manifest delivery.csv"),
    ("budget 204", "204 budget.xlsx"),
    ("school acoustics", "acoustics_school.pdf"),
    ("résumé", "resume.pdf"),
    ("training itinerary", "training-itinerary.docx"),
    ("valve sizing", "sizing-valve.ods"),
    ("warehouse plan", "warehouse-plan.png"),
    ("tax reconciliation", "reconciliation-tax.xlsx"),
    ("river monitoring", "monitoring-river.csv"),
    ("gasket spec", "gasket-spec.pdf"),
    ("ethics memo", "memo ethics.docx"),
    ("phase 14", "phase-14.md"),
    ("meeting minutes", "Minutes Meeting.docx"),
    ("router topology", "topology-router.png"),
    ("pump curve", "curve-pump.pdf"),
    ("inventory count", "count-inventory.xlsx"),
    ("unit 302", "302-unit.pdf"),
    ("Córdoba", "Cordoba.odt"),
    ("network diagram", "diagram-network.jpg"),
]
with tempfile.TemporaryDirectory(dir=Path.home() if sys.platform == "win32" else None) as d:
    root = Path(d).resolve()
    for sub in ("Projects", "Archived", "Finance"):
        (root / sub).mkdir()
    for n, (query, name) in enumerate(pairs):
        (root / ("Projects", "Finance")[n%2] / name).touch()
        # A plausible but weaker distractor.
        (root / "Archived" / (query.split()[0]+" draft "+str(n)+".pdf")).touch()
    hits = 0
    for query, expected in pairs:
        f = commands.search(intents.Intent("find", query, "file"), [root])
        ok = bool(f.matches and f.matches[0].path.name == expected)
        hits += ok
        if not ok:
            print("entity miss", query, "=>", f.matches[0].path.name if f.matches else None, "expected", expected)
    print("entity top1", hits, len(pairs))

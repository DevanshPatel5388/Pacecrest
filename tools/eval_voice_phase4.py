"""Small post-implementation transfer check. Misses are reported, never silently dropped."""
from datetime import datetime
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services import commands, intents


def main():
    fixed = datetime(2027, 1, 2, 14)
    cases = [
        ("Could you find my assignment spreadsheet I edited yesterday?", "find", "assignment", ".xlsx", "Modified yesterday"),
        ("Look up the newest presentation in Documents", "find", "", ".pptx", "documents"),
        ("Show me PDFs mentioning VTR-874", "find", "", ".pdf", "vtr-874"),
        ("Locate a directory named Atelier", "find", "atelier", "", ""),
        ("Where are my photos from last month?", "find", "", ".jpg", "Modified last month"),
        ("Pull up the fourth result", "reference", "", "", 4),
        ("Reveal its containing folder", "reference", "", "", "parent"),
        ("Switch to Épure", "switch", "épure", "", "app"),
        ("List the slides I revised this morning", "find", "", ".pptx", "Modified this morning"),
        ("I need my largest videos", "find", "", ".mp4", "largest"),
        ("Can you retrieve the invoice PDF I saved last week?", "find", "invoice", ".pdf", "Modified last week"),
        ("Show files created this month", "find", "", "", "Created this month"),
        ("Tell me how to open a project", None, "", "", ""),
        ("Suppose I launched the application", None, "", "", ""),
        ("‘Open the payroll folder’", None, "", "", ""),
        ("What would happen if I deleted the file?", None, "", "", ""),
    ]
    hits = 0
    for text, action, target, ext, constraint in cases:
        i = intents.parse(text, fixed)
        ok = action is None and i is None
        if i:
            c = i.criteria
            ok = (i.action == action and target == i.target and (not ext or ext in c.extensions)
                  and (not constraint or constraint in (c.date_label, c.scope, c.content, c.order,
                                                        i.kind, i.reference, *i.steps)))
        if not ok:
            print("miss", text)
        hits += bool(ok)
    print("interpretation", hits, len(cases))
    pairs = [("beam load", "load_beam_final.xlsx"), ("facade", "façade.docx"),
             ("工程", "工程図.pdf"), ("acoustcs", "acoustics.pdf"),
             ("résumé", "résumé.pdf"), ("timesheet", "timesheet.csv"),
             ("map 17", "17-site-map.pdf"), ("unit", "unit.md")]
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        for _, name in pairs:
            (root / name).touch()
        for name in ("unit repairs.md", "timesheet backup.csv", "beam.pdf", "map 18.pdf"):
            (root / name).touch()
        hits = 0
        for query, expected in pairs:
            found = commands.search(intents.Intent("find", query, "file"), [root])
            if found.matches and found.matches[0].path.name == expected:
                hits += 1
            else:
                print("miss", query)
        print("retrieval", hits, len(pairs))


if __name__ == "__main__":
    main()

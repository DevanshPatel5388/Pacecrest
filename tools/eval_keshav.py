"""@file eval_keshav.py
@brief Score the parts of Keshav that do not need a model.

    python tools/eval_keshav.py [--show]

Models are not involved: how well an AI answers, sees or proposes steps is measured by
tools/eval_keshav_models.py with a real model. Failures are listed, never hidden.
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services import keshav_docs as docs
from services.keshav_route import route
from tools.keshav_eval import dev, heldout


def routing(cases):
    """@return (right, total, failures, questions wrongly taken from the AI)."""
    failures, swallowed = [], 0
    for text, wanted, options in cases:
        got = route(text, history="h" in options, attached="a" in options, results=4 if "r" in options else 0).kind
        if got != wanted:
            failures.append((text, wanted, got))
            swallowed += wanted == "answer"
    return len(cases) - len(failures), len(cases), failures, swallowed


def retrieval(cases, room=2500):
    right, failures = 0, []
    with tempfile.TemporaryDirectory() as folder:
        for number, (text, question, needle) in enumerate(cases):
            path = Path(folder) / f"{number}.txt"
            path.write_text(text, encoding="utf-8")
            parts, how = docs.choose(docs.load(path), question, room)
            if any(needle in part.text for part in parts):
                right += 1
            else:
                failures.append((question, needle, how))
    return right, len(cases), failures


def main():
    show = "--show" in sys.argv
    for name, cases in (("development", dev.ROUTING), ("held-out", heldout.ROUTING)):
        right, total, failures, swallowed = routing(cases)
        questions = sum(case[1] == "answer" for case in cases)
        print(f"routing, {name}: {right}/{total} ({right / total:.0%}); "
              f"questions kept from the AI by mistake: {swallowed}/{questions}")
        for kind in ("answer", "screen", "files", "stop", "reset", "remember", "pick"):
            of = [case for case in cases if case[1] == kind]
            bad = sum(failure[1] == kind for failure in failures)
            if of:
                print(f"    {kind:9} {len(of) - bad}/{len(of)}")
        if show:
            for text, wanted, got in failures:
                print(f"      wanted {wanted}, got {got}: {text!r}")
    right, total, failures = retrieval(heldout.RETRIEVAL)
    print(f"retrieval, held-out: {right}/{total} ({right / total:.0%}) with 2500 characters of room")
    if show:
        for question, needle, how in failures:
            print(f"      missed {needle!r} ({how}): {question}")


if __name__ == "__main__":
    main()

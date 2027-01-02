"""@file show_reports.py
@brief Show the Keshav reports as notes on the build, so that they can be read without downloading.

    python tools/show_reports.py <folder>

GitHub shows at most ten notes of one step, so long reports are cut off; the artifact holds all.
"""
import sys
from pathlib import Path

PIECE, MOST = 3800, 10          # GitHub cuts a note at about 4,000 characters


def pieces(folder):
    """@return (title, text) for every part of every report."""
    for path in sorted(Path(folder).glob("keshav-*")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".log":
            text = text[-3000:]                     # Only the end matters: why a script stopped.
            if not text.strip():
                continue
        if path.name == "keshav-models.md":         # The tables only: answers are in the artifact.
            text = "\n".join(line for line in text.splitlines() if line.startswith(("|", "## ")))
        for at in range(0, len(text), PIECE):
            yield f"{path.name} {at // PIECE + 1}", text[at:at + PIECE]


def main():
    for title, text in list(pieces(sys.argv[1]))[:MOST]:
        coded = text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::notice title={title}::{coded}".encode("ascii", "replace").decode())


if __name__ == "__main__":
    main()

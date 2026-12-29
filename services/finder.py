"""Matches typed words against everything Pacecrest can open, copy or run."""
from dataclasses import dataclass
from typing import Callable

EACH = 3            # rows of one kind
MOST = 7            # rows in all


@dataclass
class Row:
    """One thing to choose. act runs when it is chosen."""
    head: str           # the kind, shown above the first row of that kind
    name: str
    does: str           # what choosing it does
    mark: str           # icon name, or a single sign
    color: str
    act: Callable
    words: str = ""     # more text to look in


def rate(row, asked):
    """@return 0 for the best match and up, or None when a word is missing."""
    name, text = row.name.casefold(), f"{row.name} {row.words}".casefold()
    words = asked.casefold().split()
    if not all(word in text for word in words):
        return None
    if name.startswith(words[0]):
        return 0
    if any(part.startswith(words[0]) for part in name.split()):
        return 1
    return 2 if words[0] in name else 3


def find(rows, asked, room=MOST):
    """Choose the best rows, kept together by kind. The kind with the best match comes first."""
    groups = {}
    for i, row in enumerate(rows):
        score = rate(row, asked)
        if score is not None:
            groups.setdefault(row.head, []).append((score, i, row))
    best = sorted((sorted(group, key=lambda r: r[:2])[:EACH] for group in groups.values()), key=lambda g: g[0][:2])
    return [row for group in best for _, _, row in group][:room]

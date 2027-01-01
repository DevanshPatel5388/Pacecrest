import re
import time
from dataclasses import dataclass, field

LINK = re.compile(r"(https?://|www\.)[^\s/$.?#][^\s]*", re.I)
HEX = re.compile(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", re.I)
RGB = re.compile(r"rgba?\(\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*([,/]\s*[\d.]+%?\s*)?\)", re.I)


def color_of(text):
    """@return "#rrggbb" when the whole text is a colour such as #0a84ff or rgb(10, 132, 255), else ""."""
    text = text.strip()
    found = HEX.fullmatch(text)
    if found:
        code = found[1].lower()
        return "#" + ("".join(c * 2 for c in code) if len(code) == 3 else code[:6])
    found = RGB.fullmatch(text)
    if found and all(int(found[n]) <= 255 for n in (1, 2, 3)):
        return "#" + "".join(f"{int(found[n]):02x}" for n in (1, 2, 3))
    return ""


@dataclass(eq=False)
class Clip:
    label: str
    value: object
    size: int
    copied: float = field(default_factory=time.time)

    def kind(self):
        """@return Text, Links, Colors, Images or Files: the names of the filters."""
        if not isinstance(self.value, str):
            return "Files" if hasattr(self.value, "suffix") else "Images"
        if color_of(self.value):
            return "Colors"
        return "Links" if LINK.fullmatch(self.value.strip()) else "Text"

    def about(self):
        """What it is and how long ago it was copied."""
        minutes = int((time.time() - self.copied) // 60)
        age = "just now" if minutes < 1 else f"{minutes} min" if minutes < 60 else f"{minutes // 60} h"
        kind = {"Links": "Link", "Colors": "Color", "Images": "Image", "Files": "File"}.get(self.kind())
        kind = kind or getattr(self, "smart", "Text")   # JSON, Code, Email or Path, once it was looked at
        return f"{kind} \u2022 {age}"


class History:
    def __init__(self, limit=24, budget=64 * 1024**2):
        self.limit = limit
        self.budget = budget
        self.pins = set()
        self.clear()

    def clear(self):
        """Forget everything except what is pinned."""
        self.items = [clip for clip in getattr(self, "items", []) if clip in self.pins]
        self.selected = []
        self.queue = []

    def add(self, clip):
        if clip.size > self.budget:
            return False
        remaining = [clip] + self.items
        victims = []
        while len(remaining) > self.limit or sum(c.size for c in remaining) > self.budget:
            old = next((c for c in reversed(remaining) if c not in self.pins), None)
            if old is None or old is clip:
                return False
            remaining.remove(old)
            victims.append(old)
        self.items = remaining
        for old in victims:
            for group in (self.selected, self.queue):
                if old in group:
                    group.remove(old)
        return True

    def toggle(self, clip):
        if clip in self.selected:
            self.selected.remove(clip)
        else:
            self.selected.append(clip)

    def enqueue(self):
        if self.selected:
            self.queue = self.selected.copy()
            self.selected.clear()

    def copy_next(self, write):
        if self.queue:
            write(self.queue[0].value)
            self.queue.pop(0)

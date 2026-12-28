import time
from dataclasses import dataclass, field


@dataclass(eq=False)
class Clip:
    label: str
    value: object
    size: int
    copied: float = field(default_factory=time.time)

    def about(self):
        """What it is and how long ago it was copied."""
        minutes = int((time.time() - self.copied) // 60)
        age = "just now" if minutes < 1 else f"{minutes} min" if minutes < 60 else f"{minutes // 60} h"
        kind = "Text" if isinstance(self.value, str) else "File" if hasattr(self.value, "suffix") else "Image"
        if kind == "Text" and self.value.strip().lower().startswith(("http://", "https://")):
            kind = "Link"
        return f"{kind} \u2022 {age}"


class History:
    def __init__(self, limit=24, budget=64 * 1024**2):
        self.limit = limit
        self.budget = budget
        self.pins = set()
        self.clear()

    def clear(self):
        self.pins.clear()
        self.items = []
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

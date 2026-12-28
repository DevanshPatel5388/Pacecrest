from dataclasses import dataclass


@dataclass(eq=False)
class Clip:
    label: str
    value: object
    size: int


class History:
    def __init__(self, limit=24, budget=64 * 1024**2):
        self.limit = limit
        self.budget = budget
        self.clear()

    def clear(self):
        self.items = []
        self.selected = []
        self.queue = []

    def add(self, clip):
        if clip.size > self.budget:
            return False
        self.items.insert(0, clip)
        while len(self.items) > self.limit or sum(c.size for c in self.items) > self.budget:
            old = self.items.pop()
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
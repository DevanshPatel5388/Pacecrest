"""Bounded streaming safeguards. No model output is logged."""
import re


class StreamBudget:
    def __init__(self, start):
        self.start = self.last = start
        self.size = self.checked = 0
        self.tail = ""

    def check(self, now, part=""):
        if now - self.start >= 150:
            return "Answer exceeded the time limit"
        if now - self.last >= (30 if self.size else 60):
            return "AI stopped responding" if self.size else "AI took too long to start"
        if not part:
            return ""
        self.last = now
        self.size += len(part)
        if self.size > 32000:
            return "Answer exceeded the length limit"
        self.tail = (self.tail + part)[-4096:]
        if self.size - self.checked >= 96:
            self.checked = self.size
            if not any(mark in self.tail for mark in ("|", "    ", "\x60\x60\x60")):
                words = re.findall(r"\S+", self.tail.casefold())
                for n in range(1, min(48, len(words)//8)+1):
                    if len(words) >= 40 and words[-n:]*8 == words[-8*n:]:
                        return "Stopped a repeating answer"
        return ""

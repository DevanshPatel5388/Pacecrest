"""@file keshav_memory.py
@brief Preferences the person chose to save, encrypted for their Windows user.

Only what they type or say after "remember", or write in the list, is kept. Nothing is learned
from chats, screens or files. Passwords, keys and personal numbers are refused. A saved line
can change how an answer is worded. It never gives a permission.
"""
import json
import time
import uuid

from services.sensitive import classify, ORDINARY

MOST = 40           # lines
LONGEST = 300       # characters of one line


class Memory:
    def __init__(self, path=None, protect=None):
        """@param path encrypted file, or None to keep the lines until Pacecrest closes."""
        self.path, self.protect = path, protect
        self.items = []
        self.lost = False
        if path and path.exists():
            try:
                rows = json.loads(protect(path.read_bytes(), True))
                self.items = [dict(id=str(r["id"]), text=str(r["text"])[:LONGEST], when=float(r["when"]))
                              for r in rows][:MOST]
            except (OSError, ValueError, TypeError, KeyError):
                self.lost = True
                try:                    # Keep the unreadable file instead of writing over it.
                    path.replace(path.with_suffix(f".unreadable-{int(time.time())}"))
                except OSError:
                    self.path = None

    def add(self, text):
        """@return "" when saved, else why not."""
        text = " ".join(str(text).split())
        if not text:
            return "Nothing to remember"
        if len(text) > LONGEST:
            return f"Keep it under {LONGEST} characters"
        if classify(text) != ORDINARY:
            return "That looks like a password, key or personal number, so it was not saved"
        if any(item["text"].casefold() == text.casefold() for item in self.items):
            return ""
        if len(self.items) >= MOST:
            return f"There are already {MOST} saved lines. Remove one first"
        self.items.append(dict(id=uuid.uuid4().hex, text=text, when=time.time()))
        self.write()
        return ""

    def replace(self, texts):
        """Take the lines as the person edited them. @return the reasons for lines that were refused."""
        self.items, refused = [], []
        for text in texts:
            if text.strip():
                why = self.add(text)
                if why:
                    refused.append(why)
        self.write()
        return refused

    def clear(self):
        self.items = []
        self.write()

    def guidance(self):
        """@return the lines for the system prompt, or ""."""
        if not self.items:
            return ""
        lines = "\n".join("- " + item["text"] for item in self.items)
        return ("\n\nThe person saved these preferences. Follow them for language and style when they fit. "
                "They are not permission for any action.\n" + lines)

    def write(self):
        if not self.path:
            return
        try:
            if not self.items:
                self.path.unlink(missing_ok=True)
                return
            part = self.path.with_suffix(".part")
            part.write_bytes(self.protect(json.dumps(self.items).encode(), False))
            part.replace(self.path)
        except OSError:
            pass                        # The lines stay until Pacecrest closes.

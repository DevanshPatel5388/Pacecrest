"""Earlier chats of the Ask page, saved encrypted on this PC.

A chat is a dictionary: its id, when it was last used, its messages in "talk", and "here",
which is True while every message in it stayed on this PC. A message has "role", "content" and
"shown", "here" when it stayed on this PC, and on an answer "kind", "by" and "model": who gave it.
A chat belongs to no AI: each answer may come from another one.
"""
import json
import time
import uuid

MOST = 100              # chats that are kept, the newest ones


class Chats:
    """The list of chats, newest first, and the one that is open."""

    def __init__(self, path=None, protect=None):
        """@param path file to keep them in, or None to keep them until Pacecrest closes."""
        self.path, self.protect = path, protect
        self.kept = []
        self.current = self.new()
        self.lost = False           # True when the saved chats could not be read
        if path and path.exists():
            try:
                data = json.loads(protect(path.read_bytes(), True))
                for chat in data["chats"]:
                    talk = [self.message(m, bool(chat.get("here"))) for m in chat["talk"]]
                    if talk and not talk[-1]["content"]:        # Closed while it was answering.
                        del talk[-2:]
                    if talk:
                        self.kept.append(dict(id=str(chat["id"]), when=float(chat["when"]),
                                              here=bool(chat.get("here")), talk=talk))
                self.current = next((c for c in self.kept if c["id"] == data.get("open")), self.current)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                self.kept, self.lost = [], True
                try:                # Keep the unreadable file instead of writing over it.
                    path.replace(path.with_suffix(f".unreadable-{int(time.time())}"))
                except OSError:
                    self.path = None

    @staticmethod
    def message(m, here):
        """@param here what older files knew: the whole chat stayed on this PC."""
        message = dict(role=str(m["role"]), content=str(m["content"]), shown=str(m.get("shown", m["content"])),
                       here=bool(m.get("here", here)))
        for name in ("kind", "by", "model", "note"):
            if m.get(name):
                message[name] = str(m[name])
        if m.get("external"):
            message["external"] = True
        return message

    @staticmethod
    def new():
        return dict(id=uuid.uuid4().hex, when=time.time(), here=False, talk=[])

    @staticmethod
    def title(chat):
        """@return the first question, cut to one short line."""
        text = " ".join(chat["talk"][0]["shown"].split()) if chat["talk"] else "New chat"
        return text if len(text) <= 58 else text[:57] + "\u2026"

    def keep(self):
        """Note that the open chat changed, and save."""
        chat = self.current
        chat["here"] = bool(chat["talk"]) and all(m.get("here") for m in chat["talk"])
        others = [c for c in self.kept if c["id"] != chat["id"]]
        if chat["talk"]:
            chat["when"] = time.time()
            others.insert(0, chat)
        self.kept = others[:MOST]
        self.write()

    def start(self):
        """Put the open chat away and begin an empty one."""
        self.current = self.new()
        self.write()

    def open(self, ident):
        self.current = next((c for c in self.kept if c["id"] == ident), self.current)
        self.write()

    def delete(self, ident=None):
        """Remove one chat from the disk, or all of them without an id."""
        self.kept = [c for c in self.kept if ident and c["id"] != ident]
        if not ident or self.current["id"] == ident:
            self.current = self.new()
        self.write()

    def write(self):
        if not self.path:
            return
        data = json.dumps(dict(chats=self.kept, open=self.current["id"])).encode()
        try:
            part = self.path.with_suffix(".part")
            part.write_bytes(self.protect(data, False))
            part.replace(self.path)
        except OSError:
            pass                    # The chats stay until Pacecrest closes.

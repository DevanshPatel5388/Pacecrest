"""Two-source text comparison. All discovery and reads go through Voice Commands v1."""
import re
from pathlib import Path


def targets(text):
    name = r'"([^"/\\:\x00-\x1f]{1,90}\.(?:txt|md|log|csv))"'
    found = re.fullmatch(r'compare ' + name + r' (?:with|and|to) ' + name + r'[.!?]?', text, re.I)
    if (found and found[1].casefold() != found[2].casefold()
            and all(name.isprintable() and not set(name) & set("<>|?*") for name in found.groups())):
        return found.groups()


class Comparison:
    """One short-lived workflow. No opener, no cloud access, no fallback on denial."""
    def __init__(self, roots, names, consent):
        self.consent = consent
        from services import action_session as api
        self.api = api
        self.names = tuple(names)
        self.workflow = api.token()
        self.session = api.Session(roots, approve=self.approved)
        self.identity = self.session.session
        self.expected = None

    def approved(self, operation, path):
        return (operation == "read" and path.name == self.expected and self.identity == self.session.session
                and self.consent(path) is True and self.identity == self.session.session)

    def cancel(self):
        self.session.reset()

    def run(self, cancelled):
        from services import keshav_docs as docs
        from services.intents import Intent

        def step(op, **args):
            if cancelled() or self.identity != self.session.session:
                raise docs.Unreadable("Comparison cancelled")
            if op == "read":
                import time
                args["deadline"] = time.monotonic() + 90
            req = self.api.Request(self.identity, self.workflow, op, **args)
            result = self.session.run(req)
            if (cancelled() or result.version != 1 or result.session != self.identity
                    or result.request != req.request or result.workflow != self.workflow
                    or result.state != "success" or not result.complete):
                raise docs.Unreadable("Comparison incomplete · check access, search scope and file size")
            return result

        selected = []
        for name in self.names:
            search = step("search", intent=Intent("find", Path(name).stem, "file"))
            matches = [e for e in search.entities if e.name == name and not e.folder]
            if len(matches) != 1:
                raise docs.Unreadable("Choose two unique text files from approved folders")
            selected.append((name, dict(query=search.query, reference=matches[0].reference)))
        documents = []
        for name, selection in selected:
            if "read" not in step("resolve", **selection).followups:
                raise docs.Unreadable("This result cannot be read as plain text")
            self.expected = name
            try:
                text = step("read", **selection).excerpt
            finally:
                self.expected = None
            parts = docs.by_lines(text)
            if not parts or any(docs.classify(p.text) in docs.HELD for p in parts):
                raise docs.Unreadable("Empty or sensitive text · comparison stopped")
            documents.append(docs.Document(name, "line", tuple(parts)))
        for _, selection in selected:
            step("resolve", **selection)
        return documents

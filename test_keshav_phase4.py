import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import keshav_docs as docs, keshav_vision as vision
from services.assistant import Link
from services.keshav_compare import Comparison
from services.keshav_route import route


class Intelligence(unittest.TestCase):
    def test_correction_does_not_execute(self):
        result = route("I meant the second file, not the first one.", results=3)
        self.assertEqual((result.kind, result.number), ("clarify", 2))
        self.assertEqual(route("Actually the fifth one", results=2).number, 0)
        self.assertEqual(route("Actually the fifth one").kind, "answer")

    def test_no_capture(self):
        for question in ("Don't read my screen", "How can I check my screen?",
                         "Explain this chart type", "What if you look at my screen?"):
            self.assertEqual(route(question).kind, "answer", question)
        self.assertEqual(route("Explain that graph", history=True).kind, "answer")

    def test_literal_and_duplicate_refs(self):
        index = {}
        docs.index_figures(index, [docs.Part("p.1", "1,200 contracts")])
        self.assertFalse(docs.evidence_notes("1200 contracts [p.1]", index))
        self.assertTrue(docs.evidence_notes("100 contracts [p.1]", index))
        self.assertTrue(docs.evidence_notes("1200 contracts", index))
        docs.index_figures(index, [docs.Part("p.1", "other")])
        self.assertTrue(docs.evidence_notes("1200 contracts [p.1]", index))

    def test_metadata(self):
        link = Link("mistral", "", "x")
        self.assertIsNone(vision.read(link, "x", {"data":[{"id":"x","capabilities":{"vision":"false"}}]}))
        with patch.dict(vision.known, clear=True), patch.object(vision, "monotonic", return_value=1) as clock:
            self.assertTrue(vision.sees(link, "x", lambda *_: True)[0])
            clock.return_value = 302
            self.assertFalse(vision.sees(link, "x", lambda *_: False)[0])


@unittest.skipUnless(importlib.util.find_spec("services.action_session"), "requires Voice Commands v1")
class Shared(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.names = ("sales.txt", "invoices.txt")
        self.roots = [self.root]
        self.flow = Comparison(lambda: self.roots, self.names)
        for name in self.names:
            (self.root / name).write_text("revenue 100", encoding="utf8")

    def test_pair(self):
        self.assertEqual([d.name for d in self.flow.run(lambda: False)], list(self.names))

    def test_ambiguous(self):
        (self.root / "other").mkdir()
        (self.root / "other" / self.names[0]).write_text("different")
        with self.assertRaises(docs.Unreadable):
            self.flow.run(lambda: False)

    def test_revoked(self):
        def revoke(*_):
            self.roots.clear()
            return True
        self.flow.session.approve = revoke
        with self.assertRaises(docs.Unreadable):
            self.flow.run(lambda: False)

    def test_cancel(self):
        self.flow.cancel()
        with self.assertRaises(docs.Unreadable):
            self.flow.run(lambda: False)

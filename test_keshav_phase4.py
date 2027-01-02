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
        self.flow = Comparison(lambda: self.roots, self.names, lambda path: path.parent == self.root)
        for name in self.names:
            (self.root / name).write_text("revenue 100", encoding="utf8")

    def test_pair(self):
        self.assertEqual([d.name for d in self.flow.run(lambda: False)], list(self.names))

    def test_denied(self):
        asked = []
        self.flow.consent = lambda path: asked.append(path)
        with self.assertRaises(docs.Unreadable):
            self.flow.run(lambda: False)
        self.assertEqual(asked, [self.root / self.names[0]])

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


class Presentation(unittest.TestCase):
    def test_priority(self):
        from ui.keshav_ambient import activity
        self.assertEqual(activity(False, "Listening", "", "", "", 22, True), "")
        self.assertEqual(activity(True, "", "Approval", "Search", "", 22, True), "Approval")
        self.assertEqual(activity(True, "Listening", "", "", "Speaking", 22, True), "Listening")
        self.assertEqual(activity(True, "", "", "", "", None, False), "")

    def test_idle_and_levels(self):
        from PySide6.QtWidgets import QApplication, QWidget
        from ui.keshav_ambient import Indicator
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        indicator = Indicator(parent)
        prefs = dict(appearance="Ambient", wave=True)
        indicator.sync("Listening", prefs)
        indicator.level(.75)
        self.assertEqual(indicator.samples[-1], .75)
        indicator.clear()
        indicator.level(1)
        self.assertFalse(any(indicator.samples))
        self.assertFalse(indicator.timer.isActive())
        parent.close()

    def test_no_implicit_screen_review(self):
        for prompt in ('Draft a reminder to check my screen', 'If you read my screen will it be saved?',
                       'Translate "check my screen" to German'):
            self.assertEqual(route(prompt).kind, "answer")

    def test_ordinal_does_not_turn_into_search(self):
        self.assertEqual(route("open the fifth file", results=1).kind, "clarify")

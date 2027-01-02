import tempfile
import unittest
from pathlib import Path
from services.assistant import Link
from services.keshav import Sentences, with_capture, visual, command, find, allowed


class Core(unittest.TestCase):
    def test_stream(self):
        s = Sentences(True)
        self.assertEqual(list(s.feed("Hello. **See** [this](https://abc)")), ["Hello."])
        self.assertEqual(list(s.feed(". More. ", True)), ["See this."])

    def test_code(self):
        s = Sentences()
        fence = chr(96)*3
        self.assertEqual(list(s.feed(fence+"print('secret')\n")), [])
        self.assertEqual(list(s.feed(fence+"Done", True)), ["Done"])

    def test_visual(self):
        self.assertTrue(visual(Link("gemini", "", ""), "gemini-2.5-flash"))
        self.assertFalse(visual(Link("qwen", "", ""), "gpt-4o"))
        self.assertFalse(visual(Link("ollama", "", ""), "llava:cloud"))
        body = [dict(content="rules"), dict(content="why?")]
        result = with_capture(body, ("abc", ""))
        self.assertIn("base64,abc", str(result))
        self.assertNotIn("abc", str(body))
        self.assertIn("OCR only", str(with_capture(body, ("", "words"))))

    def test_command(self):
        self.assertEqual(command("Open my Networking folder."), ("open", "networking"))
        for bad in ("open ../bad", "open C:\\bad", "delete everything", "please run cmd"):
            self.assertIsNone(command(bad))

    def test_scope(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root/"lab.exe").touch()
            (root/"Lab.pdf").touch()
            self.assertEqual(find(root, "lab", lambda: False), [root/"Lab.pdf"])
            self.assertFalse(allowed(root.parent, root))
            self.assertEqual(find(root, "lab", lambda: True), [])

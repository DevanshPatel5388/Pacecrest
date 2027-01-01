import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


class PrivateClipboard(unittest.TestCase):
    def test_flags(self):
        tree = ast.parse(Path(__file__).with_name("pacecrest.py").read_text(encoding="utf8"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "read")
        env = {"excluded": lambda _: False, "HELD": ("sensitive", "potential"), "UNCLASSIFIED": "unclassified"}
        exec(compile(ast.Module([fn], []), "pacecrest.py", "exec"), env)
        for name, value, allowed in [
            ("ExcludeClipboardContentFromMonitorProcessing", b"", False),
            ("CanIncludeInClipboardHistory", bytes(4), False),
            ("Clipboard Viewer Ignore", b"", False),
            ("CanIncludeInClipboardHistory", bytes([1, 0, 0, 0]), True)
        ]:
            calls = []
            fmt = f'application/x-qt-windows-mime;value="{name}"'
            data = SimpleNamespace(hasFormat=lambda f: f == fmt, data=lambda _: value,
                                   hasImage=lambda: calls.append(True), hasText=lambda: False, hasHtml=lambda: False)
            panel = SimpleNamespace(capture=SimpleNamespace(isChecked=lambda: True),
                                    blocked=lambda: [], cb=SimpleNamespace(mimeData=lambda: data),
                                    guard=SimpleNamespace(level=lambda *_: "ordinary"))
            env["read"](panel)
            self.assertEqual(bool(calls), allowed)

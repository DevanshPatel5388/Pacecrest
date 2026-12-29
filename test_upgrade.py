import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from PySide6.QtGui import QImage
from history import Clip, History
from batch import convert
from pypdf import PdfWriter, PdfReader


class Upgrade(unittest.TestCase):
    def test_pinned(self):
        h = History(limit=2, budget=10)
        a, b, c = [Clip(t,t,4) for t in "abc"]
        h.add(a)
        h.pins.add(a)
        h.add(b)
        h.add(c)
        self.assertEqual(h.items, [c, a])
        h.pins.add(c)
        self.assertFalse(h.add(b))
        self.assertEqual(h.items, [c, a])
        h.clear()
        self.assertEqual(set(h.items), h.pins)     # Clearing keeps what is pinned.

    def test_pdf(self):
        with TemporaryDirectory() as tmp:
            paths = []
            for i in (100, 200):
                writer = PdfWriter()
                writer.add_blank_page(width=i, height=300)
                paths.append(Path(tmp)/f"{i}.pdf")
                writer.write(str(paths[-1]))
            merged = convert(paths, tmp, "Merge PDFs") / "Combined.pdf"
            self.assertEqual([p.mediabox.width for p in PdfReader(merged).pages], [100,200])
            split = convert([merged], tmp, "Split PDF")
            self.assertEqual(len(list(split.glob("*.pdf"))), 2)

    def test_batch(self):
        with TemporaryDirectory() as tmp:
            image = QImage(10, 10, QImage.Format_RGB32)
            image.fill(0)
            path = Path(tmp) / "input.bmp"
            self.assertTrue(image.save(str(path)))
            out = convert([path, path], tmp, "Batch PNG")
            self.assertEqual(len(list(out.glob("*.png"))), 2)
            self.assertTrue(path.exists())

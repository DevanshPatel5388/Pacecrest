"""Scans become searchable, pictures become a PDF, and large PDFs become smaller."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
from PySide6.QtWidgets import QApplication

from services import convert, scans
from services.convert import Converter, Job, Trouble, carry_out, text_to_pdf
from services.pdfedit import PdfPlan
from services.pdfview import PdfView


def photo(path, wide=2400, tall=1600, text=""):
    """A picture with fine detail, like a real photo or scan."""
    image = QImage(wide, tall, QImage.Format_RGB32)
    image.fill(QColor("#ffffff"))
    p = QPainter(image)
    if text:
        font = QFont("Segoe UI")
        font.setPixelSize(tall // 12)
        p.setFont(font)
        p.setPen(QColor("#111111"))
        p.drawText(QRectF(wide * .1, tall * .1, wide * .8, tall * .5), 0, text)
    else:
        for i in range(0, wide, 6):
            p.fillRect(i, i * 7 % tall, 40, tall // 3, QColor.fromHsv(i * 13 % 360, 180, 90 + i % 160))
    p.end()
    assert image.save(str(path))
    return path


def fake_reader(files, job):
    """Stands in for Windows: one line at a known place."""
    found = []
    for file in files:
        size = QImage(str(file)).size()
        found.append([("Booking 58213", (size.width() * .1, size.height() * .1, size.width() * .4, size.height() * .05))])
    return found


def text_of(path):
    return " ".join(" ".join(lines) for lines in convert.pdf_text(path))


class ScansTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        letters = Path(os.environ.get("WINDIR", "")) / "Fonts" / "segoeui.ttf"
        if letters.is_file():
            QFontDatabase.addApplicationFont(str(letters))

    def setUp(self):
        box = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(box.cleanup)
        self.folder = Path(box.name)

    def view(self, path, page=0):
        view = PdfView(Path(path).read_bytes())
        self.addCleanup(view.close)
        return view, view.draw(page, 600, 600)

    def test_pictures_become_pages_of_their_shape(self):
        wide, tall = photo(self.folder / "a.png", 900, 600), photo(self.folder / "b.jpg", 500, 1000)
        made, _ = carry_out("pictures", [wide, tall], Job())
        self.assertEqual(made.name, "a.pdf")
        view, shot = self.view(made)
        self.assertAlmostEqual(view.size(0)[0] / view.size(0)[1], 1.5, 1)
        self.assertAlmostEqual(view.size(1)[0] / view.size(1)[1], .5, 1)
        self.assertEqual((len(view.file), shot.isNull()), (2, False))
        clear = QImage(300, 300, QImage.Format_ARGB32)
        clear.fill(0)
        clear.save(str(self.folder / "clear.png"))
        made, _ = carry_out("pictures", [self.folder / "clear.png"], Job())
        self.assertGreater(self.view(made)[1].pixelColor(200, 200).lightness(), 250)
        (self.folder / "no.png").write_bytes(b"nothing")
        with self.assertRaisesRegex(Trouble, "no.png"):
            carry_out("pictures", [wide, self.folder / "no.png"], Job())

    def test_scan_gets_hidden_words(self):
        source = self.folder / "scan.pdf"
        scans.pictures([photo(self.folder / "page.png", 850, 1100, "Booking 58213")], source)
        with self.assertRaises(convert.Scan):
            convert.pdf_text(source)
        before = self.view(source)[1]
        with patch.object(scans, "recognize", fake_reader):
            scans.searchable(source, self.folder / "out.pdf", Job(), fake_reader)
        self.assertIn("58213", text_of(self.folder / "out.pdf"))
        self.assertEqual(self.view(self.folder / "out.pdf")[1], before)     # Nobody sees a difference.
        plan = PdfPlan()        # The words follow a page that was scanned sideways.
        plan.add(source)
        plan.turn([0], 90)
        plan.save(self.folder / "side.pdf")
        scans.searchable(self.folder / "side.pdf", self.folder / "out2.pdf", Job(), fake_reader)
        self.assertIn("58213", text_of(self.folder / "out2.pdf"))
        view, _ = self.view(self.folder / "out2.pdf")
        self.assertGreater(*view.size(0))
        words = view.file[0].get_textpage()
        self.assertTrue(words.count_rects())
        found = words.get_rect(0)     # left, bottom, right, top
        self.assertLess(found[0], view.size(0)[0] * .15)
        self.assertGreater(found[3], view.size(0)[1] * .8)

    def test_scan_becomes_word_text(self):
        source = self.folder / "scan.pdf"
        scans.pictures([photo(self.folder / "page.png", 850, 1100)], source)
        self.assertEqual(scans.scan_words(source, Job(), fake_reader), [["Booking 58213"]])
        with patch.object(convert, "scan_words", lambda path, job: [["Booking 58213"]]):
            made, note = convert.convert(source)
        self.assertEqual((made.name, "scan" in note), ("scan.docx", True))
        with self.assertRaisesRegex(Trouble, "No text"):
            scans.searchable(source, self.folder / "x.pdf", Job(), lambda files, job: [[] for _ in files])

    def test_text_is_not_read_twice(self):
        (self.folder / "a.txt").write_text("Already text", encoding="utf-8")
        text_to_pdf(self.folder / "a.txt", self.folder / "a.pdf")
        with self.assertRaisesRegex(Trouble, "already"):
            scans.searchable(self.folder / "a.pdf", self.folder / "b.pdf", Job(), fake_reader)

    def test_smaller(self):
        big = self.folder / "big.pdf"
        scans.pictures([photo(self.folder / "a.png", 3200, 2400)], big)
        made, note = carry_out("small", [big], Job())
        self.assertEqual(made.name, "big (smaller).pdf")
        self.assertLess(made.stat().st_size, .7 * big.stat().st_size)
        self.assertIn("became", note)
        one, two = self.view(big)[1], self.view(made)[1]
        off = [abs(one.pixelColor(x, y).lightness() - two.pixelColor(x, y).lightness())
               for x in range(20, 580, 40) for y in range(20, 420, 40)]
        self.assertLess(sum(off) / len(off), 25)
        with self.assertRaisesRegex(Trouble, "small as it gets"):
            carry_out("small", [made], Job())

    def test_locked_and_broken_files_are_explained(self):
        scans.pictures([photo(self.folder / "a.png", 300, 300)], self.folder / "a.pdf")
        plan = PdfPlan()
        plan.add(self.folder / "a.pdf")
        plan.save(self.folder / "locked.pdf", password="key")
        (self.folder / "broken.pdf").write_bytes(b"%PDF-1.4 nothing")
        for kind in ("scan", "small"):
            with self.assertRaisesRegex(Trouble, "password"):
                carry_out(kind, [self.folder / "locked.pdf"], Job())
            with self.assertRaises(Trouble):
                carry_out(kind, [self.folder / "broken.pdf"], Job())

    def test_queue_keeps_pictures_together(self):
        bot = Converter()
        with patch.object(bot, "start"):
            bot.add(["a.png", "b.png"], "pictures")
            bot.add(["a.pdf", "b.pdf"], "small")
        self.assertEqual(bot.waiting, [("pictures", ["a.png", "b.png"]), ("small", ["a.pdf"]), ("small", ["b.pdf"])])


if __name__ == "__main__":
    unittest.main()

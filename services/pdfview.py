"""Draws PDF pages for the screen with PDFium, the engine that also shows PDFs in Chrome."""
import threading

from PySide6.QtGui import QImage

from services.convert import Trouble


TURN = threading.RLock()        # PDFium works for one thread at a time.


class PdfView:
    """One opened file."""

    def __init__(self, data, password=""):
        import pypdfium2
        try:
            with TURN:
                self.file = pypdfium2.PdfDocument(data, password=password or None)
        except pypdfium2.PdfiumError:
            raise Trouble("This PDF could not be shown") from None

    def size(self, index):
        """@return (width, height) in points, as the page is seen."""
        with TURN:
            page = self.file[index]
            try:
                return page.get_size()
            finally:
                page.close()

    def draw(self, index, wide, tall, turn=0):
        """@param wide, tall the box to fill, in pixels. @param turn extra degrees clockwise. @return QImage."""
        with TURN:
            page = self.file[index]
            try:
                width, height = page.get_size()
                if turn % 180:
                    width, height = height, width
                bitmap = page.render(scale=min(wide / max(1, width), tall / max(1, height)), rotation=turn, rev_byteorder=True,
                                     force_bitmap_format=4, fill_color=(255, 255, 255, 255))
                shot = QImage(bytes(bitmap.buffer), bitmap.width, bitmap.height, bitmap.stride, QImage.Format_RGBA8888)
                return shot.copy()
            finally:
                page.close()

    def close(self):
        with TURN:
            self.file.close()

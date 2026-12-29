"""Draws a QR code."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class QrCode(QWidget):
    """Dark squares on white, in both looks, because cameras need that."""
    QUIET = 3       # empty squares around the code

    def __init__(self, side):
        super().__init__()
        self.rows = []
        self.setFixedSize(side, side)

    def show_text(self, text):
        import segno
        self.rows = [list(row) for row in segno.make(text, error="m", micro=False).matrix] if text else []
        self.setAccessibleName(f"QR code for {text}" if text else "")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        if not self.rows:
            return
        p.setRenderHint(QPainter.Antialiasing, False)
        ratio = self.devicePixelRatioF()
        count = len(self.rows) + 2 * self.QUIET
        step = max(1, int(self.width() * ratio / count)) / ratio        # Whole pixels stay sharp.
        left = (self.width() - step * len(self.rows)) / 2
        p.setBrush(QColor("#0b0d16"))
        for y, row in enumerate(self.rows):
            for x, dark in enumerate(row):
                if dark:
                    p.drawRect(QRectF(left + x * step, left + y * step, step, step))

"""Combines several clips so that one paste inserts them all, in order.

Text alone stays plain text. With images, the clipboard gets two rich versions, because
programs differ: RTF for Word and other desktop editors, HTML for web pages and mail.
"""
import base64
import html

from PySide6.QtCore import QBuffer, QIODevice, QMimeData
from PySide6.QtGui import QImage

RTF = 'application/x-qt-windows-mime;value="Rich Text Format"'
WIDEST = 9000   # twips, about the text width of a page


def png(image):
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise ValueError("Cannot encode image")
    return bytes(buffer.data())


def rtf_text(text):
    """Escape text for RTF, which writes other characters as signed 16-bit numbers."""
    out = []
    for char in text.replace("\r\n", "\n").replace("\r", "\n"):
        if char == "\n":
            out.append("\\line ")
        elif char == "\t":
            out.append("\\tab ")
        elif char in "\\{}":
            out.append("\\" + char)
        elif " " <= char < "\x7f":
            out.append(char)
        elif ord(char) >= 0x80:
            raw = char.encode("utf-16-le", "surrogatepass")
            out += [f"\\u{int.from_bytes(raw[i:i + 2], 'little', signed=True)}?" for i in range(0, len(raw), 2)]
    return "".join(out)


def rtf_image(image, data):
    wide, tall = image.width() * 15, image.height() * 15   # 15 twips per pixel at 96 dpi
    if wide > WIDEST:
        wide, tall = WIDEST, round(tall * WIDEST / wide)
    return (f"{{\\pict\\pngblip\\picw{image.width()}\\pich{image.height()}"
            f"\\picwgoal{wide}\\pichgoal{tall}\n{data.hex()}}}")


def bundle(values):
    """@param values texts and images in paste order. @return QMimeData with all of them."""
    data = QMimeData()
    texts = [value for value in values if isinstance(value, str)]
    if texts:
        data.setText("\n".join(texts))
    if len(texts) == len(values):
        return data
    if len(values) == 1:
        data.setImageData(values[0])
        return data
    rich, page = [], []
    for value in values:
        if isinstance(value, QImage):
            raw = png(value)
            rich.append(rtf_image(value, raw))
            page.append(f'<p><img width="{value.width()}" height="{value.height()}" '
                        f'src="data:image/png;base64,{base64.b64encode(raw).decode("ascii")}"></p>')
        else:
            rich.append(rtf_text(value))
            page.append(f'<p style="white-space:pre-wrap">{html.escape(value)}</p>')
    data.setData(RTF, ("{\\rtf1\\ansi\\uc1\\pard " + "\\par\n".join(rich) + "\\par}").encode("ascii"))
    data.setHtml("".join(page))
    return data

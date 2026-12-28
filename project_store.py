"""Only explicitly saved project content is serialized. Never store clipboard history."""
import base64
import ctypes as c
import json
from pathlib import Path
from PySide6.QtCore import QBuffer, QIODevice, QSaveFile
from PySide6.QtGui import QImage
from history import Clip


class Blob(c.Structure):
    _fields_ = [('length', c.c_uint32), ('address', c.c_void_p)]


def protect(raw, decrypt=False):
    buf = c.create_string_buffer(raw)
    src = Blob(len(raw), c.addressof(buf))
    dst = Blob()
    crypto = c.windll.crypt32
    call = crypto.CryptUnprotectData if decrypt else crypto.CryptProtectData
    if not call(c.byref(src), None, None, None, None, 1, c.byref(dst)):
        raise c.WinError()
    try:
        return c.string_at(dst.address, dst.length)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dst.address))


def encode(clip):
    value = clip.value
    if isinstance(value, QImage):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not value.save(buf, "PNG"):
            raise ValueError("Cannot encode image")
        return ["image", bytes(buf.data().toBase64()).decode("ascii")]
    return ["file" if isinstance(value, Path) else "text", str(value)]


def decode(pair):
    kind, data = pair
    if kind == "image":
        image = QImage.fromData(base64.b64decode(data, validate=True), "PNG")
        if image.isNull():
            raise ValueError("Invalid image")
        return Clip(f"Image {image.width()}×{image.height()}", image, image.sizeInBytes())
    if kind not in ("file", "text"):
        raise ValueError("Unknown type")
    return Clip(data, Path(data) if kind == "file" else data, len(data.encode()))


def save_project(path, title, clips):
    raw = json.dumps([title, [encode(item) for item in clips]]).encode()
    data = protect(raw)
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(data) != len(data) or not out.commit():
        raise OSError("Project save failed")


def load_project(path):
    if path.stat().st_size > 128 * 1024**2:
        raise ValueError("Project too large")
    title, rows = json.loads(protect(path.read_bytes(), True))
    return title, [decode(row) for row in rows]


def export_notes(folder, title, clips):
    folder.mkdir(exist_ok=False)
    lines = ["# " + title]
    for n, clip in enumerate(clips, 1):
        if isinstance(clip.value, QImage):
            name = f"capture-{n}.png"
            if not clip.value.save(str(folder / name)):
                raise OSError("Image export failed")
            lines.append(f"![Capture {n}]({name})")
        else:
            lines.append(str(clip.value))
    (folder / "Notes.md").write_text("\n\n".join(lines), encoding="utf-8")

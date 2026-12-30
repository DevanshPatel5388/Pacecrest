"""@file make_msix.py
@brief Lay out the folder of the Microsoft Store package: the built program, its manifest and logos.

Run by the build server: python tools/make_msix.py dist/Pacecrest dist/msix
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QImageReader

from version import VERSION

LOGOS = {"StoreLogo.png": 50, "Square150x150Logo.png": 150, "Square44x44Logo.png": 44,
         "Square44x44Logo.targetsize-44_altform-unplated.png": 44}


def package_version(version=VERSION):
    """@brief The Store refuses 0 as the first number and keeps the fourth one for itself.
    @return 0.25.0 as 1.25.0.0, so every later version stays higher.
    """
    major, minor, patch = (int(part) for part in version.split("."))
    return f"{major + 1}.{minor}.{patch}.0"


def biggest(icon):
    """@brief Read the largest picture of an .ico file. @return it."""
    reader = QImageReader(str(icon))
    pictures = []
    for index in range(max(reader.imageCount(), 1)):
        reader.jumpToImage(index)
        pictures.append(reader.read())
    return max(pictures, key=QImage.width)


def main(program, target):
    """@brief Copy the program and add the manifest and the logos."""
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841  Needed to read pictures.
    program, target = Path(program), Path(target)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(program, target)
    manifest = (ROOT / "msix" / "AppxManifest.xml").read_text(encoding="utf-8")
    (target / "AppxManifest.xml").write_text(manifest.replace("{version}", package_version()), encoding="utf-8")
    logos = target / "logos"
    logos.mkdir()
    picture = biggest(ROOT / "assets" / "Pacecrest.ico")
    for name, size in LOGOS.items():
        small = picture.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if not small.save(str(logos / name)):
            raise SystemExit(f"Could not make {name}")
    print("package", package_version(), "largest icon", picture.width())


if __name__ == "__main__":
    main(*sys.argv[1:3])

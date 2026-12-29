"""@file notices.py
@brief Put the third-party notices and license texts beside the built program.

Run by Build-Pacecrest.cmd after PyInstaller: python notices.py <program folder>
"""
import shutil
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Tools that build the program and are not part of it.
BUILD_ONLY = {"pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib",
              "altgraph", "pefile", "pywin32-ctypes", "packaging"}
# Their wheels carry no license file. The texts in licenses/ cover them.
COVERED = ("pyside6", "shiboken6", "winrt")


def collect(target: Path) -> None:
    """@brief Copy the notices, the fixed license texts and each package's own.
    @param target Folder of the built program.
    @throws SystemExit when a package has no license text.
    """
    folder = target / "licenses"
    shutil.copytree(ROOT / "licenses", folder, dirs_exist_ok=True)
    shutil.copy(ROOT / "THIRD-PARTY-NOTICES.md", target)
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python.txt")
    missing = []
    for package in metadata.distributions():
        name = package.metadata["Name"].lower().replace("_", "-")
        if name in BUILD_ONLY or name.startswith(COVERED):
            continue
        texts = [f for f in package.files or []
                 if ".dist-info" in str(f) and (f.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
                                                or "licenses" in f.parts)]
        for text in texts:
            (folder / name).mkdir(exist_ok=True)
            shutil.copy(package.locate_file(text), folder / name / text.name)
        if not texts:
            missing.append(name)
    if missing:
        raise SystemExit("No license text for: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    collect(Path(sys.argv[1]))

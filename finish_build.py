"""@file finish_build.py
@brief Complete the built program and let it test itself, before the installer is made.

Run by Build-Pacecrest.cmd after PyInstaller: python finish_build.py <program folder>
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def finish(target: Path) -> None:
    """@brief Add what PyInstaller leaves out, then run the program's own check.
    @param target Folder of the built program.
    @throws SystemExit when the program lacks a part.
    """
    # The encryption library loads this file, and PyInstaller does not find it by itself.
    for name in ("python3.dll", "python3t.dll"):
        source = Path(sys.base_prefix) / name
        if source.is_file() and not (target / "_internal" / name).exists():
            shutil.copy(source, target / "_internal")
            print("added", name)
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.txt"
        subprocess.run([str(target / "Pacecrest.exe"), "--self-check", str(report)], timeout=180)
        said = report.read_text(encoding="utf-8") if report.exists() else "no answer"
    print("self-check:", said)
    if said != "ok":
        raise SystemExit("The built program is not complete")


if __name__ == "__main__":
    finish(Path(sys.argv[1]))

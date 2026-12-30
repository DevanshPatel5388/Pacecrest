"""@file finish_build.py
@brief Complete the built program and let it test itself, before the installer is made.

Run by Build-Pacecrest.cmd after PyInstaller: python finish_build.py <program folder>
"""
import ctypes
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def loaded_python_files() -> list[Path]:
    """@brief Find the Python DLLs that the encryption library uses. PyInstaller may miss python3t.dll.
    @return Their paths, as Windows loaded them into this process.
    """
    from cryptography.hazmat.primitives.ciphers import Cipher  # noqa: F401
    kernel = ctypes.windll.kernel32
    kernel.GetModuleHandleW.restype = ctypes.c_void_p
    found = []
    for name in ("python3.dll", "python3t.dll"):
        handle = kernel.GetModuleHandleW(name)
        if handle:
            path = ctypes.create_unicode_buffer(1024)
            kernel.GetModuleFileNameW(ctypes.c_void_p(handle), path, 1024)
            found.append(Path(path.value))
    print("loaded:", *found)
    return found


def finish(target: Path) -> None:
    """@brief Add what PyInstaller leaves out, then run the program's own check.
    @param target Folder of the built program.
    @throws SystemExit when the program lacks a part.
    """
    for source in loaded_python_files():
        if not (target / "_internal" / source.name).exists():
            shutil.copy(source, target / "_internal")
            print("added", source)
    if Path("voice/whisper-cli.exe").exists():
        reader = target / "_internal" / "voice" / "whisper-cli.exe"
        ran = subprocess.run([str(reader), "-h"], capture_output=True, timeout=60)
        print("speech reader:", ran.returncode, reader.stat().st_size)
        if b"--language" not in ran.stdout + ran.stderr:
            raise SystemExit("The speech reader does not run")
    if Path("llm/llama-server.exe").exists():
        server = target / "_internal" / "llm" / "llama-server.exe"
        ran = subprocess.run([str(server), "--version"], capture_output=True, timeout=60)
        print("model engine:", ran.returncode, (ran.stdout + ran.stderr).decode(errors="replace").strip())
        if ran.returncode:
            raise SystemExit("The model engine does not run")
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.txt"
        subprocess.run([str(target / "Pacecrest.exe"), "--self-check", str(report)], timeout=180)
        said = report.read_text(encoding="utf-8") if report.exists() else "no answer"
    print("self-check:", said)
    if said != "ok":
        raise SystemExit("The built program is not complete")


if __name__ == "__main__":
    finish(Path(sys.argv[1]))

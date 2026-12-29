"""Starts Pacecrest once more, for changes that only a fresh start can make."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QProcess

FLAG = "--after"


def restart():
    """Start a second Pacecrest that waits for this one to end, then end this one."""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        command = [str(exe)]
    else:
        quiet = exe.with_name("pythonw.exe")
        command = [str(quiet if quiet.exists() else exe), str(Path(__file__).resolve().parent.parent / "pacecrest.py")]
    done = QProcess.startDetached(command[0], [*command[1:], FLAG, str(os.getpid())])
    if done if isinstance(done, bool) else done[0]:
        QCoreApplication.quit()
        return True
    return False


def wait_for(pid, longest=15000):
    """Wait until a program has ended, so two of them never write the same files."""
    if sys.platform != "win32":
        return
    import ctypes as c
    from ctypes import wintypes as w
    kernel = c.windll.kernel32
    kernel.OpenProcess.restype = w.HANDLE
    handle = kernel.OpenProcess(0x100000, False, int(pid))
    if handle:
        kernel.WaitForSingleObject(w.HANDLE(handle), longest)
        kernel.CloseHandle(w.HANDLE(handle))

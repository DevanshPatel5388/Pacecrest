"""Brings over what the app saved while it was called Vela. The old copies stay where they are."""
import shutil
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

OLD, NEW = "Vela", "Pacecrest"
FILES = ("todo.dat", "library.dat", "lastplayed.dat", "agenda.dat")
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def data_folder():
    """Where everything is kept: Pacecrest in the local application data of this user."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / NEW


def bring_files(local, folder):
    """Copy each saved file that is not here yet. The newest old copy wins.

    @param local the local application data folder. The old app kept its files one level
    deeper, in a folder named after the program that ran it.
    """
    for name in FILES:
        if (folder / name).exists():
            continue
        found = [path for program in (OLD, "pythonw", "python") if (path := local / program / OLD / name).is_file()]
        if found:
            folder.mkdir(parents=True, exist_ok=True)
            part = folder / (name + ".part")
            shutil.copy2(max(found, key=lambda path: path.stat().st_mtime), part)
            part.replace(folder / name)


def bring_settings(old, new):
    """Copy every preference, once."""
    if not new.allKeys():
        for key in old.allKeys():
            new.setValue(key, old.value(key))


def bring_startup(command):
    """Start the new program with Windows if the old one did."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            winreg.QueryValueEx(key, OLD)
            winreg.SetValueEx(key, NEW, 0, winreg.REG_SZ, command)
            winreg.DeleteValue(key, OLD)
    except OSError:
        pass  # It did not.


def bring_all():
    folder = data_folder()
    try:
        bring_files(folder.parent, folder)
    except OSError:
        pass  # The next start tries again; nothing old was touched.
    bring_settings(QSettings(OLD, "Desktop"), QSettings(NEW, "Desktop"))

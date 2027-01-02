"""Lists the programs installed on this PC, read from Start menu and desktop shortcuts."""
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QFileInfo, QStandardPaths

SKIP = ("uninstall", "unins0", "setup", "installer", "readme", "help", "documentation", "website")


def shortcut_folders():
    """Start menu and desktop folders, for this user and for everyone."""
    found = []
    for place in (QStandardPaths.ApplicationsLocation, QStandardPaths.DesktopLocation):
        found += [Path(folder) for folder in QStandardPaths.standardLocations(place)]
    return found


def started_by_updater(target, name):
    """Some programs, such as Discord, are started by an Update.exe next to their versions.

    @return the program inside the newest version folder, or None.
    """
    wanted = name.replace(" ", "").casefold() + ".exe"
    found = [path for path in Path(target).parent.glob("app-*/*.exe") if path.name.casefold() == wanted]
    return str(max(found, key=lambda path: path.stat().st_mtime)) if found else None


def programs(folders=None, resolve=lambda path: QFileInfo(path).symLinkTarget(), full=False):
    """@return [file name, name] of each installed program, sorted by name.

    @param folders where to look for shortcuts. @param resolve gives a shortcut's target.
    @param full give each program's path in place of its file name.
    """
    found = {}
    for folder in shortcut_folders() if folders is None else folders:
        for link in sorted(Path(folder).rglob("*.lnk")):
            name = link.stem
            if any(word in name.casefold() for word in SKIP):
                continue
            target = resolve(str(link))
            if target and PureWindowsPath(target).name.casefold() == "update.exe":
                target = started_by_updater(target, name)
            if not target or not target.casefold().endswith(".exe"):
                continue
            exe = PureWindowsPath(target).name.casefold()
            if not exe.startswith("unins"):
                found.setdefault(exe, (target if full else exe, name))
    return sorted(([key, name] for key, name in found.values()), key=lambda row: row[1].casefold())

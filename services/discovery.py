"""Lazy Windows discovery. Known folders are suggestions, never implicit grants."""
import os
import stat
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

from services import commands
from services.workspaces import program_problem

MAX_APPS = 512


def known_folders():
    from PySide6.QtCore import QStandardPaths as Q
    return {name: Q.writableLocation(kind) for name, kind in (
        ("desktop", Q.DesktopLocation), ("documents", Q.DocumentsLocation),
        ("downloads", Q.DownloadLocation), ("pictures", Q.PicturesLocation),
        ("videos", Q.MoviesLocation), ("music", Q.MusicLocation))}


def scoped_roots(scope, roots):
    if not scope:
        return tuple(roots)
    raw = known_folders().get(scope)
    if not raw or not commands.local_drive(Path(raw)):
        return ()
    root = commands.root_for(raw)
    if not root:
        return ()
    grants = [p for r in roots if (p := commands.root_for(r))]
    if any(root.is_relative_to(p) for p in grants):
        return (root,)
    return tuple(p for p in grants if p.is_relative_to(root))


@dataclass(frozen=True)
class Program:
    name: str
    path: Path
    identity: tuple


def trusted_program(raw):
    """Allow registered desktop executables only in ordinary installation roots.
    A registry value is not a command line; refuse links, args and network paths.
    """
    try:
        path = Path(raw)
        if (not commands.local_drive(path) or program_problem(str(path)) or
                any(word in path.stem.casefold() for word in ("uninstall", "unins", "setup", "installer", "updater", "update", "repair"))):
            return None
        bases = [Path(os.environ[k]) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432") if os.environ.get(k)]
        if os.environ.get("LOCALAPPDATA"):
            bases.append(Path(os.environ["LOCALAPPDATA"]) / "Programs")
        if not any(path.is_relative_to(base) and path != base for base in bases):
            return None
        for part in reversed((path, *path.parents)):
            if part == Path(path.anchor):
                continue
            info = part.lstat()
            flags = getattr(info, "st_file_attributes", 0)
            if stat.S_ISLNK(info.st_mode) or flags & commands.REPARSE:
                return None
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
            return None
        return Program(path.stem, path, commands.fingerprint(info))
    except (OSError, ValueError, TypeError, RuntimeError):
        return None


def programs(target, cancelled=lambda: False):
    """Inspect Windows App Paths registry, not shortcut payloads or PATH."""
    if sys.platform != "win32":
        return ()
    import winreg
    found = {}
    start = time.monotonic()
    examined = 0
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths", 0, winreg.KEY_READ | view) as key:
                    for at in range(MAX_APPS):
                        if cancelled() or examined >= MAX_APPS or time.monotonic()-start >= 2:
                            return tuple(found.values())
                        try:
                            name = winreg.EnumKey(key, at)
                        except OSError:
                            break
                        examined += 1
                        try:
                            with winreg.OpenKey(key, name) as item:
                                raw, type_ = winreg.QueryValueEx(item, None)
                            if type_ == winreg.REG_EXPAND_SZ:
                                raw = os.path.expandvars(raw)
                            p = trusted_program(raw) if type_ in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) else None
                            if p:
                                from windows import title_of
                                friendly = title_of(str(p.path))
                                if not commands.safe_words(friendly):
                                    friendly = p.name
                                if (commands.advanced_score(friendly, target) is not None or
                                        commands.advanced_score(p.name, target) is not None):
                                    found[p.path] = replace(p, name=friendly)
                        except (OSError, ValueError, TypeError):
                            continue
            except OSError:
                continue
    return tuple(found.values())


def launch(program):
    if sys.platform != "win32":
        return False
    current = trusted_program(str(program.path))
    if not current or current.identity != program.identity or current.path != program.path:
        return False
    try:
        # Fixed exact executable, no shell or transcript-supplied arguments.
        import subprocess
        subprocess.Popen([str(program.path)], cwd=str(program.path.parent), shell=False)
        return True
    except OSError:
        return False

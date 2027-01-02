"""Lazy Windows discovery. Known folders are suggestions, never implicit grants."""
import os
import re
import stat
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

from services import commands
from services.workspaces import program_problem, AUMID
from services import native_search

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
    registration: tuple = ()


@dataclass(frozen=True)
class PackagedProgram:
    name: str
    app_id: str

    @property
    def path(self):
        # In the confirmation UI, show the real registered ID rather than an
        # invented executable path.
        return self.app_id


def packaged(name, app_id):
    if not commands.safe_words(name) or not AUMID.fullmatch(app_id):
        return None
    if any(word in (name+" "+app_id).casefold() for word in (
            "terminal", "powershell", "command prompt", "registry", "security", "installer", "settings", "defender")):
        return None
    return PackagedProgram(name, app_id)


def icon_executable(value):
    """Registry DisplayIcon may be an exact EXE and optional icon index.
    Never accept a command line, argument, indirect resource, DLL or shortcut."""
    if not isinstance(value, str) or len(value) > 1024:
        return None
    match = re.fullmatch(r'(?:"([^"]+\.exe)"|([^",]+\.exe))(?:,-?[0-9]{1,5})?', value.strip(), re.I)
    if not match:
        return None
    return match[1] or match[2]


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
        if commands.skipped(path.name, info) or not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
            return None
        return Program(path.stem, path, commands.fingerprint(info))
    except (OSError, ValueError, TypeError, RuntimeError):
        return None


def programs(target, cancelled=lambda: False, include_packaged=True):
    """Inspect Windows App Paths registry, not shortcut payloads or PATH."""
    if sys.platform != "win32":
        return ()
    rank = commands.name_ranker(target)
    import winreg
    found = {}
    start = time.monotonic()
    examined = 0
    def entries(subkey):
        nonlocal examined
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view) as key:
                        for at in range(MAX_APPS):
                            if cancelled() or examined >= MAX_APPS or time.monotonic()-start >= 2:
                                return
                            try:
                                name = winreg.EnumKey(key, at)
                            except OSError:
                                break
                            examined += 1
                            try:
                                with winreg.OpenKey(key, name) as item:
                                    yield item, (hive, view, subkey + "\\" + name)
                            except OSError:
                                continue
                except OSError:
                    continue

    for item, registration in entries(r"Software\Microsoft\Windows\CurrentVersion\App Paths"):
        try:
            raw, type_ = winreg.QueryValueEx(item, None)
            if type_ == winreg.REG_EXPAND_SZ:
                raw = os.path.expandvars(raw)
            p = trusted_program(raw) if type_ in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) else None
            if p:
                from windows import title_of
                friendly = title_of(str(p.path))
                if not commands.safe_words(friendly):
                    friendly = p.name
                if (rank(friendly) is not None or
                        rank(p.name) is not None):
                    found[p.path] = replace(p, name=friendly, registration=(*registration, ""))
        except (OSError, ValueError, TypeError):
            continue

    for item, registration in entries(r"Software\Microsoft\Windows\CurrentVersion\Uninstall"):
        try:
            name, _ = winreg.QueryValueEx(item, "DisplayName")
            if not commands.safe_words(name) or rank(name) is None:
                continue
            raw, kind = winreg.QueryValueEx(item, "DisplayIcon")
            if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                continue
            path = icon_executable(os.path.expandvars(raw) if kind == winreg.REG_EXPAND_SZ else raw)
            p = trusted_program(path) if path else None
            if p:
                found.setdefault(p.path, replace(p, name=name, registration=(*registration, "DisplayIcon")))
        except (OSError, TypeError, ValueError):
            continue
    if include_packaged and not cancelled():
        for name, ident in native_search.start_apps(cancelled):
            p = packaged(name, ident)
            if p and rank(name) is not None:
                found.setdefault(ident, p)
    return () if cancelled() else tuple(found.values())


def registered(program):
    """Re-read the exact registry source captured during discovery."""
    if type(program) is not Program or len(program.registration) != 4:
        return False
    try:
        import winreg
        hive, view, key, value = program.registration
        with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as item:
            raw, kind = winreg.QueryValueEx(item, value or None)
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            return False
        if kind == winreg.REG_EXPAND_SZ:
            raw = os.path.expandvars(raw)
        path = icon_executable(raw) if value == "DisplayIcon" else raw
        return bool(path and Path(path) == program.path)
    except (ImportError, OSError, TypeError, ValueError):
        return False


def launch(program, active=lambda: True):
    if sys.platform != "win32":
        return False
    if type(program) is PackagedProgram:
        # Require the same current-user registration immediately before launch.
        if packaged(program.name, program.app_id) != program or (program.name, program.app_id) not in native_search.start_apps(lambda: not active()):
            return False
        try:
            from services.window_layout import Desk
            from services.workspaces import App
            if not active():
                return False
            Desk().launch(App("app:" + program.app_id, program.name))
            return True
        except (OSError, RuntimeError):
            return False
    if type(program) is not Program:
        return False
    if not active() or not registered(program):
        return False
    current = trusted_program(str(program.path))
    if not current or current.identity != program.identity or current.path != program.path:
        return False
    try:
        # Fixed exact executable, no shell or transcript-supplied arguments.
        import subprocess
        if not active():
            return False
        subprocess.Popen([str(program.path)], cwd=str(program.path.parent), shell=False)
        return True
    except OSError:
        return False

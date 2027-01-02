"""Bounded, read-only bridge to Windows' existing Search catalog and Start menu.

The fixed PowerShell scripts receive data on stdin; no user-controlled shell
argument, execution-policy bypass, network catalog or persistent index.
"""
import base64
import ctypes
import json
import re
import subprocess
import sys
import time
from pathlib import Path

MAX_ROWS = 160
MAX_OUTPUT = 512 * 1024
INDEX_TIMEOUT = 1.75
APP_TIMEOUT = 2.0

INDEX_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if ([Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') { throw 'STA required' }
$query = [Console]::In.ReadToEnd()
$conn = [System.Data.OleDb.OleDbConnection]::new('Provider=Search.CollatorDSO.1;Extended Properties="Application=Windows";')
try {
  $conn.Open()
  $cmd = $conn.CreateCommand()
  $cmd.CommandText = $query
  $cmd.CommandTimeout = 1
  $reader = $cmd.ExecuteReader()
  $rows = @()
  while ($reader.Read() -and $rows.Count -lt 160) {
    if (-not $reader.IsDBNull(0)) {
      $p = [string]$reader.GetValue(0)
      if ($p.Length -le 1024) { $rows += $p }
    }
  }
  $reader.Close()
  ConvertTo-Json -InputObject @($rows) -Compress
} finally { $conn.Dispose() }
"""
APPS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$rows = @(Get-StartApps | Select-Object -First 512 | ForEach-Object {
  if ($_.Name.Length -le 200 -and $_.AppID.Length -le 200) {
    @{name=[string]$_.Name; id=[string]$_.AppID}
  }
})
ConvertTo-Json -InputObject $rows -Compress
"""


def system_powershell():
    """Use the OS system directory, never PATH or an environment override."""
    if sys.platform != "win32":
        return None
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetSystemDirectoryW(buf, len(buf))
    if not 0 < n < len(buf):
        return None
    return Path(buf.value) / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def request(script, data="", timeout=INDEX_TIMEOUT, cancelled=lambda: False):
    if cancelled() or script not in (INDEX_SCRIPT, APPS_SCRIPT):
        return None
    exe = system_powershell()
    if not exe:
        return None
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    child = None
    try:
        deadline = time.monotonic() + timeout
        child = subprocess.Popen([str(exe), "-NoLogo", "-NoProfile", "-NonInteractive", "-Sta",
                                  "-EncodedCommand", encoded], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        payload = data.encode("utf-8")
        while not cancelled():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                output, _ = child.communicate(payload, timeout=min(.1, remaining))
                if cancelled() or time.monotonic() >= deadline or child.returncode or len(output) > MAX_OUTPUT:
                    return None
                result = json.loads(output.decode("utf-8-sig"))
                return result if isinstance(result, list) else None
            except subprocess.TimeoutExpired:
                payload = None
    except (OSError, ValueError, UnicodeError):
        return None
    finally:
        if child and child.poll() is None:
            child.kill()
            child.communicate()
    return None


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def query_for(roots, command):
    """Only validated local roots; fixed local catalog; no free-form SQL fragments."""
    from services import commands
    scopes = []
    for root in roots:
        root = commands.root_for(root)
        if root is not None:
            scopes.append("SCOPE=" + literal("file:" + root.as_posix()))
    if not scopes:
        return None
    where = ["(" + " OR ".join(scopes) + ")"]
    # Use a conservative alphanumeric filename hint, not arbitrary LIKE syntax.
    # Index hints do not replace the local fuzzy matcher or prove completeness.
    tokens = re.findall(r"[^\W_]+", command.target, re.UNICODE)
    if tokens:
        word = max(tokens, key=len)
        where.append("System.FileName LIKE " + literal("%" + word + "%"))
    criteria = getattr(command, "criteria", None)
    if criteria and criteria.extensions:
        extensions = [e for e in criteria.extensions if e in commands.DOCUMENTS]
        if extensions:
            where.append("(" + " OR ".join("System.FileExtension=" + literal(e) for e in extensions) + ")")
    order = {"recent": "System.DateModified DESC", "oldest": "System.DateModified ASC",
             "largest": "System.Size DESC", "smallest": "System.Size ASC"}.get(
                 getattr(criteria, "order", ""), "System.FileName ASC")
    return f"SELECT TOP {MAX_ROWS} System.ItemPathDisplay FROM SystemIndex WHERE " + " AND ".join(where) + " ORDER BY " + order


def candidates(roots, command, cancelled=lambda: False, runner=request):
    query = query_for(roots, command)
    if not query or cancelled():
        return None
    rows = runner(INDEX_SCRIPT, query, INDEX_TIMEOUT, cancelled)
    if rows is None or cancelled():
        return None
    # Even local catalog data is untrusted: no path examined here.
    return tuple(x for x in rows[:MAX_ROWS] if type(x) is str and 0 < len(x) <= 1024 and "\0" not in x)


def start_apps(cancelled=lambda: False, runner=request):
    rows = runner(APPS_SCRIPT, "", APP_TIMEOUT, cancelled)
    if rows is None or cancelled():
        return ()
    return tuple((r["name"], r["id"]) for r in rows[:512]
                 if type(r) is dict and set(r) == {"name", "id"}
                 and all(type(r[k]) is str and 0 < len(r[k]) <= 200 for k in r))

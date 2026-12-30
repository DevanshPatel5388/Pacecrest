"""Lets a phone in the same network reach Pacecrest through the Windows firewall.

Windows blocks a program for good when its question was closed, and a blocking rule always
wins. So the old rules of this program go first. Windows asks for permission before any of
this happens.
"""
import sys

RULE = "Pacecrest phone link"


def commands(program):
    """@return the netsh commands. Only devices in the same network may connect, and only by TCP."""
    return (f'netsh advfirewall firewall delete rule name=all dir=in program="{program}"',
            f'netsh advfirewall firewall add rule name="{RULE}" dir=in action=allow program="{program}" '
            f'protocol=TCP remoteip=localsubnet profile=any enable=yes')


def allow(program=None):
    """Ask Windows to run the commands as administrator. @return False when the person said no."""
    if sys.platform != "win32":
        return False
    import ctypes as c
    run = c.windll.shell32.ShellExecuteW
    run.restype = c.c_void_p
    line = " & ".join(commands(program or sys.executable))
    return (run(None, "runas", "cmd.exe", f'/d /c "{line}"', None, 0) or 0) > 32

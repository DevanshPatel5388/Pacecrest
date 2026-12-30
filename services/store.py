"""What is different when Pacecrest comes from the Microsoft Store.

A Store app cannot use the Run key of the registry to start with Windows. It asks Windows
for its startup task, which msix/AppxManifest.xml declares.
"""
import asyncio
import ctypes
import sys
import threading

TASK = "PacecrestStartup"
NO_PACKAGE = 15700          # APPMODEL_ERROR_NO_PACKAGE


def packaged():
    """@return whether this Pacecrest was installed as a package, as the Store does."""
    if sys.platform != "win32":
        return False
    length = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != NO_PACKAGE


def ask(change=None):
    """Read the startup task, or change it. @param change True, False, or None to only look.

    @return (it starts with Windows, the person or an administrator may change it here).
    """
    from winrt.windows.applicationmodel import StartupTask, StartupTaskState

    async def talk():
        task = await StartupTask.get_async(TASK)
        if change:
            await task.request_enable_async()
        elif change is False:
            task.disable()
        state = (await StartupTask.get_async(TASK)).state
        on = state in (StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY)
        return on, state in (StartupTaskState.ENABLED, StartupTaskState.DISABLED)

    answer = []

    def run():                  # WinRT must not be waited for on the thread of the window.
        try:
            answer.append((asyncio.run(talk()), None))
        except Exception as error:
            answer.append((None, error))
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(10)
    if not answer:
        raise OSError("Windows did not answer")
    if answer[0][1]:
        raise OSError(str(answer[0][1]))
    return answer[0][0]

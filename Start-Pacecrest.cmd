@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || goto failed
)
".venv\Scripts\python.exe" -c "import PySide6.QtMultimedia, icalendar, recurring_ical_events, tzdata, pypdf, winrt.windows.media.control, winrt.windows.media, winrt.windows.storage.streams, winrt.windows.foundation.collections" 2>nul || (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
)
start "" ".venv\Scripts\pythonw.exe" pacecrest.py
exit /b 0
:failed
echo Setup failed. Check Python 3.12 x64 with the py launcher and internet access.
pause
exit /b 1

@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .build || exit /b 1
set "PY=.build\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt pyinstaller || exit /b 1
"%PY%" -m unittest -v || exit /b 1
"%PY%" -c "import base64,pathlib; pathlib.Path('Vela.ico').write_bytes(base64.b64decode(pathlib.Path('icon.b64').read_bytes()))" || exit /b 1
"%PY%" -m PyInstaller --clean --noconfirm --windowed --onedir --name Vela --icon Vela.ico --collect-all winrt --collect-all tzdata --collect-all icalendar --collect-all recurring_ical_events --collect-all x_wr_timezone --add-data "icon.b64;." --add-data "ocr.ps1;." vela.py || exit /b 1
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" Vela.iss
exit /b %errorlevel%

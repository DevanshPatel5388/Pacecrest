@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .build || exit /b 1
set "PY=.build\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt pyinstaller || exit /b 1
"%PY%" -m unittest -v || exit /b 1
rem The encryption library loads python3t.dll, which PyInstaller does not find by itself.
set "MORE="
for /f "delims=" %%i in ('"%PY%" -c "import sys; print(sys.base_prefix)"') do if exist "%%i\python3t.dll" set MORE=--add-binary "%%i\python3t.dll;."
"%PY%" -m PyInstaller %MORE% --clean --noconfirm --windowed --onedir --name Pacecrest --icon assets\Pacecrest.ico --collect-all winrt --collect-all tzdata --collect-all icalendar --collect-all recurring_ical_events --collect-all x_wr_timezone --add-data "assets;assets" --collect-all pypdfium2 --collect-all cryptography --hidden-import _cffi_backend --collect-all pypdfium2_raw --add-data "ocr.ps1;." --add-data "convert.ps1;." pacecrest.py || exit /b 1
"%PY%" notices.py dist\Pacecrest || exit /b 1
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" Pacecrest.iss
exit /b %errorlevel%

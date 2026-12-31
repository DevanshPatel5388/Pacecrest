@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .build || exit /b 1
set "PY=.build\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt pyinstaller || exit /b 1
"%PY%" -X faulthandler -m unittest -v || exit /b 1
rem The speech reader is optional here. The build server makes it from the source of whisper.cpp first.
set "VOICE="
if exist voice\whisper-cli.exe set VOICE=--add-binary "voice\whisper-cli.exe;voice"
set "LLM="
if exist llm\llama-server.exe set LLM=--add-binary "llm;llm"
"%PY%" -m PyInstaller --clean --noconfirm --windowed --onedir --name Pacecrest --icon assets\Pacecrest.ico --collect-all winrt --collect-all tzdata --collect-all icalendar --collect-all recurring_ical_events --collect-all x_wr_timezone --add-data "assets;assets" --collect-all pypdfium2 --collect-all cryptography --hidden-import _cffi_backend --collect-all pypdfium2_raw --add-data "ocr.ps1;." --add-data "convert.ps1;." %VOICE% %LLM% pacecrest.py || exit /b 1
"%PY%" finish_build.py dist\Pacecrest || exit /b 1
"%PY%" notices.py dist\Pacecrest || exit /b 1
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" Pacecrest.iss
exit /b %errorlevel%

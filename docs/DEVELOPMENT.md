# Developer guide

## Run from source

1. Install 64-bit Python 3.12 or newer with the Python launcher (`py`).
2. Clone the repository and double-click `Start-Pacecrest.cmd`. The first start needs internet to install the packages in `requirements.txt` into a local `.venv`.

To see errors, run `.venv\Scripts\python.exe pacecrest.py`.

## Test

- `python -m unittest -v` runs the unit tests. Those that use windows run on offscreen Qt and leave the real clipboard alone.
- `windows_check.py` walks through the app on a real Windows desktop: notch, clipboard, to-do list, focus mode in Edge, Chrome and Firefox, and quick launch. It changes the clipboard, minimizes windows and closes browsers, so use it only on a build server.
- `installer_check.ps1` installs the new setup over a program with the old name. It is for the build server too.

Check by hand: real players, the camera, sleep and lock, several displays, scaling above 100%, and pasting images into Word and mail, battery messages on a laptop, Bluetooth headphones that connect and leave, answers with real AI keys, a real microphone, and the phone link with a real iPhone and Android phone, including the firewall question of Windows.

## Build the installer

`Build-Pacecrest.cmd` needs Inno Setup 6 in its default folder. It creates a separate `.build` environment, runs the tests, lets the built program check that it has every part (`finish_build.py`) and writes `dist\Pacecrest-Setup.exe`. The installer is for the current user and is not signed.

## Make a release

1. Set the same version in `version.py` and `Pacecrest.iss`, and push to `main`. A published release with a higher number makes older copies offer the update.
2. Create a draft release on GitHub with a new tag, such as `v0.7.0`.
3. Run the workflow **Pacecrest Windows** by hand and enter that tag. It builds, tests, and adds the installer and its SHA-256 file to the draft.
4. Check the draft and publish it. The download link in the README always points to the latest release.

## Behaviour worth knowing

- Conversion with Microsoft Office needs a PC that has it. The build server checks LibreOffice only, so try Word, Excel, PowerPoint and PDF to Word by hand.
- To convert a PDF, Word is told for that moment not to ask first (`DisableConvertPdfWarning`). The old setting is put back.
- Clipboard history drops the oldest unpinned entries beyond 24 items or an estimated 64 MiB.
- Use only made-up keys and card test numbers in tests. See [CLIPBOARD_SECURITY.md](CLIPBOARD_SECURITY.md).
- Windows does not always tell which program owns the clipboard, so the list of skipped programs is a help, not a guarantee.
- The size is `QT_SCALE_FACTOR`, set before Qt starts. That is why it needs a restart.
- A restored backup waits in `restore.waiting` and is put in place at the next start, before anything reads its files.
- *Live glass* keeps the backdrop moving. Windows then leaves the open notch out of screenshots and screen sharing.
- Text recognition uses the OCR built into Windows, and depends on the installed languages.
- The PDF editor keeps a protected file protected unless the person chooses otherwise. The new file is AES-256, and is reopened and checked before it gets its name. The owner password of the original is never known, so its restrictions are copied and locked with a random one.
- Merge and Split on the Shelf do not open files that need a password. A file with restrictions only loses them there.
- PDF and image jobs write to a new folder. A failed job may leave part of its output.

## Code layout

| Part | What it holds |
| --- | --- |
| `pacecrest.py` | Starts the app and connects pages, services and the notch |
| `ui/physics.py` | Springs with mass, stiffness and damping, friction, rubber bands, one shared clock |
| `ui/material.py` | Glass: blur, refraction by Snell's law, edge light by Fresnel, tint and shadow |
| `ui/elements.py` | `Element` and everything built on it: buttons, switches, sliders, tabs, cards |
| `ui/ink.py` | Text colours of the dark and the light look. Paint with these and `veil()`, never with fixed white, except on the black closed notch (`PAPER`) |
| `ui/notch.py` | The window that changes shape |
| `ui/player.py`, `ui/home.py`, `ui/clipboard.py`, `ui/settings.py` | Pages and players |
| `ui/tabs.py` | The tabs, the door to search, and the More page |
| `services/finder.py`, `ui/search.py`, `quick.py` | The search: matching, the box with its results, and the actions |
| `ui/status.py` | The line for messages |
| `ui/tuck.py` | Decides when the notch gets out of the way |
| `ui/window.py` | `GlassWindow`, the parent of the to-do list, its editor, alerts and reports |
| `ui/todo.py`, `ui/editor.py`, `ui/reports.py`, `tasks.py` | The to-do list, and the code that connects it |
| `services/launch.py`, `ui/launch.py` | Quick launch sites |
| `services/lyrics.py`, `ui/lyrics.py` | Finds synced lyrics and follows the song |
| `services/places.py`, `ui/today.py` | Weather and world clocks, and the Today page |
| `services/cities.py`, `ui/cities.py`, `assets/cities.json.gz` | The city search with its list. `tools/make_cities.py` renews the list |
| `services/voice.py`, `ui/voice.py` | The microphone, and who writes down the words. The build server makes `voice\whisper-cli.exe` from the source of whisper.cpp |
| `services/assistant.py`, `services/context.py`, `services/names.py` | The AI connections, the chosen AI and model, what of a chat goes to it, and readable model names. A new service needs one entry in `SERVICES`. See [ASK_REDESIGN.md](ASK_REDESIGN.md) |
| `ui/ask.py`, `ui/connect.py` | The Ask and Translate pages, and the selector, connect and connections panels |
| `services/phone.py`, `ui/phone.py`, `ui/qr.py`, `assets/phone.html` | The link with a phone: the server, its page on the PC, and the page the phone sees |
| `services/convert.py`, `convert.ps1`, `ui/documents.py` | Conversion with Office or LibreOffice, and the Documents page |
| `services/scans.py`, `ocr.ps1` | Searchable scans, pictures to PDF and smaller PDFs |
| `services/pdfedit.py`, `services/pdfview.py`, `ui/pdfeditor.py` | The PDF editor: the plan of pages, drawing them, and the window |
| `services/notes.py`, `ui/notes.py` | Quick notes |
| `services/shortcuts.py`, `Hotkeys` in `windows.py` | The keys that work everywhere |
| `services/power.py`, `Gauges` in `ui/status.py` | Battery and Bluetooth devices |
| `services/hud.py`, `services/soundwatch.py`, `services/system.py` | The System HUD: what shows first, and what Windows tells about sound, screen, power and lock keys. See [SYSTEM_HUD.md](SYSTEM_HUD.md) |
| `services/backup.py`, `services/again.py` | Backup and restore, and starting again. A new data file must be added to `FILES` |
| `ui/welcome.py` | The tour on the first start |
| `services/updates.py`, `version.py` | Asks GitHub for a newer version |
| `services/firewall.py` | The rule that lets a phone in. Windows asks for administrator rights |
| `services/single.py` | Lets only one copy run |
| `services/countdown.py`, `services/reminders.py` | Quick timers, and reminders before calendar events |
| `services/maths.py` | Works out a typed sum without running code |
| `services/former.py` | Brings over what was saved under the old name |
| `bundle.py` | Combines several clips into one paste |
| `services/sensitive.py` | The rules that recognise passwords and keys |
| `services/guard.py`, `services/hello.py` | What is kept, when the clipboard is emptied, Undo, and Windows Hello |
| `services/smart.py`, `clip_actions.py` | What kind a clip is, and the actions that fit it |
| `services/focus.py`, `services/browser.py`, `ui/focus.py` | Focus mode: the rules, the address bar reader, the cover and the list |
| `services/` | Media, volume, calendar, camera, the remembered track, and the to-do record with its timer |
| Other files | Clipboard history, shelf, projects, file tools and Windows integration |

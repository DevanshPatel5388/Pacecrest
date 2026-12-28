# Pacecrest

Version 0.7 • A click-to-open Windows productivity notch. Choose the display and top-edge position in Settings.

## Run on Windows 11

1. Install 64-bit Python 3.12 with the Python launcher (py). Extract the repository ZIP.
2. Double-click Start-Pacecrest.cmd. First launch needs internet to install the packages in requirements.txt into a local .venv. No administrator rights required.
3. Click the notch at the top center. Choose Exit Pacecrest in Settings, or in the tray menu, to stop it.

For debugging run `.venv\Scripts\python.exe pacecrest.py` from the extracted folder.

## Try the paste queue

Enable capture, then copy three separate images using Copy image or Snipping Tool. Click the notch, open Clipboard and Ctrl+click cards in the desired order. Queue replaces any previous queue. Copy next closes the notch and returns to your last window. Click the target document and press Ctrl+V. Repeat Copy next and paste for each item.

Explorer files use Shelf. Copy files in Explorer, choose Add copied files, select paths and Copy selected files. Paths must still exist. Tools operate on the current clipboard or selected history cards.

## Privacy and limits

Capture starts off. While enabled it can collect sensitive data from any app. Pause before copying secrets. Settings allows Windows process-name exclusions. These are best-effort because clipboard ownership can be unavailable. Explicit Snip and Shelf actions are manual. Do not rely on exclusions to protect secrets. Clear history removes Pacecrest's queue and captured items only. Clear Shelf and Snippets separately. Exit discards session state. Windows clipboard, history and sync remain independent.

History evicts oldest unpinned entries including queued items past 24 entries or 64 MiB estimated payload. This is not a process memory limit. The optional Windows paste shortcut sends Ctrl+V.

## Windows desktop and file tools

- The tray menu opens Pacecrest, pauses capture, clears history or exits. Fullscreen hiding can be switched off.
- On Shelf select PDF files to merge or one PDF to split into pages. Batch PNG converts selected images. Each job creates a new output directory. Failed jobs may leave partial output.
- See [Projects and Actions](PROJECTS.md) for protected project saves, mixed queues and unencrypted exports.

## What's new

- Pacecrest is the new name of Vela. On first start it copies your tasks, snippets, calendar link, last track and settings. The old files stay in place. Setup removes the old Vela program. Projects saved as .vela still open.
- Home has a quick launch row for up to 8 sites. Choose Add sites, type an address and an optional name. A click opens the site in your default browser. When you add a site, Pacecrest asks that site once for its icon. The list is encrypted for your Windows user.

- Copy several clips and paste them in one go. On Clipboard, click the circle on each card, or Ctrl+click, in the order you want. Choose Copy together, then press Ctrl+V once. Texts arrive as plain text, one per line. A mix with images arrives as rich text, so the destination must accept images, such as Word or a mail editor. Plain text boxes get the texts only.

- A task can have focus mode. While its timer runs, Pacecrest covers every program and site that is not on the task's list, and asks what to do: add it to the list for good, allow it for 5 minutes, or end focus for now. Pausing or finishing the timer ends focus mode.
- Turn it on where you add or change a task. Choose programs from the ones that are open, and type or paste sites. A site includes everything below it, so example.com also opens docs.example.com. Browsers open by themselves; only their sites are checked.
- Pacecrest reads the address bar of Chrome, Edge, Firefox, Brave, Opera, Vivaldi and similar browsers through Windows accessibility, only while focus mode is on. It does not read pages, and only keeps the sites you add. Blank tabs, local pages, common sign-in pages and parts of Windows are never covered.
- Focus mode is a reminder, not a lock. It does not close anything, and sound from a covered page keeps playing. A site that was installed as an app has no address bar and is not covered.

- A to-do list sits on the desktop, behind your windows. Give each task a length, the days it repeats and, if you like, a time to finish by. Start its timer from the list. The notch shows the countdown.
- One timer runs at a time. It pauses when the computer sleeps or is locked, so time away does not count. When the time is up, Pacecrest plays a sound, shows a card and checks the task off. You can undo that, or add 15 minutes.
- Drag the list to move it. Drag an edge, or use the arrows, to switch between the full list and a small card. Click a task to change or delete it. Settings can hide the list. The timer and the record keep working.
- Reports show a week or a month: planned and spent time, on time, late, partial, missed, and streaks. Export CSV saves the same days as a table. On time means done that day, before the finish time if there is one. Days when Pacecrest was closed are filled in the next time it starts.
- The list and its record are one file, encrypted for your Windows user. Nothing is sent anywhere. An exported CSV is not encrypted.
- When a window reaches under the closed notch, the notch shrinks to a thin line that lets every click through. Rest the pointer on the line to bring it back. The line shows the progress of the timer or the song. Ctrl+Alt+H hides the notch completely, and shows it again. Settings can turn tucking off.

- While a browser or player is publishing media to Windows (YouTube, Spotify and others), the notch widens into a mini player with cover art, progress, previous, play or pause, next and volume buttons. Scroll over it to change the system volume. Sites control which buttons work.
- When nothing is playing, the notch keeps the last track and where it was paused. While the player is still open, play resumes it. After it has been closed, play searches for the track on Spotify or YouTube. Only that one track is saved, encrypted for your Windows user. Turning the player off in Settings deletes it.

- The notch and the panel are one glass window. It rests as a small black notch and springs open into Home, Clipboard, Shelf, Snippets, Projects, Tools, Actions and Settings. Click it, pull it down, or press Ctrl+Alt+Space. Push it up, press Esc or click elsewhere to close it.
- Home shows the player with position and volume sliders, the next days with events from your calendar, and Read text, Snip and Mirror. Mirror uses the camera only while it is showing. No picture is saved.
- The glass is a blurred picture of the desktop taken when the notch opens. It never leaves the computer and is not saved. Live glass keeps it moving; Windows then leaves the open notch out of screenshots and screen sharing.
- To see events, add an .ics file or a private https iCal link in Settings. A link is read every 15 minutes. Besides that, only the icons of quick launch sites come from the internet. It is stored encrypted for your Windows user. Pacecrest cannot change your calendar.
- Settings offers three gradient palettes, glass opacity and reduced motion. Reduce motion removes the springs. Appearance, placement, full-screen hiding and application exclusions persist locally. Capture and automatic paste start off.
- Clipboard supports search, type filters and session stars. Stars protect clips from eviction until unpinned or cleared. Unselect and reselect to adjust order before queuing.
- Turn on Ctrl+Alt+F8 in Settings to send one queued paste per press while the panel is closed. Check the target first. An application may reject the paste after the queue advances. Use Copy next for manual control.
- Drop local files onto the closed notch, or use Shelf to keep named collections of paths. Ctrl-click to select several. Drag out to compatible targets.
- Snip captures the selected display. Drag a crop, then choose Redact, Arrow, Highlight or Box with keys 1–4. Drag to draw. Space hides the toolbar and Ctrl+Z undoes. Backspace undoes, Enter copies and Esc cancels.
- Tools exports PNG, JPEG or WebP where supported. Extract text uses local Windows OCR via PowerShell. Windows policy and installed OCR languages may affect availability. Text remains for review before copying.

## Windows packaging

Build-Pacecrest.cmd requires the Python launcher and Inno Setup 6 in its default Program Files (x86) location. It creates a separate .build environment, runs tests and builds dist/Pacecrest-Setup.exe with PyInstaller and Inno Setup. The installer targets the current user. The Windows workflow is configured to upload the unsigned installer on a successful build. No signed release yet.

## Verification

Run `python -m unittest -v` with PySide6-Essentials installed. The UI tests use offscreen Qt and skips Windows to avoid changing real clipboard data. Manually check click-only opening, Esc and outside dismissal, Word image paste order, Explorer paths, pause and clear, scaling, and top-edge overlap. Windows validation pending.

## Code layout

| Part | What it holds |
| --- | --- |
| `pacecrest.py` | Starts the app and connects pages, services and the notch |
| `ui/physics.py` | Springs with mass, stiffness and damping, friction, rubber bands, one shared clock |
| `ui/material.py` | Glass: blur, refraction by Snell's law, edge light by Fresnel, tint and shadow |
| `ui/elements.py` | `Element` and everything built on it: buttons, switches, sliders, tabs, cards |
| `ui/notch.py` | The window that changes shape |
| `ui/player.py`, `ui/home.py`, `ui/clipboard.py`, `ui/settings.py` | Pages and players |
| `ui/tuck.py` | Decides when the notch gets out of the way |
| `ui/window.py` | `GlassWindow`, the parent of the to-do list, its editor, alerts and reports |
| `ui/todo.py`, `ui/editor.py`, `ui/reports.py`, `tasks.py` | The to-do list, and the code that connects it |
| `services/launch.py`, `ui/launch.py` | Quick launch sites |
| `services/former.py` | Brings over what was saved under the old name |
| `bundle.py` | Combines several clips into one paste |
| `services/focus.py`, `services/browser.py`, `ui/focus.py` | Focus mode: the rules, the address bar reader, the cover and the list |
| `services/` | Media, volume, calendar, camera, the remembered track, and the to-do record with its timer |
| Other files | Clipboard history, shelf, projects, file tools and Windows integration |

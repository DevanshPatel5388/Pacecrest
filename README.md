<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
  <img src="docs/logo.png" alt="Pacecrest logo" width="112">
</picture>

# Pacecrest

**Stay in your flow.**

A glass notch for Windows 11 that keeps your music, tasks, clipboard and daily tools at the top of the screen, and out of your way.

### [Download for Windows](../../releases/latest/download/Pacecrest-Setup.exe)

[All releases](../../releases) · [Features](#features) · [Privacy](#privacy) · [For developers](docs/DEVELOPMENT.md)

<img src="docs/home.png" alt="Pacecrest open on its Home page, with a music player, calendar, quick tools and a row of sites" width="860">

</div>

## Install

1. **[Download Pacecrest-Setup.exe](../../releases/latest/download/Pacecrest-Setup.exe)** and run it. It needs no administrator rights.
2. If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**. Windows shows this because the installer is not signed yet. You can compare the file with the SHA-256 value on the [release page](../../releases/latest).
3. Pacecrest starts as a small black notch at the top of your screen. Click it, pull it down, or press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Space</kbd>.

You need 64-bit Windows 11. To remove Pacecrest, open Windows **Settings > Apps > Installed apps**.

## Features

| | |
| --- | --- |
| **Music controls** on the closed notch | **Daily to-do list** with timers, on your desktop |
| **Focus mode** for each task | **Reports** for the week and the month |
| **Clipboard history** with bulk paste | **Quick launch** for your favourite sites |
| **Screen snips**, text from pictures, file tools | **Calendar** events at a glance |

### A notch that shows what matters

<img src="docs/notch.png" alt="The closed notch at rest, with music, with music and a timer, and with a timer" width="860">

- Control YouTube, Spotify and other players without opening them: cover art, previous, pause, next and volume. Scroll over the notch to change the volume.
- Nothing playing? The notch keeps your last track, ready to resume.
- When a window reaches under the notch, it shrinks to a thin line that lets every click through. Rest the pointer on the line to bring it back.

### A to-do list on your desktop

<img src="docs/desktop.png" alt="A Windows desktop with the to-do list on the right and a countdown in the notch" width="860">

- Plan what you do every day, such as 2 hours of French and 1 hour of networking. Choose the days it repeats and a time to finish by.
- Start a task's timer and the countdown appears in the notch. The timer pauses while the computer sleeps or is locked.
- When the time is up, Pacecrest plays a sound and checks the task off. You can undo that, or add 15 minutes.
- Drag the list anywhere, or shrink it to a small card.

<div align="center">
<img src="docs/time-is-up.png" alt="A card that says the time is up, with buttons to start the next task, add 15 minutes or undo" width="420">
</div>

### Focus mode

<img src="docs/focus.png" alt="A video site covered by a card that asks whether to add it to the list of the current task" width="860">

- Choose the programs and sites that each task needs. While its timer runs, everything else is covered.
- Need something new? Pacecrest asks first. Add it to the task for good, or allow it for 5 minutes.
- Works with Chrome, Edge and Firefox. No browser extension needed.

<img src="docs/focus-list.png" alt="The task editor with the list of allowed programs and sites" width="860">

> Focus mode is a reminder, not a lock. It closes nothing, and sound from a covered page keeps playing. A site installed as an app is not covered.

### Reports

<img src="docs/reports.png" alt="A monthly report with time spent, a chart of hours per day, a coloured calendar and a table of tasks" width="860">

See your week or month: planned and spent time, tasks done on time, late, partial or missed, and your streaks. Export it all as a CSV table.

### Clipboard with bulk paste

<img src="docs/clipboard.png" alt="The clipboard page with two selected cards and a button to copy them together" width="860">

- Turn on **Enable capture** to keep the texts and images you copy, up to 24 items, until you exit.
- Select several cards, choose **Copy together**, and paste them all with one <kbd>Ctrl</kbd>+<kbd>V</kbd>. Pasting images needs a program that accepts them.
- Or queue them, and paste one after another.
- Search, filter and pin what you use often.

### And more

- **Quick launch:** up to 8 sites on Home. One click opens them in your default browser.
- **Snip:** capture part of the screen, then redact, highlight, or add arrows and boxes.
- **Read text:** copy the text out of any part of the screen. It works on your computer, without the internet.
- **Shelf:** drop files on the notch to keep them at hand, merge or split PDFs, and convert images to PNG.
- **Projects and Snippets:** collect clips, notes and files for a topic, and keep texts you reuse. See [Projects and Actions](PROJECTS.md).
- **Mirror:** a quick look in your camera before a call. No picture is saved.
- **Calendar:** show events from an .ics file or a private iCal link. Pacecrest cannot change your calendar.
- **Your style:** three colour palettes, glass strength, position, display and reduced motion.

## Shortcuts

| Keys | What they do |
| --- | --- |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Space</kbd> | Open Pacecrest |
| <kbd>Esc</kbd> | Close it |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>H</kbd> | Hide or show the notch |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>F8</kbd> | Paste the next queued item. Turn this on in Settings. |

## Privacy

Pacecrest has no account, no ads and no tracking.

- Your tasks, reports, snippets, sites and calendar link are saved only on your computer, encrypted for your Windows account. Files you export are not encrypted.
- Clipboard capture is off until you turn it on. The history is never written to disk, and it is gone when you exit. Pause capture before you copy passwords.
- During focus mode, Pacecrest reads the address bar of your browser, never the page. It keeps only the sites that you add.
- Pacecrest uses the internet for two things only: your calendar link, if you add one, and the icon of a site when you add it to quick launch. Playing a track whose player was closed opens a search for it in Spotify or your browser.

## Questions

<details>
<summary><b>The notch covers my browser tabs. What can I do?</b></summary>

It should shrink to a thin line when a window is under it. Check that **Tuck the notch away when a window is under it** is on in Settings. <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>H</kbd> hides the notch completely.
</details>

<details>
<summary><b>I used Vela. What happens to my data?</b></summary>

Pacecrest is the new name of Vela. Setup replaces the old program, and the first start copies your tasks, snippets, calendar link and settings. The old files stay as a backup. Projects saved as .vela still open.
</details>

<details>
<summary><b>Where is my data?</b></summary>

In `%LOCALAPPDATA%\Pacecrest`. Uninstalling does not delete it.
</details>

<details>
<summary><b>Something does not work. Where can I report it?</b></summary>

Open an [issue](../../issues) and describe what you did, what you expected and what happened. Leave out private information.
</details>

## Third-party software

Pacecrest uses Qt and Qt for Python (PySide6) under the GNU LGPL version 3, and other open-source software. See [third-party notices](THIRD-PARTY-NOTICES.md) for licenses and source links. Setup installs the same notices and license texts with the program.

## For developers

Pacecrest is written in Python with PySide6. The [developer guide](docs/DEVELOPMENT.md) explains how to run it from source, test it, build the installer and make a release.

<sub>The pictures were rendered by the app with sample data.</sub>

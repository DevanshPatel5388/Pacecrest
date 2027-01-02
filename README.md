<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
  <img src="docs/logo.png" alt="Pacecrest logo" width="112">
</picture>

# Pacecrest

**Stay in your flow.**

A glass notch for Windows 11 that keeps your music, tasks, clipboard and daily tools at the top of the screen, and out of your way.

### [Download for Windows](../../releases/latest/download/Pacecrest-Setup.exe)

[All releases](../../releases) · [Demo video](#demo) · [Features](#features) · [Privacy](#privacy) · [For developers](docs/DEVELOPMENT.md)

<img src="docs/home.png" alt="Pacecrest open on its Home page, with a music player, calendar, quick tools, the next task, the latest note and a row of sites" width="860">

</div>

## Demo

https://github.com/user-attachments/assets/1f50daf4-97cc-4ee4-a57c-3570f492c317

The Pacecrest interface in this video is drawn by the app's own code. The desktop, documents, names and figures around it are examples.

## Feedback and ideas

What would you like Pacecrest to do next? [Open an issue](../../issues/new) with your suggestion or feature idea.

## Install

1. **[Download Pacecrest-Setup.exe](../../releases/latest/download/Pacecrest-Setup.exe)** and run it. It needs no administrator rights.
2. If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**. Windows shows this because the installer is not signed yet. You can compare the file with the SHA-256 value on the [release page](../../releases/latest).
3. Pacecrest starts as a small black notch at the top of your screen, and a short tour shows you around. See it again with **Take the tour** in Settings.

<img src="docs/welcome.png" alt="The first step of the welcome tour, with a small moving picture of the notch" width="860">

You need 64-bit Windows 11. To remove Pacecrest, open Windows **Settings > Apps > Installed apps**.

## Features

| | |
| --- | --- |
| **Music controls** on the closed notch | **Daily to-do list** with timers, on your desktop |
| **Focus mode** for each task | **Reports** for the week and the month |
| **Clipboard history** sorted by kind, with bulk paste | **Quick launch** for your favourite sites |
| **Documents:** convert, read scans, make PDFs smaller | **PDF editor:** order, rotate, merge, split, add text, lock |
| **Screen snips** with redaction, and text from pictures | **Calendar** events at a glance |
| **Shelf** for files, PDFs and pictures | **Snippets** and **Projects** |
| **One search box** to find, run, work out or ask | **Quick actions** for copied text and pictures |
| **Synced lyrics** on the notch and on their own page | **Today:** weather in several cities, world clocks and your progress |
| **Ask** an AI you choose, or Qwen offline on your PC | **Translate** between 29 languages |
| **Phone link:** files, photos and text, both ways, no app | **Several AIs** that take over from each other |
| **Event reminders** with a button to join the meeting | **Quick timers:** type `10 min` in the search |
| **Quick notes** with one shortcut | **Battery and Bluetooth** at a glance |
| **Speak** questions, translations and notes | **City search** that forgives wrong spelling |
| **Dark or light glass** that takes the colours of the album cover | **Backup** with a password, to move to another PC |

### Home

<img src="docs/home.png" alt="The Home page, with the player on the left, the calendar in the middle, quick tools on the right, and the next task, the latest note and sites below" width="860">

Rest the pointer on the notch, click it, or pull it down. Home shows:

- **Player:** cover art, title and artist, previous, play or pause and next and a position slider with the time. The lyrics button is beside the title.
- **Calendar:** the month and a strip of days. Click a day or scroll to move. Below it is the next event of that day; click it to see the others. Without a calendar, it takes you to Settings to add one.
- **Quick tools:** **Read text**, **Snip** and **Mirror**.
- **Next task:** what comes next on your to-do list, with a button that starts or pauses its timer.
- **Latest note:** one click opens it.
- **Quick launch:** your sites in a row. The last tile adds, removes or reorders them.

Swipe sideways on a touchpad, or press <kbd>Ctrl</kbd>+<kbd>Tab</kbd>, to slide to the next page. Messages appear at the bottom for a moment. Beside them is the charge of your laptop, and of connected headphones that report it.

**Tabs:** Home, Today, Ask, Clipboard and Shelf are always there. **More** holds Notes, Phone, Documents, Snippets, Projects and Reports. Point at one and choose **Pin** to give it a tab, and drag tabs to change their order.

<img src="docs/more.png" alt="The More page with six cards" width="860">

### Search

<img src="docs/search.png" alt="The search box with results from projects, the clipboard and the shelf, and an offer to ask the AI" width="860">

Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Space</kbd> anywhere and type.

- Find clips, notes, snippets, tasks, projects, shelf files, sites and pages. <kbd>Enter</kbd> copies, opens or starts the chosen one.
- Run an action, such as snip the screen, add a task, format JSON or count words.
- Type a sum such as `15% of 80`, and <kbd>Enter</kbd> copies the answer.
- Type `10 min` or `tea 4 minutes` to start a quick timer. It counts down in the notch.
- Or send your words to the AI you connected. Nothing you type is sent anywhere unless you choose **Ask AI**.

#### Voice commands

Click the microphone in Search (or press **Ctrl + Alt + V**, configurable under Shortcuts).
Speak a short command, for example:

- **Open Networking folder**, **Open Assignment.pdf**, or **Find résumé**.
- **Open Calculator** or **Open Notepad**; open a previously saved site, note or project by name.
- **Resume French Study workspace**; choose the matching workspace to restore it through the existing confirmation and protection controls.
- **Start a 25-minute timer**, **Set volume to 40 percent**, **Pause music**, or **Take a screenshot**.

First select **Settings > Voice > Voice command locations and aliases** and add the local
folders you want Pacecrest to search. You can assign a personal name to a supported file
or folder inside those locations. Duplicate or approximate matches are shown for you to
choose; only a unique exact match from a completed search opens automatically. Say
“Open the first one” for a displayed choice, or use the keyboard or mouse.

Commands use the existing offline speech reader even if ordinary dictation is set to a
connected AI. The **57 MB** speech model must already be downloaded explicitly. There is
no automatic cloud fallback, no listening in the background and no whole-drive indexing.
The microphone stops after silence or after 20 seconds; closing the notch cancels the command.
Only approved local folders and supported document/media formats are searched. Hidden,
system, linked and network locations, executables and scripts are excluded. Folder grants
and aliases are encrypted for the Windows account and excluded from portable backups.
Removing a grant revokes access. Search limits may require selecting a smaller folder.
Voice commands do not execute arbitrary shell commands or destructive actions.

### A notch that shows what matters

<img src="docs/notch.png" alt="The closed notch at rest, with music, with music and a timer, and with a timer" width="860">

- Control YouTube, Spotify and other players without opening them: cover art, previous, pause, next and volume. Scroll over the notch to change the volume.
- A short message shows when something was copied or a task is done. The ones that matter come out over a window for a moment, and your clicks still reach the window.
- Open the notch for a position slider.
- Nothing playing? The notch keeps your last track, ready to resume.
- Rest the pointer on the notch to open it. It closes when you leave. Over a window it waits for a click, so it never gets in the way of your tabs.
- When a window reaches under the notch, it shrinks to a thin line that lets every click through. Rest the pointer on the line to bring it back.

### System HUD

<img src="docs/hud.png" alt="The closed notch showing the volume, the volume below music, the brightness below a timer, and Caps Lock" width="860">

- Volume, mute, microphone mute and the device that plays, brightness of a laptop screen, charger, battery saver and low battery, Bluetooth devices, Caps, Num and Scroll Lock, and the progress of recordings, conversions, downloads and phone transfers.
- Music and timers stay where they are. The change gets a row below them and then goes.
- The most important message goes first, and holding a key moves one bar.
- Windows still shows its own volume popup. Pacecrest leaves it alone. Brightness of external monitors is not shown. More in [docs/SYSTEM_HUD.md](docs/SYSTEM_HUD.md).

### Lyrics that follow the song

<img src="docs/lyrics.png" alt="The lyrics page, with the cover on the left and the line being sung lit up on the right" width="860">

- The line being sung lights up, and the page glides along. Click a line to jump to it.
- The closed notch shows the current line under the player. You can turn that off in Settings.
- A song out of time? Move its lines **Earlier** or **Later** in steps of 0.1 seconds. Pacecrest remembers the correction for that recording, and **Reset** or **Settings > Clear saved lyrics timing** removes it.
- Lines follow the position the player reports to Windows. When a player reports none, the words are shown without a highlight instead of guessing.
- Open them with the lyrics button on Home. They come from [LRCLIB](https://lrclib.net), a free community library, so some songs are missing. Lyrics are off until you turn them on.

### Quick notes

<img src="docs/notes.png" alt="The Notes page with three notes on the left and an open note on the right" width="860">

- Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>N</kbd> anywhere and type. The note is saved as you write.
- Find it again with the search, by any word in it.
- Deleted one by mistake? **Undo delete** brings it back.

### Speak instead of typing

<img src="docs/voice.png" alt="The Notes page while the microphone listens, with a red microphone button" width="860">

- Click the microphone on **Ask**, **Translate** or **Notes**, and speak. A question is sent, and a text is translated, as soon as you stop speaking.
- Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>M</kbd> anywhere to speak a note. Press it again when you are done. Take your time: a note waits through pauses, for up to 5 minutes.
- Choose who writes it down in **Settings > Voice**:
  - **This PC:** free and private. It needs one download of 57 MB, and your voice never leaves your computer.
  - **My connected AI:** Groq, Gemini, Mistral or OpenAI. More accurate, above all in other languages. Your voice is sent to that service.
- Pacecrest listens only after you click, and stops when you click again or close the notch. Recordings are not kept.

<img src="docs/voice-settings.png" alt="The Voice settings, with the choice of who writes down what you say, the language and a download button" width="860">

### Dark, light and in between

<img src="docs/light.png" alt="The Home page in the light look, tinted by the album cover" width="860">

- Choose dark glass, light glass, or the same as Windows.
- The glass takes on the colours of the album cover while music is shown.
- Make everything larger, or turn on stronger contrast for clearer text.

### Today

<img src="docs/today.png" alt="The Today page with the weather in one of four cities, a world clock that scrolls and a ring that shows progress on the to-do list" width="860">

- **Weather:** now and the next five days, for up to 12 cities. Swipe the card to go to the next city, like on a phone. You can also drag it, turn the mouse wheel over it, or click a dot.
- **°C or °F:** one click on the card changes between Celsius and Fahrenheit.
- **World clock:** the time in up to 24 cities. A longer list scrolls.
- **Find a city as you type.** A list opens with the best matches, their time and their region. Beside each one, choose **+ Weather** or **+ World clock**. With the keyboard, <kbd>↑</kbd> <kbd>↓</kbd> choose a city, <kbd>Tab</kbd> changes where it goes, and <kbd>Enter</kbd> adds it.
- **Wrong spelling is fine:** "Tornto" finds Toronto and "Ahemdabad" finds Ahmedabad. Older names and other scripts work too, such as Bombay or मुंबई. Add a country or region to be exact: `London, Canada`.
- The list has 34,000 cities and is part of Pacecrest, so typing sends nothing. For a smaller place, choose **Search online**.

<img src="docs/cities.png" alt="The Today page while a misspelled city is typed, with a list that offers to add Ahmedabad to the weather or to the world clock" width="860">

- **To-do today:** how much of your plan is done, and what comes next.

### Ask an AI

<img src="docs/ask.png" alt="The Ask page with a conversation answered by two different AIs, and the box to type in with the model beside it" width="860">

- Ask a question, typed or spoken, and watch the answer appear. The search can send a question too. <kbd>Enter</kbd> sends, <kbd>Shift</kbd>+<kbd>Enter</kbd> starts a new line, and **Stop** ends an answer.
- **One chat, any AI:** choose the AI and the model beside the box, also in the middle of a chat. Under each answer is who gave it, with **Copy**, **Copy code** and **Retry**.
- **Your chat stays yours:** when a chat has messages from an AI on your PC and you switch to an online one, Pacecrest asks first. Choose **Include conversation context**, **Send only the new message** or **Cancel**.
- **Copied text:** press the clipboard button in the box, then **Summarize**, **Fix writing**, **Draft a reply** or **Explain**, or ask your own question about it. Nothing is taken from the clipboard before that.
- **Connect without leaving the chat:** the selector has **Connect another AI**. What you typed stays.
- **Use your ChatGPT plan, without a key:** with ChatGPT Plus or Pro, connect **ChatGPT** and sign in on OpenAI's page. Questions count toward your plan. **Manage usage** shows how much Pacecrest used and lets you set a limit.
- **Open in Claude, without a key:** with the Claude app on your PC, your question opens there. Press <kbd>Enter</kbd> in Claude, and the answer appears in Claude. A free account is enough. Very long text is shortened to fit.
- **Many AIs, your choice:** Google Gemini, Groq, OpenRouter, Mistral, Cerebras, OpenAI, Claude, DeepSeek, xAI Grok, any other service that speaks the OpenAI chat format, or Ollama and LM Studio on your own PC. The first five can be used for free, within daily limits. These online services need your own key.
- **Automatic fallback, if you want it:** it is off until you turn it on under **⋯ > Connections**. Then another AI answers when the chosen one cannot, and a line tells you which. Another online AI and the earlier messages each need their own switch. Paid services never step in, and a question for an AI on your PC never goes online.
- **Test all** shows which of your keys work now.

<img src="docs/connections.png" alt="The Connections panel with three connected AIs, their preferred models and the switch for automatic fallback" width="860">

- **Qwen on your PC, free and offline:** choose **Connect another AI**, then **Qwen on this PC**, pick a model and press **Download**. Pacecrest suggests one for your memory. The download happens once. After that it answers without the internet, for example on a flight.

  | Model | Download | Memory of the PC | Good for |
  | --- | --- | --- | --- |
  | Qwen3.5 0.8B | 0.5 GB | 4 GB or more | Fastest, short questions |
  | Qwen3.5 2B | 1.3 GB | 6 GB or more | Rewriting and summaries |
  | Qwen3.5 4B | 2.7 GB | 8 GB or more | Everyday writing and translation |
  | Qwen3.5 9B | 5.7 GB | 16 GB or more | Better answers, help with code |

  Without a connection, choose Qwen beside the box, or turn on automatic fallback and it steps in by itself. The first question takes longer while the model loads. It is closed after 3 minutes without a question to free the memory. A small model knows less than the online AIs and can be wrong more often. It cannot look anything up.
- **Chat history:** **+** starts a new chat and keeps the old one. **⋯ > Chat history** opens, or deletes, your last 100 chats. They are saved encrypted on this PC only.
- AI can be wrong. It cannot see your screen or change anything on your PC.

### Translate

<img src="docs/translate.png" alt="The Translate page with French on the left and English on the right" width="860">

Type or paste up to 5,000 characters and press <kbd>Enter</kbd>, or click the microphone and speak. It finds the language by itself. **Swap** translates the result back. Translate uses the AI you connected on the Ask page.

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

- Choose allowed programs from those installed on your PC, or browse to one.

> Focus mode is a reminder, not a lock. It closes nothing, and sound from a covered page keeps playing. A site installed as an app is not covered.

### Reports

<img src="docs/reports.png" alt="A monthly report with time spent, a chart of hours per day, a coloured calendar and a table of tasks" width="860">

See your week or month: planned and spent time, tasks done on time, late, partial or missed, and your streaks. Export it all as a CSV table.

### Documents

<img src="docs/documents.png" alt="The Documents page with six tiles, from To PDF to Smaller PDF, and two finished files" width="860">

Drag documents to the notch and drop them on a tile, or click a tile to choose files.

- **To PDF:** Word, Excel, PowerPoint, OpenDocument, CSV and text files.
- **To Word:** a PDF becomes a file you can edit. Simple layouts come out best. A scan gives you its text only.
- **Read a scan:** a scanned PDF or a photo of a page becomes a PDF whose text you can search and copy. It looks the same. Windows reads the text on your PC, so check important words and numbers.
- **Pictures to PDF:** choose several pictures and each gets its own page.
- **Smaller PDF:** shrinks the pictures inside, for mail and uploads. Text stays sharp. A digital signature does not survive.
- For To PDF and To Word, Pacecrest uses the Microsoft Office on your PC. Without it, install the free [LibreOffice](https://www.libreoffice.org). Text files need neither, and a PDF still gives you its text.
- New files go next to the original, which is never changed. Drag them from the list to where you need them.

<img src="docs/pdf-editor.png" alt="The PDF editor with small pages on the left and a page with added text on the right" width="860">

**Edit PDF** opens a window where you drag pages into order, rotate or delete them, add another PDF, put text on a page, save only some pages, or lock the new file with a password (AES-256). A PDF that was protected stays protected: you can keep its password (the default), set a new one, or remove it after confirming. You choose the name and folder, and no file is replaced. Form fields and digital signatures may not work in the new file.

### Your phone

<img src="docs/phone.png" alt="The Phone page with a QR code, two files for the phone and one from it" width="860">

Move photos, videos, files, text and links between your PC and an iPhone or Android phone. The phone needs no app.

1. Open **More > Phone** and choose **Start the link**.
2. Scan the code with the camera of your phone and open the page.
3. Your PC asks if you really want to connect. Choose how long to keep the connection, then **Connect**. The phone gets nothing before that.
4. Send photos or files from the phone, or drop files on the notch and save them on the phone. Text from the phone lands on your clipboard.

- Both need the same Wi-Fi. Files go straight from one to the other, not over the internet. Files from the phone go to **Downloads > From phone**.
- **Stay connected.** Keep the connection until it is unused for 15 minutes, for 24 hours, or until restart. Quitting Pacecrest or restarting the PC always ends it.
- **Disconnect** at any time, with the button on the Phone page of the notch or on the phone. The old code never works again.
- **The page does not open?** The Phone page shows the steps for **iPhone** and for **Android**.

  <img src="docs/phone-help.png" alt="The Phone page before a phone is connected, with a QR code and the steps for an iPhone" width="820">

  1. On the PC, choose **Allow in firewall** on the Phone page, then **Yes**. This adds one rule, for devices in your own network only.
  2. On the phone, turn off mobile data and any VPN. Do not use a guest Wi-Fi, because it keeps devices apart.
  3. On an iPhone or iPad, open the page in Safari, which needs no permission. For Chrome or another browser, turn it on in **Settings > Privacy & Security > Local Network**. A VPN app must be off, or allow the local network.
  4. On Android 17, allow Chrome to reach your network: **Settings > Apps > Chrome > Permissions > Nearby devices**.
  5. Still nothing? Some routers keep devices apart. Turn on the hotspot of your phone (iPhone: **Settings > Personal Hotspot > Allow Others to Join**), connect the PC to it, and scan the new code.
  6. If the PC shows several networks under the code, choose the one your phone is in.
- The link is not encrypted, so use a Wi-Fi that you trust, above all when you keep it for a long time. Its address holds a random key, and only the one device that you said yes to can use it. Pacecrest keeps the key in memory only and saves it nowhere. **Copy address** also leaves it out of the clipboard history. The browser of your phone may remember the address, but it stops working when the connection ends.

### Clipboard with bulk paste

<img src="docs/clipboard.png" alt="The clipboard page with a selected JSON clip and the actions that fit it" width="860">

- Turn on **Enable capture** to keep the texts and images you copy, up to 24 items, until you exit.
- To have it on every time, choose **Always keep my clipboard history** in the welcome tour, or in **Settings > Privacy and backup**. The history itself is never written to disk, except what you pin.
- Select several cards, choose **Copy together** and paste them all with one <kbd>Ctrl</kbd>+<kbd>V</kbd>. Pasting images needs a program that accepts them.
- Or choose **Paste one by one**, and paste them one after another.
- The buttons follow what you select: format and check JSON, clean tracking from a link, make a QR code, open a file path, compare or merge two texts, and ask your AI to summarize or explain. A result is shown first and copied only when you choose.
- Select a picture to read its text, scan a QR code, mark it up, make it smaller or save it as PNG, JPEG or WebP.
- **Passwords and keys** that Pacecrest recognises are not kept, and leave the Windows clipboard after a minute. It cannot recognise every one. See [clipboard privacy](docs/CLIPBOARD_SECURITY.md).
- **Clear history** can be undone for 10 seconds, for ordinary text and files only.
- Clips are sorted into text, links, colours and images. A colour such as `#0A84FF` shows its shade.
- Type to search, pick with <kbd>↑</kbd> <kbd>↓</kbd> and copy with <kbd>Enter</kbd>.
- Pin what you use often. Pinned clips stay after a restart, and when you clear the history.

### Quick launch, calendar and mirror

- **Quick launch:** up to 8 sites on Home. One click opens them in your default browser. Add, name, reorder or remove them.
- **Calendar:** show events from an .ics file or a private iCal link, and move between days. Five minutes before an event a card reminds you, with a button to join a Zoom, Google Meet, Teams or Webex meeting. Pacecrest cannot change your calendar.
- **Mirror:** a quick look in your camera before a call. No picture is saved.

### Snip and read text

<img src="docs/snip.png" alt="A screen capture with a hidden booking code, a highlight, a box and an arrow" width="860">

- Drag to capture part of the screen, then redact, highlight, or add arrows and boxes. **Copy** puts the result on your clipboard.
- Press <kbd>1</kbd> to <kbd>4</kbd> to pick a tool, <kbd>Ctrl</kbd>+<kbd>Z</kbd> or <kbd>Backspace</kbd> to undo, <kbd>Space</kbd> to hide the toolbar, <kbd>Enter</kbd> to copy and <kbd>Esc</kbd> to cancel.
- **Read text** copies the words out of any part of the screen, ready to paste. It works on your computer, without the internet.

### Shelf

<img src="docs/shelf.png" alt="The Shelf page with five files, two of them selected, and buttons to merge, copy and remove them" width="860">

- Drop files on the notch to keep them at hand, or add files you have copied.
- Sort them into named collections.
- Drag files back out into any app.
- Select files to see what you can do with them: copy the files or their paths, take them off the Shelf, merge PDFs, split a PDF into pages, or convert pictures to PNG.

### Snippets

<img src="docs/snippets.png" alt="The Snippets page with three saved texts" width="860">

Keep the texts you type often, such as an address or a reply. Write on the right, and it is saved as you type. Double-click a snippet to copy it. Snippets stay after a restart.

### Projects

<img src="docs/projects.png" alt="A project named Trip planning with two notes and a file" width="860">

- Collect clips, notes, links and files for one topic, and put them in order.
- Choose **Paste one by one**, and paste the items one after another.
- Save a project to open it later on the same Windows account, or export it as a folder of readable notes and pictures. The export is not encrypted.

More detail: [Projects and actions](PROJECTS.md).

### Settings and tray menu

<img src="docs/settings.png" alt="The Settings page with seven groups on the left and the options for the look on the right" width="860">

- **Look:** dark or light, three colour palettes, size, opacity, tint from the album cover, see-through, live glass (leaves the open notch out of screenshots), stronger contrast and reduced motion. A new size needs a restart, which one button does for you.
- **Notch:** choose the display and the top centre, left or right. Tuck the notch away under windows and hide it in full screen. **Start with Windows** starts Pacecrest when you sign in.
- **System HUD:** choose which changes of Windows the notch shows, for how long, and whether over full screen apps.
- **Voice:** choose who writes down what you say, and your language.
- **Shortcuts:** choose your own keys. Pacecrest tells you when another app already uses them.
- **New versions:** Pacecrest tells you when there is one, and opens the download page. It never installs anything by itself. You can turn this off.
- **Private apps:** clipboard capture and shortcut paste ignore the programs you list. Common password managers are listed already.
- **Tray icon:** open Pacecrest, search, write or speak a note, hide or show the notch, add a task, open reports, pause capture, clear the history or exit.

### Backup

**Settings > Privacy and backup** saves your tasks, reports, notes, snippets, shelf lists, pinned clips, sites, cities, calendar link and settings in one file, locked with a password you choose. Restore it on this or another PC.

- Without the password nobody can open the file, not even you.
- Your AI key and saved projects are not in it. Enter the key again on the new PC, and export projects to move them.
- Files on the Shelf are links, so copy the files themselves too.
- Restoring replaces what is there. Pacecrest first moves the old data to `before-restore` in its data folder. The folder of an earlier restore is kept with its date in the name.

## Shortcuts

| Keys | What they do |
| --- | --- |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Space</kbd> | Open or close the search |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> | Speak a local voice command |
| <kbd>Esc</kbd> | Close it |
| <kbd>Ctrl</kbd>+<kbd>Tab</kbd> | Next page. Add <kbd>Shift</kbd> to go back |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>N</kbd> | Write a quick note |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>M</kbd> | Speak a note, and stop |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>H</kbd> | Hide or show the notch |
| Your choice | Paste the next queued item. Off until you choose keys for it. |

Change the keys that work everywhere in **Settings > Shortcuts**.

<img src="docs/shortcuts.png" alt="The Shortcuts settings with a box for the keys of each action" width="860">

## Privacy

Pacecrest has no account, no ads and no tracking.

- Your tasks, reports, notes, snippets, shelf file lists, sites and calendar link are saved only on your computer, encrypted for your Windows account. Files you export are not encrypted.
- Clipboard capture is off until you turn it on. The history is gone when you exit and is never written to disk, except for the clips you pin. Those are saved encrypted. Passwords and keys that Pacecrest recognises are not kept at all, and are removed from the Windows clipboard after a minute. It cannot recognise every one, and Windows and other programs can still keep what you copy. Details: [clipboard privacy](docs/CLIPBOARD_SECURITY.md).
- A backup is a file that you make yourself. It is encrypted with your password (AES-256) and is sent nowhere.
- Volume, brightness, battery, Bluetooth and lock key messages come from Windows. Pacecrest installs no keyboard hook and reads no typed keys. Nothing about your devices is stored or sent.
- Documents are converted and edited on your computer. Nothing is uploaded.
- During focus mode, Pacecrest reads the address bar of your browser, never the page. It keeps only the sites that you add.
- Pacecrest uses the internet for what you add or turn on: your calendar link, the icon of a site when you add it to quick launch, lyrics, weather and AI. Besides that, it asks GitHub once a day whether there is a newer version. Turn that off in **Settings > Privacy and backup**.
- **Lyrics** are off until you turn them on. Then the title and artist of what you play, videos under 15 minutes included, go to lrclib.net. Lyrics are never saved. If you correct the timing of a song, Pacecrest keeps that number on this PC, encrypted, under a fingerprint of the recording rather than its name.
- **Weather** sends the coordinates of the cities you add to it to open-meteo.com. The world clock sends nothing. The name you type is sent there only when you choose **Search online**. Pacecrest does not read your location.
- **Voice:** the microphone is on only between your click and the next one, or until you close the notch. With **This PC**, your voice never leaves your computer. With **My connected AI**, the recording goes to that service under its own terms. Pacecrest keeps no recording.
- **Voice commands in Search** always use the offline speech reader. They search only folders you grant and keep no command history or persistent file index. Folder grants and aliases are encrypted for your Windows account and can be revoked under Settings > Voice.
- **Ask and Translate** do nothing until you connect a service. Then what you ask or translate goes straight to the AI shown beside the box, under that service's own terms. A question takes the last messages of its chat along. Messages that stayed on your PC go to an online service only after you say yes, until Pacecrest closes. Copied text is sent only when you add it. Google may use what you send on its free tier to improve its products. Another AI answers for the chosen one only if you turn on automatic fallback; it is off at first, and paid services are never used that way. With Qwen on this PC, Ollama or LM Studio, nothing you ask leaves your PC, except with an Ollama model that is marked as cloud. Downloading a Qwen model gets it from huggingface.co. Your keys are saved encrypted. Your last 100 chats are saved encrypted on this PC, until you delete them under **Chat history**. They are not part of a backup.
- **ChatGPT sign-in** happens in your browser, on OpenAI's page. Pacecrest never sees your password and cannot read your ChatGPT chats. It keeps your email address and the sign-in encrypted on this PC. **Disconnect** ChatGPT under **Connections** to sign out.
- **Open in Claude** hands your question to the Claude app on your PC. Nothing is sent before you press <kbd>Enter</kbd> there.
- **Phone:** the link is off until you start it. Your PC then serves one page inside your own network. A device gets access only after you say yes on the PC, and only one device can be connected. Only the files and text that you add to it can be opened. The key of the connection is never saved. Nothing goes over the internet.
- If the player was closed, the play button opens Spotify, when installed, and resumes it. Without the app, a song from Spotify's web player reopens the web player, where you press play. Other tracks open a search.

## Questions

<details>
<summary><b>The notch covers my browser tabs. What can I do?</b></summary>

It should shrink to a thin line when a window is under it. Check that **Tuck the notch away when a window is under it** is on in Settings. <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>H</kbd> hides the notch completely.
</details>

<details>
<summary><b>I have an older version. What happens to my data?</b></summary>

Run the new setup over it. Your tasks, notes, snippets, calendar link and settings stay, also from the first versions. Saved projects still open.
</details>

<details>
<summary><b>Where is my data?</b></summary>

In `%LOCALAPPDATA%\Pacecrest`. Uninstalling asks whether to delete it, and keeps it unless you choose Yes.
</details>

<details>
<summary><b>Something does not work. Where can I report it?</b></summary>

Open an [issue](../../issues) and describe what you did, what you expected and what happened. Leave out private information.
</details>

## Third-party software

Pacecrest is free and open source under the [MIT License](LICENSE).

Pacecrest uses Qt and Qt for Python (PySide6) under the GNU LGPL version 3, and other open-source software. See [third-party notices](THIRD-PARTY-NOTICES.md) for licenses and source links. Setup installs the same notices and license texts with the program.

## For developers

Pacecrest is written in Python with PySide6. The [developer guide](docs/DEVELOPMENT.md) explains how to run it from source, test it, build the installer and make a release.

<sub>The pictures were rendered by the app with sample data.</sub>

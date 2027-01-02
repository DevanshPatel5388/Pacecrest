# Smart Workspaces

Save a working setup once and resume it with one click. This page holds the audit, the design, the threat model and the limits.

## Audit: what already existed

| Part | What it does | Use here |
| --- | --- | --- |
| `projects.py`, `project_store.py` | Notes, clips and file references. Kept in memory, saved only to a DPAPI file the person chooses | A workspace refers to a saved project file. Nothing is copied |
| `project_store.protect` | Windows DPAPI for the current user | Encrypts `workspaces.dat` |
| `windows.py` | Window enumeration, lock state, program names | Reused for capture and restore |
| `services/installed.py` | Programs from Start menu shortcuts | Choosing programs by hand |
| `services/hello.py` | Real Windows Hello prompt | Protected workspaces |
| `services/finder.py` | Search rows | "Resume ..." results |
| `services/todo.py` | Tasks with one timer | Optional task |
| `services/launch.py` | Sites on Home (opens links only) | Not changed. It does not start programs |

## Plan

* `services/workspaces.py`: data model, validation, encrypted store.
* `services/window_layout.py`: all Windows calls and the display arithmetic.
* `services/restore.py`: resume steps, driven by a timer. No thread, nothing runs when idle.
* `ui/workspaces.py`: list, details, preview, editor and progress.
* The Projects tab gets a Projects / Workspaces switch. No new tab. Home shows up to three workspaces. Search finds them.

Layout: a searchable list on the left. On the right: name, a drawing of the screen, what opens, **Resume**, and a menu (edit, duplicate, pin, delete).

## Data flow

1. **Capture** runs only on a click. It reads window rectangles, window state, display sizes and the program's path. It reads no titles, pages, tabs, documents, command lines or pictures of the screen.
2. The person ticks what to keep. Nothing is ticked in advance.
3. The workspace is checked, then written to `workspaces.dat`, encrypted with DPAPI, with an atomic write.
4. **Resume** checks every target again, then starts programs without arguments and without a shell, places windows, and opens the chosen files and links.

Nothing is sent anywhere. No AI service receives workspace data.

## Stored data

Name, icon, pin and protection flags, dates; per program its path or Store app id and the window's relative position; chosen files, folders and links; and references (ids) to a project file, a note, snippets and a task. No file contents. Deleting a workspace removes it from the file. An Undo button can bring it back until Pacecrest exits.

Workspaces are **not** part of Pacecrest backups. Their paths and screen positions belong to one PC.

## Threat model

| Threat | Measure | What remains |
| --- | --- | --- |
| Someone at an unlocked PC | Optional protected workspace: Windows Hello before details, change or resume | Names stay visible. A person using your account can start programs without Pacecrest |
| Reading the file | DPAPI, current user only | Programs running as you can decrypt it |
| Changed or damaged file | DPAPI integrity, strict schema and size limits; an unreadable file is set aside | |
| Commands hidden in a workspace | No arguments, no shell. Shells and script hosts are refused. Files are limited to known document types | A document can still exploit a flaw in its own viewer |
| Replaced program | Full local path only; network and temporary folders refused | Pacecrest does not verify signatures. A replaced file at the same path would start |
| Secrets in links or paths | Links with user names, tokens, keys or signatures are refused. Paths are never logged | Detection cannot know every secret |
| Network paths leaking sign-in data | UNC paths refused | Mapped drive letters are allowed |
| Elevated programs | Never asks for elevation. Elevated windows are not captured or moved | |
| Unattended runs | Resume needs a click, stops when Windows locks, and has no schedule | |

## Dependencies and licences

No new dependency, service or paid item. Windows APIs through `ctypes`; the interface uses PySide6, which Pacecrest already ships. No PowerToys code is used; only the idea of workspaces.

## Limits

* Documents open in their default app. A workspace cannot choose the app for a document.
* Websites open in the default browser. Browser tabs are not captured or arranged.
* When a program has several windows that cannot be told apart, they are left where they are.
* File Explorer windows are not captured. Add the folder instead; it opens but is not arranged.
* Store apps can only be added by capturing them.
* Programs without a Start menu shortcut must be captured while open.
* A program that hands over to another process may be reported as not ready.
* A layout is best effort. Some apps set their own size.
* A protected workspace is a check in Pacecrest, not separate encryption.

## Testing on Windows

1. Open two programs, such as Word and a browser. Arrange them.
2. Projects > Workspaces > New > Capture current setup. Tick both. Save.
3. Close them. Press **Resume**.
4. Repeat with a second monitor, then unplug it and resume.
5. Turn on **Protected**. Resume must ask Windows Hello. Cancel must do nothing.

## Measured

| What | Result | How |
| --- | --- | --- |
| Capture (reading open windows) | 1 ms with one program open | Windows build server |
| Resume of one program, placed | 0.6 s | Windows build server |
| Save / load 50 workspaces | 3 ms / 7 ms, without DPAPI, 46 KB | Linux |
| New page, Python memory | about 23 KB, not counting Qt's own | Linux, 50 workspaces |
| Idle work | None: the only timer runs while a workspace opens | Test and Windows check |
| Installer size | about 54 KB larger than the build from `main` | Windows build server |

Startup time and idle CPU of the whole app were not measured separately.

## What has been checked

* **Automated tests** (`test_workspaces.py`, 29): rules, encryption stand-in, damaged and newer files, placement arithmetic for several displays, resume with a pretend PC, and the screens.
* **Real Windows, on the build server** (`windows_check.py`): displays, finding and leaving out a program, placing a window, DPAPI storage, starting it again in place, no second copy.
* **Not checked yet:** a real Windows Hello prompt, two monitors, other scaling, sleep and lock during a resume, Store apps, elevated programs, the dialogs used by hand, a screen reader and high contrast.

## Outstanding

Layout templates, quick actions, recommendations, reminders and undo of window positions are not built. The README does not describe workspaces yet.

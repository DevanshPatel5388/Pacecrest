# Voice commands — implementation and verification

Original base: `ea5a3d6358432e5cd8a531ac47762042c7641729` (main).
Main advanced during the implementation; the feature branch now also incorporates
`a4d34813d4d61956079e4372bff4762fafa09487` (Smart Workspaces and lyrics fixes).
The integration changed only the feature branch.
No new runtime dependency, external service, paid API or model is introduced.

## Using the feature

1. Open Settings → Voice. Download the existing offline voice reader/model if needed.
2. Open **Voice command locations and aliases**. Add a specific folder (for example
   Documents or a course folder), then close settings. An alias is optional.
3. Press **Ctrl+Alt+V** (configurable) or use the microphone in Search.
4. Say “Open Networking folder” or “Open Assignment.pdf”. An exact unique match from
   a completed search opens via Qt's local-file launcher. “Find” always shows results.
   Ambiguous or approximate matches require the user to select a result.

![Offscreen Qt search with two synthetic folders](voice-commands-search.png)

The image is from the running Qt application in the Linux offscreen environment,
using synthetic local folder names. It is not a Windows screenshot.

Other supported actions: opening saved sites, notes and projects, Calculator and
Notepad, starting/stopping a quick timer, volume adjustment, media controls, and
starting the existing screenshot tool. “Resume French Study workspace” shows a
workspace choice; choosing it invokes the existing protected workspace flow.

## Security decisions

- The existing speech engine is forced into local mode for Search, independently of
  the user's normal dictation setting. Its existing conversion temporarily writes
  a WAV file and removes it after use. A command is limited to 20 seconds.
- Command text is not offered to Ask AI or saved as conversation history. Closing
  Search, leaving the page or locking the computer cancels outstanding work and
  discards results. No cloud fallback is available.
- Search requests use explicit folder grants, an on-demand name-only traversal
  off the UI thread, limits of 25,000 entries, 16 levels, approximately 3 seconds
  and seven displayed matches. No persistent file index, file-content access or
  Windows Search dependency is introduced.
- Reject remote drives, linked/reparse paths, hidden/system/private locations,
  arbitrary path/URL speech, executables, scripts and shortcuts. Safe file types are
  allowlisted; revalidate against current grants before making the open request.
  File contents and user-configured file associations are not guaranteed safe;
  Windows filesystem permissions and normal application security still apply.
- Folder grants and aliases use the application's existing Windows-account DPAPI
  protection, not QSettings or portable backups. Removing grants removes dependent
  aliases; damaged permission data fails closed.
- A small built-in app allowlist is intentionally narrower than arbitrary app execution.
  Workspace restoration always requires explicit selection, even with one exact
  match. It invokes the existing workspace page so Windows Hello protections and
  the existing restore validation are preserved. Voice is not authentication.

## Test results

Environment: Linux, Python 3.12.16, PySide6 6.12.1, offscreen Qt.
Installed the repository's existing declared dependencies; no dependency changes.

| Check | Result |
| --- | --- |
| Initial focused `QT_QPA_PLATFORM=offscreen python -m unittest test_commands test_search test_voice` | 40 tests: 39 passed, 1 Windows-only DPAPI/path-policy check skipped (11.747 s) |
| Final integrated `QT_QPA_PLATFORM=offscreen python -m unittest test_commands test_search test_voice test_workspaces test_lyrics test_media` | 110 tests: 108 passed, 2 Windows-only checks skipped (21.569 s) |
| Broad regression run `QT_QPA_PLATFORM=offscreen python -m unittest discover -v` | 324 tests on the implementation before final small UI/test refinements: 320 passed, 2 skipped, 2 failed (279.151 s) |
| Baseline `test_documents.ConvertTest.test_libre_office` | Same failure reproduced on unchanged base: regenerated Word document does not contain the expected text |
| Baseline `test_phone.PhoneTest.test_one_copy` | Same failure reproduced on unchanged base: local single-instance IPC returns false |
| Python compilation and `git diff --check` | Passed |
| Offscreen UI inspection | Search field, microphone, two ambiguous matches and path labels rendered from the actual application |
| Synthetic 4,000 small files in 25 directories and a Networking folder | Exact name search completed in about 208 ms; missing-name search about 108 ms in this environment |

The final integrated suite includes a synthetic microphone click/transcription
handoff, offline-provider dispatch checks with cloud and network entry points
mocked to reject use, exact/ambiguous file matching, aliases, permissions and
revocation, blocked file types/symlinks, stale results, cancellation, timer
behavior, persistence wiring, explicit workspace selection and command privacy. On Linux the native voice
reader process and Windows Explorer dispatch are substituted in these tests.

## Still needs a Windows smoke test

- Physical microphone and real installed whisper-cli transcription.
- Windows Explorer/default-application opening, Calculator and Notepad launching.
- Windows global shortcut registration, default audio endpoint and media commands.
- Real Windows DPAPI storage and NTFS reparse/junction behavior.
- Native Windows dialog and multiple-DPI appearance.

This is a review branch, not a release. No merge to main or publication was requested.

## Phase 2: Universal intents

The voice command feature branch now includes the expanded [Universal Intent and Action Engine](UNIVERSAL_INTENTS.md), with contextual search, bounded workflows, security review, integration contract and test evidence.

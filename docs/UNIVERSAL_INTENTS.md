# Universal intent and action engine — Phase 2

Branch: **feature/voice-commands**, based on Phase 1 `fffd288a66d42e18d182d2e4d99ced7e3f08d77a`.
This is an isolated feature branch, not a release or a merge into main.

## User experience

Open Search (Ctrl+Alt+Space), type a recognized command and select **Run command**
with Enter, or use its microphone. A normal non-command search still finds
Pacecrest resources. Voice recognition uses the existing offline reader.
Choose folders explicitly in Settings → Voice command locations. Common folders
are offered in the same dialogue, using the OS's actual folder locations rather
than assuming a drive letter. A redirected folder that cannot pass the local-drive
and reparse checks is not silently added.

Examples of the grammar (replace names with your own):
- "Could you bring up my research folder?"
- "Find the spreadsheet I edited yesterday."
- "Find the largest videos in Downloads."
- "Find a text file mentioning quarterly revenue."
- "Find my latest presentation and open its containing folder."
- "Find my résumé and copy its file path."
- "The one from last month", then "Open it."
- "Open the second result", "Next page", "Previous page".
- "Launch Firefox app", "Switch to Firefox", "Open Bluetooth settings".
- "Clear context" or "Cancel search".

Results use the existing compact list, keyboard arrows and Enter. A partially
scanned list is a non-interactive preview; the final list is selectable. The
controller shows five matches per page with previous/next controls, explains
matching reason/date/location and marks incomplete results. Dates refer to the
filesystem modification time, not application usage or download timestamps.
A download request narrows to Downloads; no browser history is consulted.
"About" matches topic words in names, not semantic document contents.
A screenshot query uses an image extension and filename heuristic.

A plain typed/spoken explicit exact **unique** result in a complete permitted
search retains Phase 1's quick opening behavior. Other matches, planned workflows,
inferred wording and model suggestions require user selection. Copying a file
path requires a separate confirmation, with history exclusion metadata and
the existing clipboard privacy expiry (when enabled). Registered executables
require their own confirmation and show the actual path. Workspace selection
continues into the existing protected workspace review/restore path.

## Architecture and capability contract

| File | Role |
| --- | --- |
| `services/intents.py` | Frozen Intent, Criteria, Result; compositional grammar, dates, synonyms, types, references, validation; restricted JSON suggestion decoder |
| `services/commands.py` | Existing shared bounded search engine extended with fast normalized ranker, filters, local literal content reads, identity checks, partial previews |
| `services/discovery.py` | Lazy Known Folders, scope intersection, App Paths discovery and exact registered executable validation |
| `services/intent_actions.py` | Typed file capability registry, validated plan executor, resource capability metadata |
| `ui/commands.py` | One session, bounded context, stale job rejection, approvals, provider opt-in, resource routing |
| `ui/search.py` | Explicit typed command row and existing keyboard/mouse UI |

Plain names, aliases, token and accent matches, prefixes, fuzzy filename
matches, explicit filters and recent/oldest/largest/smallest ordering. More
advanced rank uses the same backend, not a second index or duplicate NLP
daemon. File search is at most 25,000 entries, 16 levels and ~3 seconds per
cooperative scan, at most 70 retained results and 5 visible per page. Time
and entry budgets are checked throughout, but cannot interrupt an individual
blocking OS call. Explicit content queries read UTF-8-compatible TXT, MD, CSV,
JSON and XML as literal bytes (no parsing/active content); up to 256 KiB per
file and 8 MiB total per search, with truncation and unsupported formats marked
as incomplete. No content/index database is created. File content is not
interpretation input. Directories and unsupported executable/macro types are
excluded from content reads.

### Registry

`Capability` defines ID, description, target types, input schema, permission,
risk, handler name, cancellation behavior and result schema. `REGISTRY` contains
only composable file actions. `RESOURCE_REGISTRY` defines named resources with
resource-specific resolvers and dispatch; Phase 1 device actions remain
explicit typed handlers.

| Capability | Target and approval |
| --- | --- |
| Find / filter / literal content | Approved local root, no external API |
| open | Identified supported document or folder; scope/identity check |
| parent | Identified document or folder; parent must independently be within grant |
| metadata | Selected path, modification, size; local display |
| copy_path | Selected path, explicit confirmation, clipboard history exclusions |
| app | Fixed Calculator/Notepad or verified installed App Paths EXE; explicit selection and confirmation for registered app |
| switch | Visible supported non-private window; selection, re-enumeration, OS focus request |
| site | Previously saved HTTP(S) site, existing URL validation |
| note / project | Existing Pacecrest resource ID/name |
| workspace | Existing verified workspace review, protected by existing restore/Windows Hello flow |
| setting | Fixed allowlist for display, sound, Bluetooth, microphone privacy |
| utility | Fixed Pacecrest page IDs |
| timer / stop_timer / volume / snip / play / pause / next / previous | Phase 1 deterministic device operations, no arbitrary args |

Plans contain at most three different same-entity steps; an open/parent step
must be last. Search discovers an identity before dispatch. The entire sequence
is validated before doing anything, each step checks the live session, current
grant and fingerprint again, and copying requires consent. Failure/cancellation
stops the remaining steps and returns completed step IDs. No invented rollback:
opening an app or copying may have already happened. Multi-entity plans and
unrelated conjunctions are rejected rather than partially executed.

### Keshav adapter

Existing Keshav adapter at `feature/keshav-voice-vision-assistant`
`fb5eec344321e00c2270b304c2f45c3060d289c0` calls
`panel.voice_commands.spoken(text)` after its review; that entry point remains
compatible. It should open Search only if not already open (the current
`open_search()` toggles it), and pass only user-reviewed/verbatim commands.
For a model-generated suggestion, use:

```python
from services.intents import Intent

# Connect once; events are path-free and should not be automatically forwarded
# to an external model. "searching" is a progress state.
panel.voice_commands.resolved.connect(on_command_result)
panel.voice_commands.submit_intent(Intent("find", "quarterly review", "file"))
```

`submit_intent` is the untrusted adapter boundary. It validates exact dataclass
types and fields, forces suggested provenance, discards caller display text,
allows only single-target search/open/switch proposals, and never executes
automatically. For actual operations, user selects in the notch. The return
value is an immediate `Result`; worker completion emits `resolved`. States:
searching, success, multiple_matches, clarification_required,
permission_required, unsupported, not_found, cancelled, partial, execution_failure.
The record carries state, short message, count, completeness and completed IDs.
Neither raw paths nor documents are serialized in the structured message.
Actual file details stay in local UI. Workspace review means review opened,
not that its applications were restored. On close/leave/lock or 120 seconds,
the search context is discarded. Closing or cancellation invalidates worker
generation and stale callbacks. No global conversation history is created.

## Security and privacy review

- Folder grants and personalized aliases reuse existing account-encrypted storage;
  new locations require the explicit picker. No whole-drive or profile-parent grant.
- Reject UNC/device/network paths, system/private dirs, reparse/junction/symlink
  components, hidden/system entries, unsupported executable document types,
  raw paths/URLs in intents and unsupported steps. Known folder suggestions do
  not grant access.
- Stable local file identity includes volume/device, file id/inode, mode and
  (for files) size and nanosecond modified time. Re-check before each operation
  and after the consent dialog. File opens use an OS path, so there is still a
  residual check-to-open race with another local process; this is not a
  sandbox/security boundary against a malicious process running as the user.
  Default file handlers and document contents are outside Pacecrest's control.
- App discovery uses registry App Paths default values and existing version
  description, not shortcut payloads or arbitrary command strings. Only executable
  paths under actual Program Files or LocalAppData/Programs are eligible;
  shell/script/install/update programs are excluded. Revalidate registration-derived
  path identity at launch. No elevated execution requested, no shell, no args.
  Windows may deny foreground switching. Existing window enumeration excludes
  private/system/elevated contexts; HWND reuse and Windows focus rules are residual risks.
- Only explicit transcript interpretation uses the existing selected provider;
  user reviews exact transcript and chooses Yes. No other files, names, paths,
  results, history or audio sent; no fallback to another provider. Existing
  secret classifier blocks suspected credentials; it is heuristic, not DLP.
  Strict response JSON accepts only a search name/type. Review suggestion
  before search; never executes directly. A provider may bill the user's own
  configured account; no mandatory provider, service, subscription or dependency.
  Cancellation discards late response but cannot retract already sent text or
  instantly terminate blocked provider I/O. Never paste secrets into a transcript.
- No background filesystem crawl, persistent result history, autonomous learning,
  destructive operations, shell execution or new third-party code/dependencies.
  Context and result list are ephemeral; Clipboard path copy excludes supported
  history mechanisms, but other apps running as the user can read a live clipboard.
- Stop via "Cancel", close notch / Esc existing notch dismissal, or lock PC.
  Running local searches cancel cooperatively; OS operations already dispatched
  cannot be undone. Permissions are rechecked once more before execution.

## Evaluated but deliberately not implemented yet

Windows Search can query the existing system index through its OLE DB provider
and Search SQL (Microsoft [querying programmatically](https://learn.microsoft.com/en-us/windows/win32/search/-search-3x-wds-qryidx-overview),
[Search SQL](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-windowssearch-entry)).
That would improve large-library/full-text results and avoid a custom index.
Here Linux cannot exercise COM/OLE DB, index scope, offline/redirected data,
query escaping or ACL behavior. Do not ship an unverified provider; the scanner
is deliberately bounded. When added, scope escaping and post-validation of
every returned path are mandatory, and index coverage must be disclosed.
No claim of exhaustive Windows-index, binary PDF/Office content, semantic
search, recent-usage telemetry, cloud placeholders, arbitrary removable/network
locations, full Start Menu or Store-app discovery, or complete natural language.
The program list is limited to registered supported desktop apps, not every app.
The containing-folder action opens the folder, not a selected Explorer item.
Multi-document metadata is visible in the result list; per-file planned actions
are explicitly selected. No arbitrary multi-entity workflow, unsupervised
desktop control, or cross-session/context learning.

## Test and performance evidence

Run `python -m unittest test_intents test_commands test_search test_voice test_workspaces test_lyrics test_media`
(Windows use normal Python; Linux set QT_QPA_PLATFORM=offscreen). See
`test_intents.py`: 180 distinct held-out synthetic instructions (162 supported
phrases and 18 intentional clarification cases), 30 generated exact Unicode/entity
resolutions, dates, bounded content reads, cancellation, ambiguity, pagination,
injection/path traversal, stale/revoked identity, partial plans, typed command UI,
follow-up resolution, no automatic adapter launch, explicit provider consent and
secret handling. These measure deterministic test-fixture outcomes, not broad
human-language or native Windows accuracy; provider and Windows launch mocked
in Linux UI tests.

Phase 1 targeted baseline: 110 tests, 108 passed, two skipped (Linux).
Phase 2 targeted results and full suite results are in `docs/UNIVERSAL_INTENTS_TESTS.txt`.

Performance: `python tools/benchmark_intents.py fffd288`. Synthetic Linux
directories, same host and matched exact name; first timed run not a truly
cold disk cache, median of two repeats, milliseconds. This run was during
regression testing and is indicative, not a production guarantee.

| Entries | Phase 1 first/repeat | Phase 2 first/repeat |
| ---: | ---: | ---: |
| 250 | 11.08 / 10.82 ms | 9.39 / 7.13 ms |
| 2,500 | 147.38 / 104.45 ms | 68.31 / 60.93 ms |
| 15,000 | 681.76 / 599.49 ms | 368.30 / 417.44 ms |

Each test found the exact target in a complete scan. 1,000 parse average
0.174 ms; 100 mocked file dispatches averaged 0.872 ms; Python heap peak
303,880 bytes for repeated 250-entry scans, retained delta 7,552 bytes after
GC across ten more searches; idle isolated core process CPU 0.058 ms over
250 ms. This does not measure the full notch idle RAM/CPU, actual app launch,
microphone inference, truly cold Windows filesystem latency or COM search.
Raw benchmark output: `docs/UNIVERSAL_INTENTS_BENCHMARK.json`.

## Windows acceptance checklist (not yet executed)

- Windows 10/11 standard non-admin account, alternate install drive, localized
  and redirected Known Folders, Unicode and long paths; approve/revoke folders.
- Click microphone; speak diverse natural commands, misspellings, dates, mixed
  names. Test typed command, ambiguity, paging, copy-path confirmation, actual
  clipboard histories (including Undo), focus switching, app confirmation,
  fixed Settings links, workspace Hello.
- Test offline with NIC disconnected, unavailable local reader; optional
  configured provider only after consent, cancellation while pending.
- Verify local PDF/document opens, file replaced between results and click,
  junction/symlink, UNC, mapped drive, offline OneDrive placeholder, inaccessible
  directory. No admin prompt or shell invocation.
- Check Esc, collapse, lock, context expiry, repeated searches; test elevated,
  private app windows and malicious shortcut/registry values.
- Run Windows packaging smoke test and resource profiling (idle entire notch,
  true cold/warm search and first preview, actual launch, and 100k+ library with
  Windows Search if later implemented). Check rounded UI at 100%, 150%, 200%
  DPI and screen reader labels.

## Integration

Main and Keshav/Claude branches untouched. Phase 1 already shares `pacecrest.py`,
voice and shortcuts with Keshav; resolve any future changes together, maintain
one voice reader and one action dispatcher. New Phase 2 changes principally
touch `services/commands.py`, `ui/commands.py`, `ui/search.py` and new modules,
not provider or microphone implementations. Test the actual integrated
Keshav adapter after its branch is merged; no merge is performed here.

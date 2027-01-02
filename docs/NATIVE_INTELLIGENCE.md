# Phase 3 — Windows Native Intelligence and Advanced Universal Search

**Development branch:** `feature/voice-commands`, based on
`01c553f06ef0704e4788e5490e9ac61327cd48bb` (Phase 2). Draft PR #20 remains
unmerged. No new package, model, API key, background index, paid service, or
Windows privilege change.

## User-facing behavior

Use the existing Search microphone or type a command and select **Run command**.
Keep granting explicit local folders through Voice command locations.

- “Find PDFs about network security” — literal text within supported PDFs.
- “Find the spreadsheet containing quarterly revenue” — stored spreadsheet text.
- “Find the presentation mentioning onboarding” — slide text.
- “Find documents mentioning a phrase” — supported PDF, Word, OpenDocument and
  plain-text formats. This is literal/accent-insensitive matching, not semantic AI.
- “Find my budget spreadsheet” — existing filename ranking and metadata filters;
  newer modification times break ties between equally ranked names.
- “Launch Firefox app” — registered desktop apps, including additional uninstall
  registry DisplayIcon candidates; “Launch Photos app” — eligible packaged
  Start menu registrations. Every discovered app requires explicit selection and
  confirmation, as before.

The existing notch UI remains compact. Search results show matching reasons,
date, location and Windows-index provenance. Partial content reads, unavailable
index and incomplete search coverage are surfaced. An index result never makes
an incomplete search eligible for automatic opening.

## Native search architecture

`services/native_search.py` is an on-demand bridge to the **local** Windows
Search catalog via the built-in Windows PowerShell and .NET OLE DB provider.
It does not start indexing, modify the catalog, connect to remote catalogs,
change UAC, or require a new dependency. It calls the executable in the
OS-reported system directory, never a PATH executable, with a fixed encoded
script and bounded data on stdin. No arbitrary transcript or code runs; no
execution-policy bypass. Query text is assembled from fixed SQL clauses,
escaped canonical folder scopes, conservative alphanumeric filename tokens,
allowlisted file extensions, and predefined ordering columns. The query
returns at most 160 path strings and no indexed document text.

The existing bounded local filesystem search remains the primary route:
it often completes quickly and includes unindexed items. A partial local scan
uses the native index to supplement results from larger libraries. This is
a deliberate conservative strategy rather than claiming index completeness.
Native query timeout is 1.75 seconds, followed by up to .75 seconds for candidate
validation; the original scan is limited to ~3 seconds/25,000 entries/16 levels.
These are cooperative/time-limited budgets; individual OS calls and process
startup may add latency. When unavailable or denied by policy, the local
partial result remains. The existing pagination and cancellation are reused.

Every returned path is untrusted: lexical scope rejection **before** path
probes, followed by existing canonical grant, type, attribute, link and identity
checks. Local filters and ranking are reapplied; duplicates are removed.
A fuzzy/typo match may not be found through the conservative indexed filename
hint, and index queries can omit stale, unindexed or unsupported items.
No indexed results are persisted or transmitted.

Official API references:
- [Windows Search SCOPE and DIRECTORY](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-folderdepth)
- [Windows Search LIKE](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-like)
- [Windows Search SQL syntax](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-windowssearch-entry)

## Document content

`services/document_search.py` uses the existing PDFium dependency for
searchable PDF text and the standard library for Office/OpenDocument archive XML.
Supported binary formats: PDF, DOCX, XLSX, PPTX, ODT, ODS, ODP. DOCX paragraphs,
PPTX slide paragraphs, XLSX stored cell values and referenced shared strings,
ODF text paragraphs/headings. No formulas calculated, no external relationships
followed, no macro execution, no OCR, no document rendering, no archive extraction
to disk. UTF-8 and BOM UTF-16 plain text are supported under the existing limits.
Binary .doc/.xls/.ppt, password-protected, scanned PDFs, non-UTF-8 archive XML,
some complex internal Office layouts and unsupported formats may be skipped.
Searchable text is not universal semantics.

Limits: 2 MiB binary input per document, 8 MiB aggregate raw content per search,
2 MiB selected uncompressed archive XML, 512 archive members, 256 Ki characters,
16 PDF pages, ~1 second per spawned parser. ZIP entry size, duplicates, encrypted
members, DTD and entity declarations are rejected/skipped. File bytes, not a
user-provided file path, are passed to a child parser; the child returns exactly
two bytes representing match/partial. A child is cancelled/terminated on timeout.
No document text appears in a tool result, log or provider request. PyInstaller
entry calls freeze_support before Qt initialization (see
[PyInstaller multiprocessing guidance](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#multi-processing)).
This is process isolation, **not** an OS sandbox or hard native memory cap.
Native PDFium security, very large PDFs and Windows packaging need validation.
A partial parser result remains partial. No background OCR or persistent cache.

## Application discovery

The existing App Paths reader is retained with a bounded shared registry scan.
Uninstall registration **DisplayIcon** entries can add a candidate only if
the display name matches and the value is an exact EXE path (optional integer
icon index), not a command line, shortcut, URL or installer. The existing
trusted installation roots, denylist and fingerprint checks remain.

Explicit app queries may additionally use the fixed current-user
`Get-StartApps` command. Only strict packaged application IDs accepted by the
existing workspace AUMID grammar are eligible; known sensitive/system/shell
app labels are excluded. No arbitrary desktop shell IDs or shortcut payloads
are executed. Reconfirm the exact current-user name/ID before launch; reuse
`Desk.launch` for the existing AppsFolder activation. User confirmation still
shows the actual path or ID. Some Start Menu desktop apps, Store apps,
portable apps and app aliases are not discoverable; do not promise universal
coverage or publisher verification.
[Microsoft Get-StartApps](https://learn.microsoft.com/en-us/powershell/module/startlayout/get-startapps)
and [AUMID documentation](https://learn.microsoft.com/en-us/windows/configuration/store/find-aumid).

## Security changes

- Scope check before touching an index candidate; recheck canonical target.
- Reject hard-linked ordinary files and offline/recall-on-open/recall-on-data
  placeholders, in addition to existing reparse, hidden and system exclusions.
- File fingerprint includes change/creation timestamp, size and identity;
  document read verifies the opened descriptor and rechecks the result.
- All parser inputs bounded, no arbitrary shell or dynamic SQL execution from
  user/model strings. Static Windows scripts are read-only; failure is safe.
- Index metadata and package registration are **hints**, not authority.
  User-level malware can still alter registrations/paths or read live clipboard;
  a default OS file handler still has the residual check-to-open race.
- No user data, content, paths or history sent to a new service. Existing AI
  interpretation remains separately consent-gated.
- No persistent ranking/usage telemetry. Mod-time tie break is deterministic
  and local; explicit aliases retain their prior precedence.

## Windows acceptance (not executed on Linux)

Use a **standard non-admin** Windows 10/11 account with an existing indexed
ordinary file and explicit permission for its parent folder:

```powershell
python tools/check_native_search.py "C:\Users\YourName\Documents" "Known file.pdf"
python -m unittest test_native_intelligence test_intents test_commands test_search
```

Replace both examples with your own already-indexed folder and file. The
check performs only local read-only discovery, prints counts/states not
paths or content, and exits nonzero if the known target is not returned.
Do not add folders to the Windows index merely for the check. Test native
Unicode/apostrophe scopes, multiple drives, stale removed files, index disabled,
non-indexed folder, App Paths, DisplayIcon, packaged Photos/Calculator, rejection
of terminal, and lock/collapse/cancel. Verify Windows Search fallback,
revalidate copy/launch, verify packaged GUI build worker spawn does not create
a second notch, test malformed and encrypted PDFs, and profile a real
100k-file folder with index available/unavailable. Test MSIX restrictions;
if OS service or PowerShell is disabled, graceful degradation is expected.
No new CI runner was started; native Windows machine unavailable here.

## Parallel branches and integration

At start: main `322ebff` (version/installer update), voice `01c553f`,
Keshav `99048ef` (its own document reasoning code and model tests),
Claude `2f13f41` (launch video). None of the other branches were modified
or merged. Read-only merge-tree inspection showed existing Keshav conflict
in docs/PRIVACY.md; the code integration must be reviewed later, including
shared document parser boundaries, Keshav adapter, and multiprocessing startup.
No duplicate permanent AI provider or speech recognizer. Keshav attachment
extraction in its parallel branch serves a different goal (cited answer chunks);
this branch's match-only bounded service intentionally does not import it.
Future consolidation should preserve the stricter search privacy boundary.

Remaining work: native Windows verification, safe indexed full-text/semantic
search (not implemented), OCR/source-code and larger file coverage, broader
Start Menu desktop/portable discovery, multi-entity workflows and shared
Keshav runtime integration.

## Actual test and benchmark evidence

See [verification record](NATIVE_INTELLIGENCE_TESTS.txt) for executed commands,
test status, baseline failure reproduction and interrupted full suite.
A Linux focused suite passed 59 tests (two platform skips); wider affected
suite passed 166, with three skips and one known LibreOffice baseline failure.

Run `python tools/benchmark_native_search.py 01c553f` from the repository
to compare the same typed intent with the Phase 2 search implementation.
Synthetic Linux directories, first measured run (not a cold disk cache)
and median of two repeats. Quieter run after stopping concurrent suites:

| Files | Phase 2 first / repeat median | Phase 3 first / repeat median |
| ---: | ---: | ---: |
| 250 | 20.67 / 16.87 ms | 61.22 / 18.02 ms |
| 2,500 | 177.47 / 193.34 ms | 164.03 / 228.20 ms |
| 15,000 | 968.07 / 1004.12 ms | 1033.63 / 999.81 ms |

Latest result in each quiet benchmark was complete with an exact match.
Initial import overhead is visible in the smaller case; no claim of universal
speed improvement. The [loaded run](NATIVE_INTELLIGENCE_BENCHMARK_LOAD.json)
also demonstrated an incomplete 15k scan under concurrent CPU/IO pressure;
this is precisely why the UI cannot claim exhaustive matches from bounded
scanning. Raw [quieter benchmark](NATIVE_INTELLIGENCE_BENCHMARK.json).
No Windows index performance measurement is possible from this Linux host.

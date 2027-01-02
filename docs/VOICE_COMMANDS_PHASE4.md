# Voice Commands Phase 4 review

Partial implementation, January 2, 2027. Keep PR 20 in draft.

| Reference | Commit |
| --- | --- |
| Voice start | 923f1613d10cc3236d78c3fd5fc237cdbfd1c311 |
| Voice ending implementation | 8c4ea1c7c0272f8647f0949f6f02a6dcacfdabbb |
| Main inspected | 322ebffd6bfb5526dd7f5351a5c0a8d930e2204c |
| Claude video branch | 2f13f419881c503ccc5f9b47f28123f8b5560a7d |
| Keshav initial | f31f6cf9fab76626dd8611e79b84213c784feb68 |
| Keshav retest | 268b7d510848cfe450d0f062dec40fbddf0e653a |

PR 19 and PR 20 overlap in README.md, docs/PRIVACY.md, pacecrest.py, services/shortcuts.py and services/voice.py. Only privacy conflicted. Kept both sections in detached tests. The final combined tree was 261f340b2af3804f2b2d4e4ba1fcdde23005ba78. No integration ref was pushed. Git HTTPS had a certificate chain error. Public Git reads used per-command verification override and branch checks against GitHub. Writes went through the authenticated connector with tree hashes checked and force disabled.

## Findings and current coverage

- **Automated tests only** — services/intents.py lines 129–195 and 230 onward distinguish created from modified dates, parse updated and revised dates, filter hypothetical instructions and resolve more ordinals. services/commands.py lines 273–305 split underscore tokens and skip impossible fuzzy comparisons based on length. Exact matches retain priority. Creation uses st_birthtime. Missing creation metadata yields partial coverage. Relative dates use the local calendar. The literal word slides remains ambiguous.
- **Automated tests only** — [v1 action contract](VOICE_COMMANDS_ACTION_CONTRACT.md). Session.run at services/action_session.py line 136 validates identity and deadlines. Line 176 bounds snapshots. Line 246 checks selection lifetime. The existing typed and spoken interface remains available. UI changes in ui/commands.py lines 227, 417, 574 and 618 cover adapter restrictions, consent generation, scope labels and stale execution. services/intent_actions.py checks cancellation after final validation.
- **Partial** — services/document_search.py line 136 includes spawn time in the budget, drains late replies after child exit and suppresses late results. services/commands.py around line 421 gives the worker the remaining local scan budget instead of an independent one-second cap. A slow document may consume the entire scan. Startup and OS calls cannot be forcibly interrupted on every platform. The exit race has a deterministic mock test. Concurrent misses occurred near one second but the historical incident cannot be uniquely attributed. See [measurements and test logs](VOICE_COMMANDS_PHASE4_TESTS.txt).
- **Requires Windows validation** — services/discovery.py lines 79, 108 and 178 check executable eligibility, reuse ranking and recheck cancellation before launch. Packaged IDs and executable identity have different verification paths. Launch readiness remains unknown. services/native_search.py line 66 drops late replies. The read-only local SystemIndex bridge remains supplemental. COM runs in the PowerShell/.NET process. Verify apartment and provider behavior there. See Microsoft's [COM initialization](https://learn.microsoft.com/en-us/windows/win32/learnwin32/initializing-the-com-library) and [scope documentation](https://learn.microsoft.com/en-us/windows/win32/search/-search-sql-folderdepth).
- **Unsupported or incomplete** — arbitrary network roots, OCR, semantic meeting history, automatic comparison, source-code extensions outside the existing allowlist, general binary document reading through v1 and hard worker memory limits. No paid service, new provider, persistent index or background monitor was added.

## Permission review and release risks

Metadata needs current approved local roots. Content search and text reading in v1 require trusted local approval. Adapter inputs cannot set risk or grant access. Identity checks cover paths and descriptor reads. Links, hardlinks, private paths, offline placeholders and remote candidates remain excluded. The trusted host must reset on revocation and never render filenames as trusted markup. OS path-based opens retain a replacement race after validation. Local registration does not establish software publisher trust. Testing demonstrates specific refusals and cancellations only. Independent Windows security and packaging review remains required.

## Native acceptance checklist — pending

Use a disposable Windows test profile with Python 3.12 and controlled folders. Record git rev-parse HEAD, architecture, OS build, locale, provider status and output.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest -v test_action_session test_commands test_intents test_native_intelligence test_search
.venv\Scripts\python.exe tools\check_native_search.py "$IndexedFixture" "Résumé.pdf"
.venv\Scripts\python.exe tools\benchmark_phase4.py
.venv\Scripts\python.exe pacecrest.py
```

1. Set IndexedFixture to an existing approved indexed folder containing the searchable fixture. Confirm known_target_returned and result_is_partial. Check Search.CollatorDSO.1 and local SystemIndex in the child, including apartment state, quoted folder names, Unicode and stale rows. Repeat on a nonindexed fixture. Expect the forced index probe to miss there and ordinary local discovery to succeed. Keep indexing settings unchanged.
2. Test redirected Known Folders, synchronized local files, two drives, duplicate names and dates with different creation and modification times. Reject junctions, hardlinks, UNC, offline placeholders, revoked grants and replacement during prompts. Repeat without an AI provider.
3. Search by serial number in a real PDF. Include encrypted, damaged and oversized files. Cancel local, native, app and parsing jobs and change pages during previews. Check process cleanup and absence of stale opens. Exercise separate spreadsheet and presentation queries in one workflow.
4. Select a previously unseen registered program. Decline first, then accept. Verify the actual window separately. Remove or change registration before confirmation and expect refusal where identity has changed.
5. Run [Pacecrest Windows](https://github.com/DevanshPatel5388/Pacecrest/actions/workflows/windows.yml) on feature/voice-commands with release blank. Match head SHA before accepting results. Check installed and frozen worker startup, upgrade, uninstall and Store packaging separately. Run intrusive windows_check.py and installer_check.ps1 only on a disposable build machine. No matching run was available. The connector lacks dispatch and the browser lacked a signed-in session.

# Phase 4 Part 2

Candidate e53478ce11e9e81940a0f6cec7ad6453af51d51c based on 268b7d510848cfe450d0f062dec40fbddf0e653a.
Read the earlier checkpoint below as history. Commits 3a37592 and 56a310f implement
the routing, document, consent, provider and UI changes. See KESHAV_ACTION_CONTRACT.md,
KESHAV_SECURITY_REVIEW.md, KESHAV_AMBIENT_UI.md and KESHAV_WINDOWS_ACCEPTANCE.md.

## Measured results

| Offline check | Previous | Current |
| --- | --- | --- |
| Existing routing | 75/79 | 78/79 |
| Frozen synthetic templates | 250/250 | 250/250 |
| Transfer templates | 200/250 | 240/250 |
| Document retrieval | 12/14 | 14/14 |

services/keshav_route.py:90 normalizes direct requests and resolves corrections.
services/keshav_docs.py:321 adds calendar cues and morphological variants to BM25.
No general semantic model was trained. Existing suites were visible during development.
Transfer failures are concentrated in file routing. The 49 additional requests in
tools/eval_keshav_phase4.py initially scored 43/49, with three false screen routes.
After using those failures for development the rerun scored 48/49. The 20 new
single-passage retrieval questions scored 19/20. These small sets do not constitute
a blind 500-case evaluation or verify generated answers.

## Validation boundaries

Git TLS verification failed and was kept enabled. GitHub connector files were checked
against blob hashes. Discovery ran in isolated partial Linux snapshots containing
six Keshav-side test modules and ten combined modules. It reached 109 passed, seven
shared-engine skips alone and 182 passed, two Windows-only skips combined. Three
overlapping Python files were combined with git merge-file using main a4d34813d4d61956079e4372bff4762fafa09487.
Full repository discovery, packaging and hardware checks remain open. The PDF and
Office fixture passed five repeats. PR 20 tests exercise startup budget and worker
exit replies, but intermittent timing failures remain unresolved.

Microbenchmarks and raw console output are in KESHAV_PHASE4_TESTS.txt. No local model
runtime or authorized live inference endpoint was verified. tools/eval_keshav_models.py:55
now measures time to nonblank output with a monotonic clock and rejects empty runs.
No real model comparison, live speech timing or native overlay performance claim is made.

# Phase 4 progress

Partial implementation. Code under test at 531dc90df06c45f00cdb5d5bdb32c0296d8bed08.
Baseline f31f6cf9fab76626dd8611e79b84213c784feb68, main a4d34813d4d61956079e4372bff4762fafa09487.
Git HTTPS failed certificate verification. Tests ran on Linux in an isolated partial snapshot
retrieved by SHA, with Qt offscreen, not a full clone. Neither PR returned head workflow runs.

## Cancellation and security review

Automated tests only. ui/ask.py:738 checks active streams. ui/keshav.py:708 checks active
jobs. Both consume explicit stops through emergency(), invalidating the local job and
pausing wake. Other drafts stay put. services/keshav_route.py:56 requires the entire
polite request to match so the first line cannot silently discard following instructions.
See test_keshav.py:502. No new provider or filesystem permissions.
The tests simulate work. They do not establish physical microphone shutdown, remote
inference termination or cancellation of an action already submitted to Windows.

## Provider matrix and performance

| Path | Phase 4 status | Live latency and resource use |
| --- | --- | --- |
| Local Qwen | Blocked pending model runtime and weights | Unknown |
| LM Studio / Ollama | No live endpoint verified | Unknown |
| ChatGPT / Claude | Authorized inference access unverified | Unknown |
| Manual handoff | Untested | No inference measured |

Generalization, retrieval, evidence validation and live workflow benchmarks remain open.
The transfer set uses repeated patterns. No new independent 500-case suite yet.

## Windows acceptance checklist

Awaiting native validation for every item.

- [ ] Run Windows CI on the exact candidate. Exercise installer and Store packaging.
- [ ] Check startup, shutdown, credentials, permissions and global shortcuts.
- [ ] Cancel during search, speech, OCR and generation. Check late events after restart.
- [ ] Test microphones, speakers, accents, noise, wake errors and extended conversation.
- [ ] Check multi-monitor capture, DPI, keyboard, reduced motion, lock and sleep/resume.
- [ ] Run full application tests including LibreOffice and phone IPC.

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

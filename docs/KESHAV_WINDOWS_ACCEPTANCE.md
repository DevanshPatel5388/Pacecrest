# Native validation gate

Blocked in this Linux environment. The GitHub connector exposes no workflow dispatch
operation and the CLI is signed out. The workflow only auto-runs for main and
feature/pacecrest. No release requested. Use [Pacecrest Windows](https://github.com/DevanshPatel5388/Pacecrest/actions/workflows/windows.yml)
on the exact candidate with the release field empty. Record the run URL and head SHA.

- [ ] Run python -m unittest -v in a full checkout. Reproduce LibreOffice conversion,
  Phone IPC, PDF startup under contention and cleanup after worker cancellation.
- [ ] Verify unsigned installer, packaged and Store self-tests, DPAPI, hotkeys,
  restart and shutdown. Check that no dormant microphone or windows survive exit.
- [ ] Test offline operation and local-only enforcement with network unavailable.
  Measure first visible token, first audio, memory, sustained load and stop latency.
- [ ] Use real microphones, speakers, accents, background noise, interruption and
  sleep/resume. Check listening indication against actual device activity.
- [ ] Validate mixed DPI, monitor removal, full screen, lock, protected desktop,
  capture exclusion, keyboard access, reduced motion and screen sharing. Measure
  CPU, GPU, FPS and RAM with each appearance mode active and idle.
- [ ] Check screenshot approval and OCR accuracy. Use contradictory documents,
  changed files, withdrawn grants, expired results and delayed provider callbacks.
  Confirm denial never causes a second tool or cloud fallback.

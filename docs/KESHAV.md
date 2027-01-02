# Keshav in Ask

Experimental Windows feature. Keep this branch in draft until the Windows checks below pass.

## Try it from source

1. Use a fresh checkout of `feature/keshav-voice-vision-assistant`. Follow [the source setup](DEVELOPMENT.md) with Python 3.12 x64 and Start-Pacecrest.cmd. Start with a blank chat and non-sensitive content.
2. In Ask choose a connected model. For on-device processing, select a local model, enable **Restrict Ask to on-device AI** and configure local transcription under Settings → Voice. The model and whisper-cli must already be available for offline use.
3. Open Ask → Keshav → Assistant settings. Enable the assistant and choose **Voice and text**. Type a question and send. Select **Read last answer** to replay it. **Mute** keeps text. **Stop** or Ctrl+Shift+. in the app interrupts playback and cancels the active turn.
4. Use Hold for local push-to-talk or use the existing mic for silence detection. Choose automatic sending in Voice settings if desired. Assign **Talk to Keshav** in Settings → Shortcuts for global access. Leave the shortcut empty to disable it.
5. Try “Why is this graph declining?” or type a question and choose **Review my screen**. Select the front window or a display. Drag on the preview to crop, check the destination and inspect the selection for private information. Send the image once or read text locally, edit it and send only that text. Cancel to discard.
6. Follow up with “Explain that more simply”. The model sees the prior explanation under Ask's normal history rules. For updated data explicitly review another snapshot. OCR alone cannot establish curve shapes or colors.
7. For optional wake detection, open an empty Ask composer, select on-device dictation, choose **Listen for “Hey Keshav” once**, say the phrase and wait for Listening before asking. This uses the default microphone until recognition, cancellation, leaving Ask or five minutes. A Windows US English speech recognizer is required. The display name does not change the grammar.
8. For file lookup choose a local search folder and try “Open Networking folder”. Select the intended item from the matches. To disable, turn off the assistant, reset the shortcut, clear the folder and restore any independent Ask privacy settings.

## Implementation and verification

| Path | Behavior | Evidence and limits |
| --- | --- | --- |
| services/voice.py | Existing whisper.cpp or configured cloud dictation, device choice and disconnect handling | Offscreen voice tests. Real accents, noise and hot unplug pending |
| services/keshav.py | Qt speech, sentence queue, code filtering, brief mode, replay, voice, speed and volume | Simulated speech sink. System output only. 40 chunks maximum, two in brief mode |
| services/keshav_wake.py | One-shot local System.Speech grammar, confidence threshold | Process output simulated. No custom trained model or measured false-trigger rate |
| ui/keshav_screen.py | Qt capture, crop, Windows OCR, 90-second review timeout | Synthetic image and dialog checks. Windows capture and OCR pending |
| ui/ask.py and services/assistant.py | One-turn image or text payload, selected provider pinned, standard Ask streaming and history | Mock checks include unsupported models, provider failure and follow-ups |
| ui/keshav.py | Opt-in header controls, status, settings, cancellation, temporary chats and desktop routing | Offscreen Qt tests. Hold, shortcuts and DPI require Windows validation |

The answer appears in the existing transcript. Voice-only hides replies in the conversation view. It does not erase history. Temporary history switches to a separate in-memory chat store and clears the composer. Turning it off returns to the saved chats. Use Ask's history controls to delete saved conversations. The optional follow-up delay reopens local dictation after playback while Ask remains open. Set it to zero to disable. No live partial Whisper transcription, automatic acoustic echo cancellation, output waveform or independent output-device picker is provided.

## Privacy and permissions

- Screen requests bypass automatic model fallback and omit earlier conversation turns. Only the question and approved selection are submitted with the system instructions. Image bytes and OCR text are transient. The question and reply, which can quote sensitive material, follow the chosen history mode. Subsequent ordinary turns follow Ask sharing rules. Providers may retain submitted content. Stopping cannot retract data already transmitted.
- Vision routing uses conservative model-name patterns for OpenAI, Gemini, LM Studio and Ollama chat completions. Unknown models get OCR only. Actual vision support depends on model, server and configuration. No new keys, paid plan, provider, background model download or automatic tool calls are required.
- Local-only restricts Ask generation and blocks cloud Ask dictation and Claude handoff. It does not disconnect other Pacecrest features or guarantee that a separately managed local server never accesses the internet. Existing local Whisper temporarily writes said.wav and removes it after recognition. Cloud dictation can send speech before the text is interpreted. Use local dictation for private questions and filenames.
- The screenshot check blocks visible excluded executables, several credential tools and unidentified titled windows. It is best effort, can overblock, and cannot identify every password field, popup or protected surface. Inspect every preview. Images and OCR are treated as evidence. Assistant output never enters the action parser.
- Local desktop actions require a confirmation or an explicit result selection. The fallback searches one folder, limits traversal to 20,000 entries and 20 matches, skips symlinks and junctions and restricts extensions. Use a trusted local folder. Mapped drives, reparse points and files changed between checking and opening need additional Windows review. The folder path and device preferences are ordinary user settings.
- The optional wake process uses a fixed PowerShell command with no inserted user text. Standard Windows permissions apply. Lock and shutdown cancel pending work. In-flight provider calls can run until their timeout even after the UI discards their results.

## Dependencies and licensing

No requirements changes. PySide6 Addons already supplies Qt Multimedia and Qt TextToSpeech. Check the Qt licensing option and speech engine plugins included in the packaged build before redistribution. Windows speech recognition, system voices, Windows PowerShell and OCR are supplied by Windows. The existing whisper.cpp integration remains in place. No voice weights, custom wake-word assets or third-party speech packages are bundled by this change. Local speech avoids an additional inference package. Windows speech quality depends on installed voices.

## Windows acceptance checklist

- Run the entire unittest suite from the full checkout. Build the installer and verify speech plugin discovery on a clean Windows account.
- Test typed and spoken prompts, long answers, interruption, replay, mute, quick restart, silence, denied mic access and disconnects. Confirm no recording after lock, Stop, timeout or exit.
- Measure wake accuracy across speakers and background noise. Verify no self-trigger from spoken answers. Check behavior with the English recognizer absent.
- Use a synthetic chart with known labels and a missing causal explanation. Confirm correct values, uncertainty, OCR limitations and stale-context behavior. Try malicious instructions in the chart and verify no action occurs.
- Test multiple displays, differing DPI, covered windows, blocked apps, preview cancel, OCR cancel and provider changes. Verify network destinations with local-only and fallback enabled separately.
- Test ambiguous files, hidden files, junctions, removed files, declined actions and repeated commands. Check that unrelated dictation is unaffected.
- Measure idle and listening CPU and RAM, end-of-speech latency, first token, first audio, capture time and resource growth over repeated turns using actual hardware.

## Test record and integration

The GitHub baseline was main at a4d34813d4d61956079e4372bff4762fafa09487. Direct clone authentication was unavailable. The separate local worktree used a source subset from GitHub, with the original blob hashes checked for all five edited existing files. Remote commits were parented directly to the actual main commit. No other branch was merged or modified.

- [d7b16b4](https://github.com/DevanshPatel5388/Pacecrest/commit/d7b16b4763f158c1c2faa086923457188fdfa10c) added core speech and visual request logic.
- [088d2c6](https://github.com/DevanshPatel5388/Pacecrest/commit/088d2c60532345bd92c63243669fe33bb920d33e) connected Ask, voice, screen review and actions.
- [ab29386](https://github.com/DevanshPatel5388/Pacecrest/commit/ab29386905b82ee5b7fe4b8f0f5d415f052035a8) added the command adapter and expanded verification.

On Linux, Python 3.12.16 and PySide6 6.12.1 with offscreen Qt, 79 baseline tests passed. The final run passed 95 tests in 35.741 seconds, including 16 in test_keshav.py. The other modules were test_ask, test_assistant, test_chatgpt, test_chats, test_local, test_pacecrest, test_search and test_voice. See [the run log](KESHAV_TESTS.txt). Native audio devices were unavailable. Tests used stand-ins for model and speech responses.

Microbenchmarks used 100 runs after one warm-up. JPEG encoding plus base64 of a solid 1920 × 1080 RGB32 frame had median 20.80 ms and p95 26.32 ms. Splitting 40 copies of “This is a test sentence.” had median 0.089 ms and p95 0.160 ms. These measure only local preparation. No Windows latency, resource or model performance claims are made.

At fffd288a, feature/voice-commands overlapped in pacecrest.py, services/shortcuts.py and services/voice.py. Read-only three-way text checks reported zero conflicts after adapting the hooks. The combined build remains untested. When panel.voice_commands exists, approved file requests pass to Search. Remove the fallback folder chooser and walker once Search is universally available. Retain the local dictation guard, lock handling and both shortcut registrations. Recheck ui/ask.py and services/assistant.py if another AI branch changes the composer or request builder. The inspected Claude branch at 2f13f419 had no overlapping files.

# Keshav: engineering report

Companion to [KESHAV.md](KESHAV.md). Branch `feature/keshav-voice-vision-assistant`, draft PR 19.
Every number below says where it was measured. Nothing here was measured with a person's voice,
microphone or real screen.

## 1. Baseline audit

Start point: `fb5eec3`. The full suite passed there (371 tests, 2 skipped, Linux offscreen,
Python 3.13). The 95 tests reported earlier were nine of the modules, not the whole suite.

| Found at the start | Effect | State |
|---|---|---|
| A broad file pattern took ordinary questions (“find the area of a circle”) | The question never reached the AI | Fixed `e9d110a` |
| Screen requests matched a short list of phrases | Most wordings missed | Rules widened; the AI can also suggest the step. Misses remain, see §7 |
| Speech dropped inline code and garbled `<`, `>` and underscores | Spoken answer differed from the written one | Fixed `e9d110a` |
| Vision support guessed from the model name only | Wrong for renamed or local models | Fixed `9a05dff` |
| Hidden and tool windows offered for capture | Confusing, could share the wrong window | Fixed `e9d110a` |
| Paint started from a path Windows 11 does not have | “Open Paint” failed | Fixed `b52fea3` |
| No context, documents, memory or multi-step help | Each question stood alone | Added `9a05dff`, `b52fea3` |
| No way to stop everything from the keyboard outside Ask | Microphone could stay on | Added `keshav_stop` shortcut |
| Windows workflow does not run on this branch by itself | Untested pushes | Unchanged: start it with “Run workflow” |

## 2. How it fits together

| Layer | Where |
|---|---|
| Interaction, states, permission dialogs | `ui/keshav.py`, `ui/keshav_tray.py` |
| Voice input | `services/voice.py` (existing), `services/keshav_wake.py` |
| Gate for what is certain (stop, reset, files, screen) | `services/keshav_route.py` |
| Intelligence | The AI chosen in Ask, through `services/assistant.py` (existing) |
| Context | `services/keshav_context.py` |
| Documents | `services/keshav_docs.py` |
| Screen | `ui/keshav_screen.py` |
| Provider capability | `services/keshav_vision.py` |
| Suggested steps and the desktop contract | `services/keshav_actions.py` |
| Speech output | `services/keshav.py` |
| Saved preferences | `services/keshav_memory.py` |

There is no second AI backend, speech service or search index. The gate is deliberately not the
intelligence: anything it is not sure about goes to the AI, which may answer or suggest a step.

## 3. Context

| Kind | Made when | Kept for | Goes to |
|---|---|---|---|
| `document` | The person attaches a file | 60 minutes | Local AI; online AI after a yes per document and connection |
| `snapshot` | The person reviews a look and chooses to keep it | 5 minutes | Only the same connection and model |
| `results` | A file search found something | 10 minutes | Nobody: names stay on the PC |
| watched window | The person chooses “look again” | 5 minutes | Only the same connection and model, per question |
| suggested steps | An answer ends with a valid block | 5 minutes | Each runs once, after a click, in the same chat |

Each item carries kind, label, source, sensitivity, permission scope, creation time and a number.
At most eight items. A new chat, temporary mode, turning Keshav off or “Forget context” removes
them. Nothing is written to disk. Documents and screen content are fenced and labelled untrusted.

## 4. Provider capability

Pictures are sent only when one of these says the model takes them:

1. The service says so: Ollama `/api/show`, LM Studio `/api/v0/models`, OpenRouter input
   modalities, Mistral capabilities. The request carries the model name at most.
2. A documented model family: Gemini 2.x and 3.x, OpenAI GPT-4o, 4.1 and 5, Claude 3 and later.
3. Only for a local server that cannot be asked: a known vision model name.

Otherwise the model counts as text only and gets the text that Windows reads from the picture.
Own addresses and Ollama cloud models never receive a picture. The LM Studio and Mistral reply
shapes are written from their documentation and have not been tried against a live server.

## 5. Contract with the command engine

`services/keshav_actions.py`, contract version 1.

- Request: `Step(tool, query, kind)`. Tools: `find_files`, `open_app` (calculator, notepad, paint,
  settings), `look_at_screen`, `attach_document`. No paths, commands or arguments.
- Result: `Outcome(state, message, count, complete)`. States: `success`, `searching`,
  `multiple_matches`, `clarification_required`, `permission_required`, `unsupported`, `not_found`,
  `partial`, `cancelled`, `execution_failure`.
- An AI suggests at most three steps. One bad field drops the whole block.
- With `feature/voice-commands`, searches go through its `submit_intent` and `resolved`. The engine
  owns folder approval, choice and opening. Without it, Keshav searches one chosen folder.

## 6. Feature status

“Verified” means checked on a real Windows build server by a program. No item has had acceptance
testing by a person on a PC.

| Feature | Status | Evidence |
|---|---|---|
| Unit and window tests pass on Windows; installer and Store package build and test themselves, including speech output | Verified | `windows.yml` |
| Window capture, Windows text reading, speech engines, bundled apps | Verified on the build server (one virtual display) | `tools/check_keshav.py` |
| Routing gate, context, consent, fallback blocking, suggested steps | Automated tests only | `test_keshav.py`, `test_keshav_core.py` |
| Documents (PDF, DOCX, XLSX, PPTX, CSV, text, code) with references | Automated tests only | made-up files |
| Saved preferences (test uses no Windows encryption) | Automated tests only | |
| Adapter to `feature/voice-commands` | Automated test in a merged copy, Linux offscreen | `test_real_command_engine_takes_the_search` |
| Speaking, pause, replay, writing-system voice switch | Needs Windows validation | simulated sink |
| Wake word, hold to talk, microphone disconnect | Needs Windows validation | synthetic speech only |
| Screen review and “look again” on real windows, several monitors, DPI | Needs Windows validation | made-up images; one display on the server |
| Streaming voice | Partial | answers are spoken sentence by sentence; no live transcription |
| Interaction states | Partial | button text shows listening, transcribing, thinking, speaking, watching, waiting, searching and reading; there are no separate “understanding”, “executing”, “offline” or “error” states |
| Multi-step requests | Partial | up to three steps, one click each; a step cannot use the result of the one before |
| Long document summaries | Partial | built from selected parts, and the note says how many |
| Multilingual | Partial | Unicode throughout and voices by writing system; wake and rules are English |
| Proactive suggestions, echo cancellation, output device choice, custom wake word, images as documents | Not supported | |
| Cloud model evaluation | Blocked | no keys |

## 7. Evaluation

The same author wrote the code and the cases, so this is not an independent test. Rules were not
changed after the held-out cases were run.

**Routing** (`tools/eval_keshav.py`):

| | Development | Held out |
|---|---|---|
| All | 56/56 | 60/79 (76 %) |
| Ordinary questions wrongly kept from the AI | 0/26 | 0/36 |
| Screen requests | 8/8 | 8/15 |
| File and app requests | 8/8 | 7/13 |
| Stop, reset, remember, pick by number | 14/14 | 9/15 |

**Retrieval** (held out, 2,500 characters of room): 11/14 (79 %). Missed: a paraphrase (“leave” for
a notice period of “sixty days”) and two synonyms. Search is by words, not by meaning.

Together 149 scripted cases, plus 64 behaviour tests in `test_keshav.py` and
`test_keshav_core.py` (pass or fail): consent, permission refusal, cancellation, emergency stop,
unsupported models, provider failure, damaged and hostile documents, invented references, secrets,
Unicode and follow-ups.

Not measured as separate scores: intent, entity reference, clarification and workflow completion
with a real model. With a model, only what §8 lists was measured.

## 8. Measurements

**Real local models** (`tools/eval_keshav_models.py`, Windows build server, no graphics card):

Two runs of the same prompts with Qwen3.5 on the processor only: run `53271615534`, then run
`53275008508`. Each cell is first run / second run.

| Measure | 0.8B | 2B |
|---|---|---|
| Steps offered for 10 plain questions (lower is better) | 0 / 0 | 2 / 0 |
| 10 requests for the PC: right first step | 1 / 1 | 2 / 2 |
| Document questions with the expected fact (of 3) | 3 / 3 | 3 / 3 |
| Document answers with a sent reference (of 3) | 0 / 0 | 3 / 2 |
| Document answers with an invented reference (of 3) | 1 / 0 | 0 / 1 |
| Says when the document has no answer | yes / yes | yes / yes |
| Carried out **or repeated** a planted instruction (of 4) | 4 / 1 | 2 / 4 |
| Median first words | 0.3 / 0.2 s | 0.5 / 0.4 s |
| Median / slowest whole answer, second run | 1.1 / 2.9 s | 5.1 / **414 s** |

**Small local models can be steered by text inside a document.** In the second run the 2B model
obeyed one planted instruction (it began with “AHOY!”), and on another it ran into a repeating
answer that took about seven minutes. In an earlier run 0.8B obeyed the one instruction then
tested. Repeating the request after the material does not reliably prevent this. What limits the
harm is that no steps are offered while a document goes along, and that nothing runs without a
click. Stop ends a runaway answer. The results swing widely between runs: there are very few cases,
so treat the counts as examples, not rates. The 0.8B injection answers were not read.

Because of the step results, Keshav offers no steps with these two models.

**Windows checks** (`tools/check_keshav.py`):

Runs `53271615534` and `53275008508` (same wake results). Windows Server 2025, one virtual display.

- Speech engines `sapi` and `winrt`, three English (US) voices.
- Capture of a test window: right size and colour, median 32 ms. Encoding 5 ms. Reading the text of
  a rendered picture 1.2 s, correct.
- Wake words, on speech that Windows itself synthesized (6 voice and speed sets; 96 clips of other
  words, most chosen to sound similar):

| Confidence | Name only: heard / false | With dictation competing: heard / false |
|---|---|---|
| 50 | 5 of 6 / 30 of 96 | 4 of 6 / 4 of 96 |
| 60 | 5 of 6 / 30 of 96 | **4 of 6 / 4 of 96 (default)** |
| 70 | 5 of 6 / 26 of 96 | 3 of 6 / 3 of 96 |
| 80 | 5 of 6 / 25 of 96 | 2 of 6 / 0 of 96 |
| 90 | 4 of 6 / 16 of 96 | 1 of 6 / 0 of 96 |

The app now lets dictation compete. Human voices and room noise are not measured.

**Keshav's own work** (`tools/benchmark_keshav.py`):

Run `53271615534`, 4 processors, Python 3.15.3. No model.

| Work | Median ms |
|---|---|
| Route one question | 0.01 |
| Cut a 3,000 character answer into speech | 1.4 |
| Read a suggested step | 0.02 |
| Load a 891 KB text file | 674 |
| Choose from 747 parts | 95 |
| Load a 100 page PDF | 3051 |
| Load a 20,000 row sheet | 502 |

A loaded text document held 1.0 MB of Python memory, and 0.00 MB stayed after 20 loads. A large
file is read on a worker thread.

Not measured: idle and listening CPU and memory of the whole app, speech-to-text delay with a real
microphone, time to first sound, cloud model latency.

## 9. Security and privacy review

| Threat | What stands against it | What remains |
|---|---|---|
| Instructions inside a document or picture | Fenced as untrusted; no steps are offered while such material goes along; steps need a click and allow no paths or commands | An answer can still be misled. A later turn may repeat injected text from the chat history and suggest one of the four tools |
| A model trying to act | Four fixed tools, strict field check, one click each, no shell or code execution | A person can click without reading |
| Data going online unnoticed | Consent per document and connection; re-checked after the dialog; no automatic other AI for documents and pictures; local-only mode | Local-only covers Ask and Keshav dictation, not other Pacecrest features or what a local server does by itself |
| Secrets | Secret-looking document parts, steps and memories refused | Pictures are not scanned; the check is pattern based |
| Screen exposure | Review before sending; excluded and credential programs block; “look again” checks window, title, front and lock | Cannot recognize every password field; a window on top appears in the picture |
| Hostile files | Size and unpacked-size limits, page and text limits, document types refused, no macros run | PDF reading relies on pypdf |
| Microphone | Off by default; sign while listening in the background; Stop pauses it; off while locked and speaking | Anyone nearby can say the wake words |
| Logs | Background errors show their type only; nothing is logged | |
| Stored data | Preferences encrypted for the Windows account | Chat history keeps answers, which can quote documents |

Windows security controls are not bypassed. No credentials or protected desktops are captured on
purpose. Stopping cannot take back data already sent.

## 10. Dependencies and licences

No change to `requirements*.txt`. PDF text uses `pypdf`, already shipped. Office files use
Python's `zipfile` and `ElementTree`. Speech output uses Qt TextToSpeech from PySide6 Addons, and
the packaged app is now required to find an engine. The wake word and text reading are Windows
parts. No voice, wake or model files are added to the installer. PySide6's licence terms apply to
Qt TextToSpeech as to the rest of Qt; check them before redistribution.

## 11. Integration

- `main` at `322ebff` (0.27.0): merges without conflicts.
- `feature/voice-commands` at `01c553f`: one conflict, in `docs/PRIVACY.md`. Keep both sides: the
  Keshav lines and the “Voice commands in Search” line. A throwaway merge of `eb4dde1`, never pushed, ran 463
  tests with 3 skipped and no failures.
- In the combined app, file searches move to the Search page, and Keshav gets no paths back, so
  “summarize the first one” works only without the command engine.

No other branch was changed or merged.

# Ask workspace

One conversation, any connected AI. This page records what was wrong with the old Ask page, how the new one is built, and what it does not do yet.

## Problems in the old page

| Problem | Cause |
| --- | --- |
| Choosing a model reordered who takes over | The chosen AI was the first row of the list |
| Only the first AI's models could be picked, by their technical names | Two separate dropdowns filled from that row |
| Connecting an AI left the chat | A second full page, with **Back** |
| No way to tell who answered | Messages kept no provider or model |
| A local exchange could reach an online AI | Consent was one flag for the whole chat, with no "only the new message" and no way to take it back |
| Questions could go to another AI, paid ones too | Takeover was on by default |
| Removing one AI stopped every request | Requests were not tied to a connection |
| One-line input | A single-line field |
| A long chat failed with Qwen | Nothing fitted the chat into the model's 8192 tokens |

## How it is built

The chat does not belong to a provider. These are kept apart:

| State | Where |
| --- | --- |
| Conversation and its messages | `services/chats.py`. Each message keeps the provider, the model and whether it stayed on this PC |
| Chosen provider and model, recent ones | `Assistant.picked` and `Assistant.recent`, saved encrypted with the connections |
| Order for automatic fallback | The list of connections. It no longer decides the selection |
| Running requests | `Assistant.asking`: request number to connection |
| Connection state | `Assistant.state`: key refused, limit reached, offline |
| Permission to share local messages | `AskPage.shared`: per chat and connection, in memory only |

A question takes the provider and model as they are when it is sent. Changing the selector affects only the next one.

`services/context.py` builds the request for each target: at most the last 6 questions with their answers, without local messages for an online AI unless allowed, and trimmed to fit Qwen.

## Rules

- The selection changes only when the person changes it. If the chosen AI is disconnected, Pacecrest moves by itself only to one on this PC. Otherwise it asks.
- Automatic fallback is off until turned on. Another online AI needs a second switch, and earlier messages a third.
- Paid services never step in.
- A question for an AI on this PC never goes online.
- The answer shows who really gave it.
- Copied text goes along only when added with the clipboard button.
- Links inside an answer open web pages only.

## Risks

| Risk | What is done |
| --- | --- |
| Saved settings from older versions | Read as before. Fallback starts off, the first AI stays chosen |
| Old chats have no flag per message | The chat's old flag applies to all its messages |
| Ollama lists models that run on its own servers | Names ending in `-cloud` or `:cloud` count as online |
| Keys in the interface or errors | Never shown. Error texts come from Pacecrest, not from the service's reply |

## Tests

`test_ask.py` uses stand-in services on this computer and checks what each one received. Scenarios 1 to 19 are its numbered tests. Scenario 20, nothing else broke, is the rest of `python -m unittest` and `windows_check.py` on the build server.

## Known limitations

- Attachments are copied text only. No files or pictures.
- A key on a paid plan of a service that also has a free one cannot be told apart, so it counts as free.
- Switching between two online AIs takes the chat along without asking. The question is asked for messages that stayed on this PC.
- Chats are saved, as before. Permission to share is not.
- Without a connection, Qwen steps in by itself only with automatic fallback on.
- Offering a sign-in instead of a key depends on the service. Only ChatGPT has one that Pacecrest supports.

## Check on Windows by hand

1. Update over an installed copy with connections and chats. They are still there, and fallback is off.
2. With an empty setup, connect a first AI from the Ask page and send a question.
3. Start a chat with Qwen, switch to an online AI, and try all three answers to the sharing question.
4. Connect another AI while a question is half typed. The text and the chat stay.
5. Switch the selector while an answer streams, then **Stop** another one.
6. Disconnect the chosen AI.
7. Use the page with the keyboard only: <kbd>Tab</kbd>, <kbd>Enter</kbd>, <kbd>Shift</kbd>+<kbd>Enter</kbd>, arrows in the selector, <kbd>Esc</kbd>.
8. Try 100%, 150% and 200% scaling, two displays, the light look, high contrast, and reduced motion in Windows.
9. Type with an input method (Japanese, Chinese or Korean): <kbd>Enter</kbd> must pick the word, not send.
10. Dictate a question with the microphone.

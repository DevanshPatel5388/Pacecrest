# Keshav

Keshav is an optional assistant on the Ask page. It is **off until you turn it on**. It is
experimental: keep the pull request in draft until the [Windows checks](#windows-checklist) pass.

See [Phase 3 changes and release gates](KESHAV_PHASE3.md). The earlier review is in [KESHAV_ENGINEERING.md](KESHAV_ENGINEERING.md).

## Set it up

1. Start Pacecrest from source ([DEVELOPMENT.md](DEVELOPMENT.md): Python 3.12 x64, then
   `Start-Pacecrest.cmd`), or install the build that the Windows workflow makes for this branch.
2. On the Ask page, connect an AI or download Qwen.
3. Open **Keshav** (button above the chat) > **Assistant settings** and turn on **Enable assistant**.
4. Choose how it answers: **Text only**, **Voice · hide transcript** or **Voice and text**.

For use that stays on the PC: choose Qwen, LM Studio or Ollama, turn on **Restrict Ask to on-device
AI**, and choose on-device dictation in Settings > Voice.

## Manual handoff

With on-device restriction off and Ask idle, type your question and open **Keshav → Manual handoff**.
Choose Claude or ChatGPT. Optionally preview document excerpts. Edit the draft and remove sensitive
content. **Copy draft** writes to your system clipboard and may enter its history. Open the site,
paste and submit yourself. To keep the answer, paste it into the reply field and choose **Import reply**.
The reply is unverified. Use **Read last answer** to listen. Import follows your chat history settings.
Do not paste passwords, confidential material or session tokens.

## What you can do

| You want to | Do this |
|---|---|
| Ask by voice | Microphone button, or hold **Hold**. Set a shortcut for **Talk to Keshav** in Settings > Shortcuts. |
| Ask about a file | **Keshav > Attach a document**. PDF, Word, Excel, PowerPoint, CSV, text and code. Then ask as usual, and follow up. |
| Ask about your screen | Type the question, for example “What does this error mean?”. Choose the window, crop, then **Send image** or **Read text locally**. |
| Keep looking at one window | With local LM Studio or local Ollama vision, choose **look at this window again when I ask**. Lasts 5 minutes. |
| Find files | “Find my lab report”, then “open the second one” or “summarize the first one”. Choose a search folder in settings first. |
| Find files, with voice commands also installed | Use Search, then return to Ask and request a numbered result while it is current. Confirm the file before reading. If results are unavailable, attach it manually. |
| Let the AI suggest a step | Ask for it in your own words. A row **Do it / Dismiss** appears. Nothing runs before you click. Not offered with Qwen 0.8B or 2B. |
| Save a preference | Turn on **Saved preferences**, then “remember that I like short answers”. See and edit them in the Keshav menu. |
| Wake it by voice | Turn on **Keep listening for “Hey Keshav”**, or choose **Listen once** in the menu. |
| Stop everything | **Stop**, <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>.</kbd>, or your shortcut for **Stop Keshav**. |

The small chips above the box show what goes along with your next question. Click one to remove it.

## What is sent, and when

- A question goes to the AI you chose. Nothing else is chosen for you.
- A document is read on your PC. Only the parts the question needs are sent. Before they go to an
  online AI, Keshav asks, once per document and AI.
- A screen picture or its text is sent only after you review it. If you chose to keep looking, the
  same window is copied again **only when you send a question**, and only while it is in front, has
  the same title, is not on the excluded list, and the PC is unlocked.
- Saved preferences go with each question while they are on.
- Questions that carry a document or a picture are not passed to another AI when one fails.
- “Hey Keshav” is recognized by Windows on your PC. While it listens in the background, the notch
  shows a sign.

See [PRIVACY.md](PRIVACY.md).

## Limits

- No live (word by word) transcription, no echo cancellation, no choice of output device.
- The wake words are fixed: “Hey Keshav”, English (United States). A new display name does not
  change them. Anyone near the microphone can say them.
- “Hey Keshav” is unreliable. It is tuned to stay quiet on similar words, so it often misses the
  name. Use the microphone button or a shortcut when it matters. Wake dictation leaves a draft for review. Check the transcription before sending.
- A small model can follow instructions hidden in a document and give a misleading answer. It
  cannot act on them.
  It can also get stuck repeating itself; press **Stop**.
- Qwen in Pacecrest reads text only. For a picture it gets the text that Windows reads from it.
- A long document is not read whole. Keshav sends the named or best matching parts and says how many.
  Wording that differs from the document (“two months” for “sixty days”) can miss the right part.
- Text that looks like a password or key is left out of documents. **Pictures are not checked.**
- A window on top of the chosen window appears in its picture. Check the preview.
- Answers can repeat what a document said, and answers are kept in chat history unless you use
  temporary history.
- With Qwen 0.8B or 2B only the fixed commands work (stop, find, open, screen): they were poor at
  naming steps. Qwen 4B and 9B are not measured.
- No reminders or suggestions that you did not ask for.

## Windows checklist

Automated Windows runs cover the unit tests, the installer and a few engine checks. These need a
person at a real PC. Mark each pass or fail.

**Setup**
- [ ] With Keshav off, Ask behaves as in the released version.
- [ ] The settings window saves every choice, and it is still there after a restart.

**Voice**
- [ ] Spoken answers start before the answer ends. Code is announced, not read.
- [ ] Pause, resume, mute, replay and Stop work. <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>.</kbd> works.
- [ ] Hold to talk records only while held.
- [ ] Unplug the microphone while recording, then the headphones while it speaks. No freeze.
- [ ] Denied microphone access gives a clear message.

**Wake word**
- [ ] With **Wake confidence** at 60, say “Hey Keshav” 20 times at arm's length. Write down how many worked.
- [ ] Leave it on for one hour with music or a video. Write down false wakes.
- [ ] It does not wake itself while it speaks.
- [ ] Nothing listens after lock, Stop, turning it off, or exit (check the Windows microphone sign).

**Screen**
- [ ] Capture a browser window, an Office window and a display. None is black or cut off.
- [ ] Repeat on a second monitor with another scale (100% and 150%).
- [ ] “Look again” refuses after switching tabs, switching windows, locking, or 5 minutes.
- [ ] A password manager on screen blocks sharing.

**Documents and files**
- [ ] Ask about a page of a real PDF, a slide and a spreadsheet cell. The references are right.
- [ ] An online AI asks first. **No** sends nothing.
- [ ] Search, then open by number. A suggested step runs only after **Do it**.

**Resources** (Task Manager, write down the numbers)
- [ ] CPU and memory: idle, listening for the name, speaking, after Stop.
- [ ] Seconds from end of speech to first words, and to first sound.
- [ ] Memory after 20 questions with a document attached.

# Clipboard privacy: how it works and where it stops

Pacecrest tries to keep passwords and keys out of its own clipboard history. It is a safety net, not a guarantee. No set of rules finds every secret.

## What was wrong before

| Finding | Before | Now |
| --- | --- | --- |
| Secrets in the history | Every copy was kept | Recognised secrets are never added |
| Undo after Clear | Brought everything back, with no time limit | Ordinary text and files only, for 10 seconds, in memory |
| Lock or sleep | Undo stayed | Undo is dropped |
| Pinned clips | A pinned key was saved to disk and put in backups | Recognised secrets are removed at start, from the saved pins and from the copy a restored backup set aside |
| Search box | Indexed every clip | Skips clips that hold a secret |
| AI and phone | Any copied text could be sent | Recognised secrets are refused |

Already in place and reused: capture off by default, ignored programs (common password managers), the Windows "do not keep" clipboard formats, and DPAPI encryption for what is saved.

## The way of a copied item

```mermaid
flowchart TD
    copy([Something is copied]) --> on{Capture on and<br>program not ignored?}
    on -- no --> stop([Nothing is read])
    on -- yes --> mark{Marked private<br>by its program?}
    mark -- yes --> stop
    mark -- no --> check{Check plain text,<br>HTML and rich text<br>on this PC}
    check -- secret or looks like one --> held[Nothing kept.<br>Still pastes in Windows.<br>Removed after 60 s]
    check -- too large or check failed --> drop([Not kept])
    check -- ordinary, or a picture --> memory[(History in memory)]
    memory -- you pin it --> disk[(pinned.dat, encrypted<br>for your Windows account)]
    memory -- Clear history --> undo[(Undo, memory only,<br>10 s)]
    undo -- in time, after Windows Hello --> memory
    undo -- time over, lock, sleep, exit --> gone([Gone])
    memory -- only when you choose an AI action --> ai([Your connected AI])
```

## Rules

- **What is recognised:** keys of OpenAI, Anthropic, Google, Grok, Groq, GitHub, GitLab, AWS, Azure, Slack, Stripe and other services by their shape; private keys; tokens (JWT, bearer); passwords in addresses, connection strings, `.env`, JSON and code; payment cards and Canadian SINs by checksum; some other ID numbers; recovery codes and seed phrases; and single words that look like made-up passwords.
- **Four results:** ordinary, potentially sensitive, sensitive, unclassified. The middle two are handled the same. Unclassified (too long to check, or a rule failed) is not kept.
- **A secret anywhere** excludes the whole item. **Keep a cleaned copy** is offered only when what is left checks as ordinary.
- **On the Windows clipboard** a recognised secret is removed after 60 seconds (30, 120 or never, in Settings). Only if nothing newer was copied: Pacecrest compares the clipboard sequence number while it holds the clipboard open. **Clear history** removes it at once.
- **Undo** lives in memory, ends after 10 seconds (30 or off, in Settings), and is dropped on lock, sleep, sign-out, user switch and exit. A second clear replaces it. Restoring checks every item again and never overwrites what is on the Windows clipboard. Pictures are not brought back, because their content cannot be checked.
- **Windows Hello** is asked before a restore where it is set up. Pacecrest only learns yes or no. If it fails or is cancelled, nothing comes back. The time spent at the prompt counts against the Undo time.
- **Delete all clipboard data** in Settings removes the history, the pins and their saved files, with no Undo.

## What is not protected

- **Other programs.** Any program you run can read the Windows clipboard. Windows Clipboard History, cloud sync and other clipboard managers may keep what you copy. Settings links to the Windows switches for that.
- **Capture off.** Pacecrest then does not read the clipboard, so it also removes nothing after a delay.
- **Unknown formats of secrets.** A plain hex token, a short ordinary-looking password or an encoded secret can pass. Harmless text can be held back by mistake.
- **Pictures and files.** A key in a screenshot is not seen. The content of copied files is not read.
- **Turned off.** With protection off, every copy is kept as before. There is no Undo then.
- **What you save yourself.** Notes, snippets, tasks and project items that you type or save are yours and are not removed. Export says when a project holds what looks like a secret.
- **Memory.** Python and Windows cannot promise that a value is wiped from memory. Memory dumps, crash reports of Windows and the page file can hold it. Malware or an administrator can read it.

## Threats

| Threat | Answer | What remains |
| --- | --- | --- |
| Someone at your unlocked PC opens the history or undoes a clear | Secrets are not in it; Undo is short and asks Windows Hello | Ordinary clips can be read |
| Your files or a backup are copied | Only pinned clips are saved, encrypted; secrets are refused | Unrecognised secrets that you pinned |
| A secret goes to an AI or a phone by mistake | Refused at both places | Unrecognised secrets |
| A copied web page hides a key in its markup | HTML and rich text are checked too | Other private formats of programs are not read, and also not kept |
| A hostile item freezes or breaks the app | Length limit, bounded patterns, failure counts as unchecked | Very large text takes a fraction of a second |
| A copied program or script is opened by a click | **Open** refuses programs and scripts; code is never run | Other files open in their own program |

## Licences

The detection rules are written for Pacecrest from the public formats of the services. No code of Gitleaks (MIT), Microsoft Presidio (MIT) or DevToys (MIT) is included; they served as references. QR codes in pictures are read with zxing-cpp (Apache-2.0), which contains zint (BSD-3-Clause). See [THIRD-PARTY-NOTICES.md](../THIRD-PARTY-NOTICES.md). The Windows Hello calls use `ctypes`, with no added package.

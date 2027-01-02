# Pacecrest privacy policy

Last updated: 2 January 2027. Publisher: Devansh Patel.

Pacecrest has no account, no ads and no tracking.

- Your tasks, reports, notes, snippets, shelf file lists, sites and calendar link are saved only on your computer, encrypted for your Windows account. Files you export are not encrypted.
- Clipboard capture is off until you turn it on. The history is gone when you exit and is never written to disk, except for the clips you pin. Those are saved encrypted. Passwords and keys that Pacecrest recognises are not kept at all, and are removed from the Windows clipboard after a minute. It cannot recognise every one, and Windows and other programs can still keep what you copy. Details: [clipboard privacy](CLIPBOARD_SECURITY.md).
- A backup is a file that you make yourself. It is encrypted with your password (AES-256) and is sent nowhere.
- Volume, brightness, battery, Bluetooth and lock key messages come from Windows. Pacecrest installs no keyboard hook and reads no typed keys. Nothing about your devices is stored or sent.
- Documents are converted and edited on your computer. Nothing is uploaded.
- During focus mode, Pacecrest reads the address bar of your browser, never the page. It keeps only the sites that you add.
- Pacecrest uses the internet for what you add or turn on: your calendar link, the icon of a site when you add it to quick launch, lyrics, weather and AI. Besides that, it asks GitHub once a day whether there is a newer version. Turn that off in **Settings > Privacy and backup**. The Microsoft Store version does not ask GitHub; the Store handles updates.
- **Lyrics** are off until you turn them on. Then the title and artist of what you play, videos under 15 minutes included, go to lrclib.net. Lyrics are never saved. If you correct the timing of a song, Pacecrest keeps that number on this PC, encrypted, under a fingerprint of the recording rather than its name.
- **Weather** sends the coordinates of the cities you add to it to open-meteo.com. The world clock sends nothing. The name you type is sent there only when you choose **Search online**. Pacecrest does not read your location.
- **Mirror:** the camera is on only while the mirror is showing. No picture is kept or sent.
- **Voice:** the microphone is on only between your click and the next one, or until you close the notch. With **This PC**, your voice never leaves your computer. With **My connected AI**, the recording goes to that service under its own terms. Pacecrest keeps no recording.
- **Voice commands in Search** always use the offline speech reader, even if ordinary voice dictation uses a connected AI. The reader briefly writes a WAV and removes the application copy after transcription. Command words and search results are not kept in chat history. Only folders you explicitly grant are searched by name; no file-content index is kept. Folder grants and personal aliases are stored encrypted for your Windows account, excluded from portable backups, and removable in Settings > Voice. Choosing a saved website or workspace may open its saved sites in your browser; no command text is supplied to an AI service.
- **Ask and Translate** do nothing until you connect a service. Then what you ask or translate goes straight to the AI shown beside the box, under that service's own terms. A question takes the last messages of its chat along. Messages that stayed on your PC go to an online service only after you say yes, until Pacecrest closes. Copied text is sent only when you add it. Google may use what you send on its free tier to improve its products. Another AI answers for the chosen one only if you turn on automatic fallback; it is off at first, and paid services are never used that way. With Qwen on this PC, Ollama or LM Studio, nothing you ask leaves your PC, except with an Ollama model that is marked as cloud. Downloading a Qwen model gets it from huggingface.co. Your keys are saved encrypted. Your last 100 chats are saved encrypted on this PC, until you delete them under **Chat history**. They are not part of a backup.
- **ChatGPT sign-in** happens in your browser, on OpenAI's page. Pacecrest never sees your password and cannot read your ChatGPT chats. It keeps your email address and the sign-in encrypted on this PC. **Disconnect** ChatGPT under **Connections** to sign out.
- **Open in Claude** hands your question to the Claude app on your PC. Nothing is sent before you press Enter there.
- **Phone:** the link is off until you start it. Your PC then serves one page inside your own network. A device gets access only after you say yes on the PC, and only one device can be connected. Only the files and text that you add to it can be opened. The key of the connection is never saved. Nothing goes over the internet.
- If the player was closed, the play button opens Spotify, when installed, and resumes it. Without the app, a song from Spotify's web player reopens the web player, where you press play. Other tracks open a search.

## Deleting your data

Your data is on your computer, not on our servers. Delete items inside the app. When you uninstall the installed version, it asks whether to delete your data, and keeps it unless you choose Yes.

## Contact

Open an issue at https://github.com/DevanshPatel5388/Pacecrest/issues

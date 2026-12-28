# Vela

A click-to-open Windows productivity notch. Prototype for the primary display.

## Run on Windows 11

1. Install 64-bit Python 3.12 with the Python launcher (py). Extract the repository ZIP.
2. Double-click Start-Vela.cmd. First launch needs internet to install PySide6-Essentials 6.12.1 into a local .venv. No administrator rights required.
3. Click the star at the top center. Choose Exit to stop Vela.

For debugging run `.venv\Scripts\python.exe vela.py` from the extracted folder.

## Try the paste queue

Enable capture, then copy three separate images using Copy image or Snipping Tool. Click the star and select thumbnails in the desired order. Queue replaces any previous queue. Copy next closes the panel. Click the target document and press Ctrl+V. Repeat Copy next and paste for each item.

Explorer files use Shelf. Copy files in Explorer, choose Add copied files, select paths and Copy selected files. Paths must still exist. Snippets last for this session. Tools operate on the current clipboard or selected history cards.

## Privacy and limits

Capture starts off. While enabled it can collect sensitive data from any app. Pause before copying secrets. No application exclusions yet. Clear history removes Vela's queue and captured items only. Clear Shelf and Snippets separately. Exit discards session state. Windows clipboard, history and sync remain independent.

History evicts oldest entries including queued items past 24 entries or 64 MiB estimated payload. This is not a process memory limit. No cloud service, startup registration or synthetic keystrokes.

## Verification

Run `python -m unittest -v` with PySide6-Essentials installed. UI test uses offscreen Qt and skips Windows to avoid changing real clipboard data. Manually check click-only opening, Esc and outside dismissal, Word image paste order, Explorer paths, pause and clear, scaling, and top-edge overlap. Windows validation pending.
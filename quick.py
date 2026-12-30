import json

from PySide6.QtCore import Qt

MOST = 1200         # pixels on the longer side of a picture that was made smaller


def transform(name, text):
    if name == "Format JSON":
        return json.dumps(json.loads(text), ensure_ascii=False, indent=2)
    if name == "Remove duplicate lines":
        return "\n".join(dict.fromkeys(text.splitlines()))
    if name == "Trim lines":
        return "\n".join(line.strip() for line in text.splitlines())
    raise ValueError(name)


def quick_actions(panel):
    """@return {name: function} of everything the search can run."""
    def apply(name):
        text = panel.cb.text()
        if not text:
            panel.status.setText("Copy text first")
            return
        try:
            panel.write(transform(name, text))
        except (ValueError, RecursionError):
            panel.status.setText("Unable to format this JSON")

    def count():
        text = panel.cb.text()
        panel.status.setText(f"{len(text.split())} words \u2022 {len(text)} characters" if text else "Copy text first")

    def plain():
        text = panel.cb.text()
        panel.write(text) if text else panel.status.setText("Copy text first")

    def shrink():
        image = panel.cb.image()
        if image.isNull():
            panel.status.setText("Copy a picture first")
        else:
            big = max(image.width(), image.height()) > MOST
            panel.write(image.scaled(MOST, MOST, Qt.KeepAspectRatio, Qt.SmoothTransformation) if big else image)

    def lead_to(name):
        return lambda: panel.open_page(name)

    actions = {"Snip the screen": panel.snip, "Read text from the screen": panel.read_screen,
               "Read text in the copied picture": lambda: panel.read_words(panel.cb.image()),
               "Save the copied picture as a file": lambda: panel.save_picture(panel.cb.image()),
               f"Shrink the copied picture to {MOST} pixels": shrink, "Copy as plain text": plain,
               "New note": panel.open_note, "Speak a note": panel.speak_note,
               "Ask with my voice": lambda: panel.speak_to("Ask"), "Translate my voice": lambda: panel.speak_to("Translate"), "Send files to or from my phone": lead_to("Phone"), "Add a task": panel.tasks.add,
               "Start a 10 minute timer": lambda: panel.start_timer(600, ""),
               "Start a 25 minute timer": lambda: panel.start_timer(1500, ""), "Open reports": panel.tasks.reports.open,
               "Start or pause clipboard capture": panel.capture.toggle,
               "Show the lyrics": lead_to("Lyrics"), "Translate text": lead_to("Translate"),
               "Convert a file to PDF": lambda: (panel.open_page("Documents"), panel.documents.to_pdf.choose()),
               "Convert a PDF to Word": lambda: (panel.open_page("Documents"), panel.documents.to_word.choose()),
               "Edit, merge or split a PDF": lambda: (panel.open_page("Documents"), panel.documents.change.choose()),
               "Make a scan searchable": lambda: (panel.open_page("Documents"), panel.documents.scan.choose()),
               "Turn pictures into a PDF": lambda: (panel.open_page("Documents"), panel.documents.pictures.choose()),
               "Make a PDF smaller": lambda: (panel.open_page("Documents"), panel.documents.small.choose()),
               "Show the welcome tour": panel.show_tour, "Open settings": lead_to("Settings"),
               "Count words and characters in copied text": count,
               "Paste the current project one by one": panel.projects.start}
    for name in ("Format JSON", "Trim lines", "Remove duplicate lines"):
        actions[f"{name} in copied text"] = lambda n=name: apply(n)
    return actions

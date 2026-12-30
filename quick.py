import json
from ui.elements import Button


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

    def lead_to(name):
        return lambda: panel.open_page(name)

    actions = {"Snip the screen": panel.snip, "Read text from the screen": panel.read_screen,
               "New note": panel.open_note, "Send files to or from my phone": lead_to("Phone"), "Add a task": panel.tasks.add,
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
    for button in panel.tabs.page("Tools").findChildren(Button):
        if button.text() in ("Copy as plain text", "Fit clipboard image within 1200 \u00d7 1200",
                             "Extract text", "Export image\u2026"):
            def tool(b=button):
                panel.open_page("Tools")
                b.click()
            actions[button.text()] = tool
    return actions

import json
from PySide6.QtWidgets import QLineEdit, QListWidget, QVBoxLayout, QWidget
from services.maths import answer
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
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 2, 0, 0)
    layout.setSpacing(8)
    query = QLineEdit()
    query.setPlaceholderText("Search actions, or type a sum such as 15% of 80 • Enter to run")
    layout.addWidget(query)
    results = QListWidget()
    layout.addWidget(results)

    def apply(name):
        text = panel.cb.text()
        if not text:
            panel.status.setText("Copy text first")
            return
        try:
            panel.write(transform(name, text))
        except (ValueError, RecursionError):
            panel.status.setText("Unable to format this JSON")

    actions = {name: lambda n=name: apply(n) for name in
               ("Format JSON", "Trim lines", "Remove duplicate lines")}
    actions["Count words and characters"] = lambda: panel.status.setText(
        f"{len(panel.cb.text().split())} words • {len(panel.cb.text())} characters")
    actions["Snip and redact screen"] = panel.snip
    actions["Start current project queue"] = panel.projects.start
    for button in panel.tabs.page("Tools").findChildren(Button):
        if button.text() in ("Copy as plain text", "Fit clipboard image within 1200 × 1200",
                              "Extract text", "Export image…"):
            def tool(b=button):
                panel.open_page("Tools")
                b.click()
            actions[button.text()] = tool

    asked = []      # the offer to send the words to the AI, always last

    def search():
        results.clear()
        asked.clear()
        result = answer(query.text())
        if result:
            results.addItem(f"= {result}")
        if query.text().strip() and not result and panel.assistant.ready:
            asked.append(f"Ask AI: {query.text().strip()}")
        results.addItems([name for name in actions if query.text().casefold() in name.casefold()])
        results.addItems(asked)
        results.setCurrentRow(0)

    def run():
        result = answer(query.text())
        if result and results.currentRow() == 0:
            if panel.write(result):
                panel.status.setText(f"{result} copied")
        elif asked and results.currentItem() and results.currentRow() == results.count() - 1:
            text = query.text().strip()
            query.clear()
            panel.ask_about(text)
        elif results.currentItem():
            actions[results.currentItem().text()]()

    query.textChanged.connect(search)
    query.returnPressed.connect(run)
    results.itemActivated.connect(run)
    button = Button("Run selected action")
    button.clicked.connect(run)
    layout.addWidget(button)
    search()
    return page

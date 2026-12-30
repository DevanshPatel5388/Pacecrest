"""Snippets: the list on the left, the text on the right, like the notes."""
from ui.notes import NotesPage


class SnippetsPage(NotesPage):
    NEW = "New snippet"
    LIST, PAPER = "Snippets", "Text of the snippet"
    ASK = "Type a text you use often, such as your address or a reply. It is saved as you type."
    NONE = ("lines", "No snippets yet", "Your address, a reply,\na phone number")

    def __init__(self, snippets):
        super().__init__(snippets)
        self.copy_all.setObjectName("next")
        self.list.itemDoubleClicked.connect(lambda _: self.copy_all.click())
        self.list.setToolTip("Double-click to copy")

    def describe(self):
        super().describe()
        text = self.paper.toPlainText()
        self.when.setText(f"{len(text)} characters \u2022 double-click a snippet to copy it" if text.strip() else "")

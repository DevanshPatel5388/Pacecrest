"""Explicit external transfer. No account access, background paste, or response scraping."""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel,
                               QPlainTextEdit, QVBoxLayout)

SITES = {"Claude": "https://claude.ai/new", "ChatGPT": "https://chatgpt.com/"}


def excerpts(items, question):
    from services import keshav_docs as docs
    from services.keshav_context import wrap
    blocks = []
    for item in items:
        parts, how = docs.choose(item.value, question, 5000 // len(items))
        if parts:
            body, _ = docs.render(item.value, parts, how)
            blocks.append(wrap(item.value.name, body))
    return "\n\n".join(blocks)


def exchange(k, site):
    if k.prefs["local"] or k.ask.number or k.job:
        k.notice("External handoff requires online mode and an idle chat")
        return
    chat = k.chat()
    dlg = QDialog(k.panel)
    dlg.setWindowTitle(f"Manual handoff · {site}")
    layout = QVBoxLayout(dlg)
    layout.addWidget(QLabel("Review the draft. Copy uses your system clipboard and may enter clipboard history.\n"
                            "Only the editable draft is copied. Paste and send in the browser yourself."))
    draft = QPlainTextEdit()
    draft.setPlainText(k.ask.box.text())
    layout.addWidget(draft)
    reply = QPlainTextEdit()
    reply.setPlaceholderText("Optional · paste a reply here to import it into this chat")
    layout.addWidget(reply)
    buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
    copy = buttons.addButton("Copy draft", QDialogButtonBox.ActionRole)
    browser = buttons.addButton("Open " + site, QDialogButtonBox.ActionRole)
    if k.context.of(chat, "document"):
        add = buttons.addButton("Preview document excerpts", QDialogButtonBox.ActionRole)

        def include():
            if active():
                block = excerpts(k.context.of(chat, "document"), draft.toPlainText())
                if block:
                    draft.appendPlainText(block)
                    add.setEnabled(False)
        add.clicked.connect(include)
    save = buttons.addButton("Import reply", QDialogButtonBox.AcceptRole)
    layout.addWidget(buttons)

    def active():
        import windows
        return not windows.locked() and not k.prefs["local"] and k.chat() == chat and not k.ask.number and not k.job

    def import_text():
        if active() and draft.toPlainText().strip() and reply.toPlainText().strip():
            if len(draft.toPlainText()) > 8000 or len(reply.toPlainText()) > 16000:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(dlg, "Import", "Shorten the draft to 8,000 and the reply to 16,000 characters.")
                return
            dlg.accept()
    copy.clicked.connect(lambda: active() and QApplication.clipboard().setText(draft.toPlainText()))
    browser.clicked.connect(lambda: active() and QDesktopServices.openUrl(QUrl(SITES[site])))
    save.clicked.connect(import_text)
    buttons.rejected.connect(dlg.reject)
    if dlg.exec() and active():
        k.import_text(site, draft.toPlainText(), reply.toPlainText())
    dlg.deleteLater()

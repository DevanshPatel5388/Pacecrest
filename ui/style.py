"""Style for the standard Qt inputs that sit on the glass."""
import re

from ui.ink import QUIET, WHITE, look, veil

# @vN@ is a veil of strength N, the other marks are colours of the look.
SHEET = """
* {color:@ink@; font-family:'Segoe UI Variable Text','Segoe UI','Inter'; font-size:13px;}
QLineEdit,QPlainTextEdit,QListWidget {background:@field@;
 border:1px solid @v30@; border-radius:11px; selection-background-color:#0a84ff;}
QLineEdit {padding:0 10px; min-height:30px;}
QPlainTextEdit {padding:6px;}
QLineEdit:focus,QPlainTextEdit:focus,QListWidget:focus {border:1px solid @v120@;}
QLineEdit:hover {background:@over@;}
QListWidget {padding:4px; outline:0;}
QListWidget::item {padding:6px 8px; border-radius:8px;}
QListWidget::item:hover {background:@v22@;}
QListWidget::item:selected {background:rgba(10,132,255,@pick@); color:#ffffff;}
QListWidget#cards {background:transparent; border:0; padding:0;}
QListWidget#recipes::item {background:@v16@; margin:2px; padding:7px;}
QListWidget#recipes::item:selected {background:rgba(10,132,255,150);}
QComboBox QAbstractItemView {background:@sheet@; border:1px solid @line@; border-radius:8px;
 selection-background-color:#0a84ff; padding:4px;}
QScrollArea,QScrollArea>QWidget>QWidget {background:transparent; border:0;}
QScrollBar:vertical {background:transparent; width:8px; margin:3px 1px;}
QScrollBar:horizontal {background:transparent; height:6px; margin:0 6px;}
QScrollBar::handle {background:@v70@; border-radius:3px; min-height:28px; min-width:28px;}
QScrollBar::handle:hover {background:@v120@;}
QScrollBar::add-line,QScrollBar::sub-line,QScrollBar::add-page,QScrollBar::sub-page {background:transparent; width:0; height:0;}
QSlider::groove:horizontal {height:4px; border-radius:2px; background:@v56@;}
QSlider::sub-page:horizontal {border-radius:2px; background:@ink@;}
QSlider::handle:horizontal {width:18px; height:18px; margin:-7px 0; border-radius:9px; background:#ffffff;}
QLabel {background:transparent;}
QLabel#hint {color:@quiet@; font-size:12px;}
QLabel#group {color:@quiet@; font-size:12px; font-weight:600;}
QMenu,QDialog,QMessageBox {background:@sheet@;}
QMenu {border:1px solid @line@; padding:5px;}
QMenu::item {padding:6px 22px; border-radius:6px;}
QMenu::item:selected {background:#0a84ff; color:#ffffff;}
QDialog QPushButton {background:@button@; border:0; border-radius:8px; padding:7px 14px;}
QToolTip {background:@sheet@; color:@ink@; border:1px solid @line@; padding:4px;}
"""


def style():
    """@return the style sheet for the look that is on."""
    marks = {"ink": WHITE.name(), "quiet": QUIET.name(), "sheet": "#f3f4f9" if look.light else "#1c1e27",
             "line": "#c3c8d6" if look.light else "#3a3d4a", "button": "#dfe3ee" if look.light else "#30333f",
             "field": "rgba(255,255,255,120)" if look.light else "@v18@",
             "over": "rgba(255,255,255,170)" if look.light else "@v28@",
             "pick": "230" if look.light else "150"}

    def fill(found):
        name = found[1]
        if name[0] == "v" and name[1:].isdigit():
            shade = veil(int(name[1:]))
            return f"rgba({shade.red()},{shade.green()},{shade.blue()},{shade.alpha()})"
        return marks[name]
    return re.sub(r"@(\w+)@", fill, re.sub(r"@(field|over)@", fill, SHEET))


"""Style for the standard Qt inputs that sit on the glass."""

STYLE = """
* {color:#ffffff; font-family:'Segoe UI Variable Text','Segoe UI','Inter'; font-size:13px;}
QLineEdit,QPlainTextEdit,QListWidget {background:rgba(255,255,255,18);
 border:1px solid rgba(255,255,255,30); border-radius:11px; selection-background-color:#0a84ff;}
QLineEdit {padding:0 10px; min-height:30px;}
QPlainTextEdit {padding:6px;}
QLineEdit:focus,QPlainTextEdit:focus,QListWidget:focus {border:1px solid rgba(255,255,255,120);}
QLineEdit:hover {background:rgba(255,255,255,28);}
QListWidget {padding:4px; outline:0;}
QListWidget::item {padding:6px 8px; border-radius:8px;}
QListWidget::item:hover {background:rgba(255,255,255,22);}
QListWidget::item:selected {background:rgba(10,132,255,150);}
QListWidget#cards {background:transparent; border:0; padding:0;}
QListWidget#recipes::item {background:rgba(255,255,255,16); margin:2px; padding:7px;}
QListWidget#recipes::item:selected {background:rgba(10,132,255,150);}
QComboBox QAbstractItemView {background:#1c1e27; border:1px solid #3a3d4a; border-radius:8px;
 selection-background-color:#0a84ff; padding:4px;}
QScrollArea,QScrollArea>QWidget>QWidget {background:transparent; border:0;}
QScrollBar:vertical {background:transparent; width:8px; margin:3px 1px;}
QScrollBar:horizontal {background:transparent; height:6px; margin:0 6px;}
QScrollBar::handle {background:rgba(255,255,255,70); border-radius:3px; min-height:28px; min-width:28px;}
QScrollBar::handle:hover {background:rgba(255,255,255,120);}
QScrollBar::add-line,QScrollBar::sub-line,QScrollBar::add-page,QScrollBar::sub-page {background:transparent; width:0; height:0;}
QSlider::groove:horizontal {height:4px; border-radius:2px; background:rgba(255,255,255,56);}
QSlider::sub-page:horizontal {border-radius:2px; background:#ffffff;}
QSlider::handle:horizontal {width:18px; height:18px; margin:-7px 0; border-radius:9px; background:#ffffff;}
QLabel {background:transparent;}
QLabel#hint {color:#c6cad6; font-size:12px;}
QLabel#group {color:#c6cad6; font-size:12px; font-weight:600;}
QMenu,QDialog,QMessageBox {background:#1c1e27;}
QMenu {border:1px solid #3a3d4a; padding:5px;}
QMenu::item {padding:6px 22px; border-radius:6px;}
QMenu::item:selected {background:#0a84ff;}
QDialog QPushButton {background:#30333f; border:0; border-radius:8px; padding:7px 14px;}
QToolTip {background:#1c1e27; color:#ffffff; border:1px solid #3a3d4a; padding:4px;}
"""

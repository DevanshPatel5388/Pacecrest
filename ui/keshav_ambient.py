"""Ask activity and optional edge strips. No recording, screenshots or model requests."""
import math
import time
from collections import deque
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget
import windows


def activity(enabled, mic, permission, job, audio, turn, watch):
    if not enabled:
        return ""
    return mic or permission or job or audio or ("Thinking" if turn else "") or ("Watching" if watch else "")


def desktop_visible():
    if not windows.WINDOWS or windows.locked():
        return False
    import ctypes
    user = ctypes.WinDLL("user32")
    user.OpenInputDesktop.restype = ctypes.c_void_p
    handle = user.OpenInputDesktop(0, False, 0x0100)
    if not handle:
        return False
    user.CloseDesktop(ctypes.c_void_p(handle))
    state = ctypes.c_int()
    return (ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0
            and state.value == 5)  # QUNS_ACCEPTS_NOTIFICATIONS


def accent(settings, state):
    if "permission" in state.lower():
        return QColor("#e5a244")
    if any(k in state.lower() for k in ("screen", "reading", "search", "comparing")):
        return QColor("#37baca")
    return QColor({"Blue": "#558de8", "Teal": "#32b6ac"}.get(settings.get("accent"), "#9572e9"))


class Strip(QWidget):
    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        for flag in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_TransparentForMouseEvents):
            self.setAttribute(flag)
        self.phase = 0.
        self.color = QColor("#9572e9")

    def paintEvent(self, event):
        p = QPainter(self)
        horizontal = self.width() > self.height()
        length = self.width() if horizontal else self.height()
        for i in range(6):
            g = QLinearGradient(0, 0, length if horizontal else 0, 0 if horizontal else length)
            for j in range(9):
                c = QColor(self.color if j % 2 else "#638af3")
                c.setAlpha(round(self.color.alpha() * (1-i/6)**2 * (.72+.27*math.sin(self.phase+j*.78))))
                g.setColorAt(j/8, c)
            offset = i if self.edge in (0, 2) else 5-i
            if horizontal:
                p.fillRect(0, offset, length, 1, g)
            else:
                p.fillRect(offset, 0, 1, length, g)
        p.end()


class Indicator(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(42, 24)
        self.setAccessibleName("Keshav activity")
        self.samples = deque([0.] * 12, maxlen=12)
        self.state = ""
        self.strips = []
        self.prefs = {}
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.frame)
        self.next_check = 0.
        self.available = False
        self.preview = False
        self.hide()
        QGuiApplication.instance().screenRemoved.connect(self.hide_edges)
        QGuiApplication.instance().aboutToQuit.connect(self.clear)

    def clear(self):
        self.sync("", self.prefs)

    def hide_edges(self, *_):
        for strip in self.strips:
            strip.hide()
        self.available = False
        self.next_check = 0.

    def sync(self, state, prefs):
        if state != self.state:
            self.samples = deque([0.] * 12, maxlen=12)
        self.state, self.prefs = state, prefs
        self.timer.stop()
        self.hide_edges()
        active = bool(state and prefs.get("appearance") in ("Ambient", "Persona"))
        self.setVisible(active)
        if active:
            self.setAccessibleDescription(state)
            self.frame()
            if not self.preview and windows.WINDOWS:
                self.timer.start(250 if prefs.get("reduce") else 33)

    def level(self, amplitude):
        if self.state == "Listening" and self.prefs.get("wave") and not self.prefs.get("reduce"):
            self.samples.append(max(0., min(1., amplitude)))
            self.update()

    def frame(self):
        if not self.state:
            return
        now = time.monotonic()
        if not self.prefs.get("reduce"):
            self.update()
        if self.preview or not windows.WINDOWS or not self.isVisible():
            if self.available:
                self.hide_edges()
            return
        if now >= self.next_check:
            if not desktop_visible():
                self.hide_edges()
                self.next_check = now + .25
                return
            screens = QGuiApplication.screens() if self.prefs.get("all_displays") else [
                QGuiApplication.screenAt(QCursor.pos()) or self.screen()]
            boxes = []
            for screen in screens:
                r = screen.geometry()
                boxes.extend([(r.x(), r.y(), r.width(), 6), (r.x(), r.bottom()-5, r.width(), 6),
                              (r.x(), r.y()+6, 6, r.height()-12), (r.right()-5, r.y()+6, 6, r.height()-12)])
            while len(self.strips) < len(boxes):
                self.strips.append(Strip(self))
            for i, strip in enumerate(self.strips):
                if i >= len(boxes):
                    strip.hide()
                    continue
                strip.edge = i % 4
                strip.setGeometry(*boxes[i])
                if not strip.isVisible():
                    if not windows.hide_from_capture(int(strip.winId()), True):
                        self.hide_edges()
                        self.next_check = now + 1
                        return
                    strip.show()
            self.available = True
            self.next_check = now + .25
        if self.available:
            for strip in self.strips:
                strip.color = accent(self.prefs, self.state)
                strip.color.setAlpha(max(0, min(190, self.prefs.get("glow", 95))))
                strip.phase = 0 if self.prefs.get("reduce") else now * self.prefs.get("motion", 100) / 80
                strip.update()

    def hideEvent(self, event):
        self.hide_edges()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(accent(self.prefs, self.state))
        if self.state == "Listening" and self.prefs.get("wave") and not self.prefs.get("reduce"):
            for i, level in enumerate(self.samples):
                h = 2 + round(18 * math.sqrt(level))
                p.drawRoundedRect(3+i*3, 12-h//2, 2, h, 1, 1)
        elif self.prefs.get("appearance") == "Persona":
            for x in (13, 24):
                p.drawRoundedRect(x, 7, 5, 10, 2, 2)
        else:
            phase = 0 if self.prefs.get("reduce") else time.monotonic()*self.prefs.get("motion", 100)/50
            for i in range(3):
                p.drawEllipse(8+i*10, 9+round(2*math.sin(phase+i)), 6, 6)
        p.end()


def customize(owner):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QSpinBox
    dlg = QDialog(owner.panel)
    dlg.setWindowTitle("Keshav · appearance")
    form = QFormLayout(dlg)
    draft = owner.prefs.copy()
    sample = Indicator(dlg)
    sample.preview = True

    def change(key, value):
        draft[key] = value
        preview = dict(draft, wave=False)
        sample.sync("Thinking", preview)

    for key, label, options in (("appearance", "Style", ["Minimal", "Ambient", "Persona"]),
                                ("accent", "Accent", ["Violet", "Blue", "Teal"])):
        box = QComboBox()
        box.addItems(options)
        box.setCurrentText(draft[key])
        box.currentTextChanged.connect(lambda value, k=key: change(k, value))
        form.addRow(label, box)
    for key, label, low, high in (("glow", "Edge brightness", 0, 190), ("motion", "Motion speed", 25, 175)):
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(draft[key])
        spin.valueChanged.connect(lambda value, k=key: change(k, value))
        form.addRow(label, spin)
    for key, title in (("wave", "Show microphone levels"), ("reduce", "Reduce motion"),
                       ("all_displays", "Light all displays")):
        check = QCheckBox(title)
        check.setChecked(draft[key])
        check.toggled.connect(lambda value, k=key: change(k, value))
        form.addRow(check)
    form.addRow("Indicator preview · no audio", sample)
    change("appearance", draft["appearance"])
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    form.addRow(buttons)
    if dlg.exec():
        for key in ("appearance", "accent", "glow", "motion", "wave", "reduce", "all_displays"):
            owner.prefs[key] = draft[key]
        owner.save()
        owner.display()
    dlg.deleteLater()

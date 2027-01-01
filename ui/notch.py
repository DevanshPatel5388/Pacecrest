"""The notch: one window that rests at the screen edge and springs open into the panel."""
from dataclasses import replace

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget
from shiboken6 import isValid

import windows
from services import hud, volume
from services.lastplayed import search_link, use_spotify
from ui.elements import Crossfade
from ui.ink import LEAF, PAPER
from ui.material import Glass
from ui.pages import picture
from ui.physics import FADE, SHAPE, Value, clock, rubber
from ui.player import ClosedFace
from ui.tuck import Tuck

RESTING = (190, 32, 14)   # width, height, corner radius
TUCKED = (190, 5, 3)
OPEN_RADIUS = 32
OPEN_WIDTH = 860
EAR = 10                  # flare where the notch meets the screen edge
REST = 320                # ms the pointer rests on the closed notch before it opens
MARGIN = 46               # room around the open notch for its shadow and overshoot


class Notch(QWidget):
    """Owns the shape, the glass and the change between closed and open.

    panel is the open content. It needs open_width(), open_height(), take_focus() and three hooks: woke(), rested()
    and dropped(mime data).
    """

    def __init__(self, panel):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setAccessibleName("Pacecrest")
        self.setToolTip("Pacecrest \u2022 click to open or drop files here")
        self.panel = panel
        self.glass = Glass()
        self.is_open = False
        self.track = None
        self.last = None
        self.capturing = False
        self.live = False
        self.still = None              # finished glass, kept while nothing moves
        self.home = QPoint(0, 0)       # top centre of the notch on the screen
        self.limits = QRect(0, 0, 1280, 720)
        self.previous = None           # window to return the keyboard to
        self.grip = None               # where a pull started
        self.pulled = 0.0
        self.send = lambda name, value=0.0: None
        self.reopen = self.open_again
        self.look = self.photograph

        width, height, radius = RESTING
        self.w, self.h = Value(self, width, SHAPE, 1.0, .05), Value(self, height, SHAPE, 1.0, .05)
        self.x_ = Value(self, 0, SHAPE, 1.0, .05)
        self.radius = Value(self, radius, SHAPE, 1.0, .05)
        self.amount = Value(self, 0, FADE)

        self.view = QWidget(self)      # clips the content to the moving shape
        self.face = ClosedFace()       # what the closed notch shows
        self.face.setParent(self.view)
        self.compact = self.face.player
        self.compact.command.connect(self.request)
        self.face.hide()
        panel.setParent(self.view)
        panel.hide()
        self.veil = Crossfade(self.view, grow=0.92)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.check)
        self.scenery = QTimer(self)
        self.scenery.setInterval(400)
        self.scenery.timeout.connect(self.see_again)
        self.hover_opens = True
        self.armed = True              # False after closing under the pointer, until it leaves
        self.rested = 0                # ms the pointer has been still enough on the notch
        self.resting = QTimer(self)
        self.resting.setInterval(60)
        self.resting.timeout.connect(self.rest_on)
        self.tucked = False
        self.ghost = False             # shown for a message, with clicks going through
        self.talk_over = True          # messages may come out over a window
        self.tuck = Tuck(self)
        self.hud = hud.Hud(self)       # which message shows, and for how long
        self.hud.show.connect(self.present)
        self.loud = None               # the volume seen last
        self.ear = QTimer(self)
        self.ear.setInterval(300)
        self.ear.timeout.connect(self.listen)

    # Shape and place

    def closed_shape(self):
        if self.tucked:
            return TUCKED
        return self.face.shape() or RESTING

    def shown_face(self):
        """The closed content, or None while there is nothing to show."""
        return self.face if self.face.shape() and not self.tucked else None

    def open_size(self):
        return min(self.panel.open_width(), self.limits.width() - 24), self.panel.open_height()

    def centre_for(self, width):
        """Keep the notch inside the screen when it sits near a corner."""
        half = width / 2 + EAR
        return min(max(self.home.x(), self.limits.left() + half), self.limits.right() + 1 - half)

    def place(self, home, limits):
        """@param home top centre in screen coordinates. @param limits usable screen area."""
        self.home, self.limits = home, limits
        self.reshape(jump=True)

    def reshape(self, jump=False, hover=False):
        """Send the shape to where the current state wants it."""
        if self.is_open:
            width, height = self.open_size()
            radius, glass = OPEN_RADIUS, 1
            self.panel.setFixedSize(width, height)
        else:
            width, height, radius = self.closed_shape()
            glass = 0
            if hover and not self.tucked:
                width, height = width + 12, height + 4
        for value, target in ((self.w, width), (self.h, height), (self.radius, radius),
                              (self.x_, self.centre_for(width)), (self.amount, glass)):
            value.jump(target) if jump else value.to(target)
        self.stretch_canvas()
        self.on_frame()

    def stretch_canvas(self):
        """Size the window for everything the motion may touch, and no more at rest."""
        width, height, _ = self.closed_shape()
        most = max(width, (self.face.shape() or RESTING)[0])
        moving = self.is_open or self.amount.value > .01 or self.w.value > most + 30
        if moving:
            width, height = max(width, self.open_size()[0]), max(self.open_size()[1], self.h.value) + MARGIN
            side = MARGIN
        else:
            width = most if self.w in clock.active.values() or self.w.value > width else width
            height, side = max(height, self.h.value) + 14, EAR + 10
        left = min(self.centre_for(width), self.x_.value) - width / 2 - side
        right = max(self.centre_for(width), self.x_.value) + width / 2 + side
        box = QRect(int(left), self.home.y(), int(right - left) + 1, int(height) + 1)
        if box != self.geometry():
            self.setGeometry(box)

    def shape_rect(self):
        """The notch outline in widget coordinates."""
        return QRectF(self.x_.value - self.w.value / 2 - self.x(), 0, self.w.value, self.h.value)

    def on_frame(self):
        if not isValid(self.panel):     # Pacecrest is closing.
            return
        r = self.shape_rect().toRect()
        self.view.setGeometry(r)
        for child in (self.face, self.panel):
            child.move((r.width() - child.width()) // 2, 0)
        self.veil.setGeometry(self.view.rect())
        self.veil.corner = max(0.0, self.radius.value)
        if not self.is_open and not self.moving():
            self.stretch_canvas()
            self.view.setGeometry(self.shape_rect().toRect())
        self.update()

    def moving(self):
        return any(id(v) in clock.active for v in (self.w, self.h, self.x_, self.amount))

    def paintEvent(self, event):
        p = QPainter(self)
        r = self.shape_rect()
        if self.moving():
            self.still = None
            self.paint_glass(p, r)
        else:  # At rest the glass is drawn once and reused while elements animate on it.
            ratio = self.devicePixelRatioF()
            key = (r.getRect(), self.radius.value, self.glass.look(), self.pos(), self.size(), ratio)
            if not self.still or self.still[0] != key:
                shot = QPixmap(self.size() * ratio)
                shot.setDevicePixelRatio(ratio)
                shot.fill(Qt.transparent)
                layer = QPainter(shot)
                self.paint_glass(layer, r)
                layer.end()
                self.still = (key, shot)
            p.drawPixmap(0, 0, self.still[1])
        if self.tucked and not self.is_open:
            self.paint_line(p, r)
        elif self.capturing and not self.is_open:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LEAF))
            p.drawEllipse(QRectF(r.right() - 13, 7, 6, 6))

    def paint_line(self, p, r):
        """Progress of the timer, else of the song, on the tucked line."""
        share, color = self.face.progress()
        if share > 0 and r.height() < 12:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(r.left() + 2, r.top() + 1, (r.width() - 4) * min(1.0, share), 3), 1.5, 1.5)

    def paint_glass(self, p, r):
        self.glass.paint(p, r, self.radius.value, EAR, min(1.0, max(0.0, self.amount.value)), self.pos())

    # Backdrop

    def photograph(self, area):
        """Return the desktop pixels behind area."""
        screen = QApplication.screenAt(area.center()) or QApplication.primaryScreen()
        if QApplication.platformName() == "offscreen":
            return None
        origin = screen.geometry().topLeft()
        return screen.grabWindow(0, area.x() - origin.x(), area.y() - origin.y(),
                                 area.width(), area.height()).toImage()

    def backdrop_area(self):
        width = min(OPEN_WIDTH, self.limits.width() - 24)     # Any page may follow a narrow one.
        centre = self.centre_for(width)
        return QRect(int(centre - width / 2) - 24, self.home.y(), width + 48, 560) & self.limits

    def see(self, covered=True):
        if not self.glass.enabled:
            self.glass.see(None, QRect())
            return
        area = self.backdrop_area()
        shape = self.shape_rect().translated(self.pos()).toAlignedRect().adjusted(-EAR, 0, EAR, 2)
        self.glass.see(self.look(area), area, shape if covered else None)

    def see_again(self):
        if self.is_open and not self.moving():
            self.see(covered=False)
            self.update()

    def set_live(self, on):
        """Keep the glass up to date while open. Screen pictures then leave Pacecrest out."""
        self.live = on
        self.follow_scenery()

    def follow_scenery(self):
        want = self.live and self.is_open and self.glass.enabled
        if QApplication.platformName() == "windows":
            ready = windows.hide_from_capture(int(self.winId()), want)
            if want and ready:
                self.scenery.start()
                return
        self.scenery.stop()

    # Open and close

    def click(self):
        self.expand()

    def expand(self, focus=True):
        """Open the notch."""
        self.show()
        if self.is_open:
            self.activateWindow()
            return
        if QApplication.platformName() == "windows":
            self.previous = windows.foreground()
            windows.accept_focus(int(self.winId()), True)
        self.see()
        old = self.contents()
        self.hud.clear()
        self.face.say("")
        self.is_open = True
        self.set_tucked(False)
        self.setToolTip("")
        self.panel.woke()
        self.reshape()
        self.swap(old, self.panel)
        self.follow_scenery()
        self.resting.stop()
        self.watch.start(700 if focus else 300)
        if focus:
            self.raise_()
            self.activateWindow()
            self.panel.take_focus()

    def collapse(self, give_back=True):
        """Close the notch and hand the keyboard back."""
        if not self.is_open:
            return
        self.watch.stop()
        old = self.contents()
        self.is_open = False
        self.armed = not self.shape_rect().translated(self.pos().toPointF()).contains(self.cursor().pos().toPointF())
        self.follow_scenery()
        self.panel.rested()
        self.write(self.hud.current or self.hud.ongoing)
        self.reshape()
        self.show_track_tip()
        self.swap(old, self.shown_face())
        if QApplication.platformName() == "windows":
            if give_back and self.isActiveWindow():
                windows.give_back(self.previous)
            windows.accept_focus(int(self.winId()), False)

    def contents(self):
        """A picture of what the notch shows now, even halfway through a change."""
        if clock.reduced or not self.isVisible():
            return None
        for part in (self.veil, self.panel, self.face):
            if part.isVisible():
                return picture(part) if part is not self.veil else part.grab()
        return None

    def swap(self, old, live):
        """Blend to other content. It takes clicks once it is fully in place."""
        self.veil.after = None
        for part in (self.panel, self.face):
            part.hide()
        if live is not None and not clock.reduced:
            live.ensurePolished()
            new = picture(live)
        else:
            new = None
        self.veil.setGeometry(self.view.rect())
        self.veil.run(old, new, lambda: self.settle(live))

    def settle(self, live):
        if live is not None:
            live.show()
            if live is self.panel and self.isActiveWindow():
                self.panel.take_focus()

    def set_tucked(self, on, through=False):
        """Shrink to a thin line that lets clicks through, or come back.

        @param through come back for a moment only, and keep letting clicks through.
        """
        if not on and not through and self.ghost:
            self.ghost = False          # The window below is gone, so take clicks again.
            if QApplication.platformName() == "windows":
                windows.pass_clicks(int(self.winId()), False)
        if on == self.tucked or (on and self.is_open):
            return
        self.ghost = through
        old = self.contents()
        self.tucked = on
        if not on and not self.is_open and not self.hud.current:
            self.write(self.hud.ongoing)
        if QApplication.platformName() == "windows":
            windows.pass_clicks(int(self.winId()), on or through)
        if not self.is_open:
            self.reshape()
            self.swap(old, self.shown_face())

    def grow(self):
        """Follow a page that needs another height."""
        if self.is_open:
            self.reshape()

    # Media

    def request(self, name, value=0.0):
        """Pass a media command on, or look the song up again if its player was closed."""
        if name == "toggle" and self.track and not self.track.live:
            self.reopen(self.track)
        else:
            self.send(name, value)

    def open_again(self, track):
        """Play in Spotify where possible; otherwise search for the song."""
        installed = windows.has_protocol("spotify")
        if installed and use_spotify(track, installed):
            if QDesktopServices.openUrl(QUrl("spotify:")):
                self.send("resume")
                return
        QDesktopServices.openUrl(QUrl(search_link(track)))

    def show_track(self, track):
        """Show a live track. Without one, fall back to the last one played."""
        if track:
            self.last = replace(track, playing=False, can_previous=False, can_next=False, live=False)
        else:
            track = self.last
        self.track = track
        before = self.face.shape()
        self.face.show_track(track)
        self.panel.show_track(track)
        self.follow_face(before)

    def show_timer(self, name, left, share):
        """Show a running task on the closed notch. An empty name removes it."""
        before = self.face.shape()
        self.face.show_timer(name, left, share)
        self.follow_face(before)

    def say(self, text, level=None, mark=None, loud=False):
        """Show a short message of Pacecrest on the closed notch. Empty text ends every message.

        @param level draws a bar. @param mark icon name and colour, a check mark if left out.
        @param loud also show it when a window has tucked the notch away.
        """
        if not text:
            self.hud.clear()
            self.present(self.hud.ongoing)
            return
        symbol, color = mark or ("check", "")
        rank = hud.ADJUST if level is not None else hud.ROUTINE
        self.hud.post(hud.Note("message", text, symbol, level, rank, color, loud))

    def present(self, note):
        """Show what the Hud chose, or end the last message. None ends it."""
        if note and note.kind != "message" and self.hud.full():
            note = None
        if note and note.loud and self.tucked and self.talk_over:
            self.tuck.call(self.hud.duration(note) / 1000 + .4)
        before = self.face.shape()
        self.write(None if self.is_open or self.tucked else note)
        self.follow_face(before)

    def write(self, note):
        """Put a note on the closed face, without changing the shape yet."""
        if not note:
            self.face.say("")
            return
        color = note.color or (LEAF if note.mark == "check" else PAPER)
        self.face.say(note.text, note.level, (note.mark, color), note.kind != "message", note.label)

    def listen(self):
        """Show the volume when anything changed it. Only for a PC where Windows cannot tell by itself."""
        if self.is_open or self.tucked or not self.isVisible():
            self.loud = None
            return
        now = volume.level()
        if now is not None and self.loud is not None and abs(now - self.loud) > .004:
            self.hud.post(hud.volume(now, False))
        self.loud = now

    def show_line(self, text):
        """Show a lyric line under the closed player. None removes it."""
        before = self.face.shape()
        self.face.sing(text)
        self.follow_face(before)

    def follow_face(self, before):
        """Change shape when the closed content needs more or less room."""
        if self.is_open:
            return
        self.show_track_tip()
        if self.tucked:
            self.update()
        elif before != self.face.shape():
            old = self.contents()
            self.reshape()
            self.swap(old, self.shown_face())

    def show_track_tip(self):
        t = self.track
        self.setToolTip(f"{t.title}\n{t.artist}\nScroll to change volume" if t
                        else "Pacecrest \u2022 click to open or drop files here")

    def forget(self):
        self.last = None
        self.show_track(None)

    def set_capturing(self, on):
        """Show a green dot while clipboard capture is on."""
        self.capturing = on
        self.update()

    def closeEvent(self, event):
        """Nothing here moves any more, so the clock can let go of it."""
        super().closeEvent(event)
        for timer in (self.hud.timer, self.resting, self.watch, self.ear, self.scenery):
            timer.stop()
        for value in (self.w, self.h, self.x_, self.radius, self.amount):
            clock.active.pop(id(value), None)

    # Input

    def enterEvent(self, event):
        if not self.is_open:
            self.reshape(hover=True)
            self.rested = 0
            if self.hover_opens and self.armed:
                self.resting.start()

    def rest_on(self):
        """Open once the pointer has rested on the notch, away from the buttons.

        A notch that sits over a window waits for a click, so reaching for a tab never opens it.
        """
        spot = self.mapFromGlobal(self.cursor().pos())
        if (self.is_open or self.tucked or not self.hover_opens
                or not self.shape_rect().contains(spot.toPointF())):
            self.resting.stop()
            return
        busy = (self.grip is not None or self.tuck.covering or self.tuck.holding() is not False
                or isinstance(self.childAt(spot), QAbstractButton))
        self.rested = 0 if busy else self.rested + self.resting.interval()
        if self.rested >= REST:
            self.expand(focus=False)

    def leaveEvent(self, event):
        self.armed = True
        self.resting.stop()
        if not self.is_open and self.grip is None:
            self.reshape()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self.is_open and not self.shape_rect().contains(event.position()):
            self.collapse()  # a click on the shadow is a click outside
            return
        self.grip, self.pulled = event.globalPosition().y(), 0.0

    def mouseMoveEvent(self, event):
        """Pull the notch like a rubber sheet: down to open, up to close."""
        if self.grip is None:
            return
        self.pulled = event.globalPosition().y() - self.grip
        way = min(0.0, self.pulled) if self.is_open else max(0.0, self.pulled)
        base = self.open_size()[1] if self.is_open else self.closed_shape()[1]
        self.h.jump(base + rubber(way, 90))
        self.stretch_canvas()
        self.on_frame()

    def mouseReleaseEvent(self, event):
        if self.grip is None:
            return
        self.grip = None
        if not self.is_open and (abs(self.pulled) < 5 or self.pulled > 24):
            if abs(self.pulled) < 5 and self.face.on_strip(event.position().y()) and not self.tucked:
                self.panel.open_page("Lyrics")
            self.expand()
        elif self.is_open and self.pulled < -36:
            self.collapse()
        else:
            self.reshape()

    def wheelEvent(self, event):
        if self.track and not self.is_open and event.angleDelta().y():
            volume.nudge(event.angleDelta().y())
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.is_open:
            self.collapse()
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.is_open and not self.isActiveWindow():
            QTimer.singleShot(60, self.left)

    def left(self):
        """Close when the person moved to another program, not to one of Pacecrest's own dialogs."""
        busy = QApplication.activeModalWidget() or QApplication.activePopupWidget()
        window = QApplication.activeWindow()
        while window and not busy:
            busy = window is self
            window = window.parentWidget()
        if self.is_open and self.isVisible() and not busy:     # Pacecrest may be ending.
            self.collapse(give_back=False)

    def check(self):
        """Close a notch that a passing drag opened and nobody used."""
        if self.is_open and not self.isActiveWindow() and not self.geometry().contains(self.cursor().pos()):
            self.left()

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() for u in event.mimeData().urls()):
            event.setDropAction(Qt.CopyAction)
            event.accept()
            if not self.is_open:
                self.panel.open_page(self.panel.page_for([u.toLocalFile() for u in event.mimeData().urls()]))
                self.expand(focus=False)

    def dragMoveEvent(self, event):
        event.setDropAction(Qt.CopyAction)
        event.accept()

    def dropEvent(self, event):
        self.panel.dropped(event.mimeData())
        event.setDropAction(Qt.CopyAction)
        event.accept()

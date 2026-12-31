"""Films the real Pacecrest interface, frame by frame, for the launch video.

python film.py <app folder> <out.mp4> [--stills t,t,...]
Every widget, spring and glass effect is the app's own code; only the wallpaper, the cursor, the dragged file
and the browser window under focus mode are drawn here. Names and texts are examples.
"""
import json, math, os, subprocess, sys
APP, OUT = sys.argv[1], sys.argv[2]
STILLS = [float(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else None
R = 2.5
os.environ.update(QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR=str(R), QT_SCALE_FACTOR_ROUNDING_POLICY="PassThrough")
sys.path.insert(0, APP)
import time
FPS, T0, T1 = 60, 2.0, 14.0
now = [T0]
BASE = 1000.0
time.monotonic = lambda: BASE + now[0]
from datetime import datetime, date
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QFont
from PySide6.QtWidgets import QApplication
from types import SimpleNamespace as NS
import ui.physics as physics
physics.Clock.add = lambda self, body: self.active.__setitem__(id(body), body)      # We turn the clock ourselves.
clock = physics.clock

app = QApplication([])
from pacecrest import Pacecrest
from ui.style import style
app.setStyleSheet(style())
from history import Clip
from services.agenda import Event
from services.assistant import Link
from services.launch import Site
from services.lyrics import Lyrics
from services.media import Track
from services.todo import Task
import ui.documents
ui.documents.helper = lambda: "Converts with your Microsoft Office"

W, H = 912, 1200

def wallpaper():
    im = QImage(int(W * R), int(H * R), QImage.Format_RGB32)
    p = QPainter(im); p.setRenderHint(QPainter.Antialiasing); p.scale(R, R)
    g = QLinearGradient(0, 0, W * .35, H)
    for at, c in ((0, "#1c2a6b"), (.32, "#4a3fa8"), (.56, "#8f4f9c"), (.76, "#e08a7c"), (1, "#f7c795")):
        g.setColorAt(at, QColor(c))
    p.fillRect(0, 0, W, H, g)
    g = QRadialGradient(W * .72, H * .74, 420)
    g.setColorAt(0, QColor(255, 226, 170, 190)); g.setColorAt(1, QColor(255, 226, 170, 0))
    p.fillRect(0, 0, W, H, g)
    for base, tall, c, f, s in ((.80, 60, "#7d4c93", 1.1, .4), (.87, 54, "#543a86", 1.7, 2.2), (.94, 40, "#2f2a68", 1.3, 4.0)):
        path = QPainterPath(QPointF(0, H)); 
        for x in range(0, W + 8, 8):
            path.lineTo(x, H * base - tall * math.sin(x / W * math.pi * f * 1.6 + s) - 16 * math.sin(x / 90 + s))
        path.lineTo(W, H); p.fillPath(path, QColor(c))
    p.end()
    return im

def cover_art():
    im = QImage(600, 600, QImage.Format_RGB32)
    p = QPainter(im); p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 520, 600)
    for at, c in ((0, "#ff6f73"), (.6, "#7b2ff2"), (1, "#24126b")): g.setColorAt(at, QColor(c))
    p.fillRect(0, 0, 600, 600, g); p.setPen(Qt.NoPen); p.setBrush(QColor("#ffcf73")); p.drawEllipse(QPointF(440, 180), 82, 82); p.end()
    raw = QByteArray(); b = QBuffer(raw); b.open(QIODevice.WriteOnly); im.save(b, "PNG")
    return im, bytes(raw)

wall = wallpaper()
art, art_png = cover_art()
pc = Pacecrest(); notch = pc.notch
pc.place = lambda *a: None
notch.look = lambda area: wall.copy(QRect(int(area.x() * R), int(area.y() * R), int(area.width() * R), int(area.height() * R)))
notch.place(QPoint(W // 2, 0), QRect(0, 0, W, H))
for t in (notch.watch, notch.tuck.timer): t.stop(); t.start = lambda *a: None
notch.left = lambda: None
pc.assistant.links = [Link("gemini", "", "gemini-3.8-flash", ["gemini-3.8-flash"])]
pc.assistant.ask = lambda messages: 7
pc.assistant.changed.emit(); pc.ask.start()
pc.set_tabs(["Home", "Today", "Ask", "Clipboard", "Shelf", "Documents"])
day = date.today()
at = lambda h, m: datetime(day.year, day.month, day.day, h, m)
pc.agenda.source = "example"
pc.agenda.receive([Event(at(14, 0), at(14, 30), "Design review")] if True else [], "")
pc.launch.sites = [Site(f"https://{n}.example", n.title()) for n in ("mail", "calendar", "documents", "news", "music", "courses")]
pc.launch.changed.emit()
todo = pc.tasks.todo
todo.put(Task("Learn French", 120)); pc.notes.put("", "Trip packing\nPassport, charger")
minute = 60; real = time.time()
for label, value, age in (("Order reference AB-20418",) * 2 + (12,), ("https://example.com/recipes/lemon-rice",) * 2 + (4,),
                          ("cover", art, 1), ("Meet at the north entrance at 6, bring the tickets.",) * 2 + (0,)):
    pc.history.items.insert(0, Clip(label, value, 100, real - age * minute))
pc.capture.blockSignals(True); pc.capture.setChecked(True); pc.capture.blockSignals(False)
pc.capture.setText("Pause capture"); pc.show_note()
pc.refresh()
pc.power.level = 82

WORDS = ["Morning rolls in over the harbour", "Coffee going cold beside the window", "I keep a little list of quiet things",
         "And every one of them leads the long way home", "So hold the light a minute longer", "Hold the light"]
SONG = Track("player", "Evening Drive", "The Paper Lanterns", True, True, True, art_png, 72.0, 141.0, started=BASE + 2.5 - 72.0)
LINES = Lyrics(tuple((72.0 - 2.5 + t, w) for t, w in zip((3.0, 5.0, 7.0, 7.72, 8.32, 9.6), WORDS)), True)
pc.lyricist.search = lambda key: None
pc.find_lyrics.setChecked(True); pc.strip.setChecked(False)

# ---- cursor
class Hand:
    x, y, seen, press = 700.0, 560.0, 0.0, -9.0
    move = None
    def to(s, spot, secs=.3): s.move = (now[0], secs, s.x, s.y, spot.x(), spot.y())
    def step(s):
        if s.move:
            t, d, x0, y0, x1, y1 = s.move
            k = min(1, (now[0] - t) / d); k = k * k * (3 - 2 * k) if k < 1 else 1
            s.x, s.y = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k - 14 * math.sin(math.pi * k)
hand = Hand()
def spot(widget, dx=None, dy=None):
    dx = widget.width() / 2 if dx is None else dx; dy = widget.height() / 2 if dy is None else dy
    return QPointF(widget.mapTo(pc, QPoint(int(dx), int(dy)))) + QPointF((W - pc.width()) / 2, 0)
def click(do=lambda: None):
    def run(): hand.press = now[0]; do()
    return run
def draw_hand(p):
    if hand.seen <= 0: return
    p.save(); p.setOpacity(hand.seen); p.translate(hand.x, hand.y)
    since = now[0] - hand.press
    s = 1.55 * (1 - .16 * math.exp(-((since - .05) / .06) ** 2))
    p.scale(s, s)
    path = QPainterPath(QPointF(0, 0))
    for x, y in ((0, 17), (4, 13.4), (6.8, 19.6), (9.6, 18.4), (6.9, 12.4), (12.2, 12.4)): path.lineTo(x, y)
    path.closeSubpath()
    p.save(); p.translate(.6, 1.4); p.fillPath(path, QColor(0, 0, 0, 90)); p.restore()
    p.setPen(QPen(QColor("white"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(QColor("#0b0b12")); p.drawPath(path)
    p.restore()

# ---- dragged file
drag = NS(on=False)
def draw_file(p, x, y, name):
    p.save(); p.translate(x + 14, y + 10)
    box = QRectF(0, 0, 150, 40)
    p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 60)); p.drawRoundedRect(box.translated(0, 4), 11, 11)
    p.setBrush(QColor("#f6f6fb")); p.drawRoundedRect(box, 11, 11)
    p.setBrush(QColor("#2f6fe0")); p.drawRoundedRect(QRectF(9, 8, 20, 24), 4, 4)
    p.setPen(QPen(QColor("white"), 1.8, Qt.SolidLine, Qt.RoundCap))
    for i, w in enumerate((11, 11, 7)): p.drawLine(QPointF(13.5, 15 + i * 5), QPointF(13.5 + w, 15 + i * 5))
    f = QFont("Inter"); f.setPixelSize(13); f.setWeight(QFont.DemiBold); p.setFont(f); p.setPen(QColor("#15151f"))
    p.drawText(QRectF(37, 0, 112, 40), Qt.AlignVCenter, name); p.restore()

# ---- browser under focus mode
from ui.focus import Cover
BOX = QRect(120, 92, 672, 640)
def page(p, box):
    p.setPen(Qt.NoPen); p.setBrush(QColor("#dfe3ee")); p.drawRoundedRect(box, 12, 12)
    p.setBrush(QColor("white")); p.drawRoundedRect(QRectF(box.x() + 10, box.y() + 8, 170, 40), 9, 9)
    p.drawRect(QRectF(box.x(), box.y() + 40, box.width(), 44))
    p.setBrush(QColor("#eef0f6")); p.drawRoundedRect(QRectF(box.x() + 60, box.y() + 48, 420, 28), 14, 14)
    f = QFont("Inter"); f.setPixelSize(13); p.setFont(f); p.setPen(QColor("#2a2d38"))
    p.drawText(QPointF(box.x() + 24, box.y() + 30), "Funny videos"); p.drawText(QPointF(box.x() + 78, box.y() + 67), "videos.example.com")
    clip = QPainterPath(); clip.addRoundedRect(box, 12, 12); p.save(); p.setClipPath(clip)
    p.fillRect(QRectF(box.x(), box.y() + 84, box.width(), box.height()), QColor("#ffffff"))
    cols = (("#ff7a59", "#ffc371"), ("#36c5a0", "#2b7fd8"), ("#7b5cff", "#d85cff"), ("#ff5c8a", "#7a3cff"), ("#ffb740", "#ff6a3d"), ("#22b8cf", "#1f6feb"))
    for i, (a, b) in enumerate(cols):
        x, y = box.x() + 24 + (i % 2) * 318, box.y() + 108 + (i // 2) * 214
        g = QLinearGradient(x, y, x + 300, y + 160); g.setColorAt(0, QColor(a)); g.setColorAt(1, QColor(b))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QRectF(x, y, 304, 158), 12, 12)
        t = QPainterPath(QPointF(x + 142, y + 62)); t.lineTo(x + 142, y + 98); t.lineTo(x + 172, y + 80); t.closeSubpath(); p.fillPath(t, QColor(255, 255, 255, 235))
        p.setBrush(QColor("#d5d8e3")); p.drawRoundedRect(QRectF(x, y + 170, 210, 10), 5, 5); p.drawRoundedRect(QRectF(x, y + 188, 130, 8), 4, 4)
    p.restore()
focus = NS(on=False, at=0, cover=None)
def cover_up():
    c = focus.cover = Cover(notch.glass)
    im = QImage(wall); q = QPainter(im); q.setRenderHint(QPainter.Antialiasing); q.scale(R, R); page(q, QRectF(BOX)); q.end()
    area = QRect(BOX.x(), BOX.y() + 84, BOX.width(), BOX.height() - 84)
    real_see = c.see
    def see():
        real_see(); c.glass.see(im.copy(QRect(int(area.x() * R), int(area.y() * R), int(area.width() * R), int(area.height() * R))), area)
    c.see = see
    c.ask("site", "videos.example.com", "videos.example.com", "Learn French", NS(hwnd=1, box=(area.x(), area.y(), area.right() + 1, area.bottom() + 1)))
    focus.area = area

ANSWER = "**About 6 minutes** for a large egg from the fridge, in water that is already boiling.\n\n- 5 minutes: runny\n- 6 minutes: soft\n- 7 minutes: jammy"
said = [0]
def talk():
    pc.ask.box.clear(); pc.ask.put("How long do I boil an egg for a soft yolk?"); pc.ask.draw(True)
def speak(k):
    n = int(len(ANSWER) * k)
    if pc.ask.talk and n > said[0]:
        pc.ask.talk[-1]["content"] = ANSWER[:n].rstrip("*") if n < len(ANSWER) else ANSWER; said[0] = n
        if k >= 1: pc.ask.number = 0
        pc.ask.draw(True)
def typed(n):
    pc.ask.box.setText("How long do I boil an egg for a soft yolk?"[:n])

cards = lambda i: pc.cards.viewport().mapTo(pc, pc.cards.visualItemRect(pc.cards.item(i)).topRight()) + QPoint((W - pc.width()) // 2 - 23, 21)
def choose(i):
    def run(): pc.cards.itemDelegate().on_circle = True; pc.cards.itemDelegate().on_mark = ""; pc.toggle(pc.cards.item(i))
    return click(run)
def drop():
    drag.on = False; tile = pc.documents.to_pdf; tile.glow.to(0)
    pdf = os.path.join(os.path.dirname(os.path.abspath(OUT)), "Proposal.pdf"); open(pdf, "wb").close()
    pc.converter.recent = [pdf]; pc.documents.refresh(); pc.status.setText("Proposal.pdf is ready \u2022 drag it from the list")
def see_hand(v): return lambda: setattr(hand, "seen", v)
tab = lambda name: pc.bar.tabs[name]
EVENTS = [
    (3.0, lambda: notch.show_track(SONG)), (3.02, lambda: pc.lyricist.take(pc.lyricist.key, LINES, True)),
    (3.75, see_hand(1.0)), (3.75, lambda: hand.to(QPointF(470, 24), .6)),
    (4.45, click(lambda: notch.expand(focus=False))),
    (6.45, lambda: hand.to(spot(pc.home.player, pc.home.player.width() - 40, 34), .42)),
    (6.95, click(lambda: pc.open_page("Lyrics"))),
    (7.0, lambda: hand.to(QPointF(840, 420), .5)),
    (7.95, lambda: hand.to(spot(tab("Clipboard")), .4)), (8.4, click(lambda: pc.open_page("Clipboard"))),
    (8.45, lambda: hand.to(QPointF(cards(0)), .26)), (8.75, choose(0)),
    (8.8, lambda: hand.to(QPointF(cards(1)), .17)), (9.0, choose(1)),
    (9.05, lambda: hand.to(QPointF(cards(2)), .17)), (9.25, choose(2)),
    (9.28, lambda: hand.to(spot(pc.together), .28)), (9.6, click(pc.copy_together)),
    (9.72, lambda: hand.to(QPointF(470, 26), .28)),
    (10.05, click(lambda: (pc.tabs.open("Ask"), pc.ask.start(), notch.expand(focus=False)))),
    (10.15, lambda: hand.to(QPointF(560, 470), .4)),
    (10.55, talk),
    (11.15, lambda: hand.to(spot(tab("Documents")), .3)), (11.5, click(lambda: pc.open_page("Documents"))),
    (11.52, lambda: hand.to(QPointF(420, 470), .18)), (11.7, lambda: setattr(drag, "on", True)),
    (11.72, lambda: hand.to(spot(pc.documents.to_pdf, 90, 30), .4)), (11.95, lambda: pc.documents.to_pdf.glow.to(1)), (12.2, drop),
    (12.2, lambda: hand.to(QPointF(520, 620), .5)),
    (12.75, lambda: todo.start(todo.rows()[0][0]) if False else notch.show_timer("Learn French", 4360, .4)),
    (12.75, lambda: notch.collapse(give_back=False)), (12.75, see_hand(0)),
    (12.8, lambda: (setattr(focus, "on", True), setattr(focus, "at", now[0]))), (13.15, cover_up),
]
for i in range(1, 15): EVENTS.append((10.2 + i * .022, lambda n=i * 3: typed(n)))
EVENTS.sort(key=lambda e: e[0])

def compose():
    im = QImage(wall); p = QPainter(im); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform); p.scale(R, R)
    if focus.on:
        k = min(1, (now[0] - focus.at) / .4); e = 1 - (1 - k) ** 4
        p.save(); p.setOpacity(min(1, k * 3)); p.translate(0, 90 * (1 - e)); page(p, QRectF(BOX)); p.restore()
        if focus.cover:
            p.save(); p.setOpacity(min(1, max(0, focus.cover.rise.value)))
            clip = QPainterPath(); clip.addRoundedRect(QRectF(focus.area).adjusted(0, -30, 0, 0), 12, 12); p.setClipPath(clip)
            p.drawPixmap(QPointF(focus.area.topLeft()), focus.cover.grab()); p.restore()
    p.drawPixmap(QPointF(notch.pos()), notch.grab())
    if drag.on: draw_file(p, hand.x, hand.y, "Proposal.docx")
    draw_hand(p); p.end()
    return im

if not STILLS:
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{int(W*R)}x{int(H*R)}", "-r", str(FPS),
        "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-g", "15",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", OUT], stdin=subprocess.PIPE)
wall.save(os.path.join(os.path.dirname(os.path.abspath(OUT)), "wall.png"))
clock.settle()
count = round((T1 - T0) * FPS); wanted = {round((t - T0) * FPS): t for t in STILLS or []}
for i in range(count):
    now[0] = T0 + i / FPS
    while EVENTS and EVENTS[0][0] <= now[0] + 1e-6: EVENTS.pop(0)[1]()
    hand.step(); clock.advance(1 / FPS)
    if notch.track: pc.lyricist.follow(); pc.lyricist.timer.stop()
    if 10.62 < now[0] < 11.3: speak(min(1, (now[0] - 10.62) / .45))
    app.processEvents()
    if STILLS:
        if i in wanted: compose().save(OUT.replace("%", f"{wanted[i]:05.2f}"))
    else:
        shot = compose().convertToFormat(QImage.Format_RGB32); ff.stdin.write(bytes(shot.constBits()))
if not STILLS: ff.stdin.close(); ff.wait()
os._exit(0)

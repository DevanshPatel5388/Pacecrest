"""Record the unmodified Pacecrest widgets and two sample documents with QtTest."""
from pathlib import Path
import argparse, json, os, sys, subprocess, time, math, shutil, tempfile
from datetime import date,timedelta
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
parser=argparse.ArgumentParser()
parser.add_argument('--repo',type=Path,default=ROOT.parent/'repo-current')
parser.add_argument('--windows',action='store_true',help='Record the real Windows screen in a blank Windows test account')
parser.add_argument('--test',action='store_true',help='Accelerated UI checks, no video')
args=parser.parse_args()
sys.path.insert(0,str(args.repo.resolve()))
if args.windows:
    if sys.platform!='win32' or os.environ.get('PACECREST_CLEAN_DESKTOP')!='YES':
        sys.exit('Windows capture requires a clean, disposable Windows account. Read README first.')
    if any((Path(os.environ['LOCALAPPDATA'])/n).exists() for n in ['Pacecrest','Vela','python/Vela','pythonw/Vela']):
        sys.exit('Use an empty Windows profile. Existing application data detected.')
    import winreg
    for key in ('Software\\Pacecrest\\Desktop','Software\\Vela\\Desktop'):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key):
                sys.exit('Existing settings detected. Use an empty test profile.')
        except FileNotFoundError: pass
else:
    os.environ['QT_QPA_PLATFORM']='offscreen:configfile='+str(ROOT/'qtconfig.json')
    os.environ['XDG_CONFIG_HOME']=tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QLineEdit,QTextEdit,QPushButton,QPlainTextEdit,QListWidget
from PySide6.QtCore import Qt,QPoint,QRect,QRectF,QTimer,QEventLoop
from PySide6.QtGui import QImage,QPainter,QPixmap,QColor,QCursor,QPen,QFontDatabase,QFont,QTextCursor,QPainterPath
from PySide6.QtTest import QTest
from pacecrest import Pacecrest,STYLE
A=QApplication(['Pacecrest'])
A.setQuitOnLastWindowClosed(False)
for f in Path('art').glob('*.ttf'):QFontDatabase.addApplicationFont(str(f))
A.setStyleSheet(STYLE)
screen=A.primaryScreen()
assert screen.geometry()==QRect(0,0,1920,1080) and screen.devicePixelRatio()==1 and len(A.screens())==1, 'Set one 1920x1080 screen at 100% scale'
if args.windows: assert A.platformName()=='windows'
OUT=ROOT/('native' if args.windows else 'take')
OUT.mkdir(exist_ok=True)
FPS=30
lines=['Offline search is ready.','Sync retries automatically.','All 48 checks passed.']
class Brief(QTextEdit):
    """Standard editable rich text destination with direct image paste support."""
    def insertFromMimeData(self,src):
        if src.hasImage():
            self.textCursor().insertImage(QImage(src.imageData()))
        else:super().insertFromMimeData(src)
class Sheet(QWidget):
    def __init__(self):
        super().__init__(None,Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(440,356,1040,470)
        self.setWindowTitle('Cedar | Fictional release documents')
        self.rows=[]
        for i,line in enumerate(lines):
            r=QLineEdit(line,self);r.setGeometry(50,111+i*40,398,37)
            r.setStyleSheet('QLineEdit{background:transparent;border:none;color:#1c3655;font: 18px "Inter"; padding:0; selection-background-color:#2264cf;}')
            self.rows.append(r)
        self.note=Brief(self);self.note.setGeometry(565,109,428,329)
        self.note.setStyleSheet('QTextEdit{background:transparent;border:none;color:#16304e;font: 18px "Inter";padding:0;selection-background-color:#2264cf;}')
        self.note.setPlaceholderText('Paste your update here')
        self.note.setFocusPolicy(Qt.ClickFocus)
        self.setFocusPolicy(Qt.StrongFocus)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for x,title,subtitle in [(10,'Build summary','CEDAR    /    QA'),(530,'Release notes','CEDAR    /    TEAM UPDATE')]:
            p.setBrush(QColor('#f6f9ff'));p.drawRoundedRect(QRectF(x,10,500,446),22,22)
            def label(a,b,t,sz,c,bold=True):
                f=QFont('Inter');f.setPixelSize(sz);f.setBold(bold);p.setFont(f)
                p.setPen(QColor(c));p.drawText(a,b,t);p.setPen(Qt.NoPen)
            label(x+38,50,subtitle,13,'#2363b9')
            label(x+38,86,title,28,'#102849')
            p.setBrush(QColor('#dbe5f3'));p.drawRect(x+37,100,422,1)
        for yy in (130,170,210):
            p.setBrush(QColor('#149a99'));p.drawEllipse(QPoint(38,yy),4,4)
        p.setBrush(QColor('#e5effb'));p.drawRoundedRect(QRectF(44,251,414,172),14,14)
        label(63,283,'Search latency',18,'#193656');label(276,283,'Median response',13,'#456782',False)
        for yy,n,v,w,c in [(309,'Before','420 ms',205,'#95abc9'),(364,'Now','180 ms',88,'#077e87')]:
            label(63,yy+17,n,15,'#365872')
            p.setBrush(QColor(c));p.drawRoundedRect(QRectF(135,yy, w,22),5,5)
            label(356,yy+17,v,16,'#112d51')
        p.end()
wall=None
if not args.windows:
    wall=QLabel(None,Qt.FramelessWindowHint);wall.setGeometry(screen.geometry())
    wall.setPixmap(QPixmap('art/fjord.png').scaled(1920,1080,Qt.IgnoreAspectRatio,Qt.SmoothTransformation));wall.show()
sheet=Sheet();sheet.show();sheet.activateWindow();sheet.setFocus()
A.clipboard().clear()
QTest.qWait(400)
log=[];mouse=[];results=[]
def note(name,*data):
    log.append([round(elapsed(),3),name,*data]);print(*log[-1],flush=True)
def check(b,s):
    if not b: raise AssertionError(s)
    results.append(s);note('verified',s)
def btn(w,text):
    return next(x for x in w.findChildren(QPushButton) if x.text()==text)
def pos(w,point=None):
    return w.mapToGlobal(point if point is not None else w.rect().center())
def elapsed():return (time.perf_counter()-start)*speed
def until(t):
    while (remaining:=(t-elapsed())/speed)>0:
        A.processEvents(QEventLoop.AllEvents,4)
        if remaining>.003:time.sleep(.001)
    A.processEvents()
def move(t,dst,dur=.57,drag=None):
    until(t-dur);begin=elapsed();src=QCursor.pos()
    while True:
        now=elapsed();k=min(1,max(0,(now-begin)/max(.01,t-begin)))
        s=k*k*(3-2*k)
        to=QPoint(round(src.x()+(dst.x()-src.x())*s),round(src.y()+(dst.y()-src.y())*s+(0 if drag else min(34,(src-dst).manhattanLength()*.055)*math.sin(math.pi*s))))
        QCursor.setPos(to)
        if drag:QTest.mouseMove(drag,drag.mapFromGlobal(to),0)
        if k>=1:break
        until(now+.009*speed)
def click(t,w,what,pt=None,dur=.57):
    assert w.isVisible() and w.isEnabled(),what+' unavailable'
    to=pos(w,pt);move(t-.06,to,dur)
    if w.window()!=A.activeWindow() and not w.window().windowFlags() & Qt.WindowDoesNotAcceptFocus:
        w.window().activateWindow();A.processEvents()
    loc=w.mapFromGlobal(to)
    until(t);note('click',what,to.x(),to.y())
    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,loc,0)
    until(t+.085);QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,loc,0);A.processEvents()
def drag(t,a,b,what):
    w=p.region;move(t-.06,a,.61);until(t);note('drag',what,a.x(),a.y())
    QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,w.mapFromGlobal(a),0)
    move(t+.98,b,.98,w);QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,w.mapFromGlobal(b),0)
    A.processEvents()
def key(t,w,k,ctrl=False):
    until(t);QTest.keyClick(w,k,Qt.ControlModifier if ctrl else Qt.NoModifier,2)
    A.processEvents()
    note('key',('Ctrl + ' if ctrl else '')+k.name[4:])
def typein(t,w,words,span):
    assert w.hasFocus(),('input has no focus',w)
    for i,ch in enumerate(words):
        until(t+span*i/len(words));QTest.keyClicks(w,ch,Qt.NoModifier,1)
    note('typed',words)
def copyline(t,i):
    w=sheet.rows[i];click(t,w,'source '+str(i+1),QPoint(134,18),.56)
    key(t+.22,w,Qt.Key_A,True);key(t+.59,w,Qt.Key_C,True)
    check(A.clipboard().text()==lines[i],'copied '+str(i+1))
def notch(t):
    click(t,p.notch,'open notch',p.notch.shape_rect().center().toPoint(),.8)
    until(t+.68);check(p.is_open,'notch opened')
def tab(t,name):
    click(t,p.bar.tabs[name],name);until(t+.74)
    check(p.tabs.name==name and p.tabs.page(name).isVisible(),name+' opened')
def snap(n):
    if args.test:screen.grabWindow(0).save(str(OUT/f'{n}.png'))
def record():
    global frames,prev,skipped
    if args.test:return
    target=min(int(elapsed()*FPS),2663)
    if target<frames:return
    img=screen.grabWindow(0).toImage().convertToFormat(QImage.Format_RGB32)
    assert img.size()==screen.size()
    xy=QCursor.pos()
    while frames<target and prev is not None:
        proc.stdin.write(prev.constBits());mouse.append(mouse[-1]);frames+=1;skipped+=1
    proc.stdin.write(img.constBits());prev=img;mouse.append([xy.x(),xy.y()]);frames+=1
def run():
    global p
    copyline(1.05,0);copyline(2.92,2)
    move(4.42,QPoint(922,644))
    until(8.25);p=Pacecrest()
    if not args.windows:p.tasks.set_shown(True)
    tasks=p.tasks;widget=tasks.widget;large=widget.large;ed=tasks.editor
    check(not tasks.todo.tasks and not p.capture.isChecked(),'empty profile and capture off')
    today=date.today();ics=OUT/'cedar.ics'
    ics.write_text('BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Cedar//Demo//EN\nBEGIN:VEVENT\nUID:brief@cedar.example\nDTSTAMP:20260101T000000Z\nDTSTART;VALUE=DATE:'+today.strftime('%Y%m%d')+'\nDTEND;VALUE=DATE:'+(today+timedelta(days=1)).strftime('%Y%m%d')+'\nSUMMARY:Cedar release\nEND:VEVENT\nEND:VCALENDAR\n')
    p.agenda.set_source(str(ics.absolute()))
    until(9.12);snap('desk')
    click(10.34,large.add,'Add task',dur=.92);until(11.01);snap('new')
    typein(11.12,ed.name,'Write release notes',1.44)
    click(13.05,ed.lengths.button(0),'Custom duration',dur=.41)
    click(13.74,ed.custom,'Minutes',dur=.36)
    key(13.98,ed.custom,Qt.Key_A,True);key(14.1,ed.custom,Qt.Key_1)
    snap('entry');click(14.98,btn(ed,'Save task'),'Save task')
    until(15.65);tid=tasks.todo.tasks[0].id;check(tasks.todo.entry(tid).goal==60,'one minute saved')
    click(16.35,large.rows[tid].play,'Start timer',dur=.66);until(17.1)
    check(tasks.todo.running and p.notch.face.task=='Write release notes','real countdown running');snap('timer')
    notch(19.62);snap('home')
    tab(22.15,'Clipboard');click(23.84,p.capture,'Enable capture',dur=.81)
    check(p.capture.isChecked(),'capture enabled');snap('capture')
    key(25.15,p.notch,Qt.Key_Escape);until(25.85)
    check(not p.is_open,'escape collapsed notch')
    for i,t in enumerate([27.25,29.56,31.94]):copyline(t,i)
    until(33.0);check(len(p.history.items)==3,'three clips captured')
    notch(34.3);snap('cards')
    for i,t in zip([2,1,0],[36.4,37.82,39.24]):
        rect=p.cards.visualItemRect(p.cards.item(i));point=p.cards.itemDelegate().circle(rect).center().toPoint()
        click(t,p.cards.viewport(),'select clip '+str(3-i),point,dur=.61)
    check([c.value for c in p.history.selected]==lines,'ordered selection');snap('selected')
    click(41.16,p.together,'Copy together');until(41.85)
    check(A.clipboard().text()=='\n'.join(lines),'bulk clipboard payload')
    click(43.16,sheet.note.viewport(),'release document',QPoint(100,18))
    key(43.82,sheet.note,Qt.Key_V,True)
    check(sheet.note.toPlainText()=='\n'.join(lines),'one paste inserted all three lines')
    key(45.14,sheet.note,Qt.Key_Return);key(45.25,sheet.note,Qt.Key_Return);snap('paste')
    notch(46.61);tab(48.01,'Home');click(49.52,p.home.snip,'Snip',dur=.7)
    until(50.27);check(p.region.isVisible(),'screen snip active')
    drag(51.56,QPoint(484,607),QPoint(895,777),'select chart')
    until(53.22);snap('crop')
    click(54.16,p.region.group.button(1),'Arrow')
    drag(55.68,QPoint(768,695),QPoint(673,730),'point to lower latency')
    until(57.54);snap('arrow')
    check(len(p.region.marks)==1,'arrow drawn')
    click(58.62,btn(p.region,'Copy'),'Copy snip')
    until(59.28);check(A.clipboard().image().width()==412,'annotated snip copied')
    click(60.26,sheet.note.viewport(),'return to brief',QPoint(168,135))
    key(60.63,sheet.note,Qt.Key_End,True);key(61.18,sheet.note,Qt.Key_V,True)
    until(62.13);check('\ufffc' in sheet.note.toPlainText(),'actual image pasted in brief');snap('brief')
    notch(63.61);tab(65.03,'Clipboard')
    check(len(p.history.items)==4,'image joined the three text clips')
    click(66.44,p.capture,'Pause capture')
    click(67.92,p.search,'Search clips',QPoint(125,16));typein(68.23,p.search,'sync',.54)
    check(len(p.visible_clips)==1 and p.visible_clips[0].value==lines[1],'search isolated one clip')
    until(69.5);snap('search')
    key(70.46,p.notch,Qt.Key_Escape)
    move(72.14,QPoint(1459,715),.78);until(73.85);snap('finish')
    if args.test:return
    until(77.92);check(bool(tasks.todo.entry(tid).done) and tasks.alert.isVisible(),'one-minute auto check-off')
    click(79.39,btn(tasks.alert,'Close'),'close alert')
    click(80.52,large.reports,'Reports',dur=.73)
    until(81.18);check(tasks.reports.isVisible(),'report displayed')
    click(82.22,btn(tasks.reports,'Month'),'Month')
    until(83.18);check(tasks.reports.kind=='month','monthly report')
    until(88.8)
speed=1.52 if args.test else 1.
QCursor.setPos(QPoint(788,720));A.processEvents()
frames=skipped=0;prev=None
timer=QTimer();timer.setTimerType(Qt.PreciseTimer);timer.timeout.connect(record)
if not args.test:
    proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pixel_format','bgra','-video_size','1920x1080','-framerate','30','-i','-','-an','-c:v','libx264','-threads','4','-preset','ultrafast','-qp','9','-pix_fmt','yuv444p',str(OUT/'capture.mkv')],stdin=subprocess.PIPE)
start=time.perf_counter()
if not args.test:timer.start(12)
try:
    run()
    if not args.test:
        record();assert frames==2664
finally:
    timer.stop()
    if not args.test:
        proc.stdin.close();assert proc.wait()==0
    (OUT/'events.json').write_text(json.dumps(dict(events=log,cursor=mouse,checks=results,platform=A.platformName(),fps=FPS,frames=frames,duplicates=skipped),indent=1))
    print('frames',frames,'duplicates',skipped)
    if 'p' in globals():p.shut_down()
    A.clipboard().clear()

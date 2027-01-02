"""Deterministic, offline Qt design fixture. Requires FFmpeg with flite and libx264."""
import math
import os
import subprocess
import sys
from array import array
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication

W, H, FPS = 1280, 720, 30
lines = [(1, .95, "slt", "Hey Keshav."), (2, 1.85, "slt", "What does this graph show?"),
         (6, 2.95, "rms", "Revenue is declining across the last three months.")]


def sound():
    # Use the same synthetic PCM for the sound and level trace.
    pcm = bytearray(320000)
    for start, duration, voice, text in lines:
        args = ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                f"flite=text='{text}':voice={voice}", "-ar", "16000", "-f", "s16le", "-"]
        raw = subprocess.check_output(args)
        ratio = len(raw) / 32000 / duration
        if ratio > 1:
            raw = subprocess.check_output(args[:-1]+["-af", f"atempo={ratio*1.02}", "-"])
        raw = raw[:int(32000*duration)]
        pcm[start*32000:start*32000+len(raw)] = raw
    return pcm


def draw(t, samples):
    frame = QImage(W, H, QImage.Format_RGB32)
    p = QPainter(frame)
    p.setRenderHint(QPainter.Antialiasing)

    def box(x, y, w, h, r, c):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c) if isinstance(c, str) else c)
        p.drawRoundedRect(QRectF(x,y,w,h), r, r)

    def label(x,y,w,s,size=16,c="#e9ecff",bold=False,center=False):
        font = QFont("Segoe UI" if os.name == "nt" else "DejaVu Sans")
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor(c))
        p.drawText(QRectF(x,y,w,32), Qt.AlignCenter if center else Qt.AlignVCenter | Qt.AlignLeft, s)

    bg = QLinearGradient(0,0,W,H)
    bg.setColorAt(0,QColor("#141b3b"))
    bg.setColorAt(.56,QColor("#343054"))
    bg.setColorAt(1,QColor("#133c50"))
    p.fillRect(frame.rect(), bg)
    box(139,147,1002,473,23,"#23000000")
    box(140,139,1000,471,22,"#10172a")
    label(173,151,400,"Pacecrest    /    Finance    /    Q4",15,"#a5b1cd")
    label(986,151,155,"—     □     ×",18)
    box(140,193,1000,1,0,"#26314a")
    label(190,218,620,"Monthly revenue",29,bold=True)
    label(190,256,540,"October – December    ·    CAD    ·    Sample data",16,"#97a6bf")
    box(907,225,175,40,12,"#342436")
    label(907,229,175,"−30%   since Oct",16,"#ffa7aa",True,True)
    for i in range(4):
        y = 326+i*65
        label(190,y-16,75,f"${120-i*20}k",14,"#9baeca")
        box(262,y,814,1,0,"#263249")
    pts = [(320,326),(662,378),(1004,443)]
    area = QPainterPath()
    area.moveTo(320,521)
    for x,y in pts:
        area.lineTo(x,y)
    area.lineTo(1004,521)
    g = QLinearGradient(0,326,0,521)
    g.setColorAt(0,QColor("#5143c8ef"))
    g.setColorAt(1,QColor("#0343c8ef"))
    p.fillPath(area,g)
    for i, (x,y) in enumerate(pts):
        if i:
            p.setPen(QPen(QColor("#63d9f5"),4))
            p.drawLine(*pts[i-1], x,y)
        box(x-7,y-7,14,14,7,"#8ce4fa")
        label(x-62,y-42,124,["$120k","$104k","$84k"][i],18,"#ccf5ff",True,True)
        label(x-65,535,130,["October","November","December"][i],16,"#b3c0db",False,True)
    label(0,633,W,"CONTROLLED DESIGN DEMO    /    SYNTHETIC SPEECH AND DATA    /    NO LIVE INFERENCE",13,"#d2d9ef",True,True)
    box(0,678,W,42,0,"#111a30")
    for i in range(4):
        box(532+11*(i%2),689+11*(i//2),9,9,1,"#60bfff")
    box(574,685,174,28,14,"#23304c")
    label(594,683,150,"Search",14)
    label(1140,682,120,"11:28 AM",14)
    a = min(1,max(0,(t-1)*3),max(0,(10-t)*1.7))
    a = a*a*(3-2*a)
    if a:
        for j in range(12):
            edge = QLinearGradient(0,0,W,H)
            for k in range(9):
                c = QColor("#54d7fc" if 4 <= t < 6 and k%2 else "#9465fc" if k%2 else "#618df9")
                c.setAlpha(round(180*a*(1-j/12)**2*(.69+.31*math.sin(t*3+k))))
                edge.setColorAt(k/8,c)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(edge,1))
            p.drawRect(j,j,W-1-2*j,H-1-2*j)
    width = 184+492*a
    box(640-width/2,-24,width,64+62*a,26,"#080c19")
    label(0,5,W,"P A C E C R E S T" if not a else "K E S H A V",13,"#c4adff",True,True)
    if a:
        p.setOpacity(a)
        state = "Listening" if t < 4 else "Analyzing screen" if t < 6 else "Speaking" if t < 9 else "Complete"
        label(400,30,480,state,14,"#91ddf0",True,True)
        caption = lines[0][3] if t<2 else lines[1][3] if t<4 else "" if t<6 else lines[2][3]
        label(310,59,660,caption,18,center=True)
        for i in range(18):
            end = max(0,int(t*16000)-(17-i)*210)
            peak = max(map(abs,samples[max(0,end-210):end]),default=0)
            h = 2+min(24,peak/650) if not 4 <= t < 6 else 10+7*math.sin(i*.53+t*5)
            box(414+i*5,45-h/2,3,h,1.5,"#b099fc")
    p.end()
    return frame


def main():
    app = QApplication([])
    pcm = sound()
    samples = array("h",pcm)
    with TemporaryDirectory() as folder:
        raw = Path(folder)/"voice.pcm"
        raw.write_bytes(pcm)
        cmd = ["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pix_fmt","bgra","-s","1280x720",
               "-r",str(FPS),"-i","-","-f","s16le","-ar","16000","-ac","1","-i",str(raw),
               "-c:v","libx264","-threads","3","-crf","17","-pix_fmt","yuv420p","-c:a","aac",
               "-movflags","+faststart",sys.argv[1] if len(sys.argv)>1 else "Keshav-Demo.mp4"]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for i in range(10*FPS):
                frame = draw(i/FPS,samples)
                proc.stdin.write(frame.constBits())
            proc.stdin.close()
            if proc.wait():
                raise SystemExit("FFmpeg failed")


if __name__ == "__main__":
    main()

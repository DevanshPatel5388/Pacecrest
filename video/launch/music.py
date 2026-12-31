"""The soundtrack, made from scratch: 120 BPM, cut to the picture. python music.py out.wav"""
import sys, wave, numpy as np
from scipy.signal import butter, sosfilt
SR=48000; N=SR*20; rng=np.random.default_rng(4); L=np.zeros(N); Rr=np.zeros(N); duck=np.ones(N)
def add(x,t,g=1,pan=0,bus=None):
    i=int(t*SR); n=min(len(x),N-i)
    if n<=0: return
    a,b=(L,Rr) if bus is None else bus
    a[i:i+n]+=x[:n]*g*(1-max(0,pan)); b[i:i+n]+=x[:n]*g*(1+min(0,pan))
T=lambda d: np.arange(int(d*SR))/SR
f=lambda m: 440*2**((m-69)/12)
def filt(x,c,k='low',o=2): return sosfilt(butter(o,c,k,fs=SR,output='sos'),x)
def kick(d=.34):
    t=T(d); return np.tanh(1.7*np.sin(2*np.pi*(47*t+ 30*(1-np.exp(-t*34))/8.5))*np.exp(-t*9))+.25*filt(rng.normal(size=len(t)),3500,'high')*np.exp(-t*220)
def clap():
    t=T(.25); e=sum(np.exp(-np.clip(t-o,0,1)*(150 if o<.02 else 24))*(t>=o) for o in (0,.011,.022)); return filt(filt(rng.normal(size=len(t)),900,'high'),7500)*e*.35
def hat(d=.05): t=T(d*3); return filt(rng.normal(size=len(t)),7800,'high')*np.exp(-t/d*1.6)*.3
def saw(fr,t,det=(0,)): 
    y=0
    for i,c in enumerate(det):
        p=(fr*2**(c/1200)*t+i*.37)%1; y=y+(2*p-1)
    return y/len(det)
def bass(m,d): t=T(d); return np.tanh(1.6*(filt(saw(f(m),t),520)+.8*np.sin(2*np.pi*f(m)*t)))*np.minimum(1,t*200)*np.minimum(1,(d-t)*60)*.5
def stab(ms,d,cut,dec=7):
    t=T(d); y=sum(saw(f(m),t,(-11,-4,5,12)) for m in ms)/len(ms); return filt(y,cut)*np.exp(-t*dec)*np.minimum(1,t*400)*np.minimum(1,(d-t)*30)
def pluck(m,d=.35): t=T(d); return (np.sin(2*np.pi*f(m)*t)+.35*np.sin(4*np.pi*f(m)*t)*np.exp(-t*14))*np.exp(-t*9)*np.minimum(1,t*600)*.4
def pad(ms,d,c0,c1):
    t=T(d); y=sum(saw(f(m),t,(-14,-5,4,13)) for m in ms)/len(ms); k=(t/d)**2; return (filt(y,c0)*(1-k)+filt(y,c1)*k)*np.minimum(1,t*4)*np.minimum(1,(d-t)*20)
mus=(np.zeros(N),np.zeros(N))
CH=[([57,60,64,69],45),([53,57,60,65],41),([55,60,64,67],48),([55,59,62,67],43)]
# hook: dry pulse
for i in range(4): add(kick(),i*.5,.75); add(hat(),i*.5+.25,.5,.2); add(bass(45,.2),i*.5,.55)
for i in range(16): add(hat(.03),i*.125,.12+.02*i,-.2)
# turn: thud, filtered swell
add(kick(.5),2.5,1.0); add(pad([57,60,64,72],2.0,350,5000),2.5,.42,0,mus)
for i,b in enumerate((3.0,3.5,4.0)): add(kick(),b,.5+.1*i)
for i in range(8): add(clap(),3.5+i*.125,.12+.09*i)
for i in range(16): add(pluck([69,72,76,81][i%4]),2.5+i*.125,.10+.02*i,(-1)**i*.4,mus)
# drop
t0=4.5
for i in range(19):
    b=t0+i*.5; add(kick(),b,1.0)
    j=int(b*SR); e=T(.3); duck[j:j+len(e)]=np.minimum(duck[j:j+len(e)],1-.72*np.exp(-e*13))
    if i%2: add(clap(),b,.9)
    add(hat(.09),b+.25,.62,.15)
    for q in (.125,.375): add(hat(.03),b+q,.34,-.25)
    ms,r=CH[(i//4)%4]
    for q in (.125,.25,.375): add(bass(r-12 if q!=.25 else r,.115),b+q,.72,0,mus)
    for q,g in ((0,.55),(.375,.45)) if i%2==0 else ((.25,.5),): add(stab(ms+[ms[0]+12],.4,3200+90*i),b+q,g*1.25,0,mus)
    for q in range(4): add(pluck(ms[(i*4+q*3)%4]+12+(12 if q==3 else 0)),b+q*.125,.26,(-1)**q*.5,mus)
# proof: three hits
for k,b in enumerate((14.0,14.66,15.33)):
    add(kick(.6),b,1.15); add(clap(),b,.8); add(stab([[53,57,60,65],[55,59,62,67],[57,60,64,69]][k],.6,4200,5),b,.95,0,mus); add(bass([41,43,45][k]-12+12,.4),b,.8,0,mus)
for i in range(8): add(hat(.03),15.5+i*.0625,.1+.05*i)
# end: resolve on C
add(kick(.7),16.0,1.1); add(stab([48,55,60,64,67,72],3.9,3800,.9),16.0,.9,0,mus); add(bass(36,1.6),16.0,.8,0,mus)
for i in range(20): add(pluck([72,76,79,84,79][i%5],.5),16.0+i*.125,.34*np.exp(-i*.11),(-1)**i*.5,mus)
def verb(x,seed):
    r=np.random.default_rng(seed); t=T(1.3); ir=filt(r.normal(size=len(t))*np.exp(-t*4.6),5200); ir/=np.sqrt((ir**2).sum()); n=len(x)+len(ir)
    return np.fft.irfft(np.fft.rfft(x,n)*np.fft.rfft(ir,n),n)[:len(x)]
out=[]
for d,m,s in ((L,mus[0],1),(Rr,mus[1],2)): out.append(d*.72+(m+.22*verb(m,s))*duck*.62)
y=np.stack(out,1); y=np.tanh(y*1.1); t=np.arange(N)/SR; y*=np.minimum(1,(20-t)/.6)[:,None]; y*=.8/np.abs(y).max()
w=wave.open(sys.argv[1],'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((y*32767).astype('<i2').tobytes())

heads=[("meet",2.5,4.45,["Meet Pacecrest."],"The notch for Windows 11"),
("home",4.5,6.95,["Your day,","one glance away."],""),("lyrics",6.95,8.4,["Lyrics that","follow along."],""),
("clip",8.4,10.05,["Copy many.","Paste once."],""),("ask",10.05,11.5,["Ask your AI.","Right here."],""),
("docs",11.5,12.75,["Word to PDF.","Just drop it."],""),("focus",12.75,13.95,["Distractions,","covered."],"")]
def lines(id,ls,sub): return "".join(f'<span class="ln"><span class="in">{l}</span></span>' for l in ls)+(f'<span class="sub"><span class="in">{sub}</span></span>' if sub else "")
H="\n".join(f'<div id="h-{i}" class="clip head" data-start="{a}" data-duration="{round(b-a,3)}" data-track-index="3">{lines(i,l,s)}</div>' for i,a,b,l,s in heads)
P="\n".join(f'<div id="p-{k}" class="clip proof" data-start="{a}" data-duration="{round(b-a,3)}" data-track-index="3"><div class="pw">{x}<br>{y}</div></div>' for k,(a,b,x,y) in enumerate([(14.0,14.66,"No","account."),(14.66,15.33,"No","ads."),(15.33,16.0,"No","tracking.")]))
sfx=[("key-press",0,.9),("key-press",.5,.9),("key-press",1.0,.9),("whoosh",1.72,.5),("impact-bass-1",2.5,.45),("click",4.45,.9),("whoosh-short",4.47,.55),("click",6.95,.8),("click",8.4,.8),("pop",8.75,.5),("pop",9.0,.5),("pop",9.25,.5),("click",9.6,.9),("click",10.05,.8),("click",11.5,.8),("pop",12.2,.7),("whoosh",12.72,.5),("impact-bass-1",16.0,.6)]
dur={"key-press":.42,"whoosh":.56,"whoosh-short":.56,"impact-bass-1":2.1,"click":.36,"pop":.7}
lanes=[]
A=""
for n,(f,t,v) in enumerate(sfx):
    d=dur[f]; k=next((i for i,e in enumerate(lanes) if e<=t),None)
    if k is None: lanes.append(0); k=len(lanes)-1
    lanes[k]=t+d
    A+=f'<audio id="fx{n}" src="assets/{f}.mp3" data-start="{t}" data-duration="{d}" data-volume="{v}" data-track-index="{11+k}"></audio>\n'
B=1080/912
cam=[(4.45,.55,B,0,"expo.out"),(5.15,.5,1.8,16,"power3.inOut"),(5.85,.55,1.8,296,"power3.inOut"),(6.95,.5,1.46,10,"expo.out"),(8.4,.4,1.6,14,"power3.out"),(9.62,.4,2.0,186,"expo.out"),(10.05,.45,1.6,14,"expo.out"),(12.75,.5,1.48,91,"expo.out")]
C="".join(f'tl.to("#cam",{{scale:{s:.5f},x:{-l*s:.2f},duration:{d},ease:"{e}"}},{t});\n' for t,d,s,l,e in cam)
heads_js="".join(f'say("#h-{i}",{a},{b});' for i,a,b,_,_ in heads)
html=f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Pacecrest launch</title>
<script src="assets/gsap.min.js"></script>
<style>
@font-face{{font-family:"Inter Var";src:url("assets/fonts/Inter.woff2") format("woff2");font-weight:100 900}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#07070d}}
#root{{position:relative;width:1080px;height:1920px;overflow:hidden;background:#07070d;color:#fff;font-family:"Inter Var",sans-serif;font-weight:800;letter-spacing:-.045em;line-height:1}}
.clip{{position:absolute}}
.glow{{position:absolute;border-radius:50%;opacity:0}}
#g1{{width:1500px;height:1500px;left:-500px;top:-700px;background:radial-gradient(closest-side,rgba(64,74,214,.62),rgba(64,74,214,0))}}
#g2{{width:1500px;height:1500px;left:180px;top:-560px;background:radial-gradient(closest-side,rgba(168,62,170,.5),rgba(168,62,170,0))}}
#ground{{inset:0;z-index:0}}
#hook{{inset:0;z-index:2}} #hookin{{position:absolute;inset:0;transform-origin:540px 620px}}
.keys{{position:absolute;left:120px;top:470px;display:flex;gap:26px}}
.key{{height:190px;padding:0 54px;border-radius:40px;background:#f5f5fa;color:#0b0b12;font-size:92px;display:flex;align-items:center;box-shadow:0 18px 0 #9b9bb0}}
.why{{position:absolute;left:120px;font-size:110px;white-space:nowrap}}
#w1{{top:760px}}#w2{{top:890px}}#w3{{top:1020px}}
#stage{{position:absolute;inset:0;z-index:3}}
#disp{{position:absolute;left:0;top:640px;width:1080px;height:1400px;overflow:hidden;background:#1c2a6b;box-shadow:0 0 0 2px #000,0 0 0 30px #14141c,0 0 0 32px rgba(255,255,255,.26),0 0 190px rgba(110,80,240,.5)}}
#cam{{position:absolute;left:0;top:0;width:912px;height:1200px;transform-origin:0 0}}
#take{{position:absolute;left:0;top:0;width:912px;height:1200px}}
.head{{left:60px;top:300px;width:960px;height:262px;z-index:4;text-align:center;font-size:112px;display:flex;flex-direction:column;justify-content:center}}
.ln,.sub{{display:block;overflow:hidden;padding:.06em 0 .16em;margin-bottom:-.14em;white-space:nowrap}}
.sub{{font-size:58px;font-weight:600;letter-spacing:-.03em;color:#c9cbe6;margin-top:18px}}
.in{{display:block}}
.proof{{inset:0;z-index:5}} .pw{{position:absolute;left:100px;top:560px;font-size:206px;line-height:.98;letter-spacing:-.055em}}
#end{{inset:0;z-index:6}}
#sky{{position:absolute;inset:0;background:url("assets/wall.png") center/cover}}
#slab{{position:absolute;left:70px;top:0;width:940px;height:1330px;background:#000}}
#lock{{position:absolute;left:70px;top:0;width:940px;height:1330px;text-align:center}}
#logo{{position:absolute;left:355px;top:330px;width:230px;height:230px}}
#name{{position:absolute;left:0;right:0;top:610px;font-size:150px}}
#tag{{position:absolute;left:0;right:0;top:786px;font-size:62px;font-weight:500;letter-spacing:-.03em;color:#c9cbe6}}
#pill{{position:absolute;left:170px;top:950px;width:600px;height:124px;border-radius:62px;background:#fff;color:#07070d;font-size:52px;font-weight:700;letter-spacing:-.035em;display:flex;align-items:center;justify-content:center}}
#open{{position:absolute;left:0;right:0;top:1124px;font-size:42px;font-weight:500;letter-spacing:-.02em;color:#c9cbe6}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="20" data-width="1080" data-height="1920" data-fps="60">
<div id="ground" class="clip" data-start="0" data-duration="20" data-track-index="0"><div id="g1" class="glow" data-layout-allow-overflow></div><div id="g2" class="glow" data-layout-allow-overflow></div></div>
<div id="hook" class="clip" data-start="0" data-duration="2.1" data-track-index="1"><div id="hookin">
<div class="keys"><div class="key" id="k1">Alt</div><div class="key" id="k2">Tab</div></div>
<div class="why" id="w1">to skip a song.</div><div class="why" id="w2">to find a link.</div><div class="why" id="w3">to ask your AI.</div></div></div>
<div id="stage"><div id="disp" data-layout-allow-overflow><div id="cam" data-layout-allow-overflow>
<video id="take" src="assets/take.mp4" muted playsinline data-start="2" data-duration="12" data-track-index="6"></video></div></div></div>
{H}
{P}
<div id="end" class="clip" data-start="16" data-duration="4" data-track-index="1"><div id="sky" data-layout-allow-overflow></div><div id="slab"></div>
<div id="lock"><img id="logo" src="assets/logo.png" alt="Pacecrest"><div id="name">Pacecrest</div><div id="tag">Stay in your flow.</div><div id="pill">Free for Windows 11</div><div id="open">Open source on GitHub</div></div></div>
<audio id="music" src="assets/music.wav" data-start="0" data-duration="20" data-volume="0.8" data-track-index="10"></audio>
{A}</div>
<script>
window.__timelines=window.__timelines||{{}};
const tl=gsap.timeline({{paused:true}});
// hook: each press adds one more reason you leave what you were doing
[0,.5,1].forEach((t,i)=>{{
  if(i)["#k1","#k2"].forEach((k,j)=>{{tl.fromTo(k,{{y:0}},{{y:14,duration:.05,ease:"power2.in",immediateRender:false}},t-.04+j*.03);tl.to(k,{{y:0,duration:.2,ease:"power3.out"}},t+.05+j*.03);}});
  if(i)tl.fromTo("#w"+(i+1),{{opacity:0,x:90,filter:"blur(14px)"}},{{opacity:1,x:0,filter:"blur(0px)",duration:.24,ease:"expo.out"}},t);
  if(i)tl.to("#w"+i,{{opacity:.5,duration:.15}},t);
}});
tl.to("#hookin",{{scaleX:.16,scaleY:.02,y:0,opacity:1,duration:.3,ease:"power4.in"}},1.72);
tl.to("#hookin",{{opacity:0,duration:.05}},2.03);
// display and ground
tl.fromTo("#disp",{{y:1500}},{{y:0,duration:.6,ease:"expo.out"}},1.95);
tl.to("#g1",{{opacity:1,duration:.8}},2.0);tl.to("#g2",{{opacity:.8,duration:.8}},2.2);
tl.to("#g1",{{x:380,y:160,duration:11,ease:"none"}},2.5);tl.to("#g2",{{x:-420,y:120,duration:11,ease:"none"}},2.5);
tl.set("#cam",{{scale:2.0,x:{-186*2.0:.2f}}},0);
{C}
tl.to("#disp",{{y:1500,duration:.32,ease:"power3.in"}},13.7);
// headlines
function say(id,a,b){{
  tl.fromTo(id+" .in",{{yPercent:112}},{{yPercent:0,duration:.42,ease:"expo.out",stagger:.07}},a);
  tl.to(id+" .in",{{yPercent:-118,duration:.16,ease:"power3.in",stagger:.02}},b-.19);
}}
{heads_js}
[14,14.66,15.33].forEach((t,i)=>tl.fromTo("#p-"+i+" .pw",{{scale:1.22,filter:"blur(12px)",transformOrigin:"0% 50%"}},{{scale:1,filter:"blur(0px)",duration:.26,ease:"expo.out"}},t));
// the notch drops open into the end card
tl.fromTo("#slab",{{clipPath:"inset(0px 330px 1250px 330px round 0px 0px 36px 36px)"}},{{clipPath:"inset(0px 0px 0px 0px round 0px 0px 96px 96px)",duration:.7,ease:"expo.out"}},16);
tl.fromTo("#sky",{{scale:1.18}},{{scale:1,duration:1.2,ease:"expo.out"}},16);
tl.fromTo("#logo",{{scale:.4,opacity:0}},{{scale:1,opacity:1,duration:.6,ease:"back.out(1.6)"}},16.22);
tl.fromTo("#name",{{y:60,opacity:0}},{{y:0,opacity:1,duration:.45,ease:"expo.out"}},16.42);
tl.fromTo("#tag",{{opacity:0,filter:"blur(8px)"}},{{opacity:1,filter:"blur(0px)",duration:.3}},16.75);
tl.fromTo("#pill",{{scale:.7,opacity:0}},{{scale:1,opacity:1,duration:.45,ease:"back.out(1.5)"}},17.0);
tl.fromTo("#open",{{opacity:0}},{{opacity:1,duration:.3}},17.3);
window.__timelines["main"]=tl;
</script></body></html>'''
open("index.html","w").write(html)

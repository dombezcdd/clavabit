# Разработческий скрипт: пересобирает картинки казино в assets/casino (нужен Playwright). На сервере бота не запускается.
import os
import math
from playwright.sync_api import sync_playwright
out=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","assets","casino")+"/"
order=['0',28,9,26,30,11,7,20,32,17,5,22,34,15,3,24,36,13,1,'00',27,10,25,29,12,8,19,31,18,6,21,33,16,4,23,35,14,2]
order=[str(x) for x in order]
reds={1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36}
cx=cy=300; R1,R2=205,158
n=len(order); step=360/n
def pt(r,a):
    t=math.radians(a-90); return cx+r*math.cos(t), cy+r*math.sin(t)
pockets='';nums=''
for i,num in enumerate(order):
    a0=i*step-step/2; a1=a0+step
    x0,y0=pt(R1,a0);x1,y1=pt(R1,a1);x2,y2=pt(R2,a1);x3,y3=pt(R2,a0)
    col='#0f8a3c' if num in('0','00') else ('#c4152a' if int(num) in reds else '#121212')
    pockets+=f'<path d="M{x0:.1f} {y0:.1f} A{R1} {R1} 0 0 1 {x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f} A{R2} {R2} 0 0 0 {x3:.1f} {y3:.1f}Z" fill="{col}" stroke="#d9b45a" stroke-width="1.6"/>'
    tx,ty=pt((R1+R2)/2+17,i*step)
    fs=15 if len(num)==2 else 17
    nums+=f'<text x="{tx:.1f}" y="{ty:.1f}" transform="rotate({i*step:.1f} {tx:.1f} {ty:.1f})" text-anchor="middle" dominant-baseline="middle" font-family="Inter" font-weight="800" font-size="{fs}" fill="#fff">{num}</text>'
defs='''<defs>
<radialGradient id="wood" cx=".5" cy=".4" r=".7"><stop offset="0" stop-color="#8a4a1c"/><stop offset=".6" stop-color="#4c230a"/><stop offset="1" stop-color="#1e0d03"/></radialGradient>
<radialGradient id="bowl" cx=".5" cy=".5" r=".5"><stop offset=".72" stop-color="#2a1608"/><stop offset=".86" stop-color="#6d3a14"/><stop offset=".95" stop-color="#2a1608"/></radialGradient>
<linearGradient id="chrome" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".25" stop-color="#9aa0aa"/><stop offset=".5" stop-color="#eef0f4"/><stop offset=".75" stop-color="#6c727c"/><stop offset="1" stop-color="#fff"/></linearGradient>
<radialGradient id="cone" cx=".4" cy=".35" r=".8"><stop offset="0" stop-color="#fff2b0"/><stop offset=".35" stop-color="#e9b838"/><stop offset=".75" stop-color="#8c5c06"/><stop offset="1" stop-color="#4a2e00"/></radialGradient>
<radialGradient id="track" cx=".5" cy=".5" r=".5"><stop offset=".66" stop-color="#34343f"/><stop offset=".8" stop-color="#1b1b24"/><stop offset=".9" stop-color="#2d2d38"/><stop offset=".98" stop-color="#6a6a78"/></radialGradient>
<filter id="sh" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="14" stdDeviation="14" flood-opacity=".7"/></filter></defs>'''
bowl=f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600" width="600" height="600">{defs}
<circle cx="300" cy="300" r="296" fill="url(#wood)" filter="url(#sh)"/><circle cx="300" cy="300" r="296" fill="none" stroke="#b9772e" stroke-width="2" opacity=".6"/>
<circle cx="300" cy="300" r="268" fill="url(#bowl)"/><circle cx="300" cy="300" r="262" fill="none" stroke="url(#chrome)" stroke-width="6"/>
<circle cx="300" cy="300" r="256" fill="url(#track)"/>
<circle cx="300" cy="300" r="207" fill="none" stroke="#d9b45a" stroke-width="3"/></svg>'''
rotor=f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600" width="600" height="600">{defs}
<g>{pockets}</g><g>{nums}</g>
<circle cx="300" cy="300" r="{R2}" fill="#241203"/><circle cx="300" cy="300" r="{R2-6}" fill="none" stroke="url(#chrome)" stroke-width="4"/>
<circle cx="300" cy="300" r="{R2-22}" fill="url(#wood)"/>
<g stroke="#c9ced6" stroke-width="9" stroke-linecap="round"><line x1="300" y1="300" x2="300" y2="168"/><line x1="300" y1="300" x2="432" y2="300"/><line x1="300" y1="300" x2="300" y2="432"/><line x1="300" y1="300" x2="168" y2="300"/></g>
<circle cx="300" cy="300" r="46" fill="url(#cone)" stroke="#5c3a00" stroke-width="3"/><circle cx="300" cy="300" r="22" fill="url(#chrome)"/>
<ellipse cx="284" cy="284" rx="14" ry="8" fill="rgba(255,255,255,.7)" transform="rotate(-40 284 284)"/></svg>'''
gloss='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600" width="600" height="600"><defs><radialGradient id="g" cx=".32" cy=".25" r=".6"><stop offset="0" stop-color="#fff" stop-opacity=".30"/><stop offset=".5" stop-color="#fff" stop-opacity=".05"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><radialGradient id="v" cx=".5" cy=".5" r=".5"><stop offset=".78" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".35"/></radialGradient></defs><circle cx="300" cy="300" r="262" fill="url(#g)"/><circle cx="300" cy="300" r="262" fill="url(#v)"/></svg>'''
bg='''<!doctype html><meta charset=utf-8><style>*{margin:0}body{width:640px;height:480px;overflow:hidden;position:relative;background:radial-gradient(ellipse at 45% 42%,#1e7448 0,#0f5232 55%,#06281b 100%)}
.f{position:absolute;inset:0;opacity:.3;mix-blend-mode:overlay;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='1.3' numOctaves='3'/></filter><rect width='200' height='200' filter='url(%23n)'/></svg>")}
.v{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 50%,transparent 55%,rgba(0,0,0,.45))}
.chip{position:absolute;width:44px;height:44px;border-radius:50%;box-shadow:0 2px 0 rgba(0,0,0,.35),0 6px 9px rgba(0,0,0,.5)}.chip::before{content:"";position:absolute;inset:0;border-radius:50%;background:repeating-conic-gradient(var(--c) 0 20deg,#fff 20deg 40deg)}.chip::after{content:"";position:absolute;inset:8px;border-radius:50%;background:radial-gradient(circle at 35% 30%,var(--c2),var(--c));border:1.5px dashed rgba(255,255,255,.7)}
</style><div class=f></div><div class=v></div>
<div class=chip style="--c:#c4152a;--c2:#ff6b7a;left:520px;top:395px"></div><div class=chip style="--c:#c4152a;--c2:#ff6b7a;left:520px;top:390px"></div><div class=chip style="--c:#c4152a;--c2:#ff6b7a;left:520px;top:385px"></div>
<div class=chip style="--c:#1c3faa;--c2:#6b8cff;left:566px;top:408px"></div><div class=chip style="--c:#1c3faa;--c2:#6b8cff;left:566px;top:403px"></div>
<div class=chip style="--c:#111;--c2:#555;left:480px;top:420px"></div>'''
with sync_playwright() as p:
    b=p.chromium.launch()
    for name,svg in (('rou_bowl',bowl),('rou_rotor',rotor),('rou_gloss',gloss)):
        pg=b.new_page(viewport={'width':600,'height':600},device_scale_factor=440/600)
        pg.set_content(f'<html style="background:transparent"><body style="margin:0;background:transparent">{svg}</body></html>'); pg.wait_for_timeout(250)
        pg.screenshot(path=out+name+'.png',omit_background=True); pg.close()
    pg=b.new_page(viewport={'width':640,'height':480}); pg.set_content(bg); pg.wait_for_timeout(250); pg.screenshot(path=out+'rou_bg.png'); pg.close()
    b.close()
import json; json.dump(order,open(out+'rou_order.json','w'))
print('ok')

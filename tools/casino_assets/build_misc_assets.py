import os
from playwright.sync_api import sync_playwright
out=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "casino") + os.sep
GOLD='''<defs><radialGradient id="g" cx=".35" cy=".3" r=".9"><stop offset="0" stop-color="#fff6c2"/><stop offset=".35" stop-color="#f6c63a"/><stop offset=".75" stop-color="#b9780a"/><stop offset="1" stop-color="#7a4a00"/></radialGradient>
<linearGradient id="rim" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff0a0"/><stop offset=".5" stop-color="#c88a12"/><stop offset="1" stop-color="#ffe27a"/></linearGradient>
<linearGradient id="tx" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3b0"/><stop offset="1" stop-color="#a86a00"/></linearGradient>
<filter id="emb"><feDropShadow dx="1.5" dy="2" stdDeviation="0.6" flood-color="#5a3500" flood-opacity=".9"/></filter></defs>'''
def face(inner):
    ticks=''.join(f'<rect x="98" y="2" width="4" height="9" rx="1.5" fill="#8c5a00" transform="rotate({a*7.5} 100 100)"/>' for a in range(48))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="240" height="240">{GOLD}
<circle cx="100" cy="100" r="99" fill="url(#rim)"/><circle cx="100" cy="100" r="93" fill="url(#g)"/>{ticks}
<circle cx="100" cy="100" r="82" fill="none" stroke="#8c5a00" stroke-width="2.5"/><circle cx="100" cy="100" r="78" fill="none" stroke="#ffe9a0" stroke-width="1.5" opacity=".8"/>
{inner}
<ellipse cx="68" cy="52" rx="34" ry="14" fill="#fff" opacity=".28" transform="rotate(-32 68 52)"/></svg>'''
heads=face('''<g filter="url(#emb)" fill="url(#tx)" stroke="#8c5a00" stroke-width="1.2">
<path d="M100 40 l7 16 l17 -3 l-9 15 l12 12 l-17 2 l-4 17 l-6 -14 l-6 14 l-4 -17 l-17 -2 l12 -12 l-9 -15 l17 3z" />
<path d="M62 118 Q70 150 100 152 Q130 150 138 118 Q124 132 100 132 Q76 132 62 118Z"/></g>
<text x="100" y="168" text-anchor="middle" font-family="Inter" font-weight="900" font-size="17" letter-spacing="3" fill="url(#tx)" stroke="#7a4a00" stroke-width=".8" filter="url(#emb)">ОРЁЛ</text>''')
tails=face('''<g filter="url(#emb)"><text x="100" y="118" text-anchor="middle" font-family="Inter" font-weight="900" font-size="92" fill="url(#tx)" stroke="#7a4a00" stroke-width="1.5">1</text>
<text x="100" y="152" text-anchor="middle" font-family="Inter" font-weight="900" font-size="15" letter-spacing="3" fill="url(#tx)" stroke="#7a4a00" stroke-width=".8">СЛАВБАКС</text>
<text x="100" y="62" text-anchor="middle" font-family="Inter" font-weight="900" font-size="17" letter-spacing="4" fill="url(#tx)" stroke="#7a4a00" stroke-width=".8">РЕШКА</text></g>''')
edge='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="240" height="240"><defs><linearGradient id="e" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7a4a00"/><stop offset=".5" stop-color="#e0a82a"/><stop offset="1" stop-color="#6a3e00"/></linearGradient></defs><circle cx="100" cy="100" r="99" fill="url(#e)"/></svg>'''
rocket='''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140" width="100" height="140"><defs><linearGradient id="b" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#9aa3b5"/><stop offset=".4" stop-color="#fff"/><stop offset="1" stop-color="#8790a3"/></linearGradient><linearGradient id="n" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#8a0f22"/><stop offset=".4" stop-color="#ff5a6e"/><stop offset="1" stop-color="#7a0c1e"/></linearGradient><radialGradient id="w" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#bfeaff"/><stop offset="1" stop-color="#1d6fb8"/></radialGradient></defs>
<path d="M50 4 C74 26 78 60 74 100 L26 100 C22 60 26 26 50 4Z" fill="url(#b)" stroke="#4a5266" stroke-width="2"/>
<path d="M50 4 C62 14 69 28 72 42 L28 42 C31 28 38 14 50 4Z" fill="url(#n)" stroke="#5a0a18" stroke-width="2"/>
<circle cx="50" cy="66" r="12" fill="url(#w)" stroke="#fff" stroke-width="3"/><circle cx="50" cy="66" r="12" fill="none" stroke="#4a5266" stroke-width="1.5"/>
<path d="M26 82 L6 118 L28 108Z M74 82 L94 118 L72 108Z" fill="url(#n)" stroke="#5a0a18" stroke-width="2"/>
<rect x="32" y="100" width="36" height="8" rx="3" fill="#59627a"/></svg>'''
coinbg='''<!doctype html><meta charset=utf-8><style>*{margin:0}body{width:800px;height:600px;overflow:hidden;position:relative;background:radial-gradient(ellipse at 50% 42%,#217c4d 0,#0f5232 52%,#05281a 100%)}
.f{position:absolute;inset:0;opacity:.33;mix-blend-mode:overlay;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='1.4' numOctaves='3'/></filter><rect width='200' height='200' filter='url(%23n)'/></svg>")}
.v{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,transparent 45%,rgba(0,0,0,.55))}.rail{position:absolute;left:-80px;right:-80px;bottom:-300px;height:380px;border-radius:50%;background:linear-gradient(#4b2a12,#1e0d04);box-shadow:0 -6px 24px rgba(0,0,0,.6),inset 0 4px 6px rgba(255,200,120,.25);border-top:3px solid #7a4a22}</style><div class=f></div><div class=v></div><div class=rail></div>'''
crashbg='''<!doctype html><meta charset=utf-8><style>*{margin:0;box-sizing:border-box}body{width:800px;height:500px;overflow:hidden;position:relative;font-family:Inter;background:radial-gradient(ellipse at 30% 100%,#17335e 0,#0b1426 55%,#05080f 100%)}
.stars i{position:absolute;width:2px;height:2px;border-radius:50%;background:#fff;opacity:.5}
.grid{position:absolute;left:70px;right:30px;top:90px;bottom:50px;border-left:2px solid rgba(255,255,255,.35);border-bottom:2px solid rgba(255,255,255,.35);background:linear-gradient(rgba(255,255,255,.08) 1px,transparent 1px) 0 0/100% 25%,linear-gradient(90deg,rgba(255,255,255,.06) 1px,transparent 1px) 0 0/12.5% 100%}
.title{position:absolute;left:30px;top:22px;font-weight:900;letter-spacing:.22em;font-size:20px;color:#ffd96b;text-shadow:0 0 14px rgba(255,190,60,.8)}
.frame{position:absolute;inset:8px;border-radius:22px;border:2px solid rgba(255,215,120,.45);box-shadow:inset 0 0 40px rgba(60,120,255,.18)}</style>
<div class=stars id=st></div><div class=frame></div><div class=title>РАКЕТА</div><div class=grid></div>
<script>let s=5;const R=()=>{s=(s*9301+49297)%233280;return s/233280};document.getElementById('st').innerHTML=Array.from({length:70},()=>`<i style="left:${R()*800}px;top:${R()*300}px;opacity:${.2+R()*.6}"></i>`).join('')</script>'''
lobbybg='''<!doctype html><meta charset=utf-8><style>*{margin:0;box-sizing:border-box}body{width:800px;height:440px;overflow:hidden;position:relative;font-family:Inter;background:radial-gradient(ellipse at 50% 0%,#3a1457 0,#160a28 55%,#07030f 100%)}
.bk i{position:absolute;border-radius:50%;filter:blur(8px);opacity:.45}
.beam{position:absolute;top:-40px;width:180px;height:520px;background:linear-gradient(rgba(255,230,160,.22),transparent 75%);filter:blur(10px);transform-origin:top}
.floor{position:absolute;left:0;right:0;bottom:0;height:70px;background:linear-gradient(#25103a,#07030f)}
.sign{position:absolute;left:70px;right:70px;top:34px;height:150px;border-radius:30px;border:6px solid #ffd96b;background:linear-gradient(#2a0a45,#12041f);box-shadow:0 0 30px rgba(255,200,90,.65),inset 0 0 40px rgba(255,60,200,.45);display:grid;place-items:center}
.sign b{font-size:92px;font-weight:900;letter-spacing:.16em;margin-left:.16em;color:#fff7d1;text-shadow:0 0 6px #fff,0 0 18px #ffb800,0 0 40px #ff7a00,0 0 70px #ff3da6}
.sign small{position:absolute;bottom:12px;left:0;right:0;text-align:center;font-weight:800;letter-spacing:.3em;font-size:15px;color:#ffc4f0;text-shadow:0 0 10px #ff3da6}
.bulbs{position:absolute;display:flex;justify-content:space-between}.bulbs i{width:14px;height:14px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff,#ffd44a 40%,#d98a00);box-shadow:0 0 12px 3px rgba(255,210,70,.9)}.bulbs i:nth-child(even){background:radial-gradient(circle at 35% 30%,#fff,#ff9bd8 40%,#d1157f);box-shadow:0 0 12px 3px rgba(255,80,190,.9)}</style>
<div class=bk id=bk></div><div class=beam style="left:60px;transform:rotate(14deg)"></div><div class=beam style="right:60px;transform:rotate(-14deg)"></div><div class=floor></div>
<div class=sign><b>КАЗИНО</b><small>СЛОТЫ · РУЛЕТКА · БЛЭКДЖЕК · КРАШ</small></div>
<div class=bulbs style="left:82px;right:82px;top:25px"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
<div class=bulbs style="left:82px;right:82px;top:177px"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
<script>let s=9;const R=()=>{s=(s*9301+49297)%233280;return s/233280};const c=['#ff3fa4','#3b82f6','#ffc93c','#22d3ee','#a855f7'];document.getElementById('bk').innerHTML=Array.from({length:26},()=>{const z=18+R()*46;return `<i style="width:${z}px;height:${z}px;left:${R()*800}px;top:${R()*440}px;background:${c[(R()*5)|0]}"></i>`}).join('')</script>'''
with sync_playwright() as p:
    b=p.chromium.launch()
    for name,svg,w in (('coin_heads',heads,240),('coin_tails',tails,240),('coin_edge',edge,240),('rocket',rocket,140)):
        pg=b.new_page(viewport={'width':300,'height':300},device_scale_factor=1)
        pg.set_content(f'<html style="background:transparent"><body style="margin:0;background:transparent"><div id=s style="display:inline-block">{svg}</div></body></html>'); pg.wait_for_timeout(200)
        pg.locator('#s').screenshot(path=out+name+'.png',omit_background=True); pg.close()
    for name,html,vw,vh,sc in (('coin_bg',coinbg,800,600,.8),('crash_bg',crashbg,800,500,.8),('lobby_bg',lobbybg,800,440,.9)):
        pg=b.new_page(viewport={'width':vw,'height':vh},device_scale_factor=sc); pg.set_content(html); pg.wait_for_timeout(300); pg.screenshot(path=out+name+'.png'); pg.close()
    b.close()
print('ok')

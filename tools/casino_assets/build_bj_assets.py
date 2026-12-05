# Разработческий скрипт: пересобирает картинки казино в assets/casino (нужен Playwright). На сервере бота не запускается.
import os
from playwright.sync_api import sync_playwright
out=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","assets","casino")+"/"
K=0.8
SUITP={'h':'M50 88 C10 56 6 30 24 18 C38 9 50 20 50 28 C50 20 62 9 76 18 C94 30 90 56 50 88Z','d':'M50 6 L86 50 L50 94 L14 50Z',
 's':'M50 6 C88 36 94 58 75 71 C63 79 54 73 52 66 C54 80 58 88 67 94 L33 94 C42 88 46 80 48 66 C46 73 37 79 25 71 C6 58 12 36 50 6Z',
 'c':'M50 12 C65 12 71 26 64 38 C80 30 95 43 88 57 C82 71 64 67 56 59 C56 73 60 85 69 94 L31 94 C40 85 44 73 44 59 C36 67 18 71 12 57 C5 43 20 30 36 38 C29 26 35 12 50 12Z'}
html='''<!doctype html><meta charset=utf-8><style>*{margin:0;box-sizing:border-box}body{background:transparent;font-family:Inter}
#c{position:relative;width:112px;height:160px;border-radius:12px;background:linear-gradient(160deg,#fff,#eceef2);box-shadow:inset 0 0 0 1px rgba(0,0,0,.18);overflow:hidden}
.ix{position:absolute;display:flex;flex-direction:column;align-items:center;line-height:1}.ix b{font-size:25px;font-weight:800;letter-spacing:-.05em}
.tl{left:8px;top:6px}.br{right:8px;bottom:6px;transform:rotate(180deg)}
.pip{position:absolute;width:26px;height:26px;margin:-13px 0 0 -13px}.pip.f{transform:rotate(180deg)}
.fc{position:absolute;inset:0;display:grid;place-items:center;font-family:Georgia,serif;font-weight:900;font-size:76px}
.fr{position:absolute;left:22px;right:22px;top:20px;bottom:20px;border:2px solid currentColor;border-radius:6px;opacity:.5}
.back{width:112px;height:160px;border-radius:12px;background:#fff;padding:7px;box-shadow:inset 0 0 0 1px rgba(0,0,0,.2)}
.back div{width:100%;height:100%;border-radius:7px;background:repeating-linear-gradient(45deg,#1b2f7a 0 6px,#2a46a8 6px 12px);box-shadow:inset 0 0 0 3px #fff,inset 0 0 0 5px #1b2f7a}
.chip{position:relative;width:64px;height:64px;border-radius:50%;box-shadow:0 3px 0 rgba(0,0,0,.4)}
.chip::before{content:"";position:absolute;inset:0;border-radius:50%;background:repeating-conic-gradient(var(--c) 0 20deg,#fff 20deg 40deg)}
.chip::after{content:attr(data-v);position:absolute;inset:11px;border-radius:50%;background:radial-gradient(circle at 35% 30%,var(--c2),var(--c));display:grid;place-items:center;font-weight:900;font-size:15px;border:2px dashed rgba(255,255,255,.75);color:var(--t,#fff)}
</style><div id=w style="padding:6px;display:inline-block"></div>'''
js='''
const SUITP=%s;
const SYM={h:'♥',d:'♦',s:'♠',c:'♣'};
function svg(k,sz,col){return `<svg viewBox="0 0 100 100" width="${sz}" height="${sz}"><path d="${SUITP[k]}" fill="${col}"/></svg>`}
const X={L:.3,C:.5,R:.7};
const LAY={'2':[['C',.2],['C',.8]],'3':[['C',.2],['C',.5],['C',.8]],'4':[['L',.2],['R',.2],['L',.8],['R',.8]],'5':[['L',.2],['R',.2],['C',.5],['L',.8],['R',.8]],
'6':[['L',.2],['R',.2],['L',.5],['R',.5],['L',.8],['R',.8]],'7':[['L',.2],['R',.2],['C',.35],['L',.5],['R',.5],['L',.8],['R',.8]],
'8':[['L',.2],['R',.2],['C',.35],['L',.5],['R',.5],['C',.65],['L',.8],['R',.8]],'9':[['L',.2],['R',.2],['L',.4],['R',.4],['C',.5],['L',.6],['R',.6],['L',.8],['R',.8]],
'10':[['L',.2],['R',.2],['C',.3],['L',.4],['R',.4],['L',.6],['R',.6],['C',.7],['L',.8],['R',.8]]};
function card(r,k){const col=(k==='h'||k==='d')?'#d3152b':'#141414';let mid='';
 if(LAY[r]){mid=LAY[r].map(([x,y])=>`<div class="pip ${y>.5?'f':''}" style="left:${X[x]*100}%%;top:${y*100}%%">${svg(k,26,col)}</div>`).join('')}
 else if(r==='A'){mid=`<div class=fc>${svg(k,64,col)}</div>`}
 else{mid=`<div class=fr style="color:${col}"></div><div class=fc style="color:${col}">${r}</div>`}
 document.getElementById('w').innerHTML=`<div id=c style="color:${col}"><div class="ix tl"><b>${r}</b>${svg(k,18,col)}</div>${mid}<div class="ix br"><b>${r}</b>${svg(k,18,col)}</div></div>`}
function back(){document.getElementById('w').innerHTML='<div id=c style="background:none;box-shadow:none"><div class=back><div></div></div></div>'}
function chip(v,c,c2,t){document.getElementById('w').innerHTML=`<div id=c style="width:64px;height:67px;background:none;box-shadow:none;overflow:visible"><div class=chip style="--c:${c};--c2:${c2};--t:${t}" data-v="${v}"></div></div>`}
''' % __import__('json').dumps(SUITP)
chips={'10':('#d9dbe3','#ffffff','#222'),'25':('#10784a','#4be09a','#fff'),'50':('#e07a1a','#ffb35c','#fff'),'100':('#c4152a','#ff6b7a','#fff'),'500':('#1c3faa','#6b8cff','#fff'),'1000':('#161616','#555','#ffd44a')}
with sync_playwright() as p:
    b=p.chromium.launch()
    pg=b.new_page(viewport={'width':220,'height':260},device_scale_factor=K)
    pg.set_content(html); pg.add_script_tag(content=js); pg.wait_for_timeout(300)
    for r in ['2','3','4','5','6','7','8','9','10','J','Q','K','A']:
        for k in 'shdc':
            pg.evaluate(f"card('{r}','{k}')"); pg.locator('#c').screenshot(path=f"{out}card_{r}{k}.png",omit_background=True)
    pg.evaluate("back()"); pg.locator('#c').screenshot(path=out+'card_back.png',omit_background=True)
    for v,(c,c2,t) in chips.items():
        pg.evaluate(f"chip('{v}','{c}','{c2}','{t}')"); pg.locator('#c').screenshot(path=f"{out}chip_{v}.png",omit_background=True)
    bgh='''<!doctype html><meta charset=utf-8><style>*{margin:0}body{width:800px;height:525px;overflow:hidden;position:relative;background:radial-gradient(ellipse at 50% 38%,#1f8a58 0,#12663d 52%,#083d25 100%)}
.f{position:absolute;inset:0;opacity:.33;mix-blend-mode:overlay;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='1.4' numOctaves='3'/></filter><rect width='200' height='200' filter='url(%23n)'/></svg>")}
.v{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,transparent 50%,rgba(0,0,0,.5))}
.rail{position:absolute;left:-80px;right:-80px;bottom:-290px;height:380px;border-radius:50%;background:linear-gradient(#4b2a12,#1e0d04);box-shadow:0 -6px 24px rgba(0,0,0,.6),inset 0 4px 6px rgba(255,200,120,.25);border-top:3px solid #7a4a22}
.ln{position:absolute;left:60px;right:60px;top:228px;height:2px;background:linear-gradient(90deg,transparent,rgba(240,207,123,.35),transparent)}
</style><div class=f></div><div class=v></div><div class=rail></div>
<svg style="position:absolute;left:0;top:0" width="800" height="525"><defs><path id="a" d="M170 262 Q400 218 630 262" fill="none"/></defs><text font-family="Inter" font-weight="800" font-size="17" letter-spacing="5" fill="#f0cf7b" opacity=".75"><textPath href="#a" startOffset="50%" text-anchor="middle">BLACKJACK ПЛАТИТ 3 К 2</textPath></text></svg>'''
    pg2=b.new_page(viewport={'width':800,'height':525},device_scale_factor=K)
    pg2.set_content(bgh); pg2.wait_for_timeout(300); pg2.screenshot(path=out+'bj_bg.png')
    b.close()
print('ok')

# Разработческий скрипт: пересобирает картинки казино в assets/casino (нужен Playwright). На сервере бота не запускается.
import json
from playwright.sync_api import sync_playwright
import os; base=os.path.dirname(os.path.abspath(__file__))+"/"
out=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","assets","casino")+"/"
K=0.8
with sync_playwright() as p:
    b=p.chromium.launch()
    def page(q):
        pg=b.new_page(viewport={'width':800,'height':600},device_scale_factor=K)
        pg.goto('file://'+base+'slots_asset.html?'+q); pg.wait_for_timeout(400); return pg
    for name,q in (('slots_bg_a','m=bg&b=0'),('slots_bg_b','m=bg&b=1'),('slots_bg_off','m=bg&b=off')):
        pg=page(q); pg.screenshot(path=out+name+'.png'); pg.close()
    pg=page('m=glass&b=0'); pg.screenshot(path=out+'slots_glass.png',omit_background=True); pg.close()
    pg=page('m=bg&b=0')
    lay=pg.evaluate('''()=>{const r=e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.width,b.height]};
      return {reels:[...document.querySelectorAll('.reel')].map(r),leds:[...document.querySelectorAll('.led')].map(r),cell:document.querySelector('.cell').getBoundingClientRect().height}}''')
    lay['k']=K; json.dump(lay,open(out+'slots_layout.json','w')); print(lay)
    # символы по отдельности
    for n in ['seven','cherry','lemon','bell','diamond','bar']:
        pg2=b.new_page(viewport={'width':200,'height':200},device_scale_factor=K*2)
        pg2.set_content('<html style="background:transparent"><body style="margin:0;background:transparent"><div id=s style="width:70px;height:70px">'+pg.evaluate('(n)=>window.SYM[n]',n)+'</div></body></html>')
        pg2.locator('#s').screenshot(path=out+'sym_'+n+'.png',omit_background=True); pg2.close()
    # монета
    pg3=b.new_page(viewport={'width':80,'height':80},device_scale_factor=K*2)
    pg3.set_content('<body style="margin:0;background:transparent"><div id=c style="width:28px;height:26px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff3b0,#f4b720 55%,#a86a00);border:2px solid #7a4b00;box-shadow:0 2px 3px rgba(0,0,0,.5)"></div></body>')
    pg3.locator('#c').screenshot(path=out+'coin.png',omit_background=True)
    b.close()

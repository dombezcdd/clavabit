"use strict";
(() => {
const $=id=>document.getElementById(id);
const fmt=x=>x.toLocaleString("ru-RU").replace(/[\u00A0\u202F]/g," ");
const ic=k=>'<svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[k]+'"/></svg>';
const esc=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const btn=(a,t,cls='primary',n=0)=>'<button data-do="'+a+'" data-n="'+n+'" class="'+cls+'">'+t+'</button>';
const row=(a,b,cls='')=>'<div class="row '+cls+'">'+a+b+'</div>';
const tag=(s,cls='')=>'<span class="chip '+cls+'">'+s+'</span>';
const item=(k,t,s,a='',n=0,c='',extra='')=>{
 let open=a?'<button class="item" data-do="'+a+'" data-n="'+n+'">':'<div class="item">';
 return open+'<span class="ico '+c+'">'+ic(k)+'</span><span class="text"><b>'+t+'</b><span class="sub">'+s+'</span></span>'+extra+(a?ic('right')+'</button>':'</div>');
}
const meter=(p,col='var(--lilac)')=>'<div class="bar"><span style="display:block;width:'+Math.min(100,p)+'%;background:'+col+'"></span></div>';
const caption=(t,s)=>'<div><h2>'+t+'</h2><span class="sub">'+s+'</span></div>';
const note=t=>'<div class="notice">'+t+'</div>';
const info=(a,b)=>row('<span class="sub">'+a+'</span>','<b>'+b+'</b>');
const goods=['Золото','Древесина','Газ','Нефть','Медь'];
const goodsIcon=['gem','tree','fire','water','mount'];
const tabs=[['map','Карта'],['city','Город'],['job','Работа'],['gov','Страна']];
const colors=[['#29245e','#8c77ed'],['#165442','#54ca9a'],['#1e3665','#669ff7'],['#8d4a19','#ffb651'],['#823650','#f582ad']];
function flag(i){
 let [a,b]=colors[i];
 let shapes=['M18 2 20.5 9.5 28 12 20.5 14.5 18 22 15.5 14.5 8 12 15.5 9.5Z','M18 2 11 13h3l-5 5h18l-5-5h3Z','M4 17 12 7l4 4 5-7 11 13Z','M11 12a7 7 0 1 1 14 0 7 7 0 0 1-14 0','M18 2 26 12 18 22 10 12Z'];
 return '<svg class="flag" viewBox="0 0 36 24"><path fill="'+a+'" d="M0 0h36v24H0Z"/><path fill="'+b+'" d="M0 12h36v12H0Z"/><path fill="#fff" d="'+shapes[i]+'"/><rect x=".3" y=".3" rx="4" width="35.4" height="23.4" fill="none" stroke="#fff3" stroke-width=".6"/></svg>'
}
function castle(i){
 let c=colors[i],roof=c[0],top=c[1];
 function tower(x,y,w,h){
  return '<g transform="translate('+x+' '+y+')"><rect width="'+w+'" height="'+h+'" fill="#ffefc7"/><rect x="'+(w*.61)+'" width="'+(w*.39)+'" height="'+h+'" fill="#bba9ab"/><path fill="'+top+'" d="M-2 1 '+(w*.5)+' -12 '+(w+2)+' 1Z"/><path fill="'+roof+'" d="M'+(w*.5)+' -12 '+(w+2)+' 1 '+(w*.61)+' 1Z"/><path fill="#523f60" d="M3 4h3v6H3Z"/></g>';
 }
 return '<svg class="cast" viewBox="0 0 72 64"><ellipse fill="#14142a88" cx="36" cy="57" rx="31" ry="6"/><path d="M33 20V1" stroke="#fff0d6" stroke-width="1.8"/><path d="M34 1l17 4-17 5Z" fill="#fff0b3"/><g stroke="#241d43" stroke-width="1.2" stroke-linejoin="round">'+tower(24,22,18,30)+tower(10,36,13,19)+tower(48,34,13,21)+'<path fill="#fff0cd" d="M17 57V43h6v4h5v-4h5v4h5v-4h6v4h6v-4h5v14Z"/><path fill="#57426a" d="M31 57v-6a5 5 0 0 1 10 0v6Z"/></g></svg>'
}
function popup(title,body){
 $('popup').innerHTML=row('<h2>'+title+'</h2>','<button class="round" data-do="close" aria-label="Закрыть">'+ic('close')+'</button>')+'<div class="stack">'+body+'</div>';
 if(!$('modal').open)$('modal').showModal();$('modal').scrollTop=0;
}
function closepop(){$('modal').close()}
$('modal').onclick=e=>{if(e.target===$('modal'))closepop()};
let z=1,cx=410,cy=347,scale=1,base=1;
function position(){
 const map=$('pan'), w=map.clientWidth,h=map.clientHeight;
 if(!w||!h)return;
 const narrow=w<550;
 base=Math.max(w/820,h/700,Math.min(w/(narrow?512:735),h/(narrow?487:645)));
 scale=base*z;
 const mx=w/(2*scale),my=h/(2*scale);
 cx=Math.max(mx,Math.min(820-mx,cx));cy=Math.max(my,Math.min(700-my,cy));
 $('atlas').style.transform='translate('+(w/2-cx*scale)+'px,'+(h/2-cy*scale)+'px) scale('+scale+')';
 $('atlas').style.setProperty('--inv',Math.min(1.25,Math.max(.7,1/scale)));
}
function zoom(k,x,y){
 const m=$('pan').getBoundingClientRect();
 const dx=(x==null?0:x-m.left-m.width/2),dy=(y==null?0:y-m.top-m.height/2);
 const prev=scale;
 z=Math.max(1,Math.min(2.6,k));cx+=dx*(1/prev-1/(z*base));cy+=dy*(1/prev-1/(z*base));position()
}
function center(i){[cx,cy]=GEO[i].xy;position()}
const pan=$('pan'),fingers=new Map();
let moved=false,start=null;
function spans(){let [a,b]=[...fingers.values()];return b?Math.hypot(a[0]-b[0],a[1]-b[1]):0}
pan.onpointerdown=e=>{
 if(e.button!==0)return;
 fingers.set(e.pointerId,[e.clientX,e.clientY]);if(fingers.size===1){start=[e.clientX,e.clientY];moved=false}
 if(fingers.size>1)moved=true;
 pan.classList.add('drag')
};
pan.onpointermove=e=>{
 const last=fingers.get(e.pointerId);if(!last)return;
 const len=spans();
 if(!moved&&Math.hypot(e.clientX-start[0],e.clientY-start[1])<5)return;
 if(!pan.hasPointerCapture(e.pointerId))pan.setPointerCapture(e.pointerId);
 moved=true;fingers.set(e.pointerId,[e.clientX,e.clientY]);
 if(len&&fingers.size===2)zoom(z*spans()/len);
 else if(fingers.size===1){cx-=(e.clientX-last[0])/scale;cy-=(e.clientY-last[1])/scale;position()}
};
function endPointer(e){fingers.delete(e.pointerId);if(!fingers.size)pan.classList.remove('drag')}
window.addEventListener('pointerup',endPointer);window.addEventListener('pointercancel',endPointer);
pan.addEventListener('wheel',e=>{e.preventDefault();zoom(z*(e.deltaY<0?1.15:1/1.15),e.clientX,e.clientY)},{passive:false});
if(window.ResizeObserver)new ResizeObserver(position).observe(pan);
window.addEventListener('resize',position);

const bridge=WorldBridge.connect();
if(!bridge)return;
const {r,mode,page,pages,c,me,has}=bridge.data;
const myIndex=c?r.findIndex(a=>a[0]===c.id):-1;
const president=c?.role==='president';
const canBuild=president||['minister','mayor'].includes(c?.role);
const stage=['','Деревня','Посёлок','Город','Большой город','Мегаполис'];
const modes={peace:'Песочница',pvp:'PvP'};
const role={president:'Президент',mayor:'Мэр',minister:'Министр развития',finance:'Министр финансов',resident:'Житель'};
const meters={power:'Энергия',water:'Вода',eco:'Экология',crime:'Преступность',happy:'Счастье',npc:'Жители'};
const boosts=['Счастье +1','Экология +2','Энергия +3','Преступность −1','Вода +3'];
const projects=[
 ['leaf','Сквер',12000,'Экология +6',80,'mint'],['book','Школа',24000,'Счастье +3',140,'sky'],
 ['energy','Подстанция',18000,'Энергия +8',100,'gold'],['medical','Больница',32000,'Счастье +5',170,''],
 ['home','Жилой квартал',26000,'Жители +120',160,'sky'],['water','Водозабор',15000,'Вода +4',90,'sky']
];
if(Number.isInteger(bridge.data.discount))projects[bridge.data.discount][2]*=0.8;
const jobs=[
 ['energy','Энергетик',3200,'Показания трёх датчиков 220, 0 и 220 В. На какой линии нет питания?',['Первая','Вторая','Третья'],'gold'],
 ['leaf','Эколог',2800,'Что улучшит качество воздуха в жилом районе?',['Сквер','Парковка','Склад'],'mint'],
 ['build','Архитектор',3600,'В квартале 3 дома по 4 подъезда. Сколько входов отметить на плане?',['7','9','12'],'sky']
];
const persons=['Мира','Лев','Соня','Ян'];
let index=myIndex>=0?myIndex:0,tab=0,resource=false,editing=0,units=[2,2,2];
const head=(name,capital,badge,right='')=>row('<div class="pair">'+flag(badge)+'<div><h1 class="cname">'+esc(name)+'</h1><div class="sub">Столица · '+esc(capital)+'</div></div></div>',right,'head');
const cost=v=>fmt(v)+' крон';
const delta=v=>(v>0?'+':'')+v;
const time=sec=>sec>=60?Math.floor(sec/60)+' мин'+(sec%60?' '+sec%60+' с':''):sec+' с';
const stat=(key,title,value)=>'<div><small>'+ic(key)+title+'</small><b>'+value+'</b></div>';
const makePanel=(view,title)=>offer(title,'Бот пришлёт актуальные данные в личку.','panel',{view},'Открыть в боте');
let request;
function offer(title,details,op,args={},caption='Продолжить в боте'){
 request={op,args};
 const message=op==='page'||op==='panel'?'Карта закроется.':'Карта закроется. Бот проверит действие. Если нужно подтверждение, оно появится в личке.';
 popup(title,'<p>'+details+'</p>'+note(message)+btn('send',caption+ic('plane'))+btn('close','Назад к карте','secondary'));
}
function transmit(){
 if(!request)return;
 const q=request;
 request=null;
 try{
  if(!bridge.send(q.op,q.args))return;
  $('hint').querySelector('p').textContent='Запрос отправлен. Вернись в бот за результатом и новой картой.';
 }catch{
  $('hint').querySelector('p').textContent='Telegram не принял запрос. Открой новую карту через «страна» в группе и проверь состояние в боте.';
 }
 closepop(); $('app').hidden=true; $('hint').hidden=false;
}
function changePage(m,p){
 if(m===mode&&p===page)return;
 offer('Перейти на другую карту',modes[m]+' · страница '+(p+1)+'. Бот пришлёт новую кнопку в личку.','page',{mode:m,page:p},'Запросить карту');
}
function markers(){
 $('shapes').innerHTML=GEO.map((g,i)=>'<path class="'+(index===i?'selected':'')+'" data-do="pick" data-n="'+i+'" d="'+g.d+'"/>').join('');
 for(const [a,b] of bridge.data.routes||[]){
  const [x,y]=GEO[r.findIndex(v=>v[0]===a)].xy,[u,v]=GEO[r.findIndex(v=>v[0]===b)].xy;
  const path='M'+x+' '+y+' L'+u+' '+v;
  $('shapes').insertAdjacentHTML('beforeend','<g style="pointer-events:none"><path d="'+path+'" style="stroke:#232033;stroke-width:6;fill:none"/><path d="'+path+'" style="stroke:#ffdd97;stroke-width:3;stroke-dasharray:3 4;fill:none"/></g>');
 }
 $('cities').innerHTML=GEO.map(({xy:[x,y]},i)=>{
  const region=r[i];
  let title='Свободно',symbol='<span class="wild">'+ic('plus')+'</span>';
  if(region){
   title=esc(region[1]);
   const id=region[8];
   symbol=resource?'<span class="rsrc">'+ic(goodsIcon[id])+goods[id]+'</span>':castle(region[3]);
  }
  return '<button aria-label="'+title+'" data-do="pick" data-n="'+i+'" class="marker '+(i===index?'sel':'')+'" style="left:'+x+'px;top:'+y+'px">'+symbol+(!resource||!region?'<span class="nm">'+title+'</span>':'')+'</button>';
 }).join('');
 document.querySelectorAll('[data-do=mode]').forEach((el,i)=>el.setAttribute('aria-pressed',String((i?'pvp':'peace')===mode)));
 document.querySelector('.layers').setAttribute('aria-pressed',String(resource));
}
function country(){
 const entry=r[index];
 let content='';
 if(!entry){
  content=caption('Свободная территория',modes[mode]+' · '+r.length+' из 5 стран на карте');
  if(has)content+=note('Ты уже основал страну в этом чате.')+btn('tab','Открыть свою страну','primary',3);
  else content+=note('При создании бот назначит следующую свободную территорию по порядку.')+btn('create',ic('flag')+'Основать страну · 5 000 славКоинов');
 }else{
  const [,name,capital,f,,npc,people,happiness,res,,,prestige]=entry;
  const mine=index===myIndex;
  const right=mine?tag('Моя страна','ok'):tag(mode==='pvp'?'Престиж '+prestige:goods[res]);
  content=head(name,capital,f,right)+'<div class="stat">'+stat('users','Население',fmt(npc+people))+stat('id','Игроки',fmt(people))+stat('smile','Счастье',happiness+'%')+'</div>';
  if(mine)content+=btn('tab','Открыть столицу '+ic('arrow'),'primary',1);
  else if(c)content+=btn('visit',ic('gov')+'О стране и дипломатия');
  else content+='<div class="actionpair">'+btn('visit','Посмотреть')+btn('create','Основать свою','secondary')+'</div>';
 }
 if(pages>1)content+=row(page>0?btn('prev','‹ Назад','inline'):'<span></span>',tag((page+1)+' / '+pages),page+1<pages?btn('nextpage','Дальше ›','inline'):'<span></span>');
 return content;
}
function visit(){
 const [id,name,capital,f,l,npc,people,happiness,res,cash,rel,prestige]=r[index];
 let s=head(name,capital,f)+info('Стадия города',stage[l])+info('Жители',fmt(npc)+' NPC · '+fmt(people)+' игр.')+
  info('Казна',cost(cash))+info('Ресурс',goods[res])+
  (mode==='pvp'?info('Престиж',prestige):'');
 if(!c)s+=btn('join','Стать гражданином');
 else if(index!==myIndex){
  const closed=rel&18;
  if(closed)s+=note((rel&2?'Ваша страна закрыла границу. ':'')+(rel&16?'Соседи закрыли границу.':''));
  if(!president&&!closed)s+=btn('migrate','Переехать');
  if(c.mode!==mode)s+=note('Дипломатия доступна в одном режиме.');
  else if(president){
   if(!closed){
    if(rel&1){
     s+=tag('В союзе','ok')+info('Эффект импорта',boosts[res]);
     if(myIndex>=0&&r[myIndex][8]===res)s+=note('Для обмена нужен другой ресурс.');
     else s+=btn('trade',rel&8?'Принять обмен':'Предложить обмен');
    }else s+=btn('ally',rel&4?'Принять союз':'Предложить союз');
   }
   s+=btn('border',rel&2?'Открыть границу':'Закрыть границу','secondary');
   if(mode==='pvp'&&!(rel&1))s+=btn('raid',ic('swords')+'Поход за флагом','primary danger');
  }else if(rel&1)s+=tag('Союзник','ok');
 }
 popup('На карте',s);
}
const symbolList=()=>'<div class="pillrow flagset">'+colors.map((_,i)=>'<button data-do="pickflag" data-n="'+i+'" aria-label="Флаг '+(i+1)+'" aria-pressed="'+(editing===i)+'">'+flag(i)+'</button>').join('')+'</div>';
function creation(){
 if(has)return;
 editing=0;
 popup('Новая страна',tag(modes[mode])+'<label>Название страны<input id="name" maxlength="20" autocomplete="off"></label><label>Столица<input id="capital" maxlength="20" autocomplete="off"></label><h3>Флаг и герб</h3>'+symbolList()+
  note('Одна страна в этом чате. Стоимость основания 5 000 славКоинов. Город использует кроны. Их нельзя обменять на славКоины или подарки.')+
  '<p id="error" role="alert" hidden></p>'+btn('preview','Проверить данные'));
}
function preview(){
 const name=$('name').value.trim().normalize('NFC'),capital=$('capital').value.trim().normalize('NFC');
 if(!WorldBridge.validName(name)||!WorldBridge.validName(capital)){
  $('error').hidden=false;
  $('error').textContent='Нужно от 2 до 20 символов. Начни с буквы. Можно добавить цифры, пробелы и дефисы между словами.';
  return;
 }
 offer('Основать страну',head(name,capital,editing)+info('Режим',modes[mode])+info('Стоимость','5 000 славКоинов')+
  (c?note('Ты сменишь гражданство.'):'')+'<p>Итоговую стоимость и баланс проверит бот.</p>','create',{name,capital,flag:editing,mode});
}

function districts(){
 const image='<img class="district" src="world/district.png" alt="Районы столицы">';
 const layers=c.built.map(i=>'<img class="built" alt="" src="world/slot-'+i+'.png">').join('');
 const lots=slots.map(([x,y],i)=>{
  const built=c.built.includes(i),pending=c.p?.[0]===i;
  return '<button class="lot '+(built?'complete':pending?'pending':'')+'" aria-label="'+esc(projects[i][1])+'" data-do="build" data-n="'+i+
   '" style="left:'+100*x/480+'%;top:'+100*y/288+'%">'+(built?'':ic(pending?'clock':'plus'))+'</button>';
 }).join('');
 return '<div class="districts">'+image+layers+lots+'</div>';
}
function pending(){
 if(!c.p)return '';
 const remaining=c.p[1]-Math.floor(Date.now()/1000);
 return remaining>0?'Осталось '+time(remaining):'Проверь завершение в боте';
}
function city(){
 const indicators=[['power','energy'],['water','water'],['eco','leaf'],['happy','smile'],['crime','shield']];
 const st=chapters[c.s];
 let s=row(caption(esc(c.capital),stage[c.stage]+' · '+esc(c.name)),tag(c.built.length+' / 6 зданий'))+
  districts()+row(caption(cost(c.cash),'В казне'),btn('stages','Стадии роста '+ic('right'),'inline'));
 if(c.p)s+=item('clock',projects[c.p[0]][1],'<span data-timer>'+pending()+'</span>','build',c.p[0],'gold');
 if(c.issue)s+=item('energy',meters[c.issue]+' · перебой','Городским службам нужна помощь','repair',0,'gold');
 s+=item('news','Письмо жителей · '+(c.s+1)+' / '+chapters.length,esc(st[2]),'story',0,'mint')+
  '<h3>Как живёт город</h3><div class="indicators">'+indicators.map(([stat,k])=>
   row('<span class="iconline">'+ic(k)+meters[stat]+'</span>','<b>'+c[stat]+'%</b>','barrow')+
   meter(c[stat],stat==='crime'?'var(--red)':'var(--green)')).join('')+'</div>';
 return s+item('home','Мой участок','Купить дом и выбрать место','plot',0,'mint')+'<h3>Площадки</h3><div>'+projects.map(([icn,title,price,eff,sec,col],i)=>
  item(icn,title,c.built.includes(i)?'Построено · '+eff:c.p?.[0]===i?'Строится':cost(price)+' · '+time(sec),'build',i,col)).join('')+'</div>';
}
function project(i){
 const [k,title,price,eff,sec,col]=projects[i];
 const built=c.built.includes(i);
 let s=item(k,title,eff,'',0,col)+info('Казна',cost(c.cash));
 if(built)s+=tag('Уже построено','ok');
 else if(c.p?.[0]===i)s+=note('<span data-timer>'+pending()+'</span>')+btn('refresh','Обновить в боте');
 else{
  s+=info('Цена',cost(price))+info('Срок',time(sec));
  if(!canBuild)s+=note('Начать строительство могут президент, мэр и министр развития.');
  else if(c.p)s+=note('Сначала дождись завершения текущего проекта.');
  else if(c.cash<price)s+=note('Не хватает '+cost(price-c.cash)+'.');
  else s+=btn('start','Начать строительство','primary',i);
 }
 popup('Районы',s);
}
const houses=[['Дача',3500],['Шале',6500],['Таунхаус',9800],['Вилла',16000],['Яблоневый сад',1200],['Пруд',1800],['Беседка',2400],['Теплица',2900]];
const lots=bridge.data.plot||Array(8).fill(-1);
let chosen=-1;
function yard(pick=-1){
 chosen=pick;
 const owned=pick>=0&&lots[pick]>=0;
 const tile=i=>'background-position:'+((i+1)*12.5)+'% 0';
 let s=info('Личный счёт',cost(me.cash))+'<div class="plots">';
 for(let n=1;n<=6;n++){
  const i=lots.indexOf(n), disabled=pick<0?i<0:lots[pick]===n||(!owned&&i>=0);
  s+='<button class="plotTile" style="'+tile(i)+'" '+(disabled?'disabled':'')+' data-do="'+(pick<0?'selectLot':'putLot')+'" data-n="'+(pick<0?i:n)+'" aria-label="Место '+n+' · '+(i<0?'Свободно':houses[i][0])+'"><span>'+n+'</span></button>';
 }
 s+='</div>';
 if(pick<0){
  s+='<p>Выбери объект, затем нажми на место. Для переноса нажми на постройку.</p><div class="lotList">';
  houses.forEach(([name,price],i)=>{
   const desc=lots[i]<0?cost(price):lots[i]?'Место №'+lots[i]:'На складе';
   s+=btn('selectLot','<span class="lotPic" style="'+tile(i)+'"></span><b>'+name+'</b><small>'+desc+'</small>','lotChoice',i);
  });
  s+='</div>';
 }else{
  s+=note(owned?'Нажми на новое место. Если оно занято, объекты поменяются местами.':
   cost(houses[pick][1])+' · '+(me.cash<houses[pick][1]?'Не хватает крон. Пройди смену в городе.':lots.filter(x=>x>0).length===6?'Убери любой объект на склад.':'Выбери свободное место на участке.'));
  if(lots[pick]>0)s+=btn('putLot','Убрать на склад','secondary',0);
  s+=btn('plot','К участку');
 }
 popup(pick<0?'Мой участок':houses[pick][0],s);
 $('modal').scrollTop=0;
}
function placeLot(slot){
 if(chosen<0)return;
 const [name,price]=houses[chosen],buy=lots[chosen]<0,other=lots.indexOf(slot);
 if(buy&&me.cash<price)return popup(name,note('Не хватает крон.')+btn('plot','К участку'));
 const desc=(!slot?'На склад':'Место №'+slot)+(buy?' · '+cost(price):' · бесплатно')+
 (slot&&other>=0?' · '+houses[other][0]+(lots[chosen]?' перейдёт на место №'+lots[chosen]:' отправится на склад'):'');
 offer(name,desc,'place',{item:chosen,slot});
}
function work(){
 const stock='<section class="bill"><small>Мои кроны</small><b>'+fmt(me.cash)+'</b><small>Налог '+c.tax+'% · смены до 00:00 МСК</small></section>';
 return stock+'<h3>Смены в городе</h3><div>'+jobs.map(([k,t,wage,,,color],i)=>
  item(k,t,me.done.includes(i)?'Смена завершена':cost(wage)+' до налога','job',i,color)).join('')+'</div>'+
  '<h3>Жизнь в столице</h3><div>'+
  item('home','Мой участок','Дома, сад и склад','plot',0,'mint')+
  item('home','Моя квартира',me.furnished?'Мебель установлена':'Обустроить за 2 500 крон',me.furnished?'':'house',0,'sky')+
  item('money','Взнос в казну',me.sent?'Сегодня уже внесён':'1 000 крон раз в день',me.sent?'':'contribute',0,'mint')+'</div>'+
  note('Кроны действуют только в мире стран. На них нельзя купить подарки или получить славКоины.');
}
function job(i){
 const [k,title,wage,q,answers]=jobs[i];
 if(me.done.includes(i))return popup(title,note('Смена завершена. Приходи после полуночи по Москве.'));
 const fee=Math.floor(wage*c.tax/100);
 popup(title,info('После налога',cost(wage-fee))+info('В казну',cost(fee))+'<p>'+q+'</p><div>'+
  answers.map((s,n)=>btn('answer',s,'secondary',3*i+n)).join('')+'</div>');
}
function letter(){
 const [author,building,title,text,...choices]=chapters[c.s];
 const ready=c.log.length===c.s;
 const allowed=president||c.role==='mayor';
 let s='<div class="pair"><img class="portrait" src="world/person-'+author+'.png" alt="">'+
  caption(esc(title),persons[author]+' · '+(c.s+1)+' / '+chapters.length)+'</div><p>'+esc(text)+'</p>';
 if(ready){
  s+=note(c.built.includes(building)?'Проект «'+projects[building][1]+'» уже построен. Оба варианта бесплатны.':'Построй «'+projects[building][1]+'», чтобы сэкономить на решении.');
  s+=choices.map(([label,,price,key,effect],i)=>{
   const amount=c.built.includes(building)?0:price;
   const details=meters[key]+' '+delta(effect)+' · '+(amount?cost(amount):'Бесплатно');
   return item(i?'star':'flag',esc(label),details+(amount>c.cash?' · Не хватает крон':''),allowed&&amount<=c.cash?'choose':'',i,i?'mint':'sky');
  }).join('');
  if(!allowed)s+=note('Решение принимают президент и мэр.');
 }else{
  s+=note(esc(choices[c.log[c.s]][1])+'.');
  if(c.log.length===chapters.length)s+=tag('Получен значок «Ночь фонарей»','ok');
  else s+=note('Новое письмо доступно после полуночи по Москве.')+(allowed?btn('next','Запросить следующее письмо'):'');
 }
 popup('Письмо жителей',s);
}
function government(){
 let s=head(c.name,c.capital,c.flag)+tag(role[c.role],'ok')+
  '<div>'+item('news','Письма жителей',chapters[c.s][2],'story',0,'gold')+
  item('city','Вокзал','Поезда между союзными столицами','rail')+
  item('star','Выставки и открытки','Собрать коллекцию городов','expo',0,'gold')+
  item('vote','Проекты жителей','Выбор следующей стройки','projects',0,'mint')+
  item('vote','Правительство','Бюллетень, назначения и выборы','government',0,'sky')+
  item('money','Налог на зарплату',c.tax+'%',president||c.role==='finance'?'tax':'',0,'mint')+
  item('flag','Флаг и герб',president?'Выбрать символ страны':'Символ страны',president?'identity':'')+
  item('map','Соседние страны','Выбери страну на карте','tab',0,'sky')+
  (president&&c.mode==='pvp'?item('shield','Оборона','Расставить 6 отрядов','defend'):'')+'</div>';
 if(!has&&!president)s+=btn('create','Основать страну · '+modes[mode],'secondary');
 return s+btn('rank','Рейтинг стран','secondary')+btn('news','Газета','secondary');
}
function squads(raid){
 const labels=['Левый фланг','Центр','Правый фланг'];
 let s=note(raid?'Победи на двух направлениях, чтобы получить очко престижа. Между походами 6 часов.':'Соседи не видят твою расстановку. Выбери новую защиту по трём направлениям.');
 s+=labels.map((v,i)=>row('<b>'+v+'</b>', '<div class="pair">'+btn('less',ic('minus'),'round',i)+'<b>'+units[i]+'</b>'+btn('more',ic('plus'),'round',i)+'</div>')).join('');
 const left=6-units.reduce((a,b)=>a+b,0);
 s+=info('Свободно отрядов',left);
 if(!left)s+=btn(raid?'attack':'protect',raid?'В поход за флагом':'Сохранить оборону');
 popup(raid?'Поход · '+esc(r[index][1]):'Оборона',s);
 document.querySelectorAll('#popup [data-do=more]').forEach(x=>{x.disabled=!left;});
 document.querySelectorAll('#popup [data-do=less]').forEach(x=>{x.disabled=!units[+x.dataset.n];});
}
function redraw(){
 const locked=!c&&tab!==0;
 const content=locked?caption('Получи гражданство','Вступи в страну на карте или создай свою.')+btn('tab','Открыть карту','primary',0)+btn('create','Основать страну','secondary'):[country,city,work,government][tab]();
 document.querySelector('main').classList.toggle('atmap',!tab);
 $('pages').innerHTML='<div class="page '+(tab?'':'country')+'">'+content+'</div>';
 $('menu').innerHTML=tabs.map(([key,title],n)=>btn('tab',ic(key)+title,tab===n?'active':'',n)).join('');
 $('pages').scrollTop=0;
 markers();position();
}

let raid=false;
document.addEventListener('click',event=>{
 const target=event.target.closest('[data-do]');
 if(!target||target.disabled||($('modal').open&&!$('modal').contains(target)))return;
 if(moved&&pan.contains(target)&&event.detail)return;
 const op=target.dataset.do,n=Number(target.dataset.n||0);
 const selected=r[index], id=selected?.[0], place=selected?esc(selected[1]):'';
 switch(op){
 case 'close':closepop();break;
 case 'send':transmit();break;
 case 'tab':tab=n;redraw();break;
 case 'mode':changePage(n?'pvp':'peace',0);break;
 case 'prev':changePage(mode,page-1);break;
 case 'nextpage':changePage(mode,page+1);break;
 case 'pick':index=n;tab=0;redraw();break;
 case 'plus':zoom(z*1.25);break;
 case 'minus':zoom(z/1.25);break;
 case 'layers':resource=!resource;markers();break;
 case 'locate':
  if(myIndex<0&&c){makePanel('main','Моя страна');break;}
  if(myIndex>=0)index=myIndex;
  z=1;cx=410;cy=347;tab=0;redraw();break;
 case 'visit':visit();break;
 case 'join':offer('Стать гражданином',place+' · '+modes[mode]+'. Доступны городские смены и жильё.',op,{id});break;
 case 'migrate':offer('Сменить страну',place+' станет твоей новой страной. Прежняя должность не сохранится.',op,{id});break;
 case 'ally':offer('Союз · '+place,selected[10]&4?'Принять предложение соседей?':'Соседи смогут принять предложение в течение суток.',op,{id});break;
 case 'trade':offer('Обмен · '+place,'Импорт · '+goods[selected[8]]+'. '+boosts[selected[8]]+'. После обмена следующая партия будет готова через 6 часов.',op,{id});break;
 case 'border':offer('Граница · '+place,selected[10]&2?'Открыть границу со своей стороны?':'Закрытие отменит союз и заявки. Переезд и обмен будут приостановлены.',op,{id});break;
 case 'defend':case 'raid':raid=op==='raid';units=[2,2,2];squads(raid);break;
 case 'less':case 'more':
  if(op==='less'&&units[n]>0)units[n]--;
  if(op==='more'&&units.reduce((a,b)=>a+b,0)<6)units[n]++;
  squads(raid);break;
 case 'attack':case 'protect':
  offer(raid?'Поход · '+place:'Новая оборона','Слева направо · '+units.join(' / '),raid?'raid':'defend',raid?{id,units}:{units});break;
 case 'create':creation();break;
 case 'preview':preview();break;
 case 'identity':editing=c.flag;popup('Флаг и герб',symbolList()+btn('flag','Применить'));break;
 case 'pickflag':
  editing=n;
  document.querySelectorAll('.flagset button').forEach((el,i)=>el.setAttribute('aria-pressed',String(n===i)));break;
 case 'flag':offer('Новая символика',head(c.name,c.capital,editing),op,{value:editing});break;
 case 'government':popup('Правительство',
  (president?btn('election','Объявить выборы'):btn('candidate','Выдвинуть кандидатуру'))+
  item('vote','Бюллетень и должности','Посмотреть текущие выборы в боте','ballot'));
  break;
 case 'candidate':offer('Выдвинуть кандидатуру','Бот проверит, идут ли сейчас выборы.',op);break;
 case 'election':offer('Выборы президента','Жители смогут выдвигать кандидатов и голосовать в течение суток.',op);break;
 case 'ballot':makePanel('government','Правительство');break;
 case 'tax':popup('Налог на новые смены',info('Сейчас',c.tax+'%')+[0,5,10].map(v=>btn('setTax',v+'%',c.tax===v?'primary':'secondary',v)).join(''));break;
 case 'setTax':offer('Налог · '+n+'%','Новая ставка действует на следующие смены.','tax',{value:n});break;
 case 'rail':case 'expo':case 'projects':makePanel(op,({rail:'Вокзал',expo:'Выставки',projects:'Проекты жителей'})[op]);break;
 case 'news':makePanel('news','Газета');break;
 case 'rank':makePanel('rank','Рейтинг стран');break;
 case 'chat':makePanel('main','Меню страны');break;
 case 'refresh':makePanel('city','Состояние стройки');break;
 case 'stages':popup('Рост столицы',stage.slice(1).map((name,i)=>item(i<c.stage?'done':'city',name,
  ['Основание','1 здание','3 здания','5 зданий','6 зданий'][i]+(i+1===c.stage?' · сейчас':''),'',0,i<c.stage?'mint':'')).join(''));break;
 case 'build':project(n);break;
 case 'start':offer(projects[n][1],'Из казны · '+cost(projects[n][2])+'. Срок · '+time(projects[n][4])+'.','build',{id:n});break;
 case 'repair':offer('Помочь городу',meters[c.issue]+' · устранить перебой и улучшить показатель до двух пунктов.',op);break;
 case 'plot':yard();break;
 case 'selectLot':yard(n);break;
 case 'putLot':placeLot(n);break;
 case 'job':job(n);break;
 case 'answer':{
  const i=Math.floor(n/3),answer=n%3;
  offer(jobs[i][1],'Твой ответ · '+jobs[i][4][answer]+'. Бот проверит решение.','work',{id:i,answer});break;}
 case 'contribute':case 'house':{
  const give=op==='contribute',price=give?1000:2500,title=give?'Взнос в казну':'Мебель в квартиру';
  if(me.cash<price)popup(title,note('Не хватает '+cost(price-me.cash)+'. Пройди городскую смену.'));
  else offer(title,info('С личного счёта',cost(price))+info('Останется',cost(me.cash-price)),op);
  break;}
 case 'story':letter();break;
 case 'choose':{
  const entry=chapters[c.s],choice=entry[4+n],price=c.built.includes(entry[1])?0:choice[2];
  offer('Решение жителей',esc(choice[0])+info('Из казны',cost(price)),op,{step:c.s,choice:n});break;}
 case 'next':offer('Следующее письмо','Если с момента решения уже наступил новый день по Москве, бот откроет письмо.',op,{step:c.s});break;
 case 'about':popup('Clavabit World',note('У каждого чата свой мир. Здесь показаны данные на момент открытия карты.')+
  '<p>Перетаскивай карту и меняй масштаб двумя пальцами. Нажми на страну, чтобы увидеть столицу и условия вступления.</p>'+
  '<p>Одна команда за запуск. После отправки бот проверит действие и при необходимости запросит подтверждение. Кнопка карты действует до 15 минут.</p>');break;
 }
});
$('hint').hidden=true;
$('app').hidden=false;
redraw();
if(c?.p)setInterval(()=>document.querySelectorAll('[data-timer]').forEach(x=>{x.textContent=pending();}),1000);
})();

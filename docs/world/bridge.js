"use strict";
// This validates presentation data only. The bot authorizes and prices each intent.
const WorldBridge = (() => {
    const number = (v, min=0, max=Number.MAX_SAFE_INTEGER) =>
        Number.isSafeInteger(v) && v >= min && v <= max;
    const validName = x => typeof x === 'string' && x.length >= 2 && x.length <= 20 &&
        /^[a-zA-Zа-яА-ЯёЁ][a-zA-Zа-яА-ЯёЁ0-9]*(?:[ -][a-zA-Zа-яА-ЯёЁ0-9]+)*$/u.test(x);
    const mode = x => x === 'peace' || x === 'pvp';
    const obj = x => x !== null && typeof x === 'object' && !Array.isArray(x);
    const indices = (v,max) => Array.isArray(v) && new Set(v).size === v.length &&
        v.every(x => number(x,0,max));
    const yes = v => typeof v === 'boolean';
    function validRow(row) {
        if (!Array.isArray(row) || row.length !== 12) return false;
        const [id,name,capital,flag,stage,npc,people,happy,resource,cash,relation,prestige]=row;
        return number(id,1) && validName(name) && validName(capital) && number(flag,0,4)
            && number(stage,1,5) && number(npc) && number(people) && number(npc+people)
            && number(happy,0,100) && number(resource,0,4) && number(cash)
            && number(relation,0,31) && number(prestige);
    }
    function validPlayer(c,m) {
        if (c === undefined && m === undefined) return true;
        return obj(c) && obj(m) && number(c.id,1) && validName(c.name) && validName(c.capital)
            && mode(c.mode) && number(c.cash) && indices(c.built,5) && number(c.flag,0,4)
            && number(c.stage,1,5) && [0,5,10].includes(c.tax)
            && [c.eco,c.power,c.happy,c.water,c.crime].every(v => number(v,0,100))
            && [null,'power','eco','water'].includes(c.issue)
            && ['president','mayor','minister','finance','resident'].includes(c.role)
            && (c.p === null || (Array.isArray(c.p) && c.p.length===2 &&
                number(c.p[0],0,5) && !c.built.includes(c.p[0]) && number(c.p[1],1)))
            && number(c.s,0,chapters.length-1) && Array.isArray(c.log)
            && [c.s,c.s+1].includes(c.log.length) && c.log.every(v => v===0 || v===1)
            && number(m.cash) && yes(m.furnished) && yes(m.sent) && indices(m.done,2);
    }
    function decode(search) {
        try {
            const values=new URLSearchParams(search).getAll("w"), raw=values[0];
            if (values.length!==1 || !/^[a-zA-Z0-9_-]{1,2000}$/.test(raw)) return null;
            const bytes=Uint8Array.from(atob(raw.replace(/-/g,'+').replace(/_/g,'/')), x=>x.charCodeAt(0));
            const d=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
            if (!obj(d) || typeof d.t!=='string' || !/^[a-zA-Z0-9_-]{14}$/.test(d.t) ||
                !yes(d.has) || !mode(d.mode) || !number(d.pages,1) || !number(d.page,0,d.pages-1) ||
                !Array.isArray(d.r) || d.r.length>5 || !d.r.every(validRow) ||
                !d.r.every((a,i)=>!i || a[0]>d.r[i-1][0]) || !validPlayer(d.c,d.me)) return null;
            if(d.plot!==undefined && (!Array.isArray(d.plot)||d.plot.length!==8||
                d.plot.some(x=>!number(x,-1,6))||!indices(d.plot.filter(x=>x>0),6)))return null;
            return d;
        } catch { return null; }
    }
    function connect() {
        const tg=window.Telegram?.WebApp;
        if (!tg || typeof tg.sendData!=='function') return null;
        tg.ready();
        tg.expand();
        const data=decode(location.search);
        if (!data || tg.platform==='unknown') return null;
        let sent=false;
        return {
            data,
            send(op,args) {
                if (sent) return false;
                const msg='cw1:'+JSON.stringify({t:data.t,op,args});
                if (msg.length>840) return false;
                sent=true;
                tg.sendData(msg);
                return true;
            }
        };
    }
    return {connect,validName,decode};
})();

"use strict";
/* Видеомонтажёр: режь ролик точно в ритм (канвас, ползунок едет по таймлайну) */
function cutter() {
  const SWEEPS = 6, BEATS = 4, SWEEP_SEC = 4, TOTAL = SWEEPS * SWEEP_SEC;
  arcade(TOTAL + 0.4, A => {
    const { ctx } = A;
    const beats = [];
    for (let s = 0; s < SWEEPS; s++) {
      const base = [0.16, 0.38, 0.6, 0.82].map(v => v + rnd(-0.03, 0.03));
      base.forEach((f, k) => beats.push({ t: s * SWEEP_SEC + f * SWEEP_SEC, f, sweep: s, res: null, flash: 0 }));
    }
    const PAL = [["#ff7ab8", "#7c5cff", "#22d3ee"], ["#ffb86b", "#ff4d9d", "#7c5cff"], ["#7cffc2", "#22d3ee", "#5a3cf2"], ["#ffd37a", "#ff7a59", "#e0449b"]];
    let pal = 0, combo = 0, best = 0, pts = 0, pops = [], extra = 0, shake = 0;
    const win = { perfect: 0.11, good: 0.24 };
    const tap = () => {
      const now = A.t || 0;
      let near = null, dd = 9;
      beats.forEach(b => { if (b.res === null) { const d = Math.abs(b.t - now); if (d < dd) { dd = d; near = b; } } });
      if (near && dd <= win.good) {
        near.res = dd <= win.perfect ? "perfect" : "good"; near.flash = 1;
        pts += near.res === "perfect" ? 1 : 0.6; combo++; best = Math.max(best, combo);
        if (near.res === "perfect") { pal = (pal + 1) % PAL.length; haptic("success"); fx("ok"); } else { haptic("success"); fx("tap"); }
        pops.push({ x: near.f, txt: near.res === "perfect" ? "PERFECT" : "GOOD", c: near.res === "perfect" ? "#7cffc2" : "#ffd37a", life: 1 });
      } else { extra += 0.25; combo = 0; shake = 1; haptic("error"); fx("bad"); pops.push({ x: ((now % SWEEP_SEC) / SWEEP_SEC), txt: "МИМО", c: "#ff5c7a", life: 1 }); }
    };
    const off = pointers(A.cv, () => tap());
    const score = () => clamp(Math.round((pts - extra) / beats.length * 100), 0, 100);
    const rr = (x, y, w, h, r) => { ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x, y, w, h, r) : ctx.rect(x, y, w, h); };
    return { off, score, step(dt, t) {
      A.t = t; const W = A.W, H = A.H;
      // мимо: бит проехал без реза
      beats.forEach(b => { if (b.res === null && t > b.t + win.good) { b.res = "miss"; combo = 0; pops.push({ x: b.f, txt: "МИМО", c: "#ff5c7a", life: 1 }); } if (b.flash > 0) b.flash -= dt * 3; });
      const sw = Math.floor(t / SWEEP_SEC), f = (t % SWEEP_SEC) / SWEEP_SEC;
      const P = PAL[pal];
      if (shake > 0) shake -= dt * 4;
      ctx.save(); if (shake > 0) ctx.translate(Math.sin(t * 90) * 4 * shake, 0);
      // превью-кадр
      const fx0 = 12, fy0 = 8, fw = W - 24, fh = Math.min(H * 0.38, 230);
      const g = ctx.createLinearGradient(fx0, fy0, fx0 + fw, fy0 + fh); g.addColorStop(0, P[0]); g.addColorStop(0.55, P[1]); g.addColorStop(1, P[2]);
      ctx.fillStyle = g; rr(fx0, fy0, fw, fh, 24); ctx.fill();
      ctx.save(); rr(fx0, fy0, fw, fh, 24); ctx.clip();
      const rg = ctx.createRadialGradient(fx0 + fw * 0.3, fy0 + fh * 0.2, 0, fx0 + fw * 0.3, fy0 + fh * 0.2, fw * 0.6); rg.addColorStop(0, "rgba(255,255,255,.45)"); rg.addColorStop(1, "rgba(255,255,255,0)"); ctx.fillStyle = rg; ctx.fillRect(fx0, fy0, fw, fh);
      const sx = fx0 + fw * (0.8 - 0.1 * f), sy = fy0 + fh * 0.32;
      const sg = ctx.createRadialGradient(sx, sy, 0, sx, sy, 60); sg.addColorStop(0, "#fff6c9"); sg.addColorStop(0.5, "#ffd37a"); sg.addColorStop(1, "rgba(255,150,100,0)"); ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(sx, sy, 60, 0, 7); ctx.fill();
      ctx.fillStyle = "rgba(30,20,90,.8)"; ctx.beginPath(); ctx.ellipse(fx0 + fw * 0.5, fy0 + fh + 30, fw * 0.75, 90, 0, 0, 7); ctx.fill();
      ctx.restore();
      const fr = Math.floor((t * 24) % 24), ss = Math.floor(t);
      ctx.fillStyle = "rgba(0,0,0,.5)"; rr(fx0 + 12, fy0 + fh - 36, 128, 26, 9); ctx.fill();
      ctx.fillStyle = "#fff"; ctx.font = "700 13px ui-monospace,monospace"; ctx.textBaseline = "middle"; ctx.textAlign = "left"; ctx.fillText("00:00:" + String(ss).padStart(2, "0") + ":" + String(fr).padStart(2, "0"), fx0 + 22, fy0 + fh - 23);
      // счёт
      ctx.textAlign = "left"; ctx.fillStyle = "#fff"; ctx.font = "900 42px Inter,system-ui"; ctx.textBaseline = "alphabetic";
      const cuts = beats.filter(b => b.res === "perfect" || b.res === "good").length;
      ctx.fillText(String(cuts), fx0 + 4, fy0 + fh + 52);
      ctx.font = "700 15px Inter,system-ui"; ctx.fillStyle = "rgba(255,255,255,.6)"; ctx.fillText("из " + beats.length + " резов", fx0 + 8 + ctx.measureText(String(cuts)).width + 34, fy0 + fh + 50);
      if (combo > 1) { ctx.textAlign = "right"; ctx.font = "900 20px Inter,system-ui"; ctx.fillStyle = "#ffd37a"; ctx.fillText("🔥 серия ×" + combo, W - 16, fy0 + fh + 48); }
      // таймлайн
      const ty = fy0 + fh + 70, th = Math.min(H * 0.34, 210), tx = 12, tw = W - 24;
      ctx.fillStyle = "rgba(16,13,31,.88)"; rr(tx, ty, tw, th, 24); ctx.fill(); ctx.strokeStyle = "rgba(255,255,255,.12)"; ctx.lineWidth = 1; ctx.stroke();
      ctx.save(); rr(tx, ty, tw, th, 24); ctx.clip();
      // клипы
      const cw = [0.22, 0.28, 0.24, 0.26];
      let cx = tx + 10; const clipTop = ty + 18, clipH = th * 0.34;
      cw.forEach((c, k) => { const w = (tw - 20) * c - 6; const gr = ctx.createLinearGradient(cx, 0, cx + w, 0); const q = PAL[(k + sw) % PAL.length]; gr.addColorStop(0, q[0]); gr.addColorStop(1, q[2]);
        ctx.fillStyle = gr; rr(cx, clipTop, w, clipH, 11); ctx.fill(); ctx.strokeStyle = "rgba(255,255,255,.55)"; ctx.lineWidth = 1.4; ctx.stroke(); cx += w + 6; });
      // звуковая волна
      const wy = ty + th * 0.74;
      for (let i = 0; i < 60; i++) { const x = tx + 14 + i * ((tw - 28) / 60); const h = (0.25 + 0.75 * Math.abs(Math.sin(i * 1.7 + sw * 2.3) * Math.cos(i * 0.6))) * th * 0.24;
        ctx.fillStyle = x < tx + 14 + f * (tw - 28) ? "#22d3ee" : "rgba(124,92,255,.8)"; rr(x, wy - h / 2, 3, h, 2); ctx.fill(); }
      // метки ритма текущего прохода
      beats.filter(b => b.sweep === sw || (b.sweep === sw + 1 && f > 0.85)).forEach(b => {
        const bx = tx + 14 + (b.sweep === sw ? b.f : -1) * (tw - 28); if (b.sweep !== sw) return;
        const near = clamp(1 - Math.abs(b.t - t) / 0.7, 0, 1);
        const col = b.res === "perfect" ? "#7cffc2" : b.res === "good" ? "#ffd37a" : b.res === "miss" ? "#ff5c7a" : "#fff";
        ctx.strokeStyle = col; ctx.globalAlpha = b.res ? 0.9 : 0.5; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(bx, ty + 10); ctx.lineTo(bx, ty + th - 10); ctx.stroke(); ctx.globalAlpha = 1;
        const r = 7 + near * 5 + Math.max(0, b.flash) * 8; ctx.fillStyle = col; ctx.shadowColor = col; ctx.shadowBlur = 12 + near * 14; ctx.beginPath(); ctx.arc(bx, clipTop + clipH + 12, r, 0, 7); ctx.fill(); ctx.shadowBlur = 0; });
      // ползунок
      const px = tx + 14 + f * (tw - 28);
      ctx.shadowColor = "#ff4d9d"; ctx.shadowBlur = 20; ctx.fillStyle = "#ff4d9d"; ctx.fillRect(px - 1.5, ty + 4, 3, th - 8);
      ctx.beginPath(); ctx.moveTo(px - 9, ty + 4); ctx.lineTo(px + 9, ty + 4); ctx.lineTo(px, ty + 17); ctx.fill(); ctx.shadowBlur = 0;
      ctx.restore();
      // всплывашки
      pops = pops.filter(p => p.life > 0);
      pops.forEach(p => { p.life -= dt * 1.6; ctx.globalAlpha = clamp(p.life, 0, 1); ctx.fillStyle = p.c; ctx.font = "900 20px Inter,system-ui"; ctx.textAlign = "center"; ctx.shadowColor = p.c; ctx.shadowBlur = 14;
        ctx.fillText(p.txt, tx + 14 + p.x * (tw - 28), ty - 8 - (1 - p.life) * 26); ctx.shadowBlur = 0; ctx.globalAlpha = 1; });
      // кнопка «РЕЗ»
      const bh = 70, by = H - bh - 8;
      const bg = ctx.createLinearGradient(tx, 0, tx + tw, 0); bg.addColorStop(0, "#ff4d9d"); bg.addColorStop(1, "#7c5cff");
      ctx.shadowColor = "rgba(255,77,157,.6)"; ctx.shadowBlur = 28; ctx.fillStyle = bg; rr(tx, by, tw, bh, 28); ctx.fill(); ctx.shadowBlur = 0;
      ctx.fillStyle = "rgba(255,255,255,.28)"; rr(tx + 3, by + 2, tw - 6, bh / 2 - 2, 25); ctx.fill();
      ctx.fillStyle = "#fff"; ctx.font = "900 22px Inter,system-ui"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText("✂  РЕЗ", W / 2, by + bh / 2 + 1);
      ctx.restore();
      pill.textContent = score();
    } };
  }, "Жми «РЕЗ», когда ползунок над меткой ритма");
}
Object.assign(JOBS, { cut: ["✂️ Видеомонтажёр", "Жми ✂ РЕЗ, когда розовый ползунок над меткой ритма", cutter] });

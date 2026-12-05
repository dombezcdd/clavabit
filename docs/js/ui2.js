"use strict";
/* Aurora Glass: цвета профессий, новый экран старта и итога смены (переопределяют runJob и finishGame из jobs.js) */
const ACCENTS = {
  kur: ["#ff9a3d", "#ff5d8f", "#7c5cff"], uby: ["#22d3ee", "#3cf0aa", "#5a3cf2"], pro: ["#3cf0aa", "#22d3ee", "#7c5cff"],
  off: ["#ff7a59", "#e0449b", "#ffb86b"], tax: ["#ffd24d", "#ff9a3d", "#7c5cff"], prg: ["#22d3ee", "#5a7cff", "#a855f7"],
  vra: ["#3cf0aa", "#22d3ee", "#5a7cff"], pil: ["#5b2fc9", "#e0549f", "#ffb176"], dir: ["#ffd24d", "#a855f7", "#5a3cf2"],
  ryb: ["#22d3ee", "#3a7bff", "#3cf0aa"], pov: ["#ff7a59", "#ffb86b", "#e0449b"], sva: ["#ff7a3d", "#ff4d6d", "#ffd24d"],
  mas: ["#3a7bff", "#22d3ee", "#7c5cff"], stu: ["#5ab8ff", "#a78bff", "#ff8fd0"], des: ["#ff6fa8", "#a855f7", "#22d3ee"],
  eng: ["#7c5cff", "#22d3ee", "#3cf0aa"], str: ["#a855f7", "#ff4d9d", "#22d3ee"], tes: ["#3cf0aa", "#22d3ee", "#a3e635"],
  bar: ["#c98a5a", "#ff9a3d", "#e0449b"], clb: ["#ff5c7a", "#e0449b", "#ffb86b"], cut: ["#ff4d9d", "#7c5cff", "#22d3ee"]
};
function setAccent(code) {
  const a = ACCENTS[code] || ["#6c4bff", "#22d3ee", "#e0449b"], r = document.documentElement.style;
  r.setProperty("--a1", a[0]); r.setProperty("--a2", a[1]); r.setProperty("--a3", a[2]);
}
const STAR = '<svg viewBox="0 0 24 24"><path fill="#ffc94d" d="M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.3 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z"/></svg>';
const STAR0 = '<svg viewBox="0 0 24 24"><path fill="rgba(255,255,255,.18)" d="M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.3 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z"/></svg>';

function runJob(code, isTraining) {
  if (isTraining) training = true;
  if (!JOBS[code]) code = pick(Object.keys(JOBS));
  curCode = code; setAccent(code);
  reset(); showBar(true); const j = JOBS[code];
  setTitle(j[0].split(" ").slice(1).join(" "), "");
  const ic = j[0].split(" ")[0], name = j[0].split(" ").slice(1).join(" ");
  const box = el("div", "center start");
  box.innerHTML = "<div class='tile'>" + ic + "</div><h1>" + name + "</h1><div class='sub'>" + j[1] + "</div>" +
    "<div class='chips'><span>⏱ короткая смена</span><span>🎯 очки 0–100</span></div>";
  const go = el("button", "btn", "Начать смену"); go.onclick = () => { reset(); j[2](finishGame); window.__started = true; };
  box.appendChild(go); stage.appendChild(box);
}

function finishGame(s) {
  if (finished) return; finished = true;
  s = clamp(Math.round(s), 0, 100); lastScore = s; setTime(0); pill.textContent = s;
  stage.innerHTML = ""; hint.textContent = ""; fx(s >= 50 ? "ok" : "bad");
  const n = s >= 80 ? 3 : s >= 50 ? 2 : s >= 20 ? 1 : 0;
  const msg = s >= 80 ? "Отличная работа!" : s >= 50 ? "Хорошая смена" : s >= 20 ? "Неплохо, можно лучше" : "Смена вышла тяжёлой";
  const note = s >= 80 ? "Начальство довольно." : s >= 50 ? "Так держать." : s >= 20 ? "Ещё немного практики." : "Попробуй ещё раз.";
  const name = JOBS[curCode] ? JOBS[curCode][0].split(" ").slice(1).join(" ") : "";
  const box = el("div", "center res");
  box.innerHTML = "<div class='eyebrow'>Смена завершена · " + name + "</div><div class='ring' id='ring'><b id='rv'>0</b><small>из 100</small></div>" +
    "<div class='stars'>" + [0, 1, 2].map(k => k < n ? STAR : STAR0).join("") + "</div><h2>" + msg + "</h2><div class='sub'>" + note + "</div>";
  if (!demo && !training) {
    const b = el("button", "btn", "💰 Забрать награду"); b.onclick = claim; box.appendChild(b);
    box.appendChild(el("div", "sub", "Откроется бот. Нажми «Старт», и результат засчитается."));
  } else {
    box.appendChild(el("div", "sub", "Это тренировка. Награду даёт смена, открытая из чата по кнопке под заданием."));
  }
  const again = el("button", "btn sec", "Ещё раз (тренировка)"); again.onclick = () => { training = true; runJob(curCode); }; box.appendChild(again);
  stage.appendChild(box);
  // плавный набор очков
  const ring = box.querySelector("#ring"), rv = box.querySelector("#rv"); let t0 = performance.now();
  (function anim(now) { const k = clamp((now - t0) / 900, 0, 1), e = 1 - Math.pow(1 - k, 3); const v = Math.round(s * e);
    rv.textContent = v; ring.style.setProperty("--p", v); if (k < 1) requestAnimationFrame(anim); })(t0);
  window.__result = s;
}

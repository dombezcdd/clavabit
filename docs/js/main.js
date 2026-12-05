"use strict";
/* Точка входа: смена профессии (ссылка из чата) или игровой хаб */
function hub() {
  reset(); setAccent(""); showBar(false); setBack(null);
  let nm = ""; try { nm = tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.first_name || ""; } catch (e) {}
  setTitle("Игры", nm ? "Привет, " + nm : "Выбирай и играй");
  pill.textContent = ""; pill.style.visibility = "hidden";
  const h = el("div", "hub");
  const sec = (t, link, fn) => { const d = el("div", "sec", "<span>" + t + "</span>"); if (link) { const b = el("button", "", link); b.onclick = fn; d.appendChild(b); } h.appendChild(d); };
  sec("Профессии", "все " + Object.keys(JOBS).length + " →", jobMenu);
  const car = el("div", "car");
  Object.keys(JOBS).forEach(k => {
    const j = JOBS[k], a = ACCENTS[k] || ["#6c4bff", "#22d3ee", "#e0449b"];
    const b = el("button", "jc", "<div class='ic'>" + j[0].split(" ")[0] + "</div><b>" + j[0].split(" ").slice(1).join(" ") + "</b><small>" + j[1] + "</small>");
    b.style.setProperty("--c1", a[0]); b.style.setProperty("--c2", a[2]);
    b.onclick = () => { pill.style.visibility = "visible"; setBack(hub); runJob(k, true); };
    car.appendChild(b);
  });
  h.appendChild(car);
  sec("Игры");
  const m = el("div", "menu"); m.style.height = "auto"; m.style.overflow = "visible";
  const add = (ic, title, sub, fn) => { const b = el("button", "card", "<div class='ic'>" + ic + "</div><div><b>" + title + "</b><span>" + sub + "</span></div>"); b.onclick = fn; m.appendChild(b); };
  add("🎩", "Монополия", "Против 1–3 ботов. С друзьями в чате: команда /monopoly", () => openGame(startMonopoly));
  add("🔢", "2048", "Двигай плитки и собери 2048", () => openGame(start2048));
  add("💣", "Сапёр", "Найди все мины на поле 9×9", () => openGame(startMines));
  add("🐍", "Змейка", "Свайпы по экрану, не врежься", () => openGame(startSnake));
  h.appendChild(m); stage.appendChild(h);
}
function openGame(fn) { pill.style.visibility = "visible"; pill.textContent = "0"; setBack(hub); fn(); }
function jobMenu() {
  reset(); setAccent(""); showBar(false); setBack(hub); setTitle("💼 Профессии", "Тренировка без награды");
  const m = el("div", "menu");
  Object.keys(JOBS).forEach(k => {
    const j = JOBS[k]; const b = el("button", "card", "<div class='ic'>" + j[0].split(" ")[0] + "</div><div><b>" + j[0].split(" ").slice(1).join(" ") + "</b><span>" + j[1] + "</span></div>");
    b.onclick = () => { pill.style.visibility = "visible"; setBack(jobMenu); runJob(k, true); };
    m.appendChild(b);
  });
  stage.appendChild(m);
}
if (sid === "hub" || (demo && q.get("hub") !== null)) hub();
else if (q.get("game")) { const g = { mono: startMonopoly, g2048: start2048, mines: startMines, snake: startSnake }[q.get("game")]; if (g) openGame(g); else hub(); }
else if (demo) hub();
else runJob(sid.slice(0, 3));

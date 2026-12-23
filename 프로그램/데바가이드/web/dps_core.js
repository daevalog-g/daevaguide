// 딜미터기 줄 그리기 — 데바가이드 탭(dps.js)과 게임 위 창(party.html)이 같이 씀. 직업 색·아이콘은 raid_core.js
const dSum = v => v >= 1e8 ? `${Math.floor(v / 1e8)}억 ${Math.floor(v % 1e8 / 1e4).toLocaleString()}만` : `${Math.round(v / 1e4).toLocaleString()}만`;      // 총 딜
const dAll = v => Math.round(v).toLocaleString();          // 1초당 딜은 어디서나 끝자리까지 (12-30: 탭만 "48.2만"이라 게임 위 창과 달랐음)
const dCp = v => v ? `<small class="pw" title="전투력">${Math.round(v / 1000).toLocaleString()}K</small>` : "";      // 전투력, 못 읽었으면 비움
const dTime = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const dWarn = r => r.bad ? `<div class="dwarn">${r.bad < 0 ? `딜이 ${-r.bad}%쯤 빠졌어요.` : `딜이 보스 체력보다 ${r.bad}%쯤 많게 읽혔어요.`} 순위는 믿지 마세요.</div>` : "";
// 명·치·강: 색 = 낮음 빨강, 충분·높음 초록. dMine = 숫자 칸 한 줄, c = [[이름, %, 등급]]
const dG = g => g === "낮음" ? "low" : g === "충분" || g === "높음" ? "high" : "";
const dMine = c => `<div class="dm" style="--n:${c.length}">${c.map(([n, v, g]) => `<p><i>${n}${g ? `<em class="g ${dG(g)}">${g}</em>` : ""}</i><b>${Math.round(v)}<small>%</small></b></p>`).join("")}</div>`;
const dPct = (r, x) => r.bad || x.pct == null ? "" : x.pct.toFixed(1) + "%";
const dName = (r, x) => {
  if (x.name) return x.name;
  if (!x.job) return "이름 모름";
  const L = r.rows.filter(y => !y.name && y.job === x.job);
  return x.job + (L.length > 1 ? " " + (x.no || L.indexOf(x) + 1) : "");
};
// 딜이 안 맞는 판은 순위·몫을 숨기고 숫자를 흐리게. tag = 줄 태그, at = 붙일 속성, cert = 인증한 이름들
function dLine(r, i, cert, tag = "div", at = "") {
  const x = r.rows[i], w = x.dmg / (r.rows[0].dmg || 1) * 100, c = (RICO[x.job] || ["", "#6b7380"])[1];
  return `<${tag} ${at} class="dl ${x.me ? "mi" : ""} ${x.name ? "" : "un"}" title="${x.job}"><s style="width:${w.toFixed(1)}%;background:${c}"></s><i>${r.bad ? "-" : i + 1}</i>${rIco(x)}<b>${esc(dName(r, x))}</b>${x.name && cert && cert.includes(x.name) ? `<u class="kf" title="한국어 인증"></u>` : ""}${dCp(x.cp)}<span>${r.bad ? "약 " : ""}${dAll(x.dps)}</span><em>${dPct(r, x)}</em></${tag}>`;
}

// fx = "움직임 효과" 스위치. 윈도우 애니메이션 설정은 안 봄. 끄면 숫자도 0.2초마다 바로 바뀜
function dRow(x, cert, nm) {
  const e = document.createElement("div"), name = esc(nm);
  e.className = "rl" + (x.me ? " mi" : "") + (x.name ? "" : " un"); e.title = x.job; e.style.setProperty("--c", (RICO[x.job] || ["", "#6b7380"])[1]);
  e.innerHTML = `<div class="pn"><s></s></div><i class="rk"> </i>${rIco(x)}<b>${name}</b>${cert ? `<u class="kf" title="한국어 인증"></u>` : ""}${dCp(x.cp)}<span> </span><em> </em><i class="fl"></i><i class="ht"></i>`;
  const q = s => e.querySelector(s);
  const bar = q("s"), num = q("span").firstChild;
  return {e, bar: {put: v => { bar.style.transform = `translateX(${v.toFixed(2)}%)`; }}, rank: q(".rk").firstChild, val: q("span"), num: {put: v => { num.nodeValue = (num.pre || "") + dAll(v); }}, txt: num, pct: q("em").firstChild, fl: q(".fl"), ht: q(".ht")};
}
// 값이 흐르게: t = {put}. 1초에 60번까지만 그리고, 바뀌는 게 없으면 멈춤
const D_RUN = new Set(), D_MS = 230;
let dRaf = 0, dLast = 0, dAsk = 0;
const dNext = () => { dAsk = performance.now(); return requestAnimationFrame(dTick); };
function dGlide(t, v, fx) {
  if (t.to === v && fx) return;
  if (t.cur === undefined || !fx || document.hidden) { t.cur = t.to = v; D_RUN.delete(t); t.put(v); return; }
  t.from = t.cur; t.to = v; t.t0 = performance.now(); D_RUN.add(t);
  if (!dRaf) dRaf = dNext();
  else if (performance.now() - dAsk > 300) { cancelAnimationFrame(dRaf); dTick(); }      // 창이 가려져 화면 갱신이 멈춘 동안에도 숫자가 옛 값에 머물지 않게
}
function dTick() {
  const now = performance.now();
  if (now - dLast >= 14) {
    dLast = now;
    for (const t of D_RUN) {
      const k = Math.min(1, (now - t.t0) / D_MS); t.cur = k < 1 ? t.from + (t.to - t.from) * k : t.to; t.put(t.cur);
      if (k === 1) D_RUN.delete(t);
    }
  }
  dRaf = D_RUN.size ? dNext() : 0;
}
// 효과는 1초에 30번쯤만 그림 (모니터 주사율대로 그리면 CPU 를 많이 씀). ez = 움직이는 느낌
const dGo = (e, k, ms, ez = "ease-out") => e.animate(k.map(x => ({easing: ez, ...x})), {duration: ms, easing: `steps(${Math.round(ms / 33)})`});
function dSync(el, r, cert, fx) {
  const M = el._m ||= new Map(), was = el._seq === r.seq, keep = new Set(), old = new Map(), set = (n, v) => { if (n.nodeValue !== v) n.nodeValue = v; };
  if (!was) { M.clear(); el.textContent = ""; }
  el._seq = r.seq; el.classList.toggle("fx", fx); el.classList.toggle("bad", !!r.bad);
  const key = x => x.id ?? "n" + (x.name || x.job), ids = r.rows.map(key).join(), moved = fx && was && ids !== el._ids;
  el._ids = ids;
  if (moved) for (const [k, o] of M) old.set(k, [o.e.offsetTop, o.i]);
  r.rows.forEach((x, i) => {
    let k = key(x); while (keep.has(k)) k += "_";
    const ok = !!x.name && cert.includes(x.name), nm = dName(r, x), sig = [nm, x.name, x.job, x.me, x.cp, ok].join("|"), had = M.get(k);
    let o = had;
    if (!o || o.sig !== sig) {
      o = {...dRow(x, ok, nm), sig, i, big: had ? had.big : x.big && x.big[0]};
      if (had) had.e.replaceWith(o.e);
      M.set(k, o);
    }
    if (el.children[i] !== o.e) el[el.moveBefore && o.e.isConnected ? "moveBefore" : "insertBefore"](o.e, el.children[i] || null);      // moveBefore = 옮겨도 막대 움직임이 안 끊김
    const w = x.dmg / (r.rows[0].dmg || 1) * 100 - 100;
    dGlide(o.bar, w, fx); o.txt.pre = r.bad ? "약 " : ""; dGlide(o.num, x.dps, fx);
    set(o.rank, r.bad ? "-" : String(i + 1)); set(o.pct, dPct(r, x));
    o.i = i; keep.add(k);
    if (x.big && x.big[0] !== o.big) {                // 큰 한 방: 패킷에서 읽은 진짜 한 대
      o.big = x.big[0];
      if (fx) {
        o.ht.textContent = "+" + (x.big[1] >= 1e5 ? Math.round(x.big[1] / 1e4).toLocaleString() + "만" : dAll(x.big[1]));
        dGo(o.fl, [{opacity: .55}, {opacity: 0}], 450);
        dGo(o.val, [{transform: "scale(1.3)"}, {transform: "none"}], 420, "cubic-bezier(.2,1.5,.4,1)");
        dGo(o.ht, [{opacity: 0, transform: "translateY(9px) scale(.7)"}, {opacity: 1, transform: "none", offset: .2}, {opacity: 1, transform: "none", offset: .7}, {opacity: 0, transform: "translateY(-9px)"}], 1100);
      }
    }
  });
  for (const [k, o] of M) if (!keep.has(k)) { o.e.remove(); M.delete(k); }
  if (moved) for (const [k, o] of M) {                // 순위가 바뀐 줄: 옛 자리에서 미끄러져 옴, 추월한 줄은 빛이 지나감
    const p = old.get(k); if (!p) continue;
    const dy = p[0] - o.e.offsetTop;
    if (dy) dGo(o.e, [{transform: `translateY(${dy}px)`}, {transform: "none"}], 380, "cubic-bezier(.2,.8,.2,1)");
    if (o.i < p[1] && !r.bad) dGo(o.fl, [{opacity: .75, transform: "skewX(-16deg) translateX(-100%)"}, {opacity: .4, transform: "skewX(-16deg) translateX(100%)"}], 520);
  }
}

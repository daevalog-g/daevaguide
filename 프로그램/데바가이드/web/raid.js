// 방장툴 화면 — 파티원 명단 + 성역 기믹 배정 (계산은 raid_core.js)
// 고르는 칸: 윈도우 기본 목록에는 그림을 못 넣어서 직접 만든 목록 (버튼 → #rd-menu)
function rSel(c, i, p) {
  return `<button class="rd-sel ${p ? "" : "none"}" data-c="${c.id}" data-i="${i}">${p ? rWho(p) : "<span>고르기</span>"}</button>`;
}
function rMenuClose() { const m = $("rd-menu"); if (m) m.remove(); }
function rMenu(b) {
  const m = document.createElement("div"), r = b.getBoundingClientRect();
  const now = rSlots(rCardOf(b.dataset.c))[b.dataset.i];
  m.id = "rd-menu";
  m.innerHTML = RD.list.map((p, k) => `<button data-k="${k}" class="${p === now ? "on" : ""}">${rWho(p)}</button>`).join("");
  document.body.append(m);
  const w = Math.max(r.width, 150), h = m.offsetHeight;
  m.style.width = w + "px";
  m.style.left = Math.max(4, Math.min(r.left, innerWidth - w - 4)) + "px";
  m.style.top = Math.max(4, r.bottom + 2 + h <= innerHeight ? r.bottom + 2 : r.top - 2 - h >= 4 ? r.top - 2 - h : innerHeight - h - 4) + "px";      // 아래가 좁으면 위로
  m.addEventListener("click", e => { const x = e.target.closest("button"); if (x) { rMenuClose(); rPick(b.dataset.c, +b.dataset.i, RD.list[x.dataset.k]); } });
}
function rPick(id, i, p) { rPickSet(id, i, p); rDraw(); rPush({card: id, pick: RD.pick[id]}); }
function rCard(c, src) {
  let b = "";
  if (c.kind === "pair") b = `<div class="rd-pairs">` + rPairs(c).map((r, i) =>
    `<div class="rd-pair"><span><b>${r.from}</b> → ${r.to}</span><div>${r.two.map(p =>
      `<button class="chip ${p === r.who ? "on" : ""}" data-c="${c.id}" data-i="${i}" data-n="${esc(p.name)}">${rWho(p)}</button>`).join("") || `<em>사람 없음</em>`}</div></div>`).join("") + `</div>`;
  else {
    const s = rSlots(c);
    if (c.kind === "clock") b = `<div class="rd-clock">` + RCELL.map(i => i < 0 ? `<i>보스</i>` : `<div><b>${c.pos[i]}</b>${rSel(c, i, s[i])}</div>`).join("") + `</div>`;
    else b = `<div class="rd-list">` + c.pos.map((_, i) => `<div><b>${c.show[i]}</b>${rSel(c, i, s[i])}</div>`).join("") +
      (c.rest ? [["11시", 1], ["5시", 2]].map(([t, pt]) => `<div><b>${t} (${pt}파티 나머지)</b><span>${esc(rRest(s)(pt))}</span></div>`).join("") : "") + `</div>`;
  }
  const m = rMiss(c);
  return `<div class="sec rd-card"><h4><b>${c.title}</b>${src ? `<em>${src}</em>` : ""}<em class="rd-st ${RD.sent.includes(c.id) ? "on" : ""}">${RD.sent.includes(c.id) ? "복사함 · 이 배정 사용 중" : "추천 배정"}</em></h4><div class="rd-desc">${c.desc}</div>${b}
    ${m ? `<div class="rd-miss">⚠ 자리 ${m}곳이 비었어요</div>` : ""}
    <div class="rd-out"><span>${m ? esc(rText(c)).replaceAll(REMPTY, `<q>${REMPTY}</q>`) : esc(rText(c))}</span><button class="btn ${m ? "miss" : ""}" data-copy="${c.id}">${m ? "그래도 복사" : "복사"}</button></div></div>`;
}

function rParty() {
  const cell = no => {
    const p = RD.list.find(x => x.no === no);
    if (RD.hand) return `<div class="rd-p"><i>${no}</i><input data-no="${no}" maxlength="12" value="${p ? esc(p.name) : ""}"><select data-job="${no}"><option value=""></option>${RJOB.map(j =>
      `<option${p && p.job === j ? " selected" : ""}>${j}</option>`).join("")}</select></div>`;
    if (!p) return `<div class="rd-p none"><i>${no}</i><b>-</b></div>`;
    return `<div class="rd-p"><i>${no}</i>${rIco(p)}<b>${esc(p.name)}</b><em class="${rHeal(p) ? "heal" : ""}">${p.job}</em></div>`;
  };
  const two = RD.hand || !RD.list.length || RD.list.some(p => p.no > 5);       // 5명 파티(원정·초월)면 2파티 칸은 숨김
  $("rd-party").classList.toggle("one", !two);
  $("rd-party").innerHTML = (two ? [0, 5] : [0]).map(k => `<div>${two ? `<h5>${k ? 2 : 1}파티</h5>` : ""}${[1, 2, 3, 4, 5].map(n => cell(k + n)).join("")}</div>`).join("");
  $("rd-hand").textContent = RD.hand ? "다 적었어요" : "직접 고치기";
  $("rd-demo").textContent = RD.demo ? "예시 끄기" : "예시로 보기";
  $("rd-demo").hidden = RD.hand || (!RD.demo && RD.list.length > 0);
  $("rd-at").classList.toggle("demo", RD.demo && !RD.hand);
  $("rd-at").textContent = RD.demo && !RD.hand ? "예시 이름이에요" : RD.hand ? "이름과 직업을 적어 주세요" : RD.list.length ? (RD.at ? `${RD.at} 게임에서 읽음` : "직접 적음") : "";
}
function rDraw() {
  rMenuClose();
  const r = RAIDS[RD.raid];
  document.querySelectorAll("#rd-raid .chip").forEach(b => b.classList.toggle("on", b.dataset.r === RD.raid));
  $("rd-cards").innerHTML = RD.list.length ? r.cards.map(c => rCard(c, r.src)).join("")
    : `<div class="sec"><div class="kempty rd-none">파티나 포스에 들어가면 이름이 저절로 채워지고, 여기에 자리 배정이 나와요.</div></div>`;
}
function rTake(s) {                                     // party_watch.py 의 상태를 받아 옴 → 바뀌었는지
  const ch = s.rev !== RD.rev || s.at !== RD.at;
  Object.assign(RD, {list: s.list, rev: s.rev, at: s.at, pick: s.pick, sent: s.sent, own: s.own, raid: s.raid, demo: s.demo});
  return ch;
}
async function rPush(d, fn = "party_set") { try { rTake(await api[fn](d)); if (!RD.hand) rParty(); rDraw(); } catch (e) { $("err").textContent = "화면 오류: " + e; } }
async function raidPoll() {
  if (!api || cur !== "sanctum" || RD.hand) return;
  try {
    const s = await api.party_state(), old = RD.rev;
    if (RD.hand) return;
    if (rTake(s)) { rParty(); if (s.rev !== old) rDraw(); }     // 바뀔 때만 다시 그림 (고르는 중에 안 닫히게)
  } catch (e) { $("err").textContent = "화면 오류: " + e; }
}
function raidOpen() { rParty(); rDraw(); raidPoll(); }
window.raidOpen = raidOpen;

async function rCopy(t) {
  try { if (await api.copy_text(t)) return true; } catch (e) {}
  const a = document.createElement("textarea");
  a.value = t; a.style.cssText = "position:fixed;opacity:0"; document.body.append(a); a.select();
  let ok = false; try { ok = document.execCommand("copy"); } catch (e) {}
  a.remove(); return ok;
}
$("page-sanctum").addEventListener("click", async e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.r) { RD.raid = b.dataset.r; rDraw(); rPush({raid: RD.raid}); }
  else if (b.dataset.n) { (RD.pick[b.dataset.c] ||= {})[b.dataset.i] = b.dataset.n; rDraw(); rPush({card: b.dataset.c, pick: RD.pick[b.dataset.c]}); }
  else if (b.dataset.copy) {
    const was = b.textContent, names = rNames(), ok = await rCopy(rText(rCardOf(b.dataset.copy)));
    b.textContent = ok ? "복사됨!" : "복사 실패"; b.classList.toggle("on", ok);
    if (ok) try {                                       // 이 배정을 쓴다는 뜻 → 게임 위 창에 내 자리. 다시 그리지 않고 글만 바꿈 ("복사됨!"이 안 지워지게)
      rTake(await api.party_set({copied: b.dataset.copy, names}));
      const t = b.closest(".rd-card").querySelector(".rd-st"), on = RD.sent.includes(b.dataset.copy);
      t.classList.toggle("on", on); t.textContent = on ? "복사함 · 이 배정 사용 중" : "추천 배정";
    } catch (x) { $("err").textContent = "화면 오류: " + x; }
    setTimeout(() => { b.textContent = was; b.classList.remove("on"); }, 1500);
  } else if (b.id === "rd-demo") rPush(RD.demo ? null : RDEMO, "party_demo");          // 끄면 게임에서 읽은 명단으로 돌아감
  else if (b.id === "rd-hand") {
    if (RD.hand) {
      const l = [];
      document.querySelectorAll("#rd-party input").forEach(i => {
        const n = i.value.trim(), j = document.querySelector(`#rd-party select[data-job="${i.dataset.no}"]`).value;
        if (n && !l.some(x => x.name === n)) l.push({no: +i.dataset.no, name: n, job: j});
      });
      const sig = a => JSON.stringify(a.map(p => [p.no, p.name, p.job]));
      RD.hand = false;
      if (sig(l) !== sig(RD.list)) { await rPush(l, "party_hand"); return; }
      rParty(); rDraw(); return;
    }
    RD.hand = true; rParty(); rDraw();
  }
});
document.addEventListener("click", e => {               // 고르는 칸 열기 / 바깥을 누르면 닫기
  const b = e.target.closest(".rd-sel"), same = b && $("rd-menu") && $("rd-menu").from === b;
  if (e.target.closest("#rd-menu")) return;
  rMenuClose();
  if (b && !same) { rMenu(b); $("rd-menu").from = b; }
});
document.addEventListener("keydown", e => { if (e.key === "Escape") rMenuClose(); });
document.addEventListener("scroll", e => { if (!e.target.closest || !e.target.closest("#rd-menu")) rMenuClose(); }, true);
addEventListener("resize", rMenuClose);
setInterval(raidPoll, 1000);

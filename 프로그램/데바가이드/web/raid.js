// 방장툴 — 포스 명단(게임에서 자동)으로 기믹 자리를 나누고 채팅에 붙여 넣을 글을 만듦. 복사만 함 (게임 입력 없음)
// 무스펠 = 사용자 설명 (12-20). 비탄 = 공략글 기준, 확인 필요. 자리 = [글에 쓰는 이름, 화면 이름]
const RD = {raid: "muspel", list: [], rev: -1, at: "", pick: {}, hand: false, demo: false, me: ""};
// 예시 명단 (지어낸 이름). 파티에 없을 때 화면을 미리 보는 용도, 진짜 명단이 오면 바로 바뀜
const RDEMO = [["든든한방패", "수호성"], ["그림자칼", "살성"], ["불꽃마법", "마도성"], ["바람화살", "궁성"], ["따뜻한손", "치유성"],
  ["강철검", "검성"], ["주먹대장", "권성"], ["물의친구", "정령성"], ["응원단장", "호법성"], ["힐링캠프", "치유성"]].map(([name, job], i) => ({no: i + 1, name, job}));
const RJOB = ["수호성", "검성", "살성", "권성", "궁성", "마도성", "정령성", "호법성", "치유성"];
const rHeal = p => p.job === "치유성", rP1 = p => p.no <= 5;
const rBy = (l, jobs) => jobs.flatMap(g => l.filter(p => g.includes(p.job)));   // 직업 묶음 차례대로, 묶음 안은 포스 번호 순

// 탱커: 첫 수호성 = 메인, 부탱 = 다른 수호성 → 검성 → 권성
function rTank(l) {
  const q = rBy(l, [["수호성"], ["검성"], ["권성"]]);
  return [q[0], q[1]];
}
// 쐐기(원거리 4명) / 보라 수정(나머지 근접 4명). 직업이 모자라면 호법성 → 다른 딜러 → 치유성 순으로 채움
function rWedge(l) {
  const far = rBy(l, [["궁성", "마도성", "정령성"], ["호법성"], ["치유성"], ["살성", "권성", "검성", "수호성"]]).slice(0, 4);
  const near = rBy(l.filter(p => !far.includes(p)), [["수호성", "검성", "살성", "권성"], ["호법성"], ["궁성", "마도성", "정령성"], ["치유성"]]).slice(0, 4);
  const s = a => [...a].sort((x, y) => x.no - y.no);
  return [s(far), s(near)];
}

const RAIDS = {
  muspel: {name: "무스펠", cards: [
    {id: "ball", title: "1넴 공 넣기", kind: "pair", desc: "둘 중 갈 사람을 누르세요",
      rows: [["3시 공", "3시 골대", 1, 0], ["9시 공", "12시 골대", 1, 2], ["12시 공", "9시 골대", 2, 0], ["6시 공", "6시 골대", 2, 2]]},
    {id: "light", title: "신호등", kind: "clock", pos: ["12시", "1시", "3시", "5시", "6시", "7시", "9시", "11시"], desc: "한 줄에 한 명 · 치유성 빼고 포스 순서",
      auto: l => [...l.filter(p => !rHeal(p)), ...l.filter(rHeal)].slice(0, 8)},
  ]},
  bitan: {name: "비탄", cards: [
    {id: "breath", title: "1넴 브레스 · 냉기 구슬", kind: "list", pos: ["메인탱", "부탱"], show: ["메인탱 (6시 → 12시)", "부탱 (9시 → 3시)"],
      desc: "브레스 순서: 메인 6시 → 부탱 9시 → 메인 12시 → 부탱 3시. 탱 자리는 공략마다 조금 달라요.",
      auto: rTank, text: n => `[브레스] 6시 ${n[0]} > 9시 ${n[1]} > 12시 ${n[0]} > 3시 ${n[1]} / [냉기구슬] 1파티 9시→12시, 2파티 3시→6시`},
    {id: "wedge", title: "2넴 얼음 쐐기 (원거리 4명)", kind: "list", pos: ["12시", "3시", "6시", "9시"], show: ["12시 (2페 1시)", "3시 (2페 5시)", "6시 (2페 7시)", "9시 (2페 11시)"],
      desc: "1페 자리는 공략마다 달라요 (1·5·7·11시로 가는 곳도 있음).",
      auto: l => rWedge(l)[0], text: n => rPhase("얼음쐐기", n)},
    {id: "crystal", title: "2넴 보라 수정 (근접 4명)", kind: "list", pos: ["12시", "3시", "6시", "9시"], show: ["12시 (2페 1시)", "3시 (2페 5시)", "6시 (2페 7시)", "9시 (2페 11시)"],
      desc: "줄을 보라 수정에만 맞추기. 파란 수정은 깨면 안 돼요.",
      auto: l => rWedge(l)[1], text: n => rPhase("보라수정", n)},
    {id: "wave", title: "2넴 마지막 파도", kind: "list", pos: ["1시", "7시"], show: ["1시 혼자 (메인탱)", "7시 혼자 (부탱)"],
      desc: "나머지는 1파티 11시, 2파티 5시. 1·3·3·3명으로 나누는 공략도 있어요.", rest: true,
      auto: rTank, text: (n, rest) => `[파도] 1시 ${n[0]} / 7시 ${n[1]} / 11시 ${rest(1)} / 5시 ${rest(2)}`},
  ]},
};
const rPhase = (t, n) => `[${t}] ` + [["12시", "1시"], ["3시", "5시"], ["6시", "7시"], ["9시", "11시"]].map(([a, b], i) => `${n[i]} ${a}(2페 ${b})`).join(" / ");

const rName = p => p ? p.name : "?";
// 고른 사람 = {카드: {자리 번호: 이름}}. 자동 배정 위에 얹고, 이미 다른 자리에 있던 사람이면 서로 자리를 바꿈
function rSlots(c) {
  const a = c.auto(RD.list), s = c.pos.map((_, i) => a[i] || null), pk = RD.pick[c.id] || {};
  for (const i in pk) {
    const p = RD.list.find(x => x.name === pk[i]);
    if (!p) continue;
    const j = s.indexOf(p);
    if (j >= 0) s[j] = s[i];
    s[i] = p;
  }
  return s;
}
// 공: 파티마다 치유성 빼고 앞 두 명 / 다음 두 명
function rPairs(c) {
  return c.rows.map(([from, to, pt, k], i) => {
    const two = RD.list.filter(p => rP1(p) === (pt === 1) && !rHeal(p)).slice(k, k + 2), pk = (RD.pick[c.id] || {})[i];
    return {from, to, two, who: two.find(p => p.name === pk) || two[0] || null};
  });
}
function rRest(s) {
  const left = RD.list.filter(p => !s.includes(p));
  return pt => left.filter(p => rP1(p) === (pt === 1)).map(rName).join(", ") || "?";
}
function rText(c) {
  if (c.kind === "pair") return rPairs(c).map(r => `${parseInt(r.from)}->${parseInt(r.to)} ${rName(r.who)}`).join(" / ");
  const s = rSlots(c);
  return c.text ? c.text(s.map(rName), rRest(s)) : `[${c.title}] ` + c.pos.map((p, i) => `${p} ${rName(s[i])}`).join(" / ");
}

const RICO = {"수호성": ["templar", "#7da0f9"], "검성": ["gladiator", "#86ddf3"], "살성": ["assassin", "#a4e79b"], "권성": ["gwonseong", "#d86868"], "궁성": ["ranger", "#62b18f"], "마도성": ["sorcerer", "#b78cf2"],
  "정령성": ["spiritmaster", "#cf6bd0"], "호법성": ["chanter", "#e4a55b"], "치유성": ["cleric", "#e7cf7d"]};
const rIco = p => { const j = p && RICO[p.job]; return j ? `<i class="jb" title="${p.job}" style="--j:url(job/job-${j[0]}.svg);background:${j[1]}"></i>` : ""; };
const rWho = p => `${rIco(p)}<span>${p.no}. ${esc(p.name)}</span>`;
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
const rCardOf = id => RAIDS[RD.raid].cards.find(x => x.id === id);
function rPick(id, i, p) {
  const now = rSlots(rCardOf(id)), j = now.indexOf(p);
  if (j >= 0) now[j] = now[i];
  now[i] = p;
  RD.pick[id] = {}; now.forEach((x, k) => { if (x) RD.pick[id][k] = x.name; });          // 지금 보이는 배정을 통째로 기억
  rDraw();
}
const RCELL = [7, 0, 1, 6, -1, 2, 5, 4, 3];            // 시계 모양 3×3 칸 → 자리 번호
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
  return `<div class="sec rd-card"><h4><b>${c.title}</b>${src ? `<em>${src}</em>` : ""}</h4><div class="rd-desc">${c.desc}</div>${b}
    <div class="rd-out"><span>${esc(rText(c))}</span><button class="btn" data-copy="${c.id}">복사</button></div></div>`;
}

function rParty() {
  if (!RD.hand) talkSync(RD.me);
  const cell = no => {
    const p = RD.list.find(x => x.no === no);
    if (RD.hand) return `<div class="rd-p"><i>${no}</i><input data-no="${no}" maxlength="12" value="${p ? esc(p.name) : ""}"><select data-job="${no}"><option value=""></option>${RJOB.map(j =>
      `<option${p && p.job === j ? " selected" : ""}>${j}</option>`).join("")}</select></div>`;
    if (!p) return `<div class="rd-p none"><i>${no}</i><b>-</b></div>`;
    const ok = TK.ok[p.name], nw = !ok && TK.fresh.includes(p.name);           // 한국어 소통 확인 (talk.js): 이름을 누르면 확인
    return `<button class="rd-p ${ok ? "ok" : nw ? "new" : ""}" data-ok="${esc(p.name)}" title="${esc(p.job)} · ${ok ? "누르면 확인을 취소해요" : "한국어로 답했으면 누르세요"}"><i>${no}</i>${rIco(p)}<b>${esc(p.name)}</b><em class="${rHeal(p) ? "heal" : ""}">${p.job}</em><u>${ok ? "✓ 확인" : nw ? "방금 들어옴" : "아직"}</u></button>`;
  };
  const two = RD.hand || !RD.list.length || RD.list.some(p => p.no > 5);       // 5명 파티(원정·초월)면 2파티 칸은 숨김
  $("rd-party").classList.toggle("one", !two);
  $("rd-party").innerHTML = (two ? [0, 5] : [0]).map(k => `<div>${two ? `<h5>${k ? 2 : 1}파티</h5>` : ""}${[1, 2, 3, 4, 5].map(n => cell(k + n)).join("")}</div>`).join("");
  const n = RD.list.length, done = RD.list.filter(p => TK.ok[p.name]).length;
  $("rd-cnt").textContent = n && !RD.hand ? `확인 ${done} / ${n}명` : "";
  $("rd-cnt").classList.toggle("all", done === n);
  $("rd-tip").hidden = !n || RD.hand || done === n;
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
async function raidPoll() {
  if (!api || cur !== "sanctum" || RD.hand) return;
  try {
    const s = await api.party_state();
    if (RD.hand) return;
    RD.me = s.me;
    if (s.rev !== RD.rev) { RD.list = s.list; RD.rev = s.rev; RD.at = s.at; RD.demo = false; rParty(); rDraw(); }     // 명단이 바뀔 때만 다시 그림 (고르는 중에 안 닫히게)
    else if (RD.at && s.at !== RD.at) { RD.at = s.at; rParty(); }
  } catch (e) { $("err").textContent = "화면 오류: " + e; }
}
function raidOpen() { talkOpen(); rParty(); rDraw(); raidPoll(); }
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
  if (b.dataset.r) { RD.raid = b.dataset.r; try { localStorage.setItem("raid", RD.raid); } catch (x) {} rDraw(); }
  else if (b.dataset.n) { (RD.pick[b.dataset.c] ||= {})[b.dataset.i] = b.dataset.n; rDraw(); }
  else if (b.dataset.copy) {
    const ok = await rCopy(rText(RAIDS[RD.raid].cards.find(c => c.id === b.dataset.copy)));
    b.textContent = ok ? "복사됨!" : "복사 실패"; b.classList.toggle("on", ok);
    setTimeout(() => { b.textContent = "복사"; b.classList.remove("on"); }, 1500);
  } else if (b.id === "rd-demo") {
    RD.demo = !RD.demo; RD.pick = {}; RD.at = "";
    Object.assign(TK, {ok: {}, fresh: [], seen: null});
    RD.list = RD.demo ? RDEMO : [];
    if (!RD.demo) RD.rev = -1;                           // 끄면 게임에서 읽은 명단으로 돌아감
    rParty(); rDraw(); raidPoll();
  } else if (b.id === "rd-hand") {
    if (RD.hand) {
      const l = [];
      document.querySelectorAll("#rd-party input").forEach(i => {
        const n = i.value.trim(), j = document.querySelector(`#rd-party select[data-job="${i.dataset.no}"]`).value;
        if (n && !l.some(x => x.name === n)) l.push({no: +i.dataset.no, name: n, job: j});
      });
      if (JSON.stringify(l) !== JSON.stringify(RD.list)) { RD.list = l; RD.at = ""; RD.demo = false; }
    }
    RD.hand = !RD.hand; rParty(); rDraw();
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
try { RD.raid = RAIDS[localStorage.getItem("raid")] ? localStorage.getItem("raid") : "muspel"; } catch (e) {}
setInterval(raidPoll, 1000);

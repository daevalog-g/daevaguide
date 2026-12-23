// 방장툴 — 기믹 자리 나누기 계산과 채팅 글 (화면 없음). 방장툴 화면(raid.js)과 게임 위 창(party.html)이 같이 씀. 복사만 함 (게임 입력 없음)
// 명단·확인·고른 자리는 party_watch.py 가 가지고 있음 → 여기 RD 는 받아 온 것
const RD = {raid: "muspel", list: [], rev: -1, at: "", pick: {}, sent: [], own: {}, hand: false, demo: false};
// 예시 명단 (지어낸 이름). 파티에 없을 때 화면을 미리 보는 용도, 진짜 명단이 오면 바로 바뀜
const RDEMO = [["든든한방패", "수호성"], ["그림자칼", "살성"], ["불꽃마법", "마도성"], ["바람화살", "궁성"], ["따뜻한손", "치유성"],
  ["강철검", "검성"], ["주먹대장", "권성"], ["물의친구", "정령성"], ["응원단장", "호법성"], ["힐링캠프", "치유성"]].map(([name, job], i) => ({no: i + 1, name, job, cert: ![2, 5, 8].includes(i), mine: i === 0}));      // cert = 한국어 인증 표시 예시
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

// my = 다른 방장이 정해 준 내 자리를 직접 고르는 칸 (방장마다 자리가 달라서 2페 자리·도착 골대는 안 적음). 없으면 pos
const RAIDS = {
  muspel: {name: "무스펠", cards: [
    {id: "ball", boss: 1, tab: "공 넣기", title: "1넴 공 넣기", kind: "pair", my: ["3시 공", "6시 공", "9시 공", "12시 공"], desc: "둘 중 갈 사람을 누르세요",
      rows: [["3시 공", "3시 골대", 1, 0], ["9시 공", "12시 골대", 1, 2], ["12시 공", "9시 골대", 2, 0], ["6시 공", "6시 골대", 2, 2]]},
    {id: "light", boss: 2, tab: "신호등", title: "신호등", kind: "clock", pos: ["12시", "1시", "3시", "5시", "6시", "7시", "9시", "11시"], desc: "한 줄에 한 명 · 치유성 빼고 포스 순서",
      auto: l => [...l.filter(p => !rHeal(p)), ...l.filter(rHeal)].slice(0, 8)},
  ]},
  bitan: {name: "비탄", cards: [
    {id: "breath", boss: 1, tab: "브레스", my: ["메인탱", "부탱", "구슬 9시→12시", "구슬 3시→6시"], mine: p => ["냉기 구슬", rP1(p) ? "9시→12시" : "3시→6시"], title: "1넴 브레스 · 냉기 구슬", kind: "list", pos: ["메인탱", "부탱"], show: ["메인탱 (6시 → 12시)", "부탱 (9시 → 3시)"],
      desc: "브레스 순서: 메인 6시 → 부탱 9시 → 메인 12시 → 부탱 3시. 탱 자리는 공략마다 조금 달라요.",
      auto: rTank, text: n => `[브레스] 6시 ${n[0]} > 9시 ${n[1]} > 12시 ${n[0]} > 3시 ${n[1]} / [냉기구슬] 1파티 9시→12시, 2파티 3시→6시`},
    {id: "wedge", boss: 2, tab: "얼음 쐐기", my: ["12시", "1시", "3시", "5시", "6시", "7시", "9시", "11시"], title: "2넴 얼음 쐐기 (원거리 4명)", kind: "list", pos: ["12시", "3시", "6시", "9시"], show: ["12시 (2페 1시)", "3시 (2페 5시)", "6시 (2페 7시)", "9시 (2페 11시)"],
      desc: "1페 자리는 공략마다 달라요 (1·5·7·11시로 가는 곳도 있음).",
      auto: l => rWedge(l)[0], text: n => rPhase("얼음쐐기", n)},
    {id: "crystal", boss: 2, tab: "보라 수정", my: ["12시", "1시", "3시", "5시", "6시", "7시", "9시", "11시"], title: "2넴 보라 수정 (근접 4명)", kind: "list", pos: ["12시", "3시", "6시", "9시"], show: ["12시 (2페 1시)", "3시 (2페 5시)", "6시 (2페 7시)", "9시 (2페 11시)"],
      desc: "줄을 보라 수정에만 맞추기. 파란 수정은 깨면 안 돼요.",
      auto: l => rWedge(l)[1], text: n => rPhase("보라수정", n)},
    {id: "wave", boss: 2, tab: "파도", my: ["1시", "5시", "7시", "11시"], mine: p => ["파도", rP1(p) ? "11시" : "5시"], title: "2넴 마지막 파도", kind: "list", pos: ["1시", "7시"], show: ["1시 혼자 (메인탱)", "7시 혼자 (부탱)"],
      desc: "나머지는 1파티 11시, 2파티 5시. 1·3·3·3명으로 나누는 공략도 있어요.", rest: true,
      auto: rTank, text: (n, rest) => `[파도] 1시 ${n[0]} / 7시 ${n[1]} / 11시 ${rest(1)} / 5시 ${rest(2)}`},
  ]},
};
const rPhase = (t, n) => `[${t}] ` + [["12시", "1시"], ["3시", "5시"], ["6시", "7시"], ["9시", "11시"]].map(([a, b], i) => `${n[i]} ${a}(2페 ${b})`).join(" / ");

const REMPTY = "빈자리", rName = p => p ? p.name : REMPTY;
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
  return pt => left.filter(p => rP1(p) === (pt === 1)).map(rName).join(", ") || REMPTY;
}
function rMiss(c) {
  if (c.kind === "pair") return rPairs(c).filter(r => !r.who).length;
  const s = rSlots(c), rest = rRest(s);
  return s.filter(p => !p).length + (c.rest ? [1, 2].filter(k => rest(k) === REMPTY).length : 0);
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
const rCardOf = id => RAIDS[RD.raid].cards.find(x => x.id === id);
function rPickSet(id, i, p) {                          // i 번 자리에 p. 이미 다른 자리에 있던 사람이면 서로 바꿈
  const now = rSlots(rCardOf(id)), j = now.indexOf(p);
  if (j >= 0) now[j] = now[i];
  now[i] = p;
  RD.pick[id] = {}; now.forEach((x, k) => { if (x) RD.pick[id][k] = x.name; });          // 지금 보이는 배정을 통째로 기억
}
function rMine(me, boss = 0) {                                   // boss = 지금 치는 보스 (0 = 모름 → 전부). mine = 따로 안 뽑힌 사람의 자리
  const p = RD.list.find(x => x.name === me), out = [];
  for (const c of RAIDS[RD.raid].cards.filter(x => !boss || x.boss === boss)) {
    const o = (c.my || c.pos)[RD.own[c.id]];
    if (o) { out.push([c.tab, o]); continue; }
    if (!p || !RD.sent.includes(c.id)) continue;
    if (c.kind === "pair") { for (const r of rPairs(c)) if (r.who === p) out.push(["공", `${r.from.replace(" 공", "")}→${r.to.replace(" 골대", "")}`]); continue; }
    const i = rSlots(c).indexOf(p);
    if (i >= 0) out.push([c.tab, (c.show || c.pos)[i]]);
    else if (c.mine) out.push(c.mine(p));
  }
  return out;
}
const rNames = () => RD.list.map(p => p.name);
const RCELL = [7, 0, 1, 6, -1, 2, 5, 4, 3];            // 시계 모양 3×3 칸 → 자리 번호

// 펫 이해도 (12-20) — 세팅 화면과 위젯이 같이 씀. 계정 공용, 종족 5개 × 9칸 × 프리셋. 전체 % 에는 안 넣음.
// 기준은 사용자가 직접 고침 (pet_goal.json): {프리셋: {"일반": [[옵션…]×9], "특수": [[옵션…]×9]}}. 안 고친 프리셋 = 아래 확정 기준
const PET_R = [["2", "지성"], ["3", "야성"], ["4", "자연"], ["5", "변형"], ["6", "특수"]];
// 사용자 확정 (12-20): 3·9번 = 강타 or 전방·후방 피해 증폭, 6번 = PVE 피해 내성 or 피해 내성,
// 1·4·7번 = 추가 명중 or 치명타, 주황(영웅) 최대치의 80% 이상이면 완성·90% 이상이면 표시 (특수 종족은 이 칸에 명중·치명타가 안 나와서 2·5·8번과 같은 기준). 2·5·8번 = 추가·최대·PVE 공격력 (추가 공격력 = 1순위 표시, 똑같이 80% 부터 완성) → 비워 두면 세지 않음
const PET_HIT = ["강타", "전·후방 피해 증폭"];
// 12-23 업데이트로 전방·후방 피해 증폭이 하나로 합쳐짐 (번호 609) → 옛 기록·옛 기준의 전방·후방도 같은 옵션으로 봄. 이름을 모르는 새 옵션(#번호)은 틀렸다고 안 하고 안 셈
const petDir = n => /^(전방|후방|전방?[^가-힣]*후방) 피해 증폭$/.test(n);
const petWant = (want, n) => want.includes(n) || petDir(n) && want.some(petDir);
const petName = n => /^#\d+$/.test(n) ? "새 옵션" : n;
const PET_DEF = ["PVE 피해 내성", "피해 내성"];
const PET_HC = ["추가 명중", "치명타"], PET_MAX = {"추가 명중": 40, "치명타": 30, "추가 공격력": 16, "최대 공격력": 20, "PVE 공격력": 20};   // 영웅 최대치 = 공식 확률표
const PET_AT = ["추가 공격력", "최대 공격력", "PVE 공격력"];
const petFill = kind => { const m = kind === "막기용" ? ["막기"] : [];      // 막기용 페이지(수호성)는 일부러 넣은 막기를 틀렸다고 안 함
  const one = h => [[...h], [...PET_AT, ...m], [...PET_HIT, ...m], [...h], [...PET_AT, ...m], [...PET_DEF, ...m], [...h], [...PET_AT, ...m], [...PET_HIT, ...m]]; return {"일반": one([...PET_HC, ...m]), "특수": one(PET_AT)}; };
const PET_NEW = 60;                                        // 방금 바뀐 줄을 강조하는 시간 (초), 서서히 사라짐
const petNew = (D, no, k) => { const l = D.pet.last; return l && l.no === no && l.race === k && l.age < PET_NEW ? l : null; };
const PET = {no: null, edit: false, set: "일반"};

const petNos = P => [...new Set(PET_R.flatMap(([k]) => Object.keys((P.r[k] || {p: {}}).p)))].sort((a, b) => a - b);
function petNo(D) {                                         // 보고 있는 프리셋: 고른 것 → 게임에서 쓰는 것 → 첫 번째
  const L = petNos(D.pet);
  if (PET.who !== D.char.name) { PET.who = D.char.name; PET.no = null; }      // 캐릭터를 바꾸면 그 캐릭터가 쓰는 페이지부터
  const act = String(D.pet.act || ""), last = D.pet.last;
  if (PET.act !== act) { PET.act = act; PET.no = null; }                      // 게임에서 페이지를 바꾸면 따라감
  if (last && last.seq !== PET.seq) { PET.seq = last.seq; if (last.age < PET_NEW) PET.no = last.no; }
  return L.includes(PET.no) ? PET.no : L.includes(act) ? act : L.find(x => !petPage(D, x).off) || L[0];
}
const petPage = (D, no) => ({off: false, ...((D.petPages || {})[no] || {})});
// 페이지 구성: 강타·피해 증폭 줄 수, 옵션별 줄 수와 합계
function petMix(D, no) {
  const T = {}; let hit = 0, amp = 0;
  for (const [k] of PET_R) for (const s of ((D.pet.r[k] || {p: {}}).p[no]) || []) {
    if (!s.g) continue;
    const t = T[s.n] = T[s.n] || {n: s.n, c: 0, v: 0, u: String(s.v).endsWith("%") ? "%" : ""};
    t.c++; t.v += parseFloat(s.v);
    if (s.n === "강타") hit++; else if (s.n.endsWith("피해 증폭")) amp++;
  }
  return {hit, amp, sums: Object.values(T).sort((a, b) => b.c - a.c || b.v - a.v)};
}
function petGoal(D, no) {
  const g = (D.petGoal || {})[no];
  if (g) return {g, own: true};
  const all = PET_R.flatMap(([k]) => ((D.pet.r[k] || {p: {}}).p[no]) || []);   // 막기를 5줄 넘게 붙인 프리셋은 막기용으로 봄
  return {g: petFill(all.filter(s => s.n === "막기").length >= 5 ? "막기용" : "공격용"), own: false};
}
// 줄마다: ok = 원하는 옵션 + 영웅(5) 등급, mid = 옵션은 맞고 등급이 낮음, bad = 바꿀 줄, none = 기준을 비워 둔 줄
function petRows(D, no) {
  const {g, own} = petGoal(D, no), out = [];
  let ok = 0, n = 0;
  for (const [k, label] of PET_R) {
    const R = D.pet.r[k], w = g[k === "6" ? "특수" : "일반"] || [];
    const rows = ((R && R.p[no]) || []).map((s, i) => { const want = w[i] || [], p = i % 3 < 2 && s.g && PET_MAX[s.n] ? parseFloat(s.v) / PET_MAX[s.n] : null,
      c = !want.length || s.g && s.n[0] === "#" ? "none" : !s.g || !petWant(want, s.n) ? "bad" : (p !== null ? p >= 0.8 : s.g >= 5) ? "ok" : "mid"; return {...s, c, want, p: c === "ok" || c === "mid" ? p : null, top: i % 3 < 2 && s.n === PET_AT[0] && want.includes(s.n)}; });
    const q = rows.filter(r => r.c === "ok").length, t = rows.filter(r => r.c !== "none").length;
    ok += q; n += t; out.push({k, label, rows, ok: q, n: t, lv: R ? R.lv : 0});
  }
  return {out, ok, n, own};
}
const petHas = D => !!(D.pet && petNos(D.pet).length);
const petSum = D => { if (!petHas(D)) return null; const no = petNo(D), r = petRows(D, no), off = petPage(D, no).off;
  return {no, ok: r.ok, n: r.n, label: `${no}번`, text: off ? "안 씀" : `${r.ok}/${r.n}`}; };

function petHtml(D, widget) {
  if (!petHas(D)) return `<div class="hc-no">아직 못 읽었어요. 캐릭터 선택창에 나갔다가 다시 접속하면 채워져요.</div>`;
  const no = petNo(D), R = petRows(D, no), L = petNos(D.pet), off = petPage(D, no).off, M = petMix(D, no);
  return `<div class="pt-h">${off ? `<b class="off">안 씀</b>` : `<b>${R.ok}<small>/${R.n}</small></b><span>완성된 줄</span>`}<b class="pt-m"><u>${M.hit}</u> : <u>${M.amp}</u></b><span>강타 : 피증</span><div class="pt-p">${L.map(x =>
      `<button data-pp="${x}" class="${x === no ? "on" : ""} ${petPage(D, x).off ? "off" : ""}">${x}번${petPage(D, x).off ? "<i>안 씀</i>" : ""}${String(D.pet.act) === x ? "<i>사용 중</i>" : ""}</button>`).join("")}</div>${
      widget ? "" : `<button class="pt-e ${PET.edit ? "on" : ""}" data-pe="1">${PET.edit ? "다 고쳤어요" : "기준 고치기"}</button>`}</div>` +
    (widget || PET.edit ? "" : `<div class="pt-s">${M.sums.slice(0, 10).map(t => `<span>${esc(petName(t.n))}<small>${t.c}줄</small><b>+${+t.v.toFixed(2)}${t.u}</b></span>`).join("")}${M.sums.length > 10 ? `<span>그 밖<small>${M.sums.slice(10).reduce((a, t) => a + t.c, 0)}줄</small></span>` : ""}</div>`) +
    (PET.edit && !widget ? petEdit(D, no) : `<div class="pt-g">${R.out.map(r => [r, petNew(D, no, r.k)]).map(([r, nw]) => `<div class="pt-c"><h4>${r.label}${nw ? `<u class="pt-nt" style="animation-delay:-${nw.age}s">방금 바뀜</u>` : ""}${off ? "" : `<em class="${r.n && r.ok === r.n ? "ok" : ""}">${r.ok}/${r.n}</em>`}</h4>${
      r.rows.map((s, i) => `<div class="pt-r ${off ? "none" : s.c}${nw && nw.ch.includes(i) ? " nw" : ""}"${nw ? ` style="animation-delay:-${nw.age}s"` : ""} title="${esc(s.want.length ? "원하는 옵션: " + s.want.join(", ") : "기준 없음")}"><i>${i + 1}</i><span class="pg${s.g}">${esc(petName(s.n) || "비어 있음")}</span>${s.top ? `<em class="pt1st">1순위 ${s.p >= 0.9 ? "90%↑" : Math.floor(s.p * 100) + "%"}</em>` : s.p === null ? "" : s.p >= 0.9 ? `<em class="hi">90% 이상</em>` : `<em>${Math.floor(s.p * 100)}%</em>`}<b>${esc(s.v)}</b></div>`).join("")
        || `<div class="hc-no">비어 있음</div>`}</div>`).join("")}</div>`) +
    `<div class="hc-n">초록 = 완성 · 주황 = 옵션은 맞고 수치·등급이 낮음 · 빨강 = 바꿀 줄 · 글자색 = 등급<br>1·4·7번 = 명중·치명타 (특수는 공격력) · 2·5·8번 = 추가·최대·PVE 공격력 · 주황 등급 최대치의 80%부터 완성</div>`;
}

function petEdit(D, no) {
  const g = petGoal(D, no).g[PET.set], names = D.petNames || [];
  const pg = petPage(D, no);
  return `<div class="pt-er"><b>${no}번</b><div><button class="pt-j ${pg.off ? "on" : ""}" data-po="1">이 페이지 안 씀</button></div></div>
    <div class="pt-eb"><span>${no}번 프리셋</span>${["일반", "특수"].map(s => `<button data-ps="${s}" class="${PET.set === s ? "on" : ""}">${s === "일반" ? "지성·야성·자연·변형" : "특수"}</button>`).join("")}
      <span class="sp"></span><button data-pf="공격용">공격용으로 채우기</button><button data-pf="막기용">막기용으로 채우기</button><button data-pf="all">모든 프리셋에 똑같이</button></div>
    ${g.map((w, i) => `<div class="pt-er"><b>${i + 1}번 줄</b><div>${w.map(x => `<button class="pt-x" data-pd="${i}" data-n="${esc(x)}" title="빼기">${esc(x)} ✕</button>`).join("") || `<small>기준 없음 (세지 않음)</small>`}
      <select data-pa="${i}"><option value="">+ 옵션 추가</option>${names.filter(x => !w.includes(x)).map(x => `<option>${esc(x)}</option>`).join("")}</select></div></div>`).join("")}`;
}

// 누르는 것 연결. draw = 다시 그리기
function petBind(box, D, draw) {
  box.querySelectorAll("[data-pp]").forEach(b => b.onclick = () => { PET.no = b.dataset.pp; draw(); });
  const e = box.querySelector("[data-pe]");
  if (e) e.onclick = () => { PET.edit = !PET.edit; draw(); };
  if (!PET.edit) return;
  const no = petNo(D), save = async f => {
    const goal = JSON.parse(JSON.stringify(D.petGoal || {})), g = goal[no] || petGoal(D, no).g;
    goal[no] = g; f(g, goal);
    if (await api.pet_goal_set(goal)) D.petGoal = goal;
    draw();
  };
  const page = async f => {
    const all = JSON.parse(JSON.stringify(D.petPages || {})), p = petPage(D, no);
    f(p); all[no] = p; PET.no = no;
    if (await api.pet_pages_set(all)) D.petPages = all;
    draw();
  };
  box.querySelector("[data-po]").onclick = () => page(p => { p.off = !p.off; });
  box.querySelectorAll("[data-ps]").forEach(b => b.onclick = () => { PET.set = b.dataset.ps; draw(); });
  box.querySelectorAll("[data-pd]").forEach(b => b.onclick = () => save(g => { g[PET.set][+b.dataset.pd] = g[PET.set][+b.dataset.pd].filter(x => x !== b.dataset.n); }));
  box.querySelectorAll("[data-pa]").forEach(s => s.onchange = () => s.value && save(g => g[PET.set][+s.dataset.pa].push(s.value)));
  box.querySelectorAll("[data-pf]").forEach(b => b.onclick = () => save((g, goal) => {
    if (b.dataset.pf === "all") petNos(D.pet).forEach(x => { goal[x] = JSON.parse(JSON.stringify(g)); });
    else g[PET.set] = petFill(b.dataset.pf)[PET.set];
  }));
}

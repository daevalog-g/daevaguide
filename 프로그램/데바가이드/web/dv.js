// 데바니온 안내 — 순서대로 찍을 칸(보드 그림 + 게임 위 표시) · 순서 편집 · 하나씩 찍어 보기
// 1초마다 api.dv_state() (이 화면을 볼 때만). 칸 번호·노드 번호는 화면에 안 보임
let DV = {s: null, board: null, edit: null, busy: false};

window.dvOpen = () => dvTick();
setInterval(() => { if (cur === "daevanion" && !DV.edit && (PW.daevanion !== false || !DV.s || DV.s.live)) dvTick(); }, 1000);

async function dvTick() {
  if (!api || DV.busy) return;
  DV.busy = true;
  try {
    const s = await api.dv_state();
    DV.s = s;
    if (s.follow && s.follow !== DV.follow) DV.board = s.follow;      // 찍어 보기: 게임 위 안내판과 같이 보드가 넘어감
    DV.follow = s.follow;
    dvDraw(s);
    if (s.board) {
      const b = await api.dv_board(DV.board || s.board);
      if (b) { DV.board = b.board; dvBoard(b); }
    }
  } catch (e) { $("dv-info").textContent = "화면 오류: " + e; }
  DV.busy = false;
}

const fmt = n => (n == null ? "-" : Number(n).toLocaleString());

function dvDraw(s) {
  const pick = s.pick || "";
  $("dv-chars").innerHTML = s.chars.length ? s.chars.map(n =>
    `<button class="chip ${n === (s.name || pick) ? "on" : ""}" data-n="${esc(n)}">${esc(n)}${n === s.game ? " ●" : ""}</button>`).join("") : "";
  $("dv-chars").querySelectorAll("button").forEach(b => b.onclick = async () => {
    await api.dv_char(b.dataset.n === s.game ? "" : b.dataset.n); DV.board = null; dvTick();
  });
  $("page-daevanion").classList.toggle("dv-none", !s.name);      // 읽기 전엔 빈 보드·포인트 칸을 숨김 (12-30)
  if (!s.name) {
    $("dv-head").innerHTML = `<div class="st-empty">게임에서 캐릭터로 접속하면<br>데바니온 포인트와 찍힌 칸을 읽어요.<br><small>${esc(s.status)}</small></div>`;
    ["dv-pools", "dv-tabs", "dv-board", "dv-tiers", "dv-trial"].forEach(id => $(id).innerHTML = "");
    return;
  }
  const where = s.live ? `<em class="live">게임 중</em>` : `<em>${esc((s.ts || "").slice(5, 16))} 기록</em>`;
  const todo = s.boards.reduce((a, b) => a + b.add + b.remove, 0);
  $("dv-head").innerHTML = `<div class="dv-h1"><b>${esc(s.name)}</b><span>${esc(s.cls)}</span>${where}</div>
    <div class="dv-big"><span>전투력</span><b>${fmt(s.cp)}</b>
      <span class="dv-todo ${todo ? "" : "done"}">${s.mode === "trial" ? "찍어 보기 중" : todo ? `바꿀 칸 ${todo}개` : "순서대로 다 찍혀 있어요"}</span></div>`;
  $("dv-pools").innerHTML = s.pools.map(p => `<div class="dv-pool"><span>${esc(p.name)}</span><b>${p.have}</b>${p.now !== p.have ? `<small>${p.now} 씀</small>` : ""}</div>`).join("")
    + (s.has_points ? "" : `<div class="dv-warn">포인트를 아직 못 읽어서 지금 쓴 만큼으로 계산했어요 (다시 접속하면 읽어요)</div>`);
  $("dv-tabs").innerHTML = s.boards.map(b =>
    `<button class="dv-tab ${b.id === (DV.board || s.board) ? "on" : ""}" data-b="${b.id}"><span>${esc(b.name)}</span>
      ${b.add ? `<i class="a">+${b.add}</i>` : ""}${b.remove ? `<i class="r">−${b.remove}</i>` : ""}${!b.add && !b.remove ? (b.ok ? `<i class="k">✓</i>` : `<i class="w">나중에</i>`) : ""}</button>`).join("");
  $("dv-tabs").querySelectorAll("button").forEach(b => b.onclick = () => { DV.board = +b.dataset.b; dvTick(); });
  const cb = s.boards.find(b => b.id === (DV.board || s.board));      // 한 칸도 안 찍고 찍을 것도 없는 보드 = 다 됨(✓)이 아님
  $("dv-later").textContent = cb && !cb.add && !cb.remove && !cb.ok ? "이 보드는 아직 안 찍어도 돼요. 지금 포인트는 순서가 앞선 다른 보드 칸에 먼저 쓰고, 포인트가 더 모이면 여기에도 번호가 나와요." : "";
  $("dv-tiers").innerHTML = s.tiers.map((t, i) =>
    `<div class="dv-tier ${t.skip ? "skip" : t.pick === t.all ? "full" : t.pick ? "part" : ""}"><small>${t.skip ? "×" : i + 1}</small><span>${esc(t.name)}</span><b>${t.pick}/${t.all}</b></div>`).join("");
  // 설정
  ovSw("dv-ov", s.overlay);
  $("dv-align").classList.toggle("on", !!s.align);
  $("dv-align").textContent = s.align ? "위치 고정하기" : "보드 위치 맞추기";
  dvTrialDraw(s);
  $("dv-info").textContent = s.status;
}

function dvBoard(b) {
  const g = Array.from({length: 15}, () => Array(15).fill(null));
  b.cells.forEach(c => { if (c.r >= 1 && c.r <= 15 && c.c >= 1 && c.c <= 15) g[c.r - 1][c.c - 1] = c; });
  $("dv-board").innerHTML = g.map(row => row.map(c => {
    if (!c) return `<i class="dc e"></i>`;
    const t = `${c.t}${c.e ? " · " + c.e : ""}${c.tier ? "\n순서: " + c.tier : ""}${c.s === "add" ? "\n→ 찍기" : c.s === "remove" ? "\n→ 빼기" : ""}`;
    return `<i class="dc ${c.s}" title="${esc(t)}">${c.s === "add" ? c.n : c.s === "remove" ? "×" : ""}</i>`;
  }).join("")).join("");
}

// ---- 하나씩 찍어 보기 ----
function dvTrialDraw(s) {
  const t = s.trial || {};
  const el = $("dv-trial");
  if (!t.on) {
    el.innerHTML = `<div class="dv-tnote">순서대로 찍은 다음, 흰 칸을 1~3개씩 바꿔 보며 전투력이 오르는지 게임에서 직접 확인해요.
      오르면 그대로, 내리면 되돌려요.${t.done ? ` (지금까지 ${t.done}번 해 봄)` : ""}</div>
      <button class="btn" id="dv-t-start">하나씩 찍어 보기 시작</button><div id="dv-t-msg" class="msg"></div>`;
    $("dv-t-start").onclick = async () => { const m = await api.dv_trial("start"); $("dv-t-msg").textContent = m || ""; dvTick(); };
    return;
  }
  const gain = t.cp - t.start;
  const head = `기준 전투력 ${fmt(t.cp)}${gain ? ` <em class="${gain > 0 ? "up" : "down"}">(시작보다 ${gain > 0 ? "+" : ""}${fmt(gain)})</em>` : ""}`;
  let body = "";
  if (t.step === "try") body = `<div class="dv-tbig try">찍어 보세요</div>
      <div class="dv-swap"><span class="r">빼기</span>${esc(t.remove)}</div><div class="dv-swap"><span class="a">찍기</span>${esc(t.add)}</div>
      <div class="dv-tnote">보드 그림·게임 위 표시대로 바꾸면 2초 뒤 전투력으로 판정해요.</div>`;
  else if (t.step === "revert") body = `<div class="dv-tbig revert">되돌려 주세요</div><div class="dv-tnote">보드 그림대로 원래 칸으로 돌리면 다음 후보가 나와요.</div>`;
  else body = `<div class="dv-tbig">더 해 볼 후보가 없어요</div>`;
  el.innerHTML = `<div class="dv-thead">${head}</div>${t.msg ? `<div class="msg">${esc(t.msg)}</div>` : ""}${body}
    <div class="btns">${t.step === "try" ? `<button class="btn" id="dv-t-skip">이건 건너뛰기</button>` : ""}<button class="btn" id="dv-t-stop">찍어 보기 끝</button></div>
    ${t.rows.length ? `<div class="log">${t.rows.map(r => `<div class="lr"><span>${r.time}</span><b class="${r.ok ? "up" : "down"}">${r.d > 0 ? "+" : ""}${fmt(r.d)}</b> ${esc(r.remove)} → ${esc(r.add)}</div>`).join("")}</div>` : ""}`;
  if ($("dv-t-skip")) $("dv-t-skip").onclick = async () => { await api.dv_trial("skip"); dvTick(); };
  $("dv-t-stop").onclick = async () => { await api.dv_trial("stop"); dvTick(); };
}

// ---- 순서 고르기·편집 (파일 = 데이터\데바가이드\데바니온순서\이름.json) ----
async function dvOrderBar() {
  const L = await api.dv_order_list();
  $("dv-order").innerHTML = `<span>순서</span><select id="dv-o-sel"><option value="">기본 순서</option>${L.list.map(n =>
      `<option ${n === L.cur ? "selected" : ""} value="${esc(n)}">${esc(n)}</option>`).join("")}</select>
    <button class="btn" id="dv-o-edit">순서 편집</button>
    <button class="btn" id="dv-o-dir" title="순서 파일이 있는 폴더 (파일만 주고받으면 돼요)">폴더 열기</button>
    ${L.cur ? `<button class="btn" id="dv-o-del">이 순서 삭제</button>` : ""}`;
  $("dv-o-sel").onchange = async e => { await api.dv_order_use(e.target.value); dvOrderBar(); dvTick(); };
  $("dv-o-edit").onclick = () => dvEditStart(L.cur);
  $("dv-o-dir").onclick = () => api.dv_order_folder();
  if ($("dv-o-del")) $("dv-o-del").onclick = async () => {
    const b = $("dv-o-del");
    if (b.dataset.sure) { await api.dv_order_delete(L.cur); dvOrderBar(); dvTick(); }
    else { b.dataset.sure = 1; b.textContent = "한 번 더 누르면 삭제"; }
  };
}

async function dvEditStart(name) {
  const [d, nm] = await Promise.all([api.dv_order_get(name), api.dv_names()]);
  DV.edit = {name: name || "", d: JSON.parse(JSON.stringify(d)), items: new Set(nm.items), skills: new Set(nm.skills)};
  $("dl-dv-items").innerHTML = nm.items.map(x => `<option value="${esc(x)}">`).join("");
  $("dl-dv-skills").innerHTML = nm.skills.map(x => `<option value="${esc(x)}">`).join("");
  $("dv-main").hidden = true;
  dvEditDraw();
}

function dvEditDraw() {
  const E = DV.edit, d = E.d;
  d.tiers = d.tiers || []; d.skip = d.skip || []; d.skip_skills = d.skip_skills || [];
  const reg = [], R = fn => (reg.push(fn), reg.length - 1);
  let bad = 0;
  const inp = (v, set, kind, w) => {
    const ok = !v || (kind === "skill" ? E.skills : E.items).has(v.trim());
    if (!ok) bad++;
    return `<input class="se-in ${ok ? "" : "bad"}" list="dl-dv-${kind === "skill" ? "skills" : "items"}" value="${esc(v)}" data-r="${R(set)}" style="width:${w || 150}px"
      title="${ok ? "" : "보드에 없는 칸 이름이에요 (오타?)"}">`;
  };
  const btn = (t, fn, c) => `<button class="se-b ${c || ""}" data-c="${R(fn)}">${t}</button>`;
  const list = (arr, kind) => `<div class="se-list">` + arr.map((v, i) =>
    `<span class="se-chip">${inp(v, x => { arr[i] = x.trim(); }, kind)}${btn("✕", () => { arr.splice(i, 1); dvEditDraw(); }, "x")}</span>`).join("")
    + btn("+ 칸", () => { arr.push(""); dvEditDraw(); }, "add") + `</div>`;
  const tiers = d.tiers.map((t, i) => `<div class="dv-et ${t.rest ? "rest" : ""}">
      <div class="dv-et-h"><small>${i + 1}</small>
        <input class="se-in" value="${esc(t.name || "")}" data-r="${R(v => { t.name = v; })}" style="width:120px">
        ${i ? btn("▲", () => { [d.tiers[i - 1], d.tiers[i]] = [d.tiers[i], d.tiers[i - 1]]; dvEditDraw(); }) : ""}
        ${i < d.tiers.length - 1 ? btn("▼", () => { [d.tiers[i + 1], d.tiers[i]] = [d.tiers[i], d.tiers[i + 1]]; dvEditDraw(); }) : ""}
        ${t.rest ? "" : btn("단계 삭제", () => { d.tiers.splice(i, 1); dvEditDraw(); }, "x")}</div>
      ${t.rest ? `<div class="dv-tnote">목록에 없는 칸은 여기 순서에 찍어요 (▲▼ 로 옮길 수 있어요)</div>` : list(t.items = t.items || [], "item")}</div>`).join("");
  $("dv-edit").innerHTML = `<div class="se-top"><b>데바니온 순서 편집</b>
      <input class="se-in" id="dv-e-name" placeholder="저장할 이름" value="${esc(E.name)}" style="width:130px">
      <button class="btn on" id="dv-e-save">저장</button><button class="btn" id="dv-e-cancel">취소</button>
      <em id="dv-e-msg"></em></div>
    <div class="dv-tnote">위 단계부터 찍어요. 칸 이름 = "색 스탯 이름" (색: 주황·파랑·초록·흰). "스킬" = 스킬 칸 전부. 같은 단계 안에서는 가까운 칸부터.</div>
    ${tiers}${btn("+ 단계 추가", () => { d.tiers.push({name: "새 단계", items: [""]}); dvEditDraw(); }, "add")}
    <div class="dv-et skip"><div class="dv-et-h"><b>안 찍기</b><span class="dv-tnote">길로 지나갈 때만 찍어요</span></div>${list(d.skip, "item")}</div>
    <div class="dv-et skip"><div class="dv-et-h"><b>안 찍을 스킬</b><span class="dv-tnote">스킬 이름 (예: 그로기용 스킬)</span></div>${list(d.skip_skills, "skill")}</div>`;
  const root = $("dv-edit");
  root.querySelectorAll("[data-r]").forEach(el => el.onchange = () => { reg[el.dataset.r](el.value); dvEditDraw(); });
  root.querySelectorAll("[data-c]").forEach(el => el.onclick = () => reg[el.dataset.c]());
  if (bad) $("dv-e-msg").textContent = `빨간 칸 ${bad}개 = 보드에 없는 이름`;
  $("dv-e-cancel").onclick = () => dvEditEnd();
  $("dv-e-save").onclick = async () => {
    d.tiers.forEach(t => { if (t.items) t.items = t.items.filter(Boolean); });
    d.skip = d.skip.filter(Boolean); d.skip_skills = d.skip_skills.filter(Boolean);
    const r = await api.dv_order_save($("dv-e-name").value, d);
    if (!r.ok) { $("dv-e-msg").textContent = r.error; return; }
    dvEditEnd();
  };
}

function dvEditEnd() {
  DV.edit = null;
  $("dv-edit").innerHTML = "";
  $("dv-main").hidden = false;
  dvOrderBar(); dvTick();
}

window.addEventListener("pywebviewready", () => {
  dvOrderBar();
  ovBind("dv-ov", async on => { await api.dv_overlay(on); dvTick(); });
  $("dv-align").onclick = async () => { await api.dv_align(); dvTick(); };
});

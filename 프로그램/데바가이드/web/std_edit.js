// 기준 편집 — 비교 기준(setting_guide.json 모양)을 데바가이드 안에서 만들고 고쳐 파일(데이터\데바가이드\기준\이름.json)로 저장·공유
// 기준 고르기: 세팅 화면 위 줄. 기본 = 랭커 기준 (12-22, 못 고침 → 고치면 다른 이름으로 저장). 기준 없음에서 만들면 지금 캐릭터의 세팅을 바탕으로 시작
// 편집: 지금 보고 있는 캐릭터의 직업만 (스킬 목표 레벨·특화, 아르카나 추천 스킬, 영혼 각인·반지 추천 순서, 날개 추천)
let SE = null;           // 편집 중: {name, data(기준 전체), cls, part(영혼 각인 고른 부위), names:{stat,skill Set}}
let STD = {list: [], cur: "", cls: {}};

// 세팅 공유: 결과 글은 잠깐 보이고 사라짐 (줄을 다시 그려도 남게 따로 기억)
let SHM = {ok: true, msg: ""}, shT = 0;
function shMsg(r) {
  SHM = r;
  const put = () => { const e = $("sh-msg"); if (e) { e.textContent = SHM.msg; e.className = SHM.ok ? "shm" : "shm bad"; } };
  put(); clearTimeout(shT);
  shT = setTimeout(() => { SHM = {ok: true, msg: ""}; put(); }, 12000);
}
async function shOut(what) {
  const sets = {};                                  // 예전 기록이라 세트가 안 적힌 아르카나는 화면이 알아낸 세트로
  ((ST.data && ST.data.char.arcana_opt) || []).forEach(a => { if (a && arcMySet(a)) sets[a.part] = arcMySet(a); });
  shMsg(await api.share_out(ST.name, what, sets));
}

async function stdBar() {
  STD = await api.std_list();
  const el = $("st-std");
  if (!el) return;
  if (SE) { el.innerHTML = ""; return; }
  el.innerHTML = `<span>기준</span><select id="std-sel"><option value="">기준 없음</option>${STD.list.map(n =>
      `<option ${n === STD.cur ? "selected" : ""} value="${esc(n)}">${esc(n)}${STD.cls[n] && !n.includes(STD.cls[n]) ? ` (${esc(STD.cls[n])})` : ""}</option>`).join("")}</select>
    <button class="x" id="std-more">더보기 ▾</button>
    <div id="std-menu" class="mm" hidden>
      <button id="std-edit">기준 편집</button>
      <button id="std-dir" title="기준 파일이 있는 폴더 (다른 사람에게 파일만 주면 돼요)">기준 폴더 열기</button>
      ${STD.cur && STD.cur !== STD.base ? `<button id="std-del">이 기준 삭제</button>` : ""}
      <hr>
      <button id="sh-out" title="지금 보는 캐릭터의 스킬·특화·스티그마·아르카나·영혼 각인을 파일로 (캐릭터 이름과 서버는 안 들어감)">내 세팅 내보내기</button>
      <button id="sh-in" title="받은 세팅 파일을 골라 내 캐릭터와 비교">세팅 불러오기</button>
      ${STD.cur ? `<button id="sh-std" title="지금 고른 기준을 파일로">이 기준 내보내기</button>` : ""}
      ${window.WEB_ON ? `<hr><button id="wb-mine">홈페이지에 올린 내 세팅</button>` : ""}</div>`;
  if ($("wb-mine")) $("wb-mine").onclick = () => webMine();
  $("std-more").onclick = () => { $("std-menu").hidden = !$("std-menu").hidden; };
  $("sh-out").onclick = () => shOut("char");
  if ($("sh-std")) $("sh-std").onclick = () => shOut("std");
  $("sh-in").onclick = async () => { const r = await api.share_in(); shMsg(r); if (r.name) { await stdBar(); await stLoad(ST.name); } };
  $("std-sel").onchange = async e => { await api.std_use(e.target.value); await stdBar(); await stLoad(ST.name); };
  $("std-edit").onclick = () => stdEditStart();
  $("std-dir").onclick = () => api.std_folder();
  if ($("std-del")) $("std-del").onclick = async () => {
    const b = $("std-del");
    if (b.dataset.sure) { await api.std_delete(STD.cur); await stdBar(); await stLoad(ST.name); }
    else { b.dataset.sure = 1; b.textContent = "한 번 더 누르면 삭제"; }
  };
}

document.addEventListener("click", e => {               // 더보기 목록: 고르거나 바깥을 누르면 닫힘 (삭제는 한 번 더 눌러야 해서 그대로)
  const m = $("std-menu");
  if (m && !m.hidden && !e.target.closest("#std-more, #std-del, hr")) m.hidden = true;
});

async function stdEditStart() {
  if (!ST.data || !ST.data.cls) return;
  const [data, nm] = await Promise.all([api.std_get(STD.cur), api.std_names()]);
  const key = soulKey;
  SE = {name: STD.cur === STD.base ? "내 기준" : STD.cur, data, cls: ST.data.cls, part: null,
        stat: new Set(nm.stats.map(key)), skill: new Set(nm.skills.map(key)), dlStat: nm.stats, dlSkill: nm.skills};
  if (!SE.data.classes[SE.cls]) SE.data.classes[SE.cls] = JSON.parse(JSON.stringify(ST.data.guide || await api.std_seed(ST.name) || ST.data.skel || {}));
  const g0 = SE.data.classes[SE.cls];
  ["skills", "stigma"].forEach(k => { g0[k] = g0[k] || []; }); g0.soul = g0.soul || {};
  stdBar();
  stDraw(true);
}

function stdEditDraw() {
  const g = SE.data.classes[SE.cls];
  const reg = [];                                  // 버튼·입력 → 할 일
  const R = fn => (reg.push(fn), reg.length - 1);
  const known = (n, kind) => !n || n.split("/").every(o => (kind === "skill" ? SE.skill : kind === "stat" ? SE.stat
    : new Set([...SE.stat, ...SE.skill])).has(soulKey(o.trim())));
  let bad = 0;
  const inp = (val, kind, set, w) => {
    const ok = known(val, kind);
    if (!ok) bad++;
    return `<input class="se-in ${ok ? "" : "bad"}" list="dl-${kind === "skill" ? "skill" : "all"}" value="${esc(val)}" data-r="${R(set)}" style="width:${w || 150}px"
      title="${ok ? "" : "게임에 없는 이름이에요 (오타?)"}">`;
  };
  const btn = (txt, fn, cls) => `<button class="se-b ${cls || ""}" data-c="${R(fn)}">${txt}</button>`;
  const redraw = () => stdEditDraw();
  // 순서 있는 목록 편집 (영혼 각인 열, 반지): items = [[이름(또는 대체)]...]
  const list = (items, kind) => `<div class="se-list">` + items.map((alts, i) =>
      `<span class="se-chip"><small>${i + 1}</small>${inp(alts.join(" / "), kind, v => { items[i] = v.split("/").map(x => x.trim()).filter(Boolean); })}` +
      (i ? btn("◀", () => { [items[i - 1], items[i]] = [items[i], items[i - 1]]; redraw(); }) : "") +
      (i < items.length - 1 ? btn("▶", () => { [items[i + 1], items[i]] = [items[i], items[i + 1]]; redraw(); }) : "") +
      btn("✕", () => { items.splice(i, 1); redraw(); }, "x") + `</span>`).join("") +
    btn("+ 추가", () => { items.push([""]); redraw(); }, "add") + `</div>`;

  let h = `<div class="se-top"><b>기준 편집 · ${esc(SE.cls)}</b><span>이름</span>
    <input id="se-name" class="se-in" value="${esc(SE.name)}" placeholder="예: 내 기준" style="width:160px">
    <button class="btn on" id="se-save">저장</button><button class="btn" id="se-cancel">취소</button>
    <em id="se-msg"></em></div>
    <div class="st-note">"A / B" 처럼 적으면 둘 중 하나면 돼요. 빨간 칸 = 게임에 없는 이름(오타). 저장하면 이 이름의 기준 파일이 돼요. 랭커 기준은 안 바뀌어요.</div>`;

  // 1) 스킬 목표 레벨·특화
  h += card("se-lv", "스킬 목표 레벨·추천 특화", "레벨 비우면 목표 없음 · 특화는 1·3·5 처럼",
    `<table class="st-tab"><tr><th>스킬</th><th>목표 레벨</th><th>추천 특화</th></tr>` + g.skills.map(s =>
      `<tr><td>${esc(s.name)}<small>${esc(s.kind)}</small></td>
        <td><input class="se-in" type="number" min="0" max="40" value="${s.lv ?? ""}" data-r="${R(v => { s.lv = v === "" ? null : +v; })}" style="width:60px"></td>
        <td><input class="se-in" value="${(s.spec || []).join("·")}" data-r="${R(v => { s.spec = v.split(/[·,.\s]+/).map(Number).filter(x => x >= 1 && x <= 5); })}" style="width:90px"></td></tr>`).join("") + `</table>`);

  // 2) 아르카나 부위별 추천 스킬·레벨
  g.arcana_opts = g.arcana_opts || {};
  h += card("se-arc", "아르카나 추천 스킬", "부위마다 옵션 4개 고정 · 스킬과 레벨 (한 스킬 최대 4, 합 9)",
    `<table class="st-tab">` + ["성배", "양피지", "나침반", "종", "거울", "천칭"].map(p => {
      const L = g.arcana_opts[p] = g.arcana_opts[p] || [];
      while (L.length < 4) L.push(["", 1]);
      return `<tr><td style="white-space:nowrap;width:1%">${p}</td><td><div class="se-arc4">` + L.map((o, i) => `<span class="se-chip">${inp(o[0], "skill", v => { o[0] = v.trim(); }, 120)}
          <input class="se-in" type="number" min="0" max="4" value="${o[1]}" data-r="${R(v => { o[1] = +v || 0; })}" style="width:44px">` +
          (L.length > 4 ? btn("✕", () => { L.splice(i, 1); redraw(); }, "x") : "") + `</span>`).join("") + `</div></td></tr>`;   // 예전에 5개 이상 넣은 기준만 지우기 표시
    }).join("") + `</table>`);

  // 3) 영혼 각인 (+반지): 부위 고르고 열마다 우선순위
  const parts = Object.keys(g.soul || {});
  if (!SE.part || !parts.includes(SE.part)) SE.part = parts[0];
  const sp = (g.soul || {})[SE.part] || {};
  h += card("se-soul", "영혼 각인 추천 순서", "왼쪽이 1순위 · 맨 뒤는 결속 칸에 좋은 옵션 · 열(제작/던전·영웅/유일)마다 따로 · 반지는 추천 스킬",
    `<div class="chips se-parts">${parts.map(p => `<button class="chip ${p === SE.part ? "on" : ""}" data-c="${R(() => { SE.part = p; redraw(); })}">${esc(p)}</button>`).join("")}</div>` +
    `<table class="st-tab">` + Object.entries(sp).map(([col, items]) =>
      `<tr><td><small>${esc(col)}</small></td><td>${list(items, SE.part.startsWith("반지") && col !== "결속" ? "skill" : "all")}</td></tr>`).join("") + `</table>`);

  // 4) 날개 추천
  g.wings = g.wings || [];
  h += card("se-wing", "추천 날개", "순서대로 1·2·3위 (이름은 자유롭게)", `<div class="se-list">` + [0, 1, 2].map(i =>
    `<span class="se-chip"><small>${i + 1}</small><input class="se-in" value="${esc(g.wings[i] || "")}" data-r="${R(v => { g.wings[i] = v.trim(); })}" style="width:170px"></span>`).join("") + `</div>`);

  h += `<datalist id="dl-skill">${SE.dlSkill.map(n => `<option value="${esc(n)}">`).join("")}</datalist>
    <datalist id="dl-all">${[...SE.dlStat.map(n => n.replace(/%$/, "")), ...SE.dlSkill].map(n => `<option value="${esc(n)}">`).join("")}</datalist>`;
  const y = document.querySelector("main").scrollTop;
  $("st-detail").innerHTML = h;
  document.querySelector("main").scrollTop = y;
  $("se-msg").textContent = bad ? `모르는 이름 ${bad}개 (빨간 칸)` : "";

  const D = $("st-detail");
  D.querySelectorAll("[data-r]").forEach(e => e.onchange = () => { reg[+e.dataset.r](e.value); if (e.list) stdEditDraw(); });
  D.querySelectorAll("[data-c]").forEach(e => e.onclick = () => reg[+e.dataset.c]());
  $("se-cancel").onclick = async () => { SE = null; await stdBar(); await stLoad(ST.name); };
  $("se-save").onclick = async () => {
    const name = $("se-name").value.trim();
    if (!name) { $("se-msg").textContent = "이름을 적어 주세요"; return; }
    for (const p in g.arcana_opts) g.arcana_opts[p] = g.arcana_opts[p].filter(o => o[0]);
    const r = await api.std_save(name, SE.data);
    if (!r.ok) { $("se-msg").textContent = r.error; return; }
    SE = null;
    await stdBar();
    await stLoad(ST.name);
  };
}

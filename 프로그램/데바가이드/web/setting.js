// 자동(게임 패킷): 스킬 레벨·특화·스티그마·아르카나·영혼 각인·주신 스탯·펜던트·아뮬렛·허리띠 강화·날개 강화 / 직접: 날개 이름, 등급, 패킷이 아직 없는 캐릭터
let ST = {name: null, data: null, timer: 0, listSig: "", game: "", tab: "lv", open: false};   // game = 마지막으로 따라간 접속 캐릭터, tab = 고른 항목, open = 다 된 것 펼침
try { ST.tab = localStorage.getItem("st_tab") || "lv"; } catch (e) {}

const GRADES = ["희귀", "전승", "유일", "영웅"];
const ARCANA = ["성배", "천칭", "양피지", "나침반", "종", "거울", "열쇠", "모래시계", "주사위", "등불"];
const GEAR = ["무기", "가더", "방어구", "장신구"];
// 게임 패킷으로 읽은 장착 부위 (char_watch.py SLOTS). 값 = 강화+돌파 합계 → 등급으로 나눔 (유일 15강·영웅 20강 넘는 만큼 = 돌파)
const GEAR_AUTO = ["무기", "가더", "투구", "견갑", "흉갑", "각반", "장갑", "장화", "망토", "목걸이", "귀걸이1", "귀걸이2",
  "반지1", "반지2", "팔찌1", "팔찌2", "브로치1", "브로치2", "인장1", "인장2"];
// 아이템 번호 5번째 자리 = 등급 (2 영웅 · 3 유일 · 4 전승) [추정: 아뮬렛 영웅·펜던트 유일·허리띠 영웅 스샷과 일치, 12-18]
const tplGrade = it => it && it.tpl ? {2: "영웅", 3: "유일", 4: "전승"}[String(it.tpl)[4]] || null : null;
const gearGrade = (part, v) => mval("grade_" + part) || (v > 20 ? "영웅" : "유일");
function splitEnh(gr, v, part) {              // 펜던트는 유일도 +20 까지가 강화, 돌파가 있는지 몰라서 넘어도 안 나눔
  if (part === "펜던트") return {top: 20, e: v, b: 0};
  const top = gr === "영웅" ? 20 : 15; return {top, e: Math.min(v, top), b: Math.max(0, v - top)};
}
const SOUL = ["무기", "가더", "팔찌", "브로치", "인장", "방어구", "장신구"];

const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const clamp01 = v => Math.max(0, Math.min(1, v));

window.settingOpen = async function () {
  await stList(true);
  clearInterval(ST.timer);
  ST.timer = setInterval(() => { if ($("page-setting").classList.contains("on") && (PW.setting !== false || ST.game)) stList(false); }, 3000);
};

async function stList(force) {
  const r = await api.setting_list();
  $("st-info").textContent = [r.error, r.status].filter(Boolean).join(" · ");
  if (ST.data && r.cur === ST.data.char.name && r.hc && JSON.stringify(r.hc) !== JSON.stringify(ST.data.hc)) { ST.data.hc = r.hc; hcDraw(); }   // 스탯은 자주 바뀌어서 이 칸만
  if (ST.data && r.cur === ST.data.char.name && r.cp && r.cp !== ST.data.cp) { ST.data.cp = r.cp; cpDraw(); }
  const sig = r.cur + "|" + r.pet + "|" + r.chars.map(c => c.name + c.ts).join("|");
  if (!force && sig === ST.listSig) return;
  ST.listSig = sig;
  if (!r.chars.length) {
    $("st-chars").innerHTML = "";
    $("st-head").innerHTML = "";
    $("st-sum").innerHTML = `<div class="st-empty">아직 읽은 캐릭터가 없어요.<br>데바가이드를 켠 채로 게임에 접속(캐릭터 선택)하면 자동으로 채워져요.</div>`;
    $("st-detail").innerHTML = "";
    return;
  }
  // 게임에서 다른 캐릭터로 접속하면 그 캐릭터로 바꿈 (그 뒤 직접 고른 캐릭터는 다음 접속까지 그대로)
  const editing = typeof SE !== "undefined" && SE;
  if (r.cur && r.cur !== ST.game && !editing && r.chars.some(c => c.name === r.cur)) { ST.game = r.cur; ST.name = r.cur; }
  if (!r.cur) ST.game = "";                                  // 기능을 껐다 켬 → 다음 접속 때 다시 따라감
  const want = ST.name && r.chars.some(c => c.name === ST.name) ? ST.name
    : r.chars.some(c => c.name === r.last) ? r.last : r.chars[0].name;
  $("st-chars").innerHTML = r.chars.map(c =>
    `<button class="chip ${c.name === want ? "on" : ""}" data-n="${esc(c.name)}">${esc(c.name)}${c.name === r.cur ? " · 접속 중" : ""}</button>`).join("");
  $("st-chars").querySelectorAll(".chip").forEach(b => b.onclick = () => stLoad(b.dataset.n));
  await stdBar();
  await stLoad(want);
}

// 게임에서 바뀌면 프로그램이 바로 부름 (3초 확인을 안 기다림). 세팅 화면을 보고 있을 때만
window.stLive = () => { if (ST.data && $("page-setting").classList.contains("on")) stList(false); };

async function stLoad(name) {
  const same = ST.data && ST.data.char.name === name;       // 같은 캐릭터가 새로 그려질 땐 보던 자리 그대로
  ST.name = name;
  $("st-chars").querySelectorAll(".chip").forEach(b => b.classList.toggle("on", b.dataset.n === name));
  ST.data = await api.setting_char(name);
  stDraw(same);
}

function mval(k, d = "") { const v = ST.data.manual[k]; return v === undefined || v === null ? d : v; }

async function mset(k, v) {
  ST.data.manual[k] = v;
  await api.setting_set(ST.name, k, v);
  stDraw(true);
}

// ---------- 비교 계산 ----------
function calcSkills(g, c) {
  const rows = g.skills.filter(s => s.lv).map(s => {
    const my = c.levels[s.id] || 0;
    return {name: s.name, kind: s.kind, my, want: s.lv, ok: my >= s.lv, learned: my > 0};
  });
  return {rows, done: rows.filter(r => r.ok).length, total: rows.length};
}

function calcSpec(g, c) {
  const rows = g.skills.filter(s => s.spec && s.spec.length && c.levels[s.id]).map(s => {
    const my = c.spec[s.id] || [];
    const miss = s.spec.filter(x => !my.includes(x));
    return {name: s.name, my, want: s.spec, ok: !miss.length};
  });
  return {rows, done: rows.filter(r => r.ok).length, total: rows.length};
}

function calcStigma(g, c) {
  if (!c.stigma) return {unknown: true, rows: [], done: 0, total: g.stigma.length};
  const rows = g.stigma.map(grp => {
    const has = id => c.stigma.includes(id);
    const opts = grp.opts.map(o => ({...o, on: o.id && c.stigma.includes(o.id), my: o.id ? (c.levels[o.id] || 0) : 0}));
    const on = opts.filter(o => o.on), good = on.filter(o => o.my >= o.lv);   // 장착 + 목표 레벨 이상
    return {pick: grp.pick, opts, ok: good.length >= grp.pick};
  });
  const extra = c.stigma.filter(id => !g.stigma.some(grp => grp.opts.some(o => o.id === id)));
  return {rows, extra, done: rows.filter(r => r.ok).length, total: rows.length};
}

function gradeScore(prefix, wantGrade, wantEnh, autoEnh, gameGrade) {      // 등급+강화 → 0~1 (autoEnh = 패킷으로 읽은 강화)
  const gr = GRADES.indexOf(autoEnh != null ? gameGrade || mval(prefix + "_grade") || wantGrade : mval(prefix + "_grade")),   // 게임에서 읽은 등급이 먼저
    enh = autoEnh != null ? autoEnh : +mval(prefix + "_enh", 0) || 0;
  if (gr < 0) return null;
  const wg = GRADES.indexOf(wantGrade);
  if (gr > wg) return 1;
  if (gr < wg) return 0.5 * clamp01(enh / wantEnh) * (gr + 1) / (wg + 1);
  return clamp01(enh / wantEnh);
}

// 영혼 각인: 내 줄 이름과 기준 추천(부위·열별)을 비교. 열은 내 각인 줄 수로 고름 (아래)
const soulKey = n => String(n).replace(/\[.*?\]/g, "").replace(/%/g, "").replace(/\s+/g, "").toUpperCase();   // PvE/PVE 같은 대소문자 차이 무시
const soulName = n => String(n).replace(/%$/, "").replace(/\[.*?\]/g, "");
const soulOdds = (kind, n) => { const t = (typeof SOUL_ODDS !== "undefined" && SOUL_ODDS[kind]) || {}; return t[soulKey(n)] ?? t["스킬"] ?? 0; };
// 결속 칸에 넣을 추천 {i: 추천 줄 번호, n: 옵션}: 특수옵션 빼고 제일 잘 뜨는 것, 같으면 뒤 순위. "A / B" 는 낀 것이 있으면 그것 (make_setting_guide.py soul_pick 과 같은 규칙)
function soulBind(kind, want, used) {
  const all = want.flatMap((w, i) => (used(w) ? [used(w)] : w.split(" / ")).map(n => ({i, n, o: soulOdds(kind, n)})));
  const easy = all.filter(x => kind === "브로치" || !SOUL_SPECIAL.includes(soulKey(x.n)));
  return (easy.length ? easy : all).reduce((a, b) => b.o > a.o || b.o === a.o && b.i > a.i ? b : a, {i: -1, n: "", o: -1});
}
function soulRows(G, guideSoul) {
  const rows = [];
  if (!G || !guideSoul) return rows;
  for (const p of GEAR_AUTO) {
    const it = G[p], gp = guideSoul[p] || guideSoul[p.replace(/\d$/, "")];
    if (it && p.startsWith("인장") && !(it.soul && it.soul.length)) { rows.push({part: p, fixed: 1}); continue; }
    if (!it || !it.soul || !it.soul.length || !gp) continue;
    // 내 기본 줄 수보다 짧은 열은 다른 등급 장비라 후보에서 뺌 (없으면 전부)
    // 반지: 기준엔 추천 스킬만 있음 → 스킬 줄(+1)만 점수에 넣고 스탯 줄은 회색
    const ring = !!gp["추천 스킬"], scoreLine = x => !x.x && (!ring || String(x.v).startsWith("+"));
    const base = it.soul.filter(scoreLine).length;
    // 줄 수가 같은 열이 여럿이어도 추천 내용이 전부 같음 (9직업 모든 부위 확인, 12-18) → 등급 구분 안 함.
    // 같은 수가 없으면 줄 수 이상 중 가장 짧은 열 (각인을 덜 채운 아이템) → 그래도 없으면 예전처럼 가장 잘 맞는 열
    // 영혼 결속 (12-20): 유일·영웅은 한 줄을 더 넣을 수 있음 = 보라색 추가 칸(x). 아직 없으면 bind → 기준 열은 결속 줄까지 센 수라 +1 로 고름
    const bind = !it.soul.some(x => x.x) && ["유일", "영웅"].includes(tplGrade(it));
    const all = Object.entries(gp).filter(([c]) => c !== "결속"), n = it.soul.length + (bind ? 1 : 0), pool = all;
    // 공유받은 세팅 (12-25): 열 = 그 사람이 낀 장비 하나. 두 개씩 끼는 부위는 결속 칸까지 더 많이 같은 열과 비교. 반지 결속 칸은 따로 적혀 옴 ("없음" = 결속 안 함)
    const shared = !!gp["결속"] || all.some(([c]) => c.startsWith("공유 세팅")), ringX = ring && gp["결속"] ? gp["결속"].flat()[0] : "";
    const same = list => { const rec = new Set(list.flat().map(soulKey)); return it.soul.filter(x => rec.has(soulKey(x.n))).length - Math.abs(list.length - it.soul.length); };
    let cols = pool.filter(([, list]) => list.length === n);
    if (!cols.length) {
      const longer = pool.filter(([, list]) => list.length >= n);
      const m = Math.min(...longer.map(([, list]) => list.length));
      cols = longer.filter(([, list]) => list.length === m);
    }
    if (!cols.length) cols = all.filter(([, list]) => list.length >= base);
    if (!cols.length) cols = all;
    if (shared && !ring) cols = [all.reduce((a, b) => same(b[1]) > same(a[1]) ? b : a)];
    let best = null;
    for (const [col, list] of cols) {
      const rec = new Set(list.flat().map(soulKey));
      const hit = it.soul.map(x => ring && !x.x && !scoreLine(x) ? null : rec.has(soulKey(x.n)));
      const n = it.soul.filter((x, i) => hit[i] && scoreLine(x)).length, den = Math.min(base, list.length) || 1;
      const sc = clamp01(n / den);
      if (!best || sc > best.sc) best = {col, sc, n, den, hit, want: list.map(a => a.join(" / "))};
    }
    const kind = p.replace(/\d$/, ""), mine = it.soul.map(x => soulKey(x.n)), used = w => w.split(" / ").find(o => mine.includes(soulKey(o)));
    const idx = k => best.want.findIndex(w => w.split(" / ").some(o => soulKey(o) === k)), odd = k => soulOdds(kind, k);
    const B = ring ? {i: -1, n: ringX === "없음" ? "" : ringX || ["공격력", "치명타", "명중"].find(o => !it.soul.some(x => !x.x && soulKey(x.n) === o)) || ""} : soulBind(kind, best.want, used);
    const bKey = soulKey(B.n), bAt = it.soul.findIndex(x => soulKey(x.n) === bKey);      // B 가 지금 있는 줄 (-1 = 없음)
    const miss = best.want.filter((w, i) => i !== B.i && !used(w));                       // 아직 없는 추천 (B 빼고, 우선순위 순)
    let k = 0, bFree = bAt < 0 && !!B.n;                                                   // bFree = B 를 새로 넣어야 함
    const swap = it.soul.map((x, i) => scoreLine(x) && best.hit[i] === false && best.sc < 1 ? miss[k++] || (bFree && !ring && !bind && it.soul.some((y, j) => y.x && best.hit[j]) ? (bFree = false, B.n) : "") : "");
    // B 가 계승되는 줄에 있고 더 뽑기 어려운 추천이 비어 있으면 그 줄을 비운 추천으로, B 는 결속 칸으로
    // 다 맞았어도 더 앞 순위 추천이 비어 있으면 '더 좋게' (점수엔 안 넣음): 가장 뒤 순위인 내 줄 → 그 추천
    let better = null, extra = false;
    if (!ring && bAt >= 0 && !it.soul[bAt].x && miss[k] && odd(miss[k].split(" / ")[0]) < odd(B.n)) {
      if (bind || it.soul.some((x, i) => x.x && best.hit[i] === false)) swap[bAt] = miss[k++];      // B 가 결속 칸으로 옮겨 가니 그 줄도 바꿀 줄
      else better = [soulName(it.soul[bAt].n), miss[k++]];
      bFree = true;
    }
    const toBind = () => bFree ? (bFree = false, B.n) : miss[k++] || "";
    let bindHint = "";                                       // 결속 칸에 추천이 있긴 한데 더 쉬운 게 있음 → 작은 글로만
    it.soul.forEach((x, i) => {
      if (!x.x) return;
      const easyRing = ring && (["공격력", "치명타", "명중"].includes(soulKey(x.n)) || ringX === "없음" || soulKey(x.n) === soulKey(ringX));
      if (easyRing) { best.hit[i] = true; return; }
      if (best.hit[i] === false) { swap[i] = toBind(); extra = extra || !!swap[i]; }
      else if (B.n && soulKey(x.n) !== bKey && !swap.includes(B.n) && odd(x.n) * 1.5 <= odd(B.n)) bindHint = B.n;
    });
    const noBind = shared && (ring ? ringX === "없음" : best.want.length <= it.soul.length && !bFree && !miss[k]);      // 공유한 사람도 결속을 안 한 장비
    const bindTo = bind && !noBind ? toBind() : null;
    if (!better && best.sc >= 1 && miss[k]) {
      const last = it.soul.filter((x, i) => scoreLine(x) && best.hit[i] && !swap[i]).sort((a, b) => idx(soulKey(b.n)) - idx(soulKey(a.n)))[0];
      if (last && best.want.indexOf(miss[k]) < idx(soulKey(last.n))) better = [soulName(last.n), miss[k]];
    }
    best.mark = best.den;                                    // 추천 글에서 빨강으로 볼 범위 (반지 추천 목록엔 결속 칸이 없음)
    it.soul.forEach((x, i) => { if (x.x && (best.hit[i] || swap[i])) { best.den++; if (best.hit[i]) best.n++; } });
    if (bindTo !== null) best.den++;
    if (!ring) best.mark = best.den;
    best.sc = clamp01(best.n / best.den);
    if (shared && best.sc >= 1) { better = null; bindHint = ""; const x = it.soul.find(x => x.x); B.i = x ? idx(soulKey(x.n)) : -1; }      // 그 사람과 같은 옵션이면 더 권하지 않음
    rows.push({part: p, lines: it.soul, ...best, swap, better, bindTo, bindAt: B.i, bindHint, ringBind: ring && ringX !== "없음" ? B.n || "공격력" : "", todo: extra || bindTo !== null});
  }
  return rows;
}

// 아르카나: 기준의 추천 옵션 맞춤이 핵심. 성배~천칭 = 추천 스킬·레벨, 열쇠~등불 = 기준 파일의 옵션 후보 (arcana_pool, 없으면 비교 안 함)
const SMALL4 = ["열쇠", "모래시계", "주사위", "등불"];
const arcPool = p => (ST.data && ST.data.guide && (ST.data.guide.arcana_pool || {})[p]) || null;      // 공유받은 세팅이면 그 사람이 낀 옵션
const ARC_POOL_GOAL = 2;
const SEP = '<b class="sep">/</b>';   // 옵션 사이 구분
const arcKey = n => soulKey(n).toUpperCase();
// 기준 세트 글 "불굴 2(성배·양피지) + 징벌 4(나침반·…)" → {성배: "불굴", …} (부위 이름 옆에 표시)
function arcSet(g) {
  const out = {};
  for (const m of String((g && g.arcana_set) || "").matchAll(/(수호|징벌|불굴)\s*\d?\(([^)]+)\)/g))
    m[2].split("·").forEach(p => { out[p.trim()] = m[1]; });
  return out;
}
// 낀 아르카나의 세트. 12-20 전에 저장된 기록엔 없음 → 주신 스탯으로 하나로 정해질 때만 (아니면 null = 모름, 다시 접속하면 채워짐)
const ARC_MAIN_SET = {"성배": {"공간": "징벌"}, "양피지": {"생명": "수호"}, "나침반": {"죽음": "징벌"}, "종": {"파괴": "징벌"}, "거울": {"환상": "수호"},
  "천칭": {"파괴운명": "징벌", "정의생명": "수호", "생명파괴": "불굴"}};
const arcMySet = a => a.set || (ARC_MAIN_SET[a.part] || {})[(a.main || []).map(x => x[0].replace(/\[.*/, "")).join("")] || null;
// 열쇠·모래시계·주사위·등불은 어느 세트든 기본 옵션이 같아 개수만 맞으면 됨 (최종 불굴 2·수호 4·징벌 4) → 낀 것을 최대한 그대로 두고 모자란 개수만 바꿈.
// 남는 세트가 있으면 추천 옵션이 적고 강화가 낮은 것부터 바꾸라고 함
function arcWant(c, g) {
  const out = arcSet(g), free = SMALL4.filter(p => out[p]), left = {}, mine = {};
  free.forEach(p => { left[out[p]] = (left[out[p]] || 0) + 1; });
  (c.arcana_opt || []).forEach((a, i) => {
    if (!a || !free.includes(a.part)) return;
    const pk = new Set((arcPool(a.part) || []).map(arcKey));
    mine[a.part] = {set: arcMySet(a), q: Math.min(ARC_POOL_GOAL, a.opts.filter(o => pk.has(arcKey(o.n))).length) * 10 + Math.min(5, (c.arcana || [])[i] || 0)};
  });
  const rest = free.filter(p => !mine[p] || !mine[p].set), bad = [];
  free.filter(p => !rest.includes(p)).sort((a, b) => mine[b].q - mine[a].q).forEach(p => {
    if (left[mine[p].set] > 0) { left[mine[p].set]--; out[p] = mine[p].set; } else bad.push(p);
  });
  const todo = [...bad, ...rest].filter(p => left[out[p]] > 0 ? (left[out[p]]--, false) : true);       // 바꿀 칸·빈 칸·모르는 칸: 되도록 기준에 적힌 세트
  todo.forEach(p => { const s = Object.keys(left).find(k => left[k] > 0); left[s]--; out[p] = s; });
  return out;
}
// 부위 이름 옆 세트 글: 맞으면 (불굴), 다르면 빨강 "징벌→불굴"
const arcSetHtml = (r, want) => !want ? "" : r && r.setBad ? `<u class="setx">${esc(r.setBad)}→${want}</u>` : "";
function arcRows(c, guideOpts, sets) {
  if (!c.arcana_opt) return [];
  return c.arcana_opt.map((a, i) => {
    if (!a) return null;
    const enh = (c.arcana || [])[i] || 0;
    const want = (guideOpts || {})[a.part];
    let opt, hit, rec, more = null, recMiss = [], need = [], up = [];   // need = 추천인데 안 낀 것, up = 줄마다 바꿀 목표 레벨 (0 = 그대로)
    if (want) {                                 // 스킬: 추천 스킬별 (내 레벨, 추천 레벨) 중 작은 쪽 합 / 추천 레벨 합
      const my = {};
      a.opts.forEach(o => { my[arcKey(o.n)] = o.lv || 0; });
      const tot = want.reduce((s, [, lv]) => s + lv, 0) || 1;
      opt = want.reduce((s, [n, lv]) => s + Math.min(my[arcKey(n)] || 0, lv), 0) / tot;
      const wk = new Set(want.map(([n]) => arcKey(n)));
      hit = a.opts.map(o => wk.has(arcKey(o.n)));
      rec = want.map(([n, lv]) => `${n} ${lv}`);
      recMiss = want.map(([n, lv]) => (my[arcKey(n)] || 0) < lv);   // 추천 레벨에 못 미친 스킬 = 빨강
      const wl = Object.fromEntries(want.map(([n, lv]) => [arcKey(n), lv]));
      need = want.filter(([n]) => !(arcKey(n) in my)).map(([n, lv]) => `${n} ${lv}`);
      // 레벨 합이 정해져 있어서 하나를 올리려면 넘친 줄을 내려야 함 → 올릴 것·내릴 것 둘 다 (모자란 게 있을 때만)
      up = a.opts.map(o => { const w = wl[arcKey(o.n)]; return w && recMiss.some(Boolean) && (o.lv || 0) !== w ? w : 0; });
    } else if (arcPool(a.part)) {             // 작은 부위: 추천 옵션이 2줄 이상이면 완료. more = 더 필요한 줄 수 (스킬 부위는 null)
      const pk = new Set(arcPool(a.part).map(arcKey));
      hit = a.opts.map(o => pk.has(arcKey(o.n)));
      more = Math.max(0, ARC_POOL_GOAL - hit.filter(Boolean).length);
      opt = 1 - more / ARC_POOL_GOAL;
      rec = arcPool(a.part);
      const mk = new Set(a.opts.map(o => arcKey(o.n)));
      need = rec.filter(n => !mk.has(arcKey(n)));
    } else return null;
    const goalE = Math.min(5, ((ST.data.guide || NO_STD).arcana_enh || {})[a.part] ?? 5);      // 강화 목표: 공유받은 세팅이면 그 사람 강화, 아니면 5
    const ws = (sets || {})[a.part], ms = arcMySet(a), setBad = ws && ms && ms !== ws ? ms : "";   // 세트가 기준과 다르면 ✓ 안 줌 (점수 20% 깎음)
    return {...a, setBad, enh, opt, hit, rec, recMiss, need, more, up, goalE, sc: (0.8 * opt + 0.2 * (goalE ? Math.min(enh, goalE) / goalE : 1)) * (setBad ? 0.8 : 1)};
  }).filter(Boolean);
}

function calcManual() {
  const has = keys => keys.some(k => ST.data.manual[k] !== undefined && ST.data.manual[k] !== "");
  const out = {}, c = ST.data.char, G = c.gear || null;
  out.auto = {arcana: !!c.arcana, gear: !!G, pend: !!(G && G["펜던트"]), amu: !!(G && G["아뮬렛"]), belt: !!(G && G["허리띠"]), wing: !!c.wing};
  const arcK = ARCANA.map(a => "arc_" + a);
  out.arcSets = arcWant(c, ST.data.guide || NO_STD);
  out.arcRows = arcRows(c, (ST.data.guide || NO_STD).arcana_opts, out.arcSets);
  out.arcana = out.arcRows.length ? out.arcRows.reduce((s, r) => s + r.sc, 0) / out.arcRows.length : null;
  const gearK = GEAR.flatMap(p => ["gear_" + p + "_grade", "gear_" + p + "_enh", "gear_" + p + "_brk"]);
  const ga = G ? GEAR_AUTO.filter(p => G[p]) : [];
  out.gear = ga.length ? ga.reduce((s, p) => {
    const v = G[p].v, x = splitEnh(gearGrade(p, v), v, p);
    return s + clamp01(v / (x.top + 5));
  }, 0) / ga.length : has(gearK) ? GEAR.reduce((s, p) => {
    const gr = mval("gear_" + p + "_grade", "유일"), e = +mval("gear_" + p + "_enh", 0) || 0, b = +mval("gear_" + p + "_brk", 0) || 0;
    const top = gr === "영웅" ? 20 : 15;
    return s + clamp01((Math.min(e, top) + Math.min(b, 5)) / (top + 5));
  }, 0) / GEAR.length : null;
  out.soulRows = soulRows(G, (ST.data.guide || NO_STD).soul);
  out.auto.soul = out.soulRows.length > 0;
  const scored = out.soulRows.filter(r => !r.fixed);
  out.soul = out.auto.soul && scored.length ? scored.reduce((a, r) => a + r.sc, 0) / scored.length : null;
  // 아뮬렛·허리띠·펜던트·날개: 정해진 기준 없음 (12-22) → 점수 없이 읽은 값만 보여 줌
  out.amu = out.belt = out.pend = out.acc = out.wing = null;
  return out;
}

// f = 달성 0~1, null = 아직 안 읽음. need = 부족한 내용 한 줄. 팔찌(주신)는 영혼 각인 안에서 한 번만 계산 (12-20)
function stItems(D) {
  const g = D.guide || NO_STD, c = D.char;
  const sk = calcSkills(g, c), sp = calcSpec(g, c), sg = calcStigma(g, c), m = calcManual();
  const low = rows => rows.filter(r => !r.fixed && r.sc < 0.99).length;
  const has = o => !!o && Object.keys(o).length > 0;
  const items = [
    {k: "lv", label: "스킬 레벨", f: sk.total ? sk.done / sk.total : null, nostd: !sk.total, need: `레벨이 모자란 스킬 ${sk.total - sk.done}개`},
    {k: "spec", label: "특화", f: sp.total ? sp.done / sp.total : null, nostd: !g.skills.some(s => s.spec && s.spec.length), need: `추천과 다른 스킬 ${sp.total - sp.done}개`},
    {k: "stig", label: "스티그마", f: sg.unknown || !sg.total ? null : sg.done / sg.total, nostd: !g.stigma.length, need: `안 맞는 스티그마 ${sg.total - sg.done}개`},
    {k: "arc", label: "아르카나", f: m.arcana, nostd: !has(g.arcana_opts) && !has(g.arcana_pool), need: `덜 맞은 부위 ${low(m.arcRows)}개`},
    {k: "soul", label: "영혼 각인", f: m.soul, nostd: !has(g.soul), need: `덜 맞은 부위 ${low(m.soulRows)}개`},
    {k: "acc", label: "아뮬렛·허리띠·펜던트", f: null, info: true},
    {k: "wing", label: "날개", f: null, info: true},
  ];
  items.forEach(x => { if (x.nostd) x.f = null; });
  const want = items.filter(x => !x.info && !x.nostd), read = want.filter(x => x.f !== null);
  return {items, sk, sp, sg, m, total: read.reduce((a, x) => a + x.f, 0) / (read.length || 1), read: read.length, none: !want.length,
    few: read.length < want.length ? `${want.length}개 중 ${read.length}개만 읽음` : ""};
}
const NO_STD = {skills: [], stigma: [], arcana_set: "", arcana_opts: {}, soul: {}, wings: []};     // 기준을 안 골랐을 때 (비교할 것 없음)
const stPct = f => f >= 1 ? 100 : Math.min(99, Math.round(f * 100));      // 99.6% 를 100% 로 안 보이게

// ---------- 내 명중·치명타·강타 (12-22: 던전별 기준 표는 뺌 → 내 값만) — 점수에는 안 넣음 ----------
// 합계 = 스탯창 명중 + PVE 명중 + 막기 관통 / 스탯창 치명타 + 전방(후방) 치명타
function hcMine(D) {
  const h = D.hc;
  if (!h) return null;
  const pos = D.pos || (h.front <= h.back ? "전방" : "후방");         // 위치가 정해지지 않은 직업은 낮은 쪽
  const add = pos === "전방" ? h.front : h.back;
  return {hit: h.hit + h.pve + h.pen, crit: h.crit + add, hard: h.hard || 0, hardOf: h.hard == null ? "접속하면 채워져요" : "스탯창 강타", hardTx: h.hard == null ? "-" : (h.hard / 100).toFixed(2) + "%", ts: h.ts,
    hitOf: `스탯창 ${h.hit} + PVE ${h.pve} + 막기 관통 ${h.pen}`, critOf: `스탯창 ${h.crit} + ${pos} ${add}`};
}
function hcBoxes(D) {
  const my = hcMine(D);
  const box = (label, v, of) => `<div class="hc-b"><span>${label}</span><div><b>${v}</b></div><i>${of}</i></div>`;
  return my ? `<div class="hc-g">${box("명중", my.hit, my.hitOf)}${box("치명타", my.crit, my.critOf)}${box("강타", my.hardTx, my.hardOf)}</div>`
    : `<div class="hc-no">아직 못 읽었어요. 이 캐릭터로 접속하면 채워져요.</div>`;
}
function cpDraw() { const el = $("st-cp"); if (el) el.innerHTML = ST.data.cp ? `전투력 <b>${ST.data.cp.toLocaleString()}</b>` : ""; }
function hcDraw() {
  const D = ST.data, el = $("st-hc");
  if (!el || !D) return;
  el.innerHTML = `<div class="hc"><div class="hc-h"><b>내 명중·치명타·강타</b></div>${hcBoxes(D)}<div class="hc-n">지금 걸린 버프 포함</div></div>`;
}

// ---------- 그리기 ----------
function card(id, title, sub, body) {
  return `<div class="st-card" id="${id}"><div class="st-ct"><b>${title}</b><span>${sub || ""}</span></div>${body}</div>`;
}

// 표: 모자란 줄만 보이고, 다 된 줄은 접힘 (누르면 펼침). rows = [[다 됐는지, html]]
// 줄은 첫 칸 글(부위·스킬 이름)로 기억 → 새로 그려져도 유지. 항목(tab)마다 따로
const PICK = {};
const pickKey = r => { const e = r.querySelector("td,.k,.p") || r; return (e.firstChild || e).textContent.trim(); };
function pickShow(box, sel, tab) {
  const rows = [...box.querySelectorAll(sel)].filter(r => !r.querySelector("th")), want = PICK[tab];
  const hit = want && rows.some(r => pickKey(r) === want);        // 접혀서 안 보이는 줄이면 흐리게 하지 않음
  rows.forEach(r => { r.classList.add("pk"); r.classList.toggle("pk-on", !!hit && pickKey(r) === want); r.classList.toggle("pk-dim", !!hit && pickKey(r) !== want); });
}
function pickBind(box, sel, tabOf) {
  box.addEventListener("click", e => {
    const r = e.target.closest(sel);
    if (!r || !r.classList.contains("pk") || e.target.closest("button,input,select,label,a")) return;
    const t = tabOf(), k = pickKey(r);
    PICK[t] = PICK[t] === k ? null : k;
    pickShow(box, sel, t);
  });
}

function foldTab(head, rows, what) {
  const bad = rows.filter(r => !r[0]), ok = rows.filter(r => r[0]), show = ST.open ? [...bad, ...ok] : bad;
  return (show.length ? `<table class="st-tab"><tr>${head.map(x => `<th>${x}</th>`).join("")}</tr>${show.map(r => r[1]).join("")}</table>` : "") +
    (ok.length ? `<button class="st-fold">✓ ${bad.length ? `다 된 ${what} ${ok.length}개` : `${what} ${ok.length}개 다 됐어요`} — 누르면 ${ST.open ? "접기" : "펼치기"}</button>` : "");
}

function stPick(k) {
  ST.tab = k; ST.open = false;
  try { localStorage.setItem("st_tab", k); } catch (e) {}
  stDraw(true);
}

function stDraw(keepScroll) {
  const D = ST.data;
  if (!D) return;
  const c = D.char, g = D.guide || NO_STD;
  $("st-head").innerHTML = `<b>${esc(c.name)}</b> <span>${esc(D.cls || "직업 모름")}${c.server ? " · " + esc(c.server) : ""}</span> <span id="st-cp"></span>
    <em>${c.src === "패킷" ? "게임에서 읽음" : esc(c.src)} ${esc((c.ts || "").slice(5, 16))}</em>` +
    (!c.gear ? `<div class="st-old">장비 정보가 아직 없어요. 데바가이드를 켠 채로 이 캐릭터로 접속하면 아르카나·영혼 각인까지 채워져요.</div>`
      : !c.arcana_opt ? `<div class="st-old">예전 버전으로 읽은 기록이에요. 이 캐릭터로 다시 접속하면 아르카나 옵션이 채워져요.</div>` : "");
  if (D.stdOther) $("st-head").innerHTML += `<div class="st-old">고른 기준은 ${esc(D.stdOther)} 세팅이라 이 캐릭터와 직업이 달라요. 이 직업 세팅 파일을 불러오거나 직접 만들어 주세요.</div>`;
  cpDraw();
  if (typeof SE !== "undefined" && SE) { $("st-sum").innerHTML = ""; stdEditDraw(); return; }   // 기준 편집 중 (std_edit.js)
  const R = stItems(D), {sk, sp, sg, m} = R;
  if (ST.tab !== "pet" && !R.items.some(x => x.k === ST.tab)) ST.tab = "lv";
  const low = R.items.filter(x => x.f !== null && x.f < 1).sort((a, b) => a.f - b.f).slice(0, 3);
  const col = f => f === null ? "unk" : f >= 1 ? "ok" : f <= 0 ? "bad" : "";

  const petTile = () => `<button class="st-tile pt-tile ${petSum(D) ? "" : "unk"} ${ST.tab === "pet" ? "on" : ""}" data-k="pet"><span id="pt-tl">펫 이해도${petSum(D) ? ` · ${esc(petSum(D).label)}` : ""}</span><b id="pt-tile">${petSum(D) ? petSum(D).text : "안 읽음"}</b></button>`;
  // 기준 없음을 고르면 달성률 대신 안내 + 버튼. 아래 칸들은 내 값만 보여 줌
  const noStd = !D.guide || R.none;
  $("st-sum").innerHTML = noStd ? `<div class="st-nostd"><div><b>비교할 기준이 없어요</b>
        <span>위 목록에서 랭커 기준을 고르거나 받은 세팅 파일을 불러오면 내 세팅과 항목마다 비교해 드려요.<br>지금은 게임에서 읽은 내 값만 보여요.</span></div>
        <button class="btn go" id="ns-in">세팅 불러오기</button><button class="btn" id="ns-ed">기준 직접 만들기</button></div>
    <div id="st-hc"></div>
    <div class="st-tiles">${R.items.map(x => `<button class="st-tile unk ${x.k === ST.tab ? "on" : ""}" data-k="${x.k}"><span>${x.label}</span><b>${x.info || x.nostd ? "보기" : "안 읽음"}</b></button>`).join("")}${petTile()}</div>`
    : `<div class="st-todo"><div class="st-tot"><b>${stPct(R.total)}%</b><span>전체 달성</span>${R.few ? `<em>${R.few}</em>` : ""}</div>
      <div class="st-low"><h3>가장 부족한 것</h3>${low.map((x, i) => `<button class="st-td" data-k="${x.k}"><i>${i + 1}</i><b>${x.label}</b><span>${x.need.split(" · ").map(t => `<u>${esc(t)}</u>`).join(" · ")}</span><em class="${col(x.f)}">${stPct(x.f)}%</em></button>`).join("")
        || `<div class="st-okl">✓ 읽은 항목은 다 됐어요</div>`}</div></div>
    <div id="st-hc"></div>
    <div class="st-tiles">${R.items.map(x => `<button class="st-tile ${col(x.f)} ${x.k === ST.tab ? "on" : ""}" data-k="${x.k}"><span>${x.label}</span><b>${x.info ? "보기" : x.nostd ? "기준 없음" : x.f === null ? "안 읽음" : x.f >= 1 ? "✓" : stPct(x.f) + "%"}</b></button>`).join("")}${petTile()}</div>`;
  hcDraw();
  if ($("ns-in")) $("ns-in").onclick = () => $("sh-in") && $("sh-in").click();
  if ($("ns-ed")) $("ns-ed").onclick = () => stdEditStart();
  $("st-sum").querySelectorAll("[data-k]").forEach(b => b.onclick = () => stPick(b.dataset.k));

  const y = document.querySelector("main").scrollTop;
  const mark = ok => ok ? '<i class="ok">✓</i>' : '<i class="bad">✕</i>';
  const H = {};
  H.lv = () => card("sc-lv", "스킬 레벨", "", foldTab(["스킬", "내 레벨", "목표", ""], sk.rows.map(r => [r.ok,
    `<tr class="${r.ok ? "ok" : "bad"}"><td>${esc(r.name)}<small>${r.kind}</small></td><td>${r.learned ? r.my : "안 배움"}</td><td>${r.want}</td>
      <td>${r.ok ? mark(1) : `<i class="bad">-${r.want - r.my}</i>`}</td></tr>`]), "스킬"));
  H.spec = () => card("sc-spec", "특화", "빨강 = 켜야 할 번호", foldTab(["스킬", "내 특화", "추천", ""], sp.rows.map(r => [r.ok,
    `<tr class="${r.ok ? "ok" : "bad"}"><td>${esc(r.name)}</td><td>${r.my.join("·") || "-"}</td>
      <td>${r.want.map(x => r.my.includes(x) ? x : `<u>${x}</u>`).join("·")}</td><td>${mark(r.ok)}</td></tr>`]), "스킬"));
  H.stig = () => card("sc-stig", "스티그마", sg.unknown ? "게임 접속(캐릭터 선택) 때 확인돼요" : "추천을 장착했고 레벨이 목표 이상이면 ✓",
    sg.unknown ? "" : foldTab(["추천", "장착·레벨", ""], sg.rows.map(r => [r.ok,
      `<tr class="${r.ok ? "ok" : "bad"}"><td>${r.pick < r.opts.length ? `<b class="sg-p">아래 ${r.opts.length}개 중 ${r.pick}개만 맞추면 돼요</b>` + r.opts.map(o =>
        `<div class="sg-o"><span class="${o.on ? "on" : "off"}">${esc(o.name)}</span><i>${o.on ? `레벨 ${o.my} / 목표 ${o.lv}` : `안 낌 / 목표 ${o.lv}`}</i>${o.note ? `<small>${esc(o.note)}</small>` : ""}</div>`).join("")
        : r.opts.map(o => `<span class="${o.on ? "on" : "off"}">${esc(o.name)}${o.note ? `<small>${esc(o.note)}</small>` : ""}</span>`).join("")}</td>
        <td>${r.pick < r.opts.length ? `${Math.min(r.pick, r.opts.filter(o => o.on && o.my >= o.lv).length)}/${r.pick}개` : r.opts.filter(o => o.on).map(o => `${o.my}/${o.lv}`).join(", ") || "안 낌"}</td><td>${mark(r.ok)}</td></tr>`]), "추천") +
      (sg.extra.length ? `<div class="st-note">추천에 없는 스티그마 ${sg.extra.length}개 장착</div>` : ""));

  const sel = (k, opts, d) => `<select data-k="${k}">${["", ...opts].map(o => `<option ${String(mval(k, d)) === String(o) ? "selected" : ""} value="${esc(o)}">${o === "" ? "-" : esc(o)}</option>`).join("")}</select>`;
  const num = (k, max) => `<input type="number" min="0" max="${max}" data-k="${k}" value="${esc(mval(k))}">`;
  const chk = (k, label, sub) => `<label class="st-chk ${mval(k, false) ? "on" : ""}"><input type="checkbox" data-k="${k}" ${mval(k, false) ? "checked" : ""}>${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ""}</label>`;

  H.arc = () => m.arcRows.length ? card("sc-arc", "아르카나", "초록 = 맞음 · 주황 = 레벨 바꾸기 · 빨강 = 바꿀 옵션·모자란 추천 · 열쇠·모래시계·주사위·등불은 추천 2줄이면 완료",
    foldTab(["부위", "강화", "내 옵션", "맞춤"], m.arcRows.map(r => [r.sc >= 0.99,
      `<tr class="${r.sc >= 0.99 ? "ok" : "bad"}"><td>${esc(r.part)}${r.setBad ? arcSetHtml(r, m.arcSets[r.part]) : m.arcSets[r.part] ? `<small class="st-set">(${esc(m.arcSets[r.part])})</small>` : ""}</td><td><b class="${r.enh >= 5 ? "ok" : "bad"}">+${r.enh}</b></td><td>${r.opts.map((o, i) =>
      `<span class="${r.up[i] ? "chg" : r.hit[i] ? "on" : r.more !== null ? "off" : "bad"}" title="${esc(o.v ?? "")}">${esc(o.n.replace(/%$/, ""))}${o.lv != null ? " " + o.lv : ""}${r.up[i] ? "→" + r.up[i] : ""}</span>`).join(SEP)}<small>${r.more ? `<u style="color:var(--orange)">추천 옵션 ${r.more}개 더</u>: ` : "추천: "}${r.rec.map((t, i) => r.recMiss[i] ? `<u>${esc(t)}</u>` : esc(t)).join(" · ")}</small></td>
      <td>${Math.round(r.opt * 100)}%</td></tr>`]), "부위"))
    : c.arcana ? card("sc-arc", "아르카나", "게임에서 읽음 · 장착 칸 10개 강화 단계 (목표 +5)", `<div class="st-grid5">` +
    c.arcana.map((v, i) => `<div class="st-in"><span>칸 ${i + 1}</span><b class="${(v || 0) >= 5 ? "ok" : "bad"}">+${v ?? "?"}</b></div>`).join("") + `</div>` +
    `<div class="st-note">추천 세트: ${esc(g.arcana_set)}</div>`)
  : card("sc-arc", "아르카나", "부위별 강화 단계 (목표 +5)", `<div class="st-grid5">` +
    ARCANA.map(a => `<label class="st-in"><span>${a}</span>${sel("arc_" + a, [0, 1, 2, 3, 4, 5])}</label>`).join("") + `</div>` +
    `<div class="st-note">추천 세트: ${esc(g.arcana_set)}</div>`);
  // 추천 줄: 우선순위 앞쪽(내 줄 수만큼) 중 내 각인에 없는 옵션은 빨강 (대체 "A / B" 는 하나라도 있으면 있음)
  const wantHtml = r => { const mk = new Set(r.lines.map(x => soulKey(x.n)));
    return r.want.map((w, i) => r.sc >= 1 || i >= r.mark || w.split(" / ").some(o => mk.has(soulKey(o))) ? wantOne(r, w, i) : `<u>${wantOne(r, w, i)}</u>`)
      .map((h, i) => [h, i === r.bindAt]).sort((a, b) => a[1] - b[1]).map(x => x[0]).join(" · ") +      // 결속 옵션은 늘 맨 뒤 (12-25)
     
      (r.ringBind ? ` · <b class="bind">결속</b> ${esc(r.ringBind)}` : ""); };
  const wantOne = (r, w, i) => i === r.bindAt ? `<b class="bind">결속</b> ${esc(w)}` : esc(w);
  const bindHtml = r => r.bindTo == null ? "" : SEP + `<span class="bind">+ 영혼 결속${r.bindTo ? ` → ${esc(r.bindTo)}` : ""}</span>`;
  H.soul = () => m.auto.soul ? card("sc-soul", "영혼 각인", "팔찌(주신)까지 전부 · 초록 = 맞음 · 빨강→주황 = 이 줄을 이걸로 바꾸기",
    (m.soulRows.some(r => r.bindTo != null) ? `<div class="bindnote"><b>+ 영혼 결속</b> = 아직 결속을 안 한 부위예요. 결속해서 이 옵션을 넣으세요. 결속 줄은 장비 계승 때 안 넘어가서, 다시 뽑기 쉬운 옵션을 추천해요. 각인율 100%에서 현자의 돌: 계시 2개 + 키나 100만.</div>` : "") +
    foldTab(["부위", "내 각인", "맞춘 열", ""], m.soulRows.map(r => [r.fixed || r.sc >= 1 && !r.todo,
      r.fixed ? `<tr><td>${esc(r.part)}</td><td colspan="3"><small>각인 줄 없음 · 전승(파란) 인장은 옵션 고정, 유일부터 각인으로 바꿀 수 있음</small></td></tr>` : `<tr class="${r.sc >= 1 ? "ok" : "bad"}"><td>${esc(r.part)}</td><td>${r.lines.map((x, i) => [x, i]).sort((a, b) => (a[0].x ? 1 : 0) - (b[0].x ? 1 : 0)).map(([x, i]) =>
      `<span class="${r.hit[i] ? "on" : r.hit[i] === null ? "" : "bad"}${x.x ? " xtra" : ""}" title="${esc(x.v)}${x.x ? " · 추가 칸" : ""}">${esc(x.n.replace(/%$/, ""))}${r.swap[i] ? `<b class="to">→${esc(r.swap[i])}</b>` : ""}</span>`).join(SEP)}${bindHtml(r)}<small>추천: ${wantHtml(r)}${r.better ? ` <i class="bt">더 좋게: ${esc(r.better[0])}→${esc(r.better[1])}</i>` : ""}${r.bindHint ? ` <i class="bt">결속 줄엔 ${esc(r.bindHint)}이(가) 좋아요</i>` : ""}</small></td>
      <td><small>${esc(r.col)}</small></td><td>${r.n}/${r.den}</td></tr>`]), "부위"))
    : card("sc-soul", "영혼 각인", "", `<div class="st-note">이 캐릭터의 영혼 각인을 아직 못 읽었어요. 데바가이드를 켠 채로 접속하면 채워져요.</div>`);
  const gradeRow = (k, label, goal, part, defGrade) => {
    const a = c.gear && c.gear[part];
    if (a) {                                   // 등급은 아이템 번호로, 강화+돌파 합계는 등급 최대 강화(유일 15·영웅 20)로 나눔
      const tgr = tplGrade(a), gr = tgr || mval(k + "_grade") || defGrade, x = splitEnh(gr, a.v, part);
      return `<div class="st-line"><span>등급</span>${tgr ? `<b class="st-auto">${tgr}</b>` : sel(k + "_grade", GRADES, gr)}<span>강화</span><b class="st-auto">+${x.e}${x.b ? ` ◆${x.b}` : ""}</b><i class="st-hand">게임에서 읽음</i></div>`;
    }
    return `<div class="st-line"><span>${label}</span>${sel(k + "_grade", GRADES, "")}<span>+</span>${num(k + "_enh", 20)}</div>`;
  };
  const accRow = (k, name, gr) => `<div class="acc-r"><h4>${name}</h4>${gradeRow(k, "등급·강화", "", name, gr)}</div>`;
  H.acc = () => card("sc-acc", "아뮬렛·허리띠·펜던트", "정해진 기준 없음 · 읽은 값만 (점수에 안 넣음)",
    accRow("amu", "아뮬렛", "영웅") + accRow("belt", "허리띠", "영웅") + accRow("pend", "펜던트", "유일")) + rune();
  H.wing = () => card("sc-wing", "날개", "정해진 기준 없음 · 읽은 값만 (점수에 안 넣음)",
    (c.wing ? `<div class="st-line"><span>낀 날개 강화</span><b class="st-auto">+${c.wing.lv ?? "?"}</b><i class="st-hand">게임에서 읽음 · 가진 날개 ${c.wing.owned}개</i></div>`
    : `<div class="st-line"><span>낀 날개 강화</span><span>+</span>${num("wing_enh", 30)}</div>`) +
    ((g.wings || []).filter(Boolean).length ? `<div class="st-note">고른 기준의 추천 날개: ${g.wings.filter(Boolean).map((w, i) => `${i + 1}. ${esc(w)}`).join(" · ")}</div>` : ""));
  const runes = ["룬1", "룬2"].filter(p => c.gear && c.gear[p]);
  const rune = () => !runes.length ? "" : card("sc-rune", "룬", "정해진 기준 없음 · 높을수록 좋음 (점수에 안 넣음)", runes.map(p => {
    const it = c.gear[p], gr = tplGrade(it), x = splitEnh(gr || "유일", it.v);
    return `<div class="st-line"><span>${p}</span>${gr ? `<b class="st-auto">${gr}</b>` : ""}<span>강화</span><b class="st-auto">+${x.e}${x.b ? ` ◆${x.b}` : ""}</b><i class="st-hand">게임에서 읽음</i></div>`;
  }).join(""));
  H.pet = () => card("sc-pet", "펫 이해도", "계정 공용 · 전체 %에는 안 넣음", `<div id="pt-box"></div>`);
  const petDraw = () => { $("pt-box").innerHTML = petHtml(D); petBind($("pt-box"), D, petDraw); const t = $("pt-tile"), q = petSum(D); if (t && q) { t.textContent = q.text; $("pt-tl").textContent = `펫 이해도 · ${q.label}`; } };
  // 기준에 없는 항목 = 게임에서 읽은 내 값만 (12-22, 비교 없음)
  const nm = id => (D.skn || {})[id] || "#" + id, inSkel = id => ((D.skel && D.skel.skills) || []).some(s => s.id === id);
  const mine = (arr, none) => arr.length ? `<div class="st-mine">${arr.map(x => `<span>${x}</span>`).join("")}</div>` : `<div class="st-note">${none || "아직 못 읽었어요. 이 캐릭터로 접속하면 채워져요."}</div>`;
  const MY = {
    lv: () => card("sc-lv", "스킬 레벨", "기준 없음 · 배운 스킬과 내 레벨", mine(Object.entries(c.levels || {}).filter(([id, v]) => v && inSkel(id))
      .sort((a, b) => b[1] - a[1]).map(([id, v]) => `${esc(nm(id))} <b>${v}</b>`))),
    spec: () => card("sc-spec", "특화", "기준 없음 · 켠 특화 번호", mine(Object.entries(c.spec || {}).filter(([, v]) => v && v.length)
      .map(([id, v]) => `${esc(nm(id))} <b>${v.join("·")}</b>`))),
    stig: () => card("sc-stig", "스티그마", "기준 없음 · 낀 스티그마와 레벨", mine((c.stigma || []).map(id => `${esc(nm(id))} <b>${(c.levels || {})[id] || "?"}</b>`))),
    arc: () => card("sc-arc", "아르카나", "기준 없음 · 부위마다 내 옵션", mine((c.arcana_opt || []).map((a, i) => a && `<em>${esc(a.part)} +${(c.arcana || [])[i] || 0}</em> ` +
      a.opts.map(o => esc(o.n.replace(/%$/, "")) + (o.lv != null ? " " + o.lv : "")).join(" · ")).filter(Boolean))),
    soul: () => card("sc-soul", "영혼 각인", "기준 없음 · 부위마다 내 각인", mine(GEAR_AUTO.filter(p => c.gear && c.gear[p] && (c.gear[p].soul || []).length)
      .map(p => `<em>${esc(p)}</em> ` + c.gear[p].soul.map(x => esc(soulName(x.n))).join(" · ")))),
  };
  R.items.forEach(x => { if (x.nostd) H[x.k] = MY[x.k]; });
  const cmp = D.std && ["lv", "spec", "stig", "arc", "soul"].includes(ST.tab) && !(R.items.find(x => x.k === ST.tab) || {}).nostd;
  $("st-detail").innerHTML = H[ST.tab]() + (cmp ? `<div class="st-note">비교 기준: ${esc(D.std)}${D.source && !D.source.startsWith(D.std) ? " · " + esc(D.source) : ""}</div>` : "");
  if (ST.tab === "pet") petDraw();
  if (keepScroll) document.querySelector("main").scrollTop = y;
  if (!ST.pickOn) { ST.pickOn = true; pickBind($("st-detail"), ".st-tab tr", () => ST.tab); }
  pickShow($("st-detail"), ".st-tab tr", ST.tab);
  const fold = $("st-detail").querySelector(".st-fold");
  if (fold) fold.onclick = () => { ST.open = !ST.open; stDraw(true); };

  $("st-detail").querySelectorAll("select[data-k]").forEach(e => e.onchange = () => mset(e.dataset.k, e.value));
  $("st-detail").querySelectorAll("input[type=number][data-k]").forEach(e => e.onchange = () => mset(e.dataset.k, e.value === "" ? "" : +e.value));
  $("st-detail").querySelectorAll("input[type=checkbox][data-k]").forEach(e => e.onchange = () => mset(e.dataset.k, e.checked));
}

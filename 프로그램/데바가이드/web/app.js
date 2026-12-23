// 데바가이드 화면 — 위 아이콘 줄에서 기능을 고르면 아래에 정보·설정·기록. 0.15초마다 큐브 상태(api.state), 3초마다 열쇠·기록
const $ = id => document.getElementById(id);
let PW = {};                 // 기능별 켜짐 {cube, setting, daevanion, sanctum}
let noticed = false;         // 이번에 접속 안내창을 이미 보여 줬는지
let api = null, first = true, msgTimer = 0;

function setRange(id, v, fmt) {
  const el = $(id);
  if (first || document.activeElement !== el) el.value = v;
  if (fmt) $(id + "-v").textContent = fmt(+el.value);
}
// 민감도 막대: 오른쪽 = 민감. 저장하는 기준값(threshold)은 낮을수록 민감해서 뒤집어 보여 줌 (12-20)
const flipThr = v => Math.round((0.80 + 0.98 - v) * 100) / 100;

const LEVEL = {near: "가까움", alert: "감지!", alert_big: "큰 큐브!", error: "오류", off: "꺼짐"};

// 기능 바꾸기: 위 아이콘 줄에서 고름. 마지막에 본 기능을 기억해서 다음에 켜면 그 화면
let cur = "";
function go(name) {
  const tb = document.querySelector(`.tb[data-go="${name}"]`) || document.querySelector(".tb");
  name = tb.dataset.go;
  const soon = tb.classList.contains("soon");
  cur = name;
  document.querySelectorAll(".tb").forEach(b => b.classList.toggle("on", b === tb));
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("on", p.id === "page-" + (soon ? "soon" : name)));
  try { localStorage.setItem("tab", name); } catch (e) {}
  pwDraw();
  if (name === "setting" && window.settingOpen) window.settingOpen();
  if (name === "daevanion" && window.dvOpen) window.dvOpen();
  if (name === "sanctum" && window.raidOpen) window.raidOpen();
  if (name === "korean" && window.krOpen) window.krOpen();
  if (name === "dps" && window.dpsOpen) window.dpsOpen();
  if (name === "cube") slow();
  if (soon) {
    $("soon-name").textContent = tb.dataset.name;
    $("soon-ico").className = "ico ico-" + name;
  }
}

// esc() 는 setting.js 에 있음 (같은 이름을 두 번 만들면 setting.js 가 통째로 안 읽혀 세팅 화면이 비어 버림)

// 히든큐브 열쇠·오늘 기록 — 3초마다 (지금 보는 기능만)
async function slow() {
  if (!api) return;
  try {
    if (cur === "cube") {
      const [k, h] = await Promise.all([api.cube_keys(), api.cube_history()]);
      $("keys").innerHTML = k.chars.length ? k.chars.map(c =>
        `<div class="kc ${c.now ? "now" : ""} ${c.total ? "" : "zero"}" title="가방 ${c.bag} · 캐릭터 창고 ${c.wh} · ${esc(c.ts)} 확인">
           <span>${esc(c.name)}</span><b>${c.total}</b></div>`).join("") +
        (k.acct ? `<div class="kc acct" title="서버 창고"><span>서버 창고</span><b>${k.acct}</b></div>` : "")
        : `<div class="kempty">캐릭터로 접속하면 열쇠 개수가 보여요</div>`;
      $("cube-log").innerHTML = h.length ? h.map(x =>
        `<div class="lr ${x.big ? "big" : x.kind}"><span>${x.time}</span><b>${x.kind === "near" ? "가까움" : esc(x.who || "히든큐브")}</b>${x.kind === "near" ? "" : " 근처"}</div>`).join("")
        : `<div class="kempty">오늘은 아직 없어요</div>`;
    }
  } catch (e) { $("err").textContent = "화면 오류: " + e; }
}

// 옵션 화면에 나오는 기능 이름·설명 (글은 여기만 고치면 됨)
const FT = {
  dps: {name: "딜미터기", tag: "beta", desc: "보스에게 준 딜을 파티원마다 순위로 보여 줘요. 게임 위 작은 창으로도 볼 수 있어요."},
  cube: {name: "히든큐브", desc: "히든큐브 소리를 듣고 방향과 거리를 알려 줘요. 캐릭터별 열쇠 개수도 보여 줘요."},
  setting: {name: "세팅", tag: "beta", desc: "내 스킬·장비·아르카나를 기준과 비교해서 부족한 곳을 알려 줘요."},
  daevanion: {name: "데바니온", tag: "beta", desc: "데바니온 보드에서 다음에 찍을 칸을 순서대로 알려 줘요."},
  boss: {name: "보스", tag: "준비 중", desc: "보스 패턴을 미리 알려 주는 기능이에요. 아직 만드는 중이에요."},
  korean: {name: "한국어 인증", tag: "beta", desc: "짧은 문제를 풀면 내 캐릭터에 인증 표시가 붙고, 파티원 중 누가 인증했는지 보여 줘요."},
  sanctum: {name: "방장툴", desc: "성역 기믹 자리와 채팅에 붙여 넣을 글을 만들어 줘요. 게임 위 작은 창으로도 볼 수 있어요."},
};
let HID = [], ORD = Object.keys(FT), ordWait = 0, drag = null;      // ORD = 탭 순서, ordWait = 저장 중(옛 순서로 되돌아가 보이지 않게)
const tabOf = k => document.querySelector(`.tb[data-go="${k}"]`);
function tabsDraw(hidden, order) {
  HID = hidden || [];
  if (order && !drag && Date.now() > ordWait) ORD = order.filter(k => FT[k]);
  ORD.forEach((k, i) => { tabOf(k).hidden = HID.includes(k); tabOf(k).style.order = i; });
  $("pw-all").hidden = Object.keys(FN).every(k => HID.includes(k));       // 켜고 끌 기능이 하나도 안 보이면 뺌
  if (cur && HID.includes(cur)) go(ORD.find(k => !HID.includes(k)));
  optDraw();
}
function optDraw() {
  if ($("opt").hidden || drag) return;
  const last = Object.keys(FT).length - HID.length <= 1;
  const html = ORD.map(k => {
    const f = FT[k], on = !HID.includes(k), lock = on && last;
    return `<div class="orow${on ? "" : " off"}" data-k="${k}"><i class="grip"></i><i class="ico ico-${k}"></i><div><b>${f.name}${f.tag ? `<small class="otag${f.tag === "beta" ? "" : " w"}">${f.tag}</small>` : ""}</b><span>${f.desc}</span></div>`
      + `<button class="sw${on ? " on" : ""}" data-tab="${k}"${lock ? ' disabled title="마지막 한 개는 숨길 수 없어요"' : ""}><i></i><em>${on ? "보임" : "숨김"}</em></button></div>`;
  }).join("");
  if ($("opt-list")._h !== html) { $("opt-list")._h = html; $("opt-list").innerHTML = html; }
}
// 끌어서 순서 바꾸기: 줄을 잡고 위아래로 끌면 자리를 바꾸고, 놓으면 저장 (위 탭 줄도 같은 순서)
function dragBind() {
  const L = $("opt-list");
  L.addEventListener("pointerdown", e => {
    const row = e.target.closest(".orow");
    if (!row || e.button || e.target.closest(".sw")) return;
    drag = {row, old: ORD.join()}; row.classList.add("drag"); L.setPointerCapture(e.pointerId); e.preventDefault();
  });
  L.addEventListener("pointermove", e => {
    if (!drag) return;
    const box = L.parentElement, b = box.getBoundingClientRect();
    if (e.clientY < b.top + 30) box.scrollTop -= 8; else if (e.clientY > b.bottom - 30) box.scrollTop += 8;
    const next = [...L.children].find(r => { if (r === drag.row) return false; const q = r.getBoundingClientRect(); return e.clientY < q.top + q.height / 2; }) || null;
    if (next !== drag.row.nextElementSibling) L.insertBefore(drag.row, next);
  });
  const end = async e => {
    if (!drag) return;
    const d = drag; drag = null; d.row.classList.remove("drag");
    if (e.type === "pointerup") ORD = [...L.children].map(r => r.dataset.k);
    L._h = "";
    if (ORD.join() === d.old) return tabsDraw(HID);
    ordWait = Infinity; tabsDraw(HID);
    try { await api.tab_order(ORD); } finally { ordWait = Date.now() + 1000; }
  };
  L.addEventListener("pointerup", end); L.addEventListener("pointercancel", end);
}

// 켜기/끄기 표시: 아이콘 줄 스위치, 전체 버튼, 꺼진 기능 화면 위 안내 줄
const FN = {dps: "딜미터기", cube: "히든큐브", setting: "세팅", daevanion: "데바니온", korean: "한국어 인증", sanctum: "방장툴"};
function pwDraw() {
  for (const k in FN) {
    const on = PW[k] !== false, tb = document.querySelector(`.tb[data-go="${k}"]`), sw = tb.querySelector(".sw");
    tb.classList.toggle("pw-off", !on);
    sw.classList.toggle("on", on);
    sw.querySelector("em").textContent = on ? "켜짐" : "꺼짐";
    $("page-" + k).classList.toggle("pw-off", !on);
  }
  $("pw-all").textContent = Object.values(PW).some(Boolean) ? "전체 끄기" : "전체 켜기";
  const off = PW[cur] === false;
  $("offbar").hidden = !off;
  if (off) $("offbar").firstElementChild.textContent = `${FN[cur]} 꺼짐 · 저장된 기록만 보여요`;
}
async function power(k, on) {
  await api.power(k, on);
  const s = await api.state();
  if (on && k !== "dps" && k !== "cube" && k !== "sanctum" && k !== "korean" && s.need) noticeShow(true);
  draw(s);
  if (cur === "setting" && ST.data && !SE) stdBar();      // 위젯 버튼 글 맞추기
}
function ovSw(id, on) { const b = $(id); b.classList.toggle("on", !!on); b.querySelector("em").textContent = on ? "켜짐" : "꺼짐"; }
function ovBind(id, fn) { $(id).addEventListener("click", () => { const on = !$(id).classList.contains("on"); ovSw(id, on); fn(on); }); }
// 게임 위 창 숨기기 단축키: 누르면 새 단축키를 기다림. 이 창에서 누른 키만 봄
let HK = {}, hkWait = false, hkErr = "";
function hkDraw(c) {
  if (c) HK = c;
  const k = $("hk-key"), set = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  k.classList.toggle("on", hkWait); set(k, hkWait ? "새 단축키를 누르세요" : HK.ptw_hk || "없음");
  const bad = hkErr || (HK.ptw_hk && HK.hk_ok === false && !hkWait ? "다른 프로그램이 쓰는 단축키예요. 다른 것으로 바꿔 주세요." : "");
  set($("hk-msg"), bad || (hkWait ? "Ctrl이나 Alt와 글자, 또는 F1~F12" : HK.ptw_hk ? "게임 중에 누르면 숨고, 한 번 더 누르면 나와요" : "단추를 눌러 정할 수 있어요")); $("hk-msg").classList.toggle("bad", !!bad);
  $("hk-off").hidden = !HK.ptw_hk || hkWait;
  set($("dps-hid"), HK.hid ? "단축키로 숨겨 둠" : "");
}
async function hkPress(e) {
  if (!hkWait) return;
  e.preventDefault(); e.stopPropagation();
  if (e.key === "Escape") { hkWait = false; hkErr = ""; return hkDraw(); }
  if (["Control", "Alt", "Shift", "Meta"].includes(e.key)) return;
  const m = /^(?:Key([A-Z])|Digit([0-9])|(F(?:[1-9]|1[0-2])))$/.exec(e.code), t = m && (m[1] || m[2] || m[3]);
  if (!t || !m[3] && !e.ctrlKey && !e.altKey) { hkErr = "Ctrl이나 Alt를 누른 채 글자나 숫자를 눌러 주세요"; return hkDraw(); }
  const k = [e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift", t].filter(Boolean).join("+");
  hkWait = false; hkErr = ""; HK = {...HK, ptw_hk: k, hk_ok: true}; hkDraw();
  await api.ptw_set("hk", k);
}
function noticeShow(on) { $("notice").hidden = !on; if (on) noticed = true; }

// 새 버전 줄: 누르면 받기 → 설치 → 다시 켜짐
function updDraw(s) {
  const u = s.update, busy = ["downloading", "ready", "installing"].includes(u.state);
  $("ver").textContent = u.version;
  $("updbar").hidden = !u.latest;
  $("updbar").firstElementChild.textContent =
    u.state === "downloading" ? `새 버전 ${u.latest} 받는 중… ${u.pct}%`
    : busy ? "설치 중이에요. 잠시 뒤 저절로 다시 켜져요."
    : u.state === "error" ? `${u.err}. 다시 눌러 주세요.`
    : `새 버전 ${u.latest}이 나왔어요`;
  $("updbar").lastElementChild.hidden = busy;
  $("updbar").lastElementChild.textContent = u.auto ? "업데이트" : "받으러 가기";
  UPN = u.notes || []; UPV = u.latest || "";
  $("upd-notes").hidden = busy || !UPN.length;
  $("npbar").hidden = !s.no_npcap;
  document.querySelector("#page-cube .dev").hidden = s.frozen;
}

// 업데이트 내역: 새 버전 알림에서 미리 보기(깃허브 릴리스 글) + 업데이트하고 처음 켜졌을 때 한 번(프로그램 안 CHANGES)
let UPN = [], UPV = "", newsShown = false;
const nEsc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
function notesHtml(lines) {
  return `<ul class="news">${lines.map(l => /^[-*·•]\s*/.test(l) || lines.length < 2 ? `<li>${nEsc(l.replace(/^[-*·•]\s*/, ""))}</li>`
    : `<li class="nh">${nEsc(l)}</li>`).join("")}</ul>`;
}
function newsDraw(n) {
  if (!n || !n.length || newsShown || typeof wdShow !== "function") return;
  newsShown = true;
  wdShow(`<h2>업데이트 내역 <small class="nv">${nEsc(n[0])}</small></h2>${notesHtml(n[1].map(l => "- " + l))}<div class="wd-r stick"><button class="btn go" id="news-ok">확인</button></div>`);
  const done = () => api.news_done();
  $("news-ok").onclick = () => { done(); wdClose(); };
  WD.querySelectorAll("[data-x]").forEach(b => b.addEventListener("click", done));
  addEventListener("keydown", e => { if (e.key === "Escape") done(); }, {once: true});
}

function draw(s) {
  updDraw(s);
  newsDraw(s.news);
  PW = s.power; tabsDraw(s.hidden, s.order); pwDraw();
  if (!s.need) { noticed = false; noticeShow(false); }        // 접속을 읽었거나 기능을 끔
  else if (s.ingame && !noticed) noticeShow(true);            // 게임 중에 데바가이드를 켠 경우
  $("dot-cube").className = "dot " + s.level;
  $("dot-cube").title = LEVEL[s.level] || s.status;

  const c = s.cfg, lo = s.thr_range[0];
  setRange("threshold", flipThr(c.threshold));
  setRange("icon_size", c.icon_size, v => v);
  document.querySelectorAll("#page-cube .chip[data-key]").forEach(b => b.classList.toggle("on", !!c[b.dataset.key]));
  const lk = s.link || {state: "wait", text: ""}, lc = {ok: "", wait: " off", error: " error"}[lk.state];
  ["dps", "setting", "daevanion", "korean", "sanctum"].forEach(k => { $("dot-" + k).className = "dot" + lc; $("dot-" + k).title = lk.text; });
  ovSw("ov-cube", c.show_icon !== false);
  ovSw("stw-tg", c.stw_on); ovSw("ptw-tg", c.ptw_on !== false); ovSw("kr-tg", c.kr_ov !== false);
  ovSw("dps-tg", c.dps_ov !== false); ovSw("fx-tg", c.dps_fx !== false);
  ovSw("lock-tg", c.ptw_lock); hkDraw(c);
  if (document.activeElement !== $("ptw-zoom")) { $("ptw-zoom").value = c.ptw_zoom; $("ptw-zoom-v").textContent = c.ptw_zoom + "%"; }
  if (document.activeElement !== $("ptw-clear")) { $("ptw-clear").value = c.ptw_clear; $("ptw-clear-v").textContent = c.ptw_clear + "%"; }
  $("move").classList.toggle("on", s.moving);
  $("move").textContent = s.moving ? "위치 고정하기" : "위치 옮기기";
  $("rebuild").hidden = !s.can_rebuild;

  $("hero").className = "hero " + s.level;
  $("status").textContent = s.status;
  const st2 = s.channels === 2;                       // 스테레오(2채널)가 아니면 방향이 틀릴 수 있음
  $("cube-only").classList.toggle("bad", !st2);
  $("cube-dev").textContent = s.level === "off" || !s.device ? "" : st2 ? `듣는 중: ${s.device}`
    : `지금 스피커(${s.device})는 스테레오가 아니라 ${s.channels}채널이에요. 윈도우 소리 설정에서 스테레오로 바꿔 주세요.`;
  $("pan").textContent = s.pan_text || "-";
  $("dist").textContent = s.dist ? `${s.dist}` : "-";

  const thr = flipThr(+$("threshold").value), pct = v => Math.max(0, Math.min(1, (v - 0.5) / 0.5)) * 100;
  const f = $("fill");
  f.style.width = pct(s.peak) + "%";
  f.style.background = s.peak >= thr ? "var(--red)" : s.peak >= thr - 0.08 ? "var(--orange)" : "var(--blue)";
  $("thrline").style.left = pct(thr) + "%";
  $("peak").textContent = s.peak.toFixed(2);

  if (s.msg_once) {
    $("msg").textContent = s.msg_once;
    clearTimeout(msgTimer); msgTimer = setTimeout(() => $("msg").textContent = "", 5000);
  }
  $("err").textContent = s.error || "";
  $("info").textContent = [s.dist ? `${s.dist_db}dB` : "", s.info, s.device].filter(Boolean).join(" · ");
  first = false;
}

async function poll() {
  try { draw(await api.state()); } catch (e) { $("err").textContent = "화면 오류: " + e; }
  setTimeout(poll, PW.cube === false ? 1000 : 150);       // 큐브를 끄면 빨리 볼 게 없어서 천천히
}

function bind() {
  document.querySelectorAll(".tb").forEach(b => b.addEventListener("click", () => go(b.dataset.go)));
  ovBind("ov-cube", on => api.set("show_icon", on));
  ovBind("stw-tg", on => api.stw_toggle(on)); ovBind("ptw-tg", on => api.ptw_toggle(on)); ovBind("kr-tg", on => api.kr_toggle(on)); ovBind("dps-tg", on => api.dps_toggle(on)); ovBind("fx-tg", on => api.dps_fx(on));
  $("ptw-clear").addEventListener("input", () => { const v = +$("ptw-clear").value; $("ptw-clear-v").textContent = v + "%"; api.ptw_clear(v); });
  $("ptw-clear").addEventListener("change", () => $("ptw-clear").blur());
  $("ptw-zoom").addEventListener("input", () => { const v = +$("ptw-zoom").value; $("ptw-zoom-v").textContent = v + "%"; api.ptw_set("zoom", v); });
  $("ptw-zoom").addEventListener("change", () => $("ptw-zoom").blur());
  ovBind("lock-tg", on => api.ptw_set("lock", on));
  $("dps-set").addEventListener("click", () => { const o = $("dps-opt"); o.hidden = !o.hidden; $("dps-set").classList.toggle("on", !o.hidden); $("dps-set").setAttribute("aria-expanded", !o.hidden); hkWait = false; });
  $("hk-key").addEventListener("click", () => { hkWait = !hkWait; hkErr = ""; hkDraw(); });
  $("hk-key").addEventListener("blur", () => { hkWait = false; hkDraw(); });
  $("hk-off").addEventListener("click", () => { hkWait = false; HK.ptw_hk = ""; hkDraw(); api.ptw_set("hk", ""); });
  addEventListener("keydown", hkPress, true);
  for (const id of ["threshold", "icon_size"]) {
    $(id).addEventListener("input", () => {
      if (id === "threshold") { api.set(id, flipThr(+$(id).value)); return; }
      $(id + "-v").textContent = $(id).value;
      api.set(id, +$(id).value);
    });
  }
  document.querySelectorAll(".chip[data-key]").forEach(b =>
    b.addEventListener("click", () => { b.classList.toggle("on"); api.set(b.dataset.key, b.classList.contains("on")); }));
  $("move").addEventListener("click", () => api.move(!$("move").classList.contains("on")));
  $("opt-open").addEventListener("click", () => { $("opt").hidden = false; optDraw(); });
  $("opt-close").addEventListener("click", () => { $("opt").hidden = true; });
  $("opt").addEventListener("click", e => { if (e.target === $("opt")) $("opt").hidden = true; });
  dragBind();
  $("opt-list").addEventListener("click", async e => {
    const b = e.target.closest("[data-tab]"); if (!b || b.disabled) return;
    b.disabled = true;                                      // 두 번 눌림 막기 (다시 그리면 풀림)
    await api.tab_show(b.dataset.tab, HID.includes(b.dataset.tab));
    $("opt-list")._h = ""; draw(await api.state()); });
  document.querySelectorAll(".tb .sw").forEach(b => b.addEventListener("click", e => {
    e.stopPropagation(); power(b.dataset.sw, PW[b.dataset.sw] === false); }));      // 탭 이동은 안 함
  $("pw-all").addEventListener("click", () => power("all", !Object.values(PW).some(Boolean)));
  $("offbar").querySelector("button").addEventListener("click", () => power(cur, true));
  $("notice-ok").addEventListener("click", () => noticeShow(false));
  $("updbar").lastElementChild.addEventListener("click", () => api.update_start());
  $("upd-notes").addEventListener("click", () => wdShow(`<h2>업데이트 내역 <small class="nv">${nEsc(UPV)}</small></h2>${notesHtml(UPN)}<div class="wd-r stick"><button class="btn" data-x>닫기</button><button class="btn go" id="upd-go">업데이트</button></div>`)
    && ($("upd-go").onclick = () => { wdClose(); api.update_start(); }));      // wdShow 는 창을 돌려줌 (|| 로 쓰면 버튼이 안 붙던 것, 1.0.5)
  $("npbar").lastElementChild.addEventListener("click", () => api.npcap_open());
  $("clip").addEventListener("click", () => api.save_clip());
  $("rebuild").addEventListener("click", () => { $("msg").textContent = "기준 소리 만드는 중…"; api.rebuild(); });
}

window.addEventListener("pywebviewready", () => {
  api = window.pywebview.api; bind(); poll();
  let t = "korean"; try { t = localStorage.getItem("tab") || t; } catch (e) {}
  go(t);
  if (window.webInit) webInit();
  setInterval(() => { if (PW[cur] !== false) slow(); }, 3000);
});

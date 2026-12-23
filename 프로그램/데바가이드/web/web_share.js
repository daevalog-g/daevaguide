// 세팅 공유 홈페이지 — 올리기(이름 고르기) · 코드나 홈페이지 버튼으로 가져오기 · 내가 올린 세팅 지우기. 세팅 화면(setting.js)과 같이 씀
let WD = null;                                  // 떠 있는 창
function wdShow(html) {
  wdClose();
  WD = document.createElement("div");
  WD.className = "wdm";
  WD.innerHTML = `<div class="wd" role="dialog" aria-modal="true">${html}</div>`;
  document.body.append(WD);
  WD.querySelectorAll("[data-x]").forEach(b => b.onclick = wdClose);
  return WD;
}
function wdClose() { if (WD) WD.remove(); WD = null; }
addEventListener("keydown", e => { if (e.key === "Escape") wdClose(); });
const wdErr = m => { const e = WD && WD.querySelector(".bad"); if (e) e.textContent = m; };

async function webInit() {
  const r = await api.web_info();
  window.WEB_ON = r && r.on;
  if (!window.WEB_ON) return;
  $("wb").hidden = false;
  $("wb-get").onclick = () => webGet($("wb-in").value);
  $("wb-in").onkeydown = e => { if (e.key === "Enter") webGet($("wb-in").value); };
  $("wb-up").onclick = webUp;
  if ($("page-setting").classList.contains("on")) stdBar();
  if (r.code) webGot(r.code);
}

// ---------- 가져오기 ----------
let webBusy = false;
async function webGet(text) {
  if (webBusy) return;
  webBusy = true;
  let r;
  try { r = await api.web_get(text); } finally { webBusy = false; }
  if (!r.ok) { shMsg(r); return r; }
  wdShow(`<h2>이 세팅을 저장할까요?</h2><div class="wd-b"><b>${esc(r.name)}</b> · ${esc(r.cls)}<small>${r.cp ? `전투력 ${r.cp.toLocaleString()} · ` : ""}추천 ${r.votes}</small><small>${r.stigma.map(esc).join(" · ")}</small></div>
    <p>저장하면 세팅 탭의 기준 목록에 들어가고, 내 세팅과 다른 점을 보여 줘요. 게임 속 내 세팅은 바뀌지 않아요.</p><p class="bad"></p>
    <div class="wd-r"><button class="btn" data-x>취소</button><button class="btn go" id="wd-ok">저장하고 비교하기</button></div>`);
  $("wd-ok").onclick = async () => {
    $("wd-ok").disabled = true;
    const s = await api.web_save(r.code);
    if (!s.ok) { wdErr(s.msg); return; }
    wdClose();
    $("wb-in").value = "";
    if (typeof SE !== "undefined") SE = null;
    go("setting");
    shMsg(s);
    await stdBar();
    if (ST.name) await stLoad(ST.name);
  };
  return r;
}
window.webGot = async code => {                   // 홈페이지 버튼
  if (typeof SE !== "undefined" && SE) { go("setting"); shMsg({ok: false, msg: `기준을 고치는 중이라 멈췄어요. 저장한 뒤 코드 ${code} 를 넣어 주세요`}); $("wb-in").value = code; return; }
  const r = await webGet(code);
  if (r && !r.ok) go("setting");
};

// ---------- 올리기 ----------
async function webUp() {
  if (!ST.data) { shMsg({ok: false, msg: "아직 읽은 캐릭터가 없어요"}); return; }
  const who = ST.name, D = ST.data, first = await api.web_name(who);
  if (!first.ok) { shMsg(first); return; }
  const last = first.last || {};                 // 전에 공유한 이름이 있으면 그대로 골라 둠
  let kind = last.kind || "random", rnd = last.kind === "random" ? last.name : first.random;
  wdShow(`<h2>어떤 이름으로 공유할까요?</h2>
    <label class="wd-o" data-k="char"><input type="radio" name="wk"><div><b>내 캐릭터 이름 공개</b><small>${esc(who)}</small></div></label>
    <label class="wd-o" data-k="random"><input type="radio" name="wk"><div><b>랜덤 이름</b><small id="wd-rn"></small></div><button class="btn" id="wd-re">다시 뽑기</button></label>
    <label class="wd-o" data-k="nick"><input type="radio" name="wk"><div><b>직접 정한 닉네임</b><small id="wd-ns">원하는 이름을 적어요</small><input type="text" id="wd-ni" maxlength="12" placeholder="2~12글자" aria-label="닉네임" hidden></div></label>
    <p id="wd-p"></p><p class="bad"></p>
    <div class="wd-r"><button class="btn" data-x>취소</button><button class="btn go" id="wd-ok">공유하기</button></div>`);
  const name = () => kind === "char" ? who : kind === "random" ? rnd : $("wd-ni").value.trim();
  const draw = () => {
    WD.querySelectorAll(".wd-o").forEach(o => { const on = o.dataset.k === kind; o.classList.toggle("on", on); o.querySelector("[type=radio]").checked = on; });
    $("wd-rn").textContent = rnd; $("wd-ni").hidden = kind !== "nick"; $("wd-ns").hidden = kind === "nick";
    $("wd-p").innerHTML = `홈페이지에 보이는 이름: <b>${esc(name()) || "-"}</b><br>직업·전투력·명중·치명타·강타와 세팅, 펫작이 같이 올라가요. 서버 이름은 안 올라가요.`;
    wdErr("");
  };
  WD.querySelectorAll(".wd-o").forEach(o => o.querySelector("[type=radio]").onchange = () => { kind = o.dataset.k; draw(); if (kind === "nick") $("wd-ni").focus(); });
  $("wd-ni").oninput = draw;
  $("wd-re").onclick = async e => { e.preventDefault(); const r = await api.web_name(who); if (r.ok && WD) { rnd = r.random; kind = "random"; draw(); } };
  $("wd-ok").onclick = async () => {
    if (kind === "nick" && name().length < 2) { wdErr("닉네임을 두 글자 이상 적어 주세요"); return; }
    const sets = {}, my = hcMine(D) || {};
    (D.char.arcana_opt || []).forEach(a => { if (a && arcMySet(a)) sets[a.part] = arcMySet(a); });
    $("wd-ok").disabled = true; $("wd-ok").textContent = "올리는 중…";
    const r = await api.web_share(who, kind, name(), {sets, hit: my.hit || 0, crit: my.crit || 0, hard: my.hard || 0});
    if (!WD) return;
    if (!r.ok) { $("wd-ok").disabled = false; $("wd-ok").textContent = "공유하기"; wdErr(r.msg); return; }
    wdShow(`<h2>${r.again ? "올린 세팅을 새로 고쳤어요" : "홈페이지에 올렸어요"}</h2><div class="wd-b"><small>코드</small><span class="wd-c">${esc(r.code)}</span></div>
      <p>다른 사람에게 이 코드나 홈페이지 주소를 주면 돼요. 세팅이 바뀌면 다시 공유를 눌러 주세요. 추천은 그대로 남아요.</p>
      <div class="wd-r"><button class="btn" data-x>닫기</button><button class="btn go" id="wd-go">홈페이지에서 보기</button></div>`);
    $("wd-go").onclick = () => { api.web_open(r.code); wdClose(); };
  };
  if (kind === "nick") $("wd-ni").value = last.name;
  draw();
}

// ---------- 내가 올린 세팅 ----------
async function webMine() {
  const r = await api.web_mine();
  if (!r.ok) { shMsg(r); return; }
  wdShow(`<h2>홈페이지에 올린 내 세팅</h2>${r.list.map(x => `<div class="wd-m"><div><b>${esc(x.name)}</b><small>${esc(x.cls)} · 추천 ${x.votes} · ${esc(x.code)}${x.state ? " · 운영자가 숨김" : ""}</small></div>
    <button class="btn" data-o="${esc(x.code)}">보기</button><button class="btn" data-d="${esc(x.code)}">지우기</button></div>`).join("") || `<p>아직 올린 세팅이 없어요.</p>`}<p class="bad"></p><div class="wd-r"><button class="btn" data-x>닫기</button></div>`);
  WD.querySelectorAll("[data-o]").forEach(b => b.onclick = () => api.web_open(b.dataset.o));
  WD.querySelectorAll("[data-d]").forEach(b => b.onclick = async () => {
    if (b.dataset.sure) { b.disabled = true; const d = await api.web_del(b.dataset.d); if (d.ok) webMine(); else { b.disabled = false; wdErr(d.msg); } return; }
    b.dataset.sure = 1; b.textContent = "정말 지울까요?";
  });
}

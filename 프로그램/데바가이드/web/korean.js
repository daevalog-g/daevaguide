// 한국어 인증 탭 — 내 인증(문제 풀기), 파티원 표시. 채점·시간은 서버가 함 (korean.py). 명단은 방장툴과 같은 것 (party_watch.py)
const KR = {s: null, qz: null, ask: ""};       // s = 마지막 상태, qz = 푸는 중인 문제, ask = 신고할지 묻는 이름
const krSay = (id, h) => { const e = $(id); if (e._h !== h) { e._h = h; e.innerHTML = h; } };
const krTime = t => new Date(t * 1000).toLocaleTimeString("ko-KR", {hour: "numeric", minute: "2-digit"});
const krDay = t => { const d = new Date(t * 1000); return `${d.getMonth() + 1}월 ${d.getDate()}일(${"일월화수목금토"[d.getDay()]})`; };
const krRule = k => k.miss ? `${k.qn}문제 중 ${k.qn - k.miss}개를 맞히면 돼요.` : k.qn > 1 ? `${k.qn}문제를 모두 맞히면 돼요.` : "맞는 답을 고르면 돼요.";
const krSum = l => l.filter(p => p.cert).length;

function krMine(k) {
  const n = `<small>문제 ${k.qn}개 · 하나에 ${k.sec}초</small>`, end = k.daily ? "내일 새벽 5시까지" : krTime(k.until) + "까지", redo = k.daily ? "내일 새벽 5시" : "새벽 5시";
  const box = (c, t, d, b = "") => `<div class="kr-me ${c}"><div><b>${t}</b><span>${d}</span></div>${b}</div>`;
  const next = k.next ? `<div class="rd-desc">다음 전체 초기화: <b>${krDay(k.next)} 새벽 5시</b> · 이때는 모두 처음 인증부터 다시 해요.</div>` : "";
  const go = `<button class="btn go" data-kr="start">인증하기${n}</button>`;
  if (!k.agree) return box("", "파티원끼리 한국말이 통하는지 미리 보여 줘요", "짧은 문제를 풀면 내 캐릭터에 <i class='kf'></i> 한국어 인증이 붙어요. 데바가이드를 쓰는 다른 파티원에게 보여요.")
    + `<ul class="kr-note"><li>내 캐릭터와 파티원의 <b>서버와 이름</b>을 데바가이드 서버에 보내요.</li><li>한 PC가 여러 번 하지 못하게, PC를 구별하는 번호를 <b>알아볼 수 없게 바꿔서</b> 같이 보내요.</li><li>파티원을 물어본 기록은 남기지 않아요.</li><li>인증하면 내 서버와 캐릭터 이름이 인증 목록에 들어가요.</li></ul><button class="btn go kr-ok" data-kr="agree">확인하고 시작</button>`;
  if (k.err && !k.ok) return box("bad", "지금은 인증을 쓸 수 없어요", `${esc(k.err)}<br>파티원 표시는 다시 연결되면 보여요.`, `<button class="btn" data-kr="retry">다시 연결</button>`);
  if (!k.known) return box("", "확인하는 중…", "");
  if (k.ok) {
    const who = k.me ? esc(k.me[1]) : "";
    return box("ok", '<i class="kf"></i> 오늘 인증했어요', k.full && !k.mine ? `${who}: 하루에 ${k.chars}명까지만 인증돼요. 내일 다시 접속하면 인증돼요.`
      : k.mine ? `${who} 인증됨 · ${end}` : k.me ? `${who} 인증하는 중…` : "던전에 들어가거나 캐릭터로 다시 접속하면 저절로 인증돼요.", `<em>오늘 ${k.used} / ${k.chars}명</em>`)
      + `<div class="rd-desc">이 PC에서 접속하는 다른 캐릭터도 저절로 인증돼요.</div>` + next;
  }
  if (k.locked) return box("bad", "오늘은 통과하지 못했어요", `${redo}가 지나면 다시 할 수 있어요.`) + next;
  if (k.off) return box("bad", "인증이 풀렸어요", "말이 안 통한다는 신고가 여러 번 들어왔어요. 문제를 다시 풀면 바로 인증돼요.", go) + next;
  return box("", "오늘 인증 전이에요", `${krRule(k)} 오늘 기회 ${k.left}번 남았어요.`, go) + (k.old ? `<div class="rd-desc">2주가 지나서 모두 처음 인증부터 다시 해요.</div>` : "") + next;
}
function krRow(p) {
  const s = KR.s, nw = s.fresh.includes(p.name) && !p.cert, n = esc(p.name);
  if (KR.ask === p.name && p.cert) return `<div class="rd-p kr-ask"><b>${n}</b><span>말이 안 통했나요?</span><button class="kb red" data-rep="${n}">신고</button><button class="kb" data-kr="no">취소</button></div>`;
  const st = p.cert ? `<u class="ce" title="한국어 인증"><i class="kf"></i> 인증</u>${p.mine || s.demo ? "" : p.sent ? `<small>신고함</small>` : `<button class="kb" data-ask="${n}" title="한국어로 말이 안 통하면 누르세요. 누가 했는지는 상대에게 안 보여요">신고</button>`}`
    : p.mine ? (s.kr.agree && !s.kr.ok && !s.kr.locked && !s.kr.err ? `<button class="kb go" data-kr="start">인증하기</button>` : `<small>나</small>`)
    : s.demo || s.kr.agree && !s.kr.err ? "<small>표시 없음</small>" : "";
  return `<div class="rd-p ${p.cert ? "ok" : nw ? "new" : ""}"><i>${p.no}</i>${rIco(p)}<b title="${esc(p.job)}">${n}</b>${nw ? "<small>방금 들어옴</small>" : ""}${st}</div>`;
}
function krDraw(s) {
  KR.s = s;
  krSay("kr-mine", krMine(s.kr));
  const l = s.list, two = l.some(p => p.no > 5), d = krSum(l);
  $("kr-cnt").textContent = l.length ? `인증 ${d} / ${l.length}명` : ""; $("kr-cnt").classList.toggle("all", d === l.length);
  $("kr-demo").hidden = !s.demo && l.length > 0; $("kr-demo").textContent = s.demo ? "예시 끄기" : "예시로 보기";
  $("kr-at").textContent = s.demo ? "예시 이름이에요" : "";
  if (!l.some(p => p.name === KR.ask)) KR.ask = "";
  krSay("kr-list", l.length ? (two ? [0, 5] : [0]).map(k => { const g = l.filter(p => p.no > k && p.no <= k + 5); return g.length ? `<div>${two ? `<h5>${k ? 2 : 1}파티</h5>` : ""}${g.map(krRow).join("")}</div>` : ""; }).join("") : `<div class="kempty">파티나 포스에 들어가면 파티원이 저절로 나와요</div>`);
  krSay("kr-tip", l.length && d < l.length ? `표시가 없는 사람은 데바가이드를 안 쓰거나 아직 인증하지 않은 사람이에요.` : "");
}
async function krPoll() {
  if (!api || cur !== "korean") return;
  try { krDraw(await api.party_state()); } catch (e) { $("err").textContent = "화면 오류: " + e; }
}
window.krOpen = krPoll;
let krTo = 0;
function krToast(t, bad) { $("kr-msg").textContent = t; $("kr-msg").classList.toggle("bad", !!bad); clearTimeout(krTo); krTo = setTimeout(() => $("kr-msg").textContent = "", 4000); }

// ───────── 문제 풀기 ─────────
const krWait = ms => new Promise(r => setTimeout(r, ms));
function krBox(h, cls = "") { $("quiz").hidden = false; $("quiz").firstElementChild.className = "qz " + cls; $("quiz").firstElementChild.innerHTML = h; }
const krBad = () => !(KR.seen || []).length ? "" : `<div class="qz-b"><span>이상한 문제가 있었나요?</span>${KR.seen.map((q, i) => `<div><img src="${q}" alt="${i + 1}번째 문제"><button class="btn" data-bad="${i}">문제 신고하기</button></div>`).join("")}</div>`;      // 방금 푼 문제 (결과·기회는 그대로)
function krEnd(t, d, cls) { KR.qz = null; krBox(`<div class="qz-r"><b>${t}</b><span>${d}</span></div><button class="btn go" data-qz="close">확인</button>${krBad()}`, cls); krPoll(); }
async function krStart() {
  if (KR.qz) return;
  const s = await api.party_state(); KR.s = s;
  if (!s.kr.agree || s.kr.ok) return krPoll();
  KR.qz = {ready: true};
  krBox(`<h2>한국어 인증</h2><p>문제가 <b>${s.kr.qn}개</b> 나와요. 하나에 <b>${s.kr.sec}초</b>예요.<br>맞는 답을 누르거나 숫자 키 1, 2, 3, 4를 누르세요.</p>
    <p class="qz-n"><b>${krRule(s.kr)}</b><br>오늘 기회는 ${s.kr.left}번 남았어요. 다 쓰면 새벽 5시가 지난 뒤에 다시 할 수 있어요.</p>
    <div class="wd-r"><button class="btn" data-qz="close">나중에</button><button class="btn" data-qz="try">연습 한 문제</button><button class="btn go" data-qz="go">시작</button></div>`);
}
window.krStart = krStart;
function krTry() {                                              // 연습: 진짜 문제가 아니고 서버와도 상관없음
  const z = KR.qz = {}, o = ["지금 간다", "안 간다", "어제 갔다", "내일 간다"];
  krBox(`<div class="qz-t"><span>연습</span><div><i id="qz-bar"></i></div></div><div class="qz-s"><b>“나 지금 가는 중이야”</b><span>무슨 뜻일까요?</span></div>
    ${o.map((t, i) => `<button class="qz-o" data-pick3="${i}"><i>${i + 1}</i><b>${t}</b></button>`).join("")}`);
  $("qz-bar").animate([{width: "100%"}, {width: "0%"}], {duration: KR.s.kr.sec * 1000, fill: "forwards"});
  new Promise(r => { z.pick = r; setTimeout(() => r(-1), KR.s.kr.sec * 1000); }).then(i => {
    z.pick = null; KR.qz = {ready: true};
    krBox(`<div class="qz-r"><b>${i === 0 ? "맞았어요" : i < 0 ? "시간이 다 됐어요" : "틀렸어요"}</b><span>이렇게 풀면 돼요. 연습은 결과에 들어가지 않아요.</span></div>
      <div class="wd-r"><button class="btn" data-qz="try">다시 연습</button><button class="btn go" data-qz="go">시작</button></div>`, i === 0 ? "good" : "");
  });
}
async function krRun() {
  KR.seen = [];
  const z = KR.qz = {};
  krBox(`<div class="qz-c">준비…</div>`);
  const fail = r => krEnd(r.error ? "문제를 받지 못했어요" : "", esc(r.error || ""), "bad");
  const s = await api.kr_quiz("start");
  if (s.done) { $("quiz").hidden = true; KR.qz = null; return krPoll(); }
  if (s.locked) return krEnd("오늘은 다시 할 수 없어요", "새벽 5시가 지나면 다시 할 수 있어요.", "bad");
  if (!s.try) return fail(s);
  z.try = s.try;
  for (let c = 3; c; c--) { krBox(`<div class="qz-c">${c}</div>`); await krWait(700); }
  for (;;) {
    const q = await api.kr_quiz("q", {try: z.try});
    if (!q.q) return fail(q);
    const ok = u => /^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(u) ? u : "";
    krBox(`<div class="qz-t"><span>${q.i + 1} / ${q.n}</span><div><i id="qz-bar"></i></div></div><img class="qz-q" src="${ok(q.q)}" alt="문제 그림" draggable="false">
      ${q.o.map((o, i) => `<button class="qz-o" data-pick3="${i}"><i>${i + 1}</i><img src="${ok(o)}" alt="보기 ${i + 1}" draggable="false"></button>`).join("")}`);
    await Promise.all([...$("quiz").querySelectorAll("img")].map(x => x.decode().catch(() => 0)));
    $("qz-bar").animate([{width: "100%"}, {width: "0%"}], {duration: q.sec * 1000, fill: "forwards"});
    const pick = await new Promise(r => { z.pick = r; setTimeout(() => r(-1), q.sec * 1000); });
    z.pick = null;
    $("quiz").querySelectorAll(".qz-o").forEach((b, i) => { b.disabled = true; b.classList.toggle("on", i === pick); });
    const a = await api.kr_quiz("a", {try: z.try, pick});
    if (a.error) { KR.seen = []; return fail(a); }
    KR.seen.push(ok(q.q));
    if (!a.ok && a.end) {
      if (a.me.locked) return krEnd(a.late ? "시간이 다 됐어요" : "통과하지 못했어요", "오늘 기회를 다 썼어요. 새벽 5시가 지나면 다시 할 수 있어요.", "bad");
      KR.qz = {ready: true}; krPoll();
      return krBox(`<div class="qz-r"><b>${a.late ? "시간이 다 됐어요" : "통과하지 못했어요"}</b><span>오늘 ${a.me.left}번 더 할 수 있어요.</span></div>
        <div class="wd-r"><button class="btn" data-qz="close">나중에</button><button class="btn go" data-qz="go">다시 풀기</button></div>${krBad()}`, "bad");
    }
    if (a.end) return krEnd('<i class="kf"></i> 한국어 인증 완료', "이제 파티원에게 내 인증 표시가 보여요. 오늘 이 PC에서 접속하는 다른 캐릭터도 저절로 인증돼요.", "good");
    const b = $("quiz").querySelector(".qz-o.on"); if (b) b.classList.add(a.ok ? "right" : "bad");
    if (!a.ok) $("quiz").querySelector(".qz-t span").textContent = a.late ? "시간 초과" : "틀림";
    await krWait(a.ok ? 600 : 1000);
  }
}
$("quiz").addEventListener("click", async e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.qz === "close") { KR.qz = null; $("quiz").hidden = true; }
  else if (b.dataset.qz === "go") krRun();
  else if (b.dataset.qz === "try") krTry();
  else if (b.dataset.bad) {
    b.disabled = true;
    const r = await api.kr_quiz("bad", {i: +b.dataset.bad});
    if (r.error) { b.disabled = false; krToast(r.error, true); } else b.textContent = "✓ 신고했어요";
  }
  else if (b.dataset.pick3 && KR.qz && KR.qz.pick) KR.qz.pick(+b.dataset.pick3);
});
document.addEventListener("keydown", e => { if (KR.qz && KR.qz.pick && ["1", "2", "3", "4"].includes(e.key)) KR.qz.pick(+e.key - 1); });

$("page-korean").addEventListener("click", async e => {
  const b = e.target.closest("button"), d = b ? b.dataset : {};
  if (!b) return;
  if (d.kr === "agree") krDraw(await api.kr_agree());
  else if (d.kr === "retry") { b.disabled = true; b.textContent = "연결하는 중…"; await api.kr_retry(); setTimeout(() => { $("kr-mine")._h = ""; krPoll(); }, 2000); }
  else if (d.kr === "start") krStart();
  else if (d.kr === "no") { KR.ask = ""; krDraw(KR.s); }
  else if (d.ask) { KR.ask = d.ask; krDraw(KR.s); }
  else if (d.rep) { KR.ask = ""; const r = await api.kr_report(d.rep); krToast(r.error || "신고했어요. 여러 사람이 신고하면 인증이 풀려요.", !!r.error); krPoll(); }
  else if (b.id === "kr-demo") krDraw(await api.party_demo(KR.s.demo ? null : RDEMO));
});
setInterval(krPoll, 1000);

// 딜미터기 탭 — 방금 전투(전투 중이면 지금) + 지난 기록. 1초마다 (이 탭을 볼 때만). 사람을 누르면 스킬·버프 자세히
let DP = {now: null, hist: []}, dpPick = null, dpOpen = -1, dpT = 0, dpWho = null, dpAsk = null;      // dpPick = 기록에서 고른 판, dpAsk = 지우기 전에 묻는 중 {step, id, char, t}
const dWhere = r => `${esc(r.dungeon || "던전 모름")}${r.no ? ` ${r.no}넴` : ""}${r.ph ? ` ${r.ph}페이즈` : ""}`;
const dFew = 30;                                 // 친 횟수가 적으면 비율을 안 보임 (dps_meter.FEW)
const dMan = n => n >= 1e8 ? `${Math.floor(n / 1e8)}<small>억</small> ${Math.floor(n % 1e8 / 1e4).toLocaleString()}<small>만</small>` : `${n >= 1e6 ? Math.round(n / 1e4).toLocaleString() : (n / 1e4).toFixed(1)}<small>만</small>`;
const dIco = (k, n) => SKI[k] ? `<img class="ski" src="skill/${SKI[k]}.webp" alt="">` : `<i class="ski">${esc([...n][0] || "?")}</i>`;      // 그림을 못 찾은 스킬 = 첫 글자
const dNo = `<span class="no">-</span>`, dP = v => v == null ? dNo : `${v}<small>%</small>`;
// x.sk 한 줄 = [이름, 딜, 타수, 그림 번호, 직접 친 수, 치명, 강타, 완벽, 다단, 전방, 후방, 최고, 사용, 간격, 특화] (dps_meter._detail), 12-29 전 기록은 앞 세 칸만
function dDetail(r, x, m) {
  const tip = JOB_TIPS[x.job] || {};
  const nw = x.sk.some(s => s.length > 3), S = x.sk.filter(s => s[2]), few = x.n < dFew, has = i => nw && S.some(s => s[i]), front = x.front > x.back, mx = Math.max(...S.map(s => s[1]), 1);
  const pos = front ? ["전방", x.front] : ["후방", x.back], T = few ? [] : m ? [...m.c] : [["치명", x.crit], ["강타", x.strong], pos];
  if (!few && x.perf) T.push(["완벽", x.perf]);
  if (!few && x.multi) T.push(["다단", x.multi]);
  const C = [["비중", s => `<b class="pc">${(s[1] / x.dmg * 100).toFixed(1)}<small>%</small></b>`], ["딜", s => `<b>${dMan(s[1])}</b>`],
    has(12) && ["쓴 횟수", s => s[12] ? `${s[12]}<small>번</small>` : dNo], ["때린 횟수", s => s[2].toLocaleString()], ["평균 한 대", s => s[2] ? dMan(s[1] / s[2]) : dNo],
    nw && ["최고 한 대", s => dMan(s[11])], nw && ["치명", s => dP(s[5])], nw && ["강타", s => dP(s[6])], nw && [pos[0], s => dP(s[front ? 9 : 10])],
    has(7) && ["완벽", s => dP(s[7])], has(8) && ["다단", s => dP(s[8])], has(13) && ["사용 간격", s => s[13] ? `${s[13].toFixed(1)}<small>초</small>` : dNo]].filter(Boolean);
  const nm = s => `<div class="snm">${dIco(s[3], s[0])}<div><p><b>${esc(s[0])}</b>${x.lv && x.lv[s[3]] ? `<small>Lv.${x.lv[s[3]]}</small>` : ""}${s[14] ? `<span class="sp" title="켠 특화 번호">${[...s[14]].map(k => `<i>${k}</i>`).join("")}</span>` : ""}</p><div class="sbr"><i style="width:${(s[1] / mx * 100).toFixed(1)}%"></i></div></div></div>`;
  const B = (x.bf || []).filter(b => b[2] >= 2), sb = B.filter(b => b[1].length < 5), it = B.filter(b => b[1].length > 4);
  return `<div class="ddet"><div class="dbig"><p class="g1"><i>1초당 딜</i><b>${dAll(x.dps)}</b></p><p class="g2"><i>총 딜</i><b>${dMan(x.dmg)}</b></p>${T.map(([n, v, g]) => `<p><i>${n}${g ? `<em class="g ${dG(g)}">${g}</em>` : ""}</i><b>${Math.round(v)}<small>%</small></b></p>`).join("")}</div>`
    + (few ? `<p class="dnote">친 횟수가 ${x.n}번뿐이라 치명·강타·위치는 안 보여 줘요</p>` : "") + (m ? m.tips.map(t => `<p class="tip">${esc(t)}</p>`).join("") : "")
    + ((x.key || []).length ? `<div class="dkey">${x.key.map(([n, v, why, c, u]) => `<div><p><b>${esc(n)}</b><span>${tip.ref?.[n] != null ? `<em>잘 치는 사람 평균 ${tip.ref[n]}${u || "%"}</em>` : ""}${v}<small>${u || "%"}</small></span></p>${u ? "" : `<div class="sbr"><i style="width:${v}%"></i></div>`}<small>${c ? `${c[1]}번 중 ${c[0]}번. ` : ""}${esc(why)}</small></div>`).join("")}</div>` : "")      // 직업 핵심 효과 (dps_meter.KEYS)
    + (tip.how ? `<div class="dtip"><p><b>세게 치는 방법</b>${esc(tip.how)}</p>${tip.miss ? `<p><b class="bad">흔한 실수</b>${esc(tip.miss)}</p>` : ""}${(x.key || []).some(k => tip.ref?.[k[0]] != null) ? `<small>평균은 비교한 ${tip.n}명 중 전투력에 비해 딜이 높은 3분의 1의 값이에요. ${esc(tip.note || "")}</small>` : ""}</div>` : "")
    + (!S.length ? "" : `<div class="dtwo ${nw ? "" : "old"}"><div><div class="dtw"><table class="dtb"><tr><th>스킬 ${S.length}개</th>${C.map(c => `<th>${c[0]}</th>`).join("")}</tr>${S.map(s => `<tr><td>${nm(s)}</td>${C.map(c => `<td>${c[1](s)}</td>`).join("")}</tr>`).join("")}</table></div>`
      + (it.length ? `<div class="ate"><h5>먹은 것</h5>${it.map(b => `<span>${dIco(b[1], b[0])}${esc(b[0])}${b[2] < 98 ? `<small>${b[2]}%</small>` : ""}</span>`).join("")}</div>` : "") + `</div>`
    + (nw ? `<div class="dbf"><h5>버프 유지<small>${r.live ? "지금까지" : "전투 중"} 켜져 있던 비율</small></h5>${sb.map(b => `<div class="bfl">${dIco(b[1], b[0])}<div><p><b>${esc(b[0])}</b><span>${b[2]}<small>%</small></span></p><div class="sbr"><i style="width:${b[2]}%"></i></div></div></div>`).join("") || `<p class="dnote">읽은 버프가 없어요</p>`}<p class="dnote">데바가이드를 켜기 전에 걸린 버프는 안 나올 수 있어요</p></div>` : "") + `</div>`)
    + `${nw ? "" : `<p class="dnote">예전 기록이라 스킬마다의 치명·강타와 버프는 없어요</p>`}</div>`;
}
function dpDraw() {
  const r = dpPick || DP.now;
  $("dps-t").textContent = dpPick ? "고른 기록" : r && r.live ? "지금 전투" : "방금 전투";
  $("dps-when").innerHTML = !r ? "" : `${dWhere(r)} · ${dTime(r.sec)} · ${r.live ? r.dum ? "1분 재는 중" : `보스 ${Math.ceil(r.hp)}%` : esc(r.end)}`;
  const h = r ? `<div class="dls ${r.bad ? "bad" : ""}">${dWarn(r)}${!r.live && r.sec < 20 ? `<div class="dnote">${Math.round(r.sec)}초 만에 끝난 짧은 판이라 1초당 딜은 참고만 하세요</div>` : ""}${r.rows.map((x, i) => dLine(r, i, null, "button", `data-i="${i}"`) + (dpOpen === i ? dDetail(r, x, x.me && r.mine) : "")).join("")}</div>`
    + (r.rows.some(x => !x.name) ? `<div class="dnote">이름을 못 읽은 사람은 직업으로 보여요. 던전에 들어가기 전에 데바가이드를 켜 두면 읽혀요.</div>` : "")
    : `<div class="kempty">보스를 치면 파티원 딜 순위가 여기에 나와요</div>`;
  if ($("dps-now")._h !== h) {                   // 싸우는 중엔 1초마다 다시 그림 → 표를 옆으로 밀어 둔 자리는 그대로
    const e = $("dps-now"), sx = (e.querySelector(".dtw") || {}).scrollLeft || 0;
    e._h = h; e.innerHTML = h;
    if (sx && e.querySelector(".dtw")) e.querySelector(".dtw").scrollLeft = sx;
  }
  // 기록 = 캐릭터를 눌러서 골라 봄. 안 골랐으면 지금 접속한 캐릭터 → 가장 최근 기록
  const C = [...new Set(DP.hist.map(x => x.char))].sort((a, b) => !a - !b), who = C.includes(dpWho) ? dpWho : C.includes(DP.char) ? DP.char : C[0];
  const w = C.length > 1 ? C.map(c => `<button class="${c === who ? "on" : ""}" data-c="${esc(c)}">${esc(c || "캐릭터 모름")}</button>`).join("") : "";
  if ($("dps-who")._h !== w) { $("dps-who")._h = w; $("dps-who").innerHTML = w; }
  if (dpAsk && !dpAsk.busy && dpAsk.char !== who) dpAsk = null;
  dpShown = who;
  const cn = (DP.cnt || {})[who] || 0, nm = esc(who || "캐릭터 모름");
  $("dps-del").hidden = !cn || !!dpAsk;
  const a = !dpAsk ? "" : dpAsk.t ? `<p>${esc(dpAsk.t)}</p>`
    : dpAsk.step === 1 ? `<p>무엇을 지울까요?</p><button data-d="one">고른 판만</button><button data-d="all">${nm} 기록 ${cn}판 모두</button><button data-d="no">취소</button>`
    : `<p>${dpAsk.id ? `${dpAsk.name} 한 판을` : `<b>${nm}</b> 기록 ${cn}판을 모두`} 지울까요? 되돌릴 수 없어요.${dpAsk.id || dpPick ? "" : "<small>한 판만 지우려면 취소하고 목록에서 그 판을 먼저 누르세요</small>"}</p><button class="go" data-d="go">지우기</button><button data-d="no">취소</button>`;
  if ($("dps-ask")._h !== a) { $("dps-ask")._h = a; $("dps-ask").innerHTML = a; }
  const l = DP.hist.filter(x => x.char === who).map(x => `<button class="drec ${dpPick && dpPick.id === x.id ? "on" : ""}" data-r="${x.id}"><b>${dWhere(x)}<small>${esc(x.time.slice(5, 16))}</small></b>${x.short ? `<em class="n">짧은 판</em>` : ""}${x.bad ? "<em>딜 안 맞음</em>" : x.end === "처치" || x.dum ? "" : `<em class="n">${esc(x.end)}</em>`}<span>${dTime(x.sec)}</span><span>${x.dps ? `${x.bad ? "약" : x.alone ? "혼자" : x.rank ? x.rank + "위" : ""} <strong>${dAll(x.dps)}</strong>` : "-"}</span>${x.mine ? `<p>${x.mine.c.map(([n, v, g]) => `<em class="g ${dG(g)}">${n} ${g || Math.round(v) + "%"}</em>`).join("")}</p>` : ""}</button>`).join("")
    || `<div class="kempty">보스 전투가 끝나면 쌓여요</div>`;
  if ($("dps-log")._h !== l) { $("dps-log")._h = l; $("dps-log").innerHTML = l; }
}
async function dpPoll() {
  clearTimeout(dpT);
  if (cur !== "dps") return;
  try { DP = await api.dps_state(); dpDraw(); } catch (e) { $("err").textContent = "화면 오류: " + e; }
  dpT = setTimeout(dpPoll, 1000);
}
window.dpsOpen = () => { dpPoll(); };
let dpShown = "";                                // 지금 목록에 보이는 캐릭터
$("dps-del").addEventListener("click", () => {
  const h = dpPick && DP.hist.find(x => x.id === dpPick.id && x.char === dpShown);
  dpAsk = h ? {step: 1, char: dpShown, pick: h.id, name: `${dWhere(h)} (${esc(h.time.slice(5, 16))})`} : {step: 2, char: dpShown}; dpDraw();
});
$("dps-ask").addEventListener("click", async e => {
  const b = e.target.closest("[data-d]"), k = b && b.dataset.d; if (!b || !dpAsk) return;
  if (k === "no") dpAsk = null;
  else if (k === "one") dpAsk = {...dpAsk, step: 2, id: dpAsk.pick};
  else if (k === "all") dpAsk = {...dpAsk, step: 2};
  else {
    const q = dpAsk; dpAsk = {...q, busy: true, t: "지우는 중"}; dpDraw();
    let n = -1; try { n = await api.dps_delete(q.id || "", q.char); } catch (x) {}
    if (n > 0 && dpPick && (!q.id || dpPick.id === q.id)) { dpPick = null; dpOpen = -1; }
    dpAsk = {...q, busy: true, t: n > 0 ? "지웠어요" : "못 지웠어요. 잠시 뒤에 다시 눌러 주세요."};
    const mine = dpAsk; setTimeout(() => { if (dpAsk === mine) { dpAsk = null; dpDraw(); } }, 2500);
    dpPoll(); return;
  }
  dpDraw();
});
$("dps-now").addEventListener("click", e => {
  const b = e.target.closest("[data-i]"); if (!b) return;
  dpOpen = dpOpen === +b.dataset.i ? -1 : +b.dataset.i; dpDraw();
});
$("dps-who").addEventListener("click", e => { const b = e.target.closest("[data-c]"); if (b) { dpWho = b.dataset.c; dpDraw(); $("dps-log").scrollTop = 0; } });
$("dps-log").addEventListener("click", async e => {      // 같은 기록을 한 번 더 누르면 방금 전투로
  const b = e.target.closest("[data-r]"); if (!b) return;
  const id = b.dataset.r, r = dpPick && dpPick.id === id ? null : await api.dps_load(id);
  dpPick = r && {...r, id}; dpOpen = -1; dpDraw();
});

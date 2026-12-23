// 확인한 사람·새로 온 사람은 party_watch.py 가 기억 (게임 위 창과 같이 씀, 파티에서 나가면 지움)
const TK = {qs: [], edit: false, ok: {}, fresh: []};
function tDraw() {                                              // 질문 목록 (체크리스트는 파티원 목록에 합침 — raid.js rParty)
  if (TK.edit) return;                                          // 질문 적는 중에는 다시 그리지 않음
  $("rd-talk").innerHTML = `<h4><b>한국어 소통 확인</b><button class="rd-hand ${TK.qs.length ? "" : "first"}" data-tk="edit">질문 적기</button></h4>` +
    (TK.qs.map((q, i) => `<div class="rd-out tk-q"><span>${esc(q)}</span><button class="btn" data-q="${i}">복사</button></div>`).join("") ||
      `<div class="rd-desc">물어볼 질문을 미리 적어 두면 여기서 바로 복사할 수 있어요.</div>`);
}
$("rd-party").addEventListener("click", e => {                  // 이름을 누르면 확인 ↔ 취소
  const b = e.target.closest("[data-ok]"); if (!b) return;
  rPush({ok: b.dataset.ok, on: !TK.ok[b.dataset.ok]});
});
function tEdit() {
  TK.edit = true;
  $("rd-talk").innerHTML = `<h4><b>한국어 소통 확인</b></h4><div class="rd-desc">질문을 한 줄에 하나씩 적으세요. 적은 그대로 복사돼요.</div>
    <textarea id="tk-ta" rows="5" maxlength="2000" spellcheck="false"></textarea>
    <div class="tk-b"><button class="btn" data-tk="cancel">취소</button><button class="btn go" data-tk="save">저장</button></div>`;
  $("tk-ta").value = TK.qs.join("\n"); $("tk-ta").focus();
}
$("rd-talk").addEventListener("click", async e => {
  const b = e.target.closest("button"); if (!b) return;
  const d = b.dataset;
  if (d.q) {
    const ok = await rCopy(TK.qs[d.q]);
    b.textContent = ok ? "복사됨!" : "복사 실패"; b.classList.toggle("on", ok);
    setTimeout(() => { b.textContent = "복사"; b.classList.remove("on"); }, 1500);
  }
  else if (d.tk === "edit") tEdit();
  else if (d.tk === "cancel") { TK.edit = false; tDraw(); }
  else if (d.tk === "save") {
    const l = [...new Set($("tk-ta").value.split("\n").map(x => x.trim()).filter(Boolean))];
    if (!await api.talk_set(l)) { $("err").textContent = "질문을 저장하지 못했어요"; return; }
    TK.qs = l; TK.edit = false; tDraw();
  }
});
async function talkOpen() { try { TK.qs = await api.talk_get(); } catch (e) {} tDraw(); }

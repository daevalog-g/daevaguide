"""
0x5611(접속 가방)·0x561B(아이템 변화) 안의 각인 블록 → 아이템마다 옵션 번호. 이름은 데이터\\imprint_ids.json.
"""
import json
import re
import sys
from pathlib import Path

import paths
from paths import log_error

_IMP = re.compile(rb"\xed\x03.\x03.{4}\x00{9}", re.S)

def parse_item_records(body):
    """0x561B 등 아이템 갱신 패킷에서 '영혼 각인' 블록이 있는 아이템을 모두 꺼낸다.
    블록: ed03 ?? 03 + 0×13, [n]{u16 스탯, u32 수치}, [n]{u16,u32 0}, [m]{u32 스킬, u8 1}, [m]{u32, u8 0},
          추가 칸(보라색 줄): [n]{u16 스탯, u32 수치}[m]{u32 스킬, u8 1}
    아이템 머리: [u56 번호][00][u32 아이템 종류][u32 개수=1][u32 0]"""
    out = []
    u16 = lambda i: int.from_bytes(body[i:i + 2], "little")
    u32 = lambda i: int.from_bytes(body[i:i + 4], "little")
    prev_end = 0
    for m in _IMP.finditer(body):
        p = m.end()
        try:
            n = body[p]; p += 1
            if n > 8: continue
            stats = [(u16(p + 6 * j), u32(p + 6 * j + 2)) for j in range(n)]; p += 6 * n
            n2 = body[p]; p += 1 + 6 * n2
            k = body[p]; p += 1
            if k > 8: continue
            skills = [u32(p + 5 * j) for j in range(k)]; p += 5 * k
            k2 = body[p]; p += 1 + 5 * k2
            tail = body[p:p + 16].hex()
            extra = []
            en = body[p]
            if en <= 2:
                q = p + 1
                ex_st = [(u16(q + 6 * j), u32(q + 6 * j + 2)) for j in range(en)]; q += 6 * en
                ek = body[q]
                if ek <= 2:
                    ex_sk = [u32(q + 1 + 5 * j) for j in range(ek)]
                    if all(1 <= st < 2000 for st, _ in ex_st) and all(10_000_000 <= sk < 30_000_000 for sk in ex_sk):
                        extra = [("stat", st, v) for st, v in ex_st] + [("skill", sk, 0) for sk in ex_sk]
                        stats += ex_st
                        skills += ex_sk
                        p = q + 1 + 5 * ek
        except IndexError:
            continue
        head = None
        lo = max(prev_end, 0)
        for i in range(m.start() - 20, lo - 1, -1):     # 1순위: 장비 머리 모양 (개수 1, 뒤 0)
            tpl = u32(i + 8)
            if (body[i + 7] == 0 and int.from_bytes(body[i:i + 6], "little") >= 0x8000
                    and 100_000_000 <= tpl < 0x30000000 and tpl & 0xFFFFFF and u32(i + 12) == 1 and u32(i + 16) == 0):
                head = (int.from_bytes(body[i:i + 8], "little"), tpl)
                break
        if not head:
            for i in range(m.start() - 12, lo - 1, -1):  # 2순위: 예전 방식
                uid, tpl = u32(i), u32(i + 8)
                if (0x8000 <= uid < 0x80000000 and body[i + 4] == 0 and body[i + 5] and body[i + 6] == 0
                        and body[i + 7] == 0 and 100_000_000 <= tpl < 0x30000000 and tpl & 0xFFFFFF):
                    head = (int.from_bytes(body[i:i + 8], "little"), tpl)
                    break
        prev_end = p
        out.append({"uid": head[0] if head else None, "template": head[1] if head else None,
                    "stats": stats, "skills": skills, "extra": extra, "tail": tail})
    return out


_NAMES = None
EXTRA = {"243": ("행동력 자연 회복", 100), "330": ("육체계 저항%", 100)}
# 이름표에 긴 설명으로 적힌 것 → 게임 설명창 이름. 322 충격계 저항·326 정신계 저항 [확인 12-20 징벌의 등불 설명창], 적중 3개는 짝·남은 계열이라 [추정]
SHORT = {"기절·넘어짐·공중 속박·잡기 적중 추가%": "충격계 적중%", "기절·넘어짐·공중 속박·잡기 저항 추가%": "충격계 저항%",
         "공포·수면·변이·도발·봉인 적중 추가%": "정신계 적중%", "공포·수면·변이·도발·봉인 저항 추가%": "정신계 저항%",
         "빙결·마비·속박·실명·무기력·둔화·중독·출혈 적중 추가%": "육체계 적중%"}


def names():
    """imprint_ids.json → (스탯 {번호: (이름, 나눌 값)}, 스킬 {코드: 이름}). exe 면 안에 넣은 것도 찾음"""
    global _NAMES
    if _NAMES is None:
        d = {}
        for p in (paths.DATA / "imprint_ids.json", Path(getattr(sys, "_MEIPASS", ".")) / "data" / "imprint_ids.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                break
            except FileNotFoundError:
                continue
            except Exception:
                log_error("soul_parse.names")
        _NAMES = ({**EXTRA, **{k: (SHORT.get(v[0], v[0]), v[1] or 1) for k, v in (d.get("stats") or {}).items()}}, d.get("skills") or {})
    return _NAMES


def soul_lines(rec):
    """아이템 하나의 조율 줄 → [{"n": 이름, "v": 수치 글자}] (스탯 먼저, 스킬 +1 다음)"""
    st, sk = names()
    ex = rec.get("extra") or []
    nx_st = sum(1 for e in ex if e[0] == "stat")         # 추가 칸(보라색 줄)은 목록 끝에 붙어 있음 → "x" 표시
    nx_sk = sum(1 for e in ex if e[0] == "skill")
    out = []
    for i, (sid, v) in enumerate(rec["stats"]):
        nm, div = st.get(str(sid), (f"#{sid}", 1))
        out.append({"n": nm, "v": f"{v / div:g}", **({"x": 1} if i >= len(rec["stats"]) - nx_st else {})})
    for i, code in enumerate(rec["skills"]):
        out.append({"n": sk.get(str(code), f"스킬 {code}"), "v": "+1", **({"x": 1} if i >= len(rec["skills"]) - nx_sk else {})})
    return out


ARC_PARTS = ["성배", "양피지", "나침반", "종", "거울", "천칭", "열쇠", "모래시계", "주사위", "등불"]


ARC_SETS = {5: "징벌", 6: "수호", 7: "불굴"}     # 종류 번호 끝자리 = 세트 [확인 12-20 공식 아이템 사전: 810630005 징벌의 천칭 …]


def arcana_lines(inv, i):
    """0x5611 아르카나 기록(머리 위치 i) → {"part", "main": [[이름, 수치]], "opts": [{"n", "lv"|"v"}]}.
    이름 뒤 03 + 0×12 다음: [n]{u16 주 스탯,u32} [n]{u16 옵션 스탯,u32 기본} [n]{u16,u32 강화로 붙은 값}
    [k]{u32 스킬,u8 기본 1} [k]{u32 스킬,u8 강화로 붙은 레벨}. 스킬 레벨 = 둘의 합 (+5 면 합 9) [확인], 스탯 수치 합 [추정]"""
    st, sk = names()
    u16 = lambda p: int.from_bytes(inv[p:p + 2], "little")
    u32 = lambda p: int.from_bytes(inv[p:p + 4], "little")
    tpl = u32(i + 8)
    part = (tpl // 100000) % 100
    p = inv.find(b"\x03" + b"\x00" * 12, i + 26, i + 120)
    if p < 0 or not 1 <= part <= 10:
        return None
    p += 13
    L = []
    for kind in "SSSKK":
        n = inv[p]; p += 1
        if n > 8:
            return None
        if kind == "S":
            L.append([(u16(p + 6 * j), u32(p + 6 * j + 2)) for j in range(n)]); p += 6 * n
        else:
            L.append([(u32(p + 5 * j), inv[p + 5 * j + 4]) for j in range(n)]); p += 5 * n
    sname = lambda s: st.get(str(s), (f"#{s}", 1))
    main = [[sname(s)[0], f"{v / sname(s)[1]:g}"] for s, v in L[0]]
    opts = []
    add = dict(L[2])
    for s, v in L[1]:
        nm, div = sname(s)
        opts.append({"n": nm, "v": f"{(v + add.get(s, 0)) / div:g}"})
    add = dict(L[4])
    for c, lv in L[3]:
        opts.append({"n": sk.get(str(c), f"스킬 {c}"), "lv": lv + add.get(c, 0)})
    return {"part": ARC_PARTS[part - 1], "set": ARC_SETS.get(tpl % 1000, "다른 세트"), "main": main, "opts": opts}

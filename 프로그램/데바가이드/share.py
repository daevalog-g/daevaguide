"""세팅 공유 — 내 캐릭터 세팅이나 직접 고친 기준을 파일 하나로 내보내고, 받은 파일을 기준으로 불러옴.
- 파일 모양 = setting_guide.json 과 같음 (classes 에 든 직업만 비교에 쓰고, 없는 직업은 비교 안 함)
- 캐릭터 이름·서버·아이템 번호는 넣지 않음
- 받은 파일은 아는 칸만 골라 새로 만듦 (모르는 칸·이상한 글자·너무 긴 글은 버림)"""
import json
import re
from pathlib import Path

TYPE = "daevaguide-setting"
SETS = ("불굴", "징벌", "수호")
BIG = ("성배", "양피지", "나침반", "종", "거울", "천칭")
SMALL = ("열쇠", "모래시계", "주사위", "등불")
PARTS = ("무기", "가더", "투구", "견갑", "흉갑", "각반", "장갑", "장화", "망토", "목걸이", "귀걸이", "반지1", "반지2", "팔찌", "브로치", "인장")
MAX_SIZE = 2_000_000


def _txt(v, n=60):
    """화면에 그대로 넣어도 안전한 짧은 글"""
    return re.sub(r"[<>&\"'`\x00-\x1f]", "", v if isinstance(v, str) else "").strip()[:n]


def _int(v, lo, hi):
    return min(hi, max(lo, v)) if isinstance(v, int) and not isinstance(v, bool) else None


def _opt(name):
    """'피해 증폭%' '시간[시엘]' → '피해 증폭' '시간' (기준 파일에 적는 모양)"""
    return re.sub(r"\[.*?\]", "", str(name)).rstrip("%").strip()


def _set_text(sets):
    """{부위: 세트} → '불굴 2(성배·양피지) + 징벌 …' (setting.js arcSet 이 읽는 모양)"""
    out = []
    for s in SETS:
        ps = [p for p in BIG + SMALL if sets.get(p) == s]
        if ps:
            out.append(f"{s} {len(ps)}({'·'.join(ps)})")
    return " + ".join(out)


def _soul(gear):
    """부위 → 열 → 추천 순서. 같은 부위 두 개(귀걸이·팔찌…)는 열 두 개로 → 어느 쪽에 껴도 더 맞는 열과 비교됨"""
    out = {}
    for slot, it in (gear or {}).items():
        lines = (it or {}).get("soul") or []
        ring = slot.startswith("반지")
        part = slot if ring else slot.rstrip("12")
        if part not in PARTS or not lines:
            continue
        if ring:                                   # 반지는 추천 스킬만 비교함
            names = [_opt(x["n"]) for x in lines if not x.get("x") and str(x.get("v", "")).startswith("+")]
            col = "추천 스킬"
        else:                                      # 결속 칸은 맨 뒤
            names = [_opt(x["n"]) for x in sorted(lines, key=lambda x: bool(x.get("x")))]
            col = "공유 세팅" + (" " + slot[-1] if slot[-1] in "12" else "")
        if names:
            out.setdefault(part, {})[col] = [[n] for n in names]
            if ring:                               # 결속 칸은 따로 (없으면 "없음") → 같은 세팅끼리 비교하면 다 맞게 (12-25)
                out[part]["결속"] = [[next((_opt(x["n"]) for x in lines if x.get("x")), "없음")]]
    return out


def missing(d):
    """내보내기에 필요한데 아직 못 읽은 것"""
    out = []
    if not d.get("levels"):
        out.append("스킬")
    if d.get("stigma") is None:
        out.append("스티그마")
    if not any(d.get("arcana_opt") or []):
        out.append("아르카나")
    if not _soul(d.get("gear")):
        out.append("영혼 각인")
    return out


def from_char(d, cls, base, sets=None, skill_names=None):
    """캐릭터 기록 → 한 직업만 든 기준. base = 그 직업 기본 기준(스킬 이름표로 씀), sets = 화면이 알아낸 {부위: 세트}"""
    lv, spec = d.get("levels") or {}, d.get("spec") or {}
    names = dict(skill_names or {})                # {4자리 번호: 이름}
    names.update({s["id"]: s["name"] for s in base.get("skills") or []})
    names.update({o["id"]: o["name"] for g in base.get("stigma") or [] for o in g["opts"] if o.get("id")})
    arc = [a for a in d.get("arcana_opt") or [] if a]
    mine = {**(sets or {}), **{a["part"]: a["set"] for a in arc if a.get("set")}}
    c = {"code": base["code"],
         "skills": [{"id": s["id"], "name": s["name"], "kind": s.get("kind", ""), "lv": lv.get(s["id"]) or None,
                     "spec": sorted(spec.get(s["id"]) or [])} for s in base.get("skills") or []],
         "stigma": [{"pick": 1, "opts": [{"id": i, "name": names.get(i, i), "lv": lv.get(i) or 1, "note": ""}]}
                    for i in d.get("stigma") or []],
         "arcana_set": _set_text(mine),
         "arcana_opts": {a["part"]: [[_opt(o["n"]), o.get("lv") or 0] for o in a["opts"]] for a in arc if a["part"] in BIG},
         "arcana_pool": {a["part"]: [_opt(o["n"]) for o in a["opts"]] for a in arc if a["part"] in SMALL},
         "arcana_enh": {a["part"]: e for a, e in zip(d.get("arcana_opt") or [], d.get("arcana") or []) if a and e is not None},
         "soul": _soul(d.get("gear"))}
    return {"type": TYPE, "v": 1, "source": f"공유 세팅 ({cls})", "classes": {cls: c}}


def from_std(std, base, cls):
    """직접 고친 기준 → 고친 직업만 (고친 게 없으면 지금 보는 직업만)"""
    sc, bc = std.get("classes") or {}, base.get("classes") or {}
    pick = {k: v for k, v in sc.items() if v != bc.get(k)} or {k: v for k, v in sc.items() if k == cls}
    return {"type": TYPE, "v": 1, "source": _txt(std.get("source"), 80), "classes": pick}


def _clean_class(c, code):
    out = {"code": code, "skills": [], "stigma": []}
    for s in c.get("skills") or []:
        if re.fullmatch(r"\d{4}", str(s.get("id"))):
            out["skills"].append({"id": str(s["id"]), "name": _txt(s.get("name")), "kind": _txt(s.get("kind"), 20),
                                  "lv": _int(s.get("lv"), 0, 60) or None,
                                  "spec": sorted({x for x in s.get("spec") or [] if _int(x, 1, 5) == x})})
    for g in (c.get("stigma") or [])[:20]:
        opts = [{"id": str(o.get("id") or "") if re.fullmatch(r"\d{4}", str(o.get("id") or "")) else "", "name": _txt(o.get("name")),
                 "lv": _int(o.get("lv"), 0, 60) or 0, "note": _txt(o.get("note"), 80)} for o in (g.get("opts") or [])[:10]]
        if opts:
            out["stigma"].append({"pick": _int(g.get("pick"), 1, len(opts)) or 1, "opts": opts})
    out["arcana_set"] = _txt(c.get("arcana_set"), 200)
    ao, pool = c.get("arcana_opts") or {}, c.get("arcana_pool") or {}
    out["arcana_opts"] = {p: [[_txt(o[0]), _int(o[1], 0, 10) or 0] for o in ao[p][:8] if _txt(o[0])] for p in BIG if ao.get(p)}
    if pool:
        out["arcana_pool"] = {p: [_txt(n) for n in pool[p][:8] if _txt(n)] for p in SMALL if pool.get(p)}
    ae = c.get("arcana_enh") or {}
    if ae:
        out["arcana_enh"] = {p: _int(ae[p], 0, 20) for p in BIG + SMALL if _int(ae.get(p), 0, 20) is not None}
    out["soul"] = {}
    for p, cols in (c.get("soul") or {}).items():
        if p in PARTS or p == "반지":
            new = {_txt(k, 20): [x for x in ([_txt(n) for n in alts[:5] if _txt(n)] for alts in rows[:12]) if x]
                   for k, rows in list(cols.items())[:8]}
            out["soul"][p] = {k: v for k, v in new.items() if k and v}
    if c.get("wings"):
        out["wings"] = [_txt(w) for w in c["wings"][:3]]
    if not out["skills"]:
        raise ValueError("no skills")
    return out


def load(path, codes):
    """받은 파일 → 깨끗한 기준. 우리 파일이 아니거나 망가졌으면 ValueError. codes = {직업: 직업 번호}"""
    p = Path(path)
    if p.stat().st_size > MAX_SIZE:
        raise ValueError("too big")
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except UnicodeError as e:
        raise ValueError(f"bad file {e!r}") from e
    return parse(d, codes)


def parse(d, codes):
    """파일이나 홈페이지에서 받은 내용 → 깨끗한 기준 (load 와 같은 검사)"""
    try:
        classes = {k: _clean_class(v, codes[k]) for k, v in d["classes"].items() if k in codes}
    except (KeyError, TypeError, AttributeError, IndexError, UnicodeError, RecursionError) as e:
        raise ValueError(f"bad file {e!r}") from e
    if not classes:
        raise ValueError("no classes")
    return {"type": TYPE if d.get("type") == TYPE else "", "source": _txt(d.get("source"), 80) or "받은 기준", "classes": classes}

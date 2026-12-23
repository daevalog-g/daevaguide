"""딜분석기: 보스 전투가 끝나면 내 명중·치명타·강타·전방/후방 비율을 숫자로 보여 주고 낮음/보통/높음을 붙임.
게임 패킷을 읽기만 함 (게임 입력 없음). packet_hub 에 필요한 번호만 구독.
  [u16 a: bit8 치명타][u16 상태: bit3 강타, bit1 패리(피해 약 절반), bit0 회피(추정), bit2 완벽(추정)][u8 위치: bit0 후방, bit1 전방, 0 = 측면]
- 내 캐릭터 번호: 0x364A 의 번호 (지역 이동마다 바뀜, 같은 번호 2번 연속이면 바꿈). 못 잡았으면 0x3847(내 스킬 재사용 대기)의 스킬을 쓴 사람
- 직업: 내가 쓴 스킬 번호 앞 두 자리 (11 검성 … 19 권성)
- 보스 판정: 한 대상을 30초 넘게, 내가 100타 넘게 친 전투
  표에 없으면 비워 둠 (잡은 순서로 세면 잡몹 때문에 틀림, 녹화로 확인). 결과에는 번호만 적고 이름·몇 넴은 볼 때 붙임 → 표를 늘리면 옛 기록에도 나옴
- 결과: 기록\\데바가이드\\deal\\날짜_시각.json (명중 연구용으로 상태 칸 비트 수도 같이 적음)"""
import json
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import paths
from paths import load_json, log_error, save_json
from hit_parse import parse_3804, parse_hp, rv

OPS = (0x3804, 0x8D00, 0x364A, 0x3847, 0x3802, 0x3633, 0x4001, 0x6100, 0x3641)
# 몬스터 번호 → 몇 넴 (전투 기록에서 늘 이 순서로 나온 것. 번호 순서와 다른 던전이 많음)
BOSS_NO = {m: i for g in (
    (2301059, 2301060), (2301089, 2301090), (2301179, 2301180),                # 무스펠 어려움·보통·쉬움
    (2301112, 2301113), (2301162, 2301163),                                    # 비탄 어려움·쉬움
    (2301209, 2301207, 2301208),                                               # 침식의 정화소
    (2301701, 2301702, 2301703), (2301721, 2301722, 2301723),                  # 타락한 데바의 성 보통·어려움
    (2300437, 2300438, 2300436), (2300443, 2300444, 2300442), (2300446, 2300447, 2300445),   # 노이란 1·2·3단계
    (2300092, 2300091, 2300090), (2301402, 2301401, 2301403),  # 신전 4단계, 환영의 회랑 탐험
    (2300950, 2300948)) for i, m in enumerate(g, 1)}                           # 우루구구 보통
BOSS_NO.update({2301115: 2, 2301143: 2, 2301145: 2, 2301165: 2, 2921437: 2, 2921373: 3})      # 2페이즈에서 번호가 바뀌는 보스
NAME_FILES = [paths.DATA / "dungeon_names.json", Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "data" / "dungeon_names.json"]
_names = None


def names():
    """dungeon_names.json {번호: {"name", "diff"}}"""
    global _names
    if _names is None:
        _names = {}
        for p in NAME_FILES:
            try:
                _names = load_json(p, {})
            except OSError:
                log_error("deal_check.names")
            if _names:
                break
    return _names


def dungeon_name(n):
    """던전 번호 → 화면에 보일 이름. 던전 밖·모르는 지도는 "" """
    d = names().get(str(n))
    if d:
        return " ".join(x for x in (d.get("name"), d.get("diff")) if x)
    return "이름 모르는 던전" if n and 600_000 <= n < 700_000 else ""
IDLE_END = 45.0          # 이 시간 동안 내가 안 치고 그 대상 체력도 안 깎이면 전투 끝 (25초였을 땐 보스 무적·이동 구간에서 한 판이 둘로 나뉨, 12-23 녹화)
AWAY_END = 180.0         # 파티원이 계속 깎고 있어도 내가 이만큼 안 치면 끝
KILL_WAIT = 3.0          # 체력 0 뒤 이만큼 안 맞으면 끝
MIN_SEC = 30.0
MIN_HITS = 100
OUT = paths.REC / "데바가이드" / "deal"
BASE_FILES = [paths.DATA / "데바가이드" / "deal_baseline.json",
              Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "data" / "deal_baseline.json"]   # exe 안에 든 것
CLASSES = {"11": "검성", "12": "수호성", "13": "살성", "14": "궁성", "15": "마도성",
           "16": "정령성", "17": "치유성", "18": "호법성", "19": "권성"}
# 위치 규칙: 전방 = 후방이 적어야 좋음, 후방 = 많아야 좋음. 나머지 직업은 위치 판정 안 함
POSITION = {"검성": "전방", "수호성": "전방", "권성": "전방", "살성": "후방"}


def load_baseline(extra=()):
    for p in list(extra) + BASE_FILES:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        except Exception:
            log_error(f"deal_check.baseline {p}")
    return {}


def grade(v, lo, hi):
    if lo is None or hi is None:
        return ""
    return "낮음" if v < lo else "높음" if v > hi else "보통"


def judge(r, base):
    """전투 결과 → 화면에 보일 줄 + 조언"""
    b = (base.get("classes") or {}).get(r["cls"] or "", {})
    rows, tips = [], []
    for key, label in (("hit", "명중"), ("crit", "치명타"), ("strong", "강타")):
        v = r[key + "_rate"]
        q = b.get(key) or [None, None]
        if key == "hit":                       # 같은 직업 기준이 아직 없음 → 고정 (추정: 97% 넘으면 높음, 90% 아래면 낮음)
            g = grade(v, 90, 97).replace("높음", "충분")   # 거의 다 맞음 = 더 올릴 필요 없음
            raw = r.get("raw") or {}
            note = f"패리 {raw.get('blocked', 0)}번 · 회피 {raw.get('evaded', 0)}번 (패리 = 피해 절반쯤)"
        elif key == "crit":
            g = grade(v, 70, 75.9).replace("높음", "충분")               # (확정 치명 스킬 때문에 80% 넘게 나올 수 있음 → 그것도 높음)
            note = "최대 80% · 76% 넘으면 충분"
        else:
            g = grade(v, q[0], q[1])
            note = f"같은 직업 보통 {q[0]}~{q[1]}%" if q[0] is not None else ""
        rows.append({"key": key, "label": label, "value": v, "grade": g, "note": note})
        if g == "낮음":
            tips.append({"crit": "치명타가 낮아요. 치명타를 더 올리세요.",
                         "hit": "명중이 낮아서 공격이 막혀요. 명중을 더 올리세요.",
                         "strong": "강타가 낮아요. 강타를 더 올리세요."}[key])
    back = r["back_rate"]
    front = r.get("front_rate", round(100 - back, 1))      # 나머지 = 측면
    pos = POSITION.get(r["cls"] or "")
    qb = b.get("back") or [None, None]
    pg = ""
    if pos == "전방":
        pg = "낮음" if front < 75 else "좋음"                 # 측면·후방 25% 까지는 봐줌 (보스 회전·이동)
        if pg == "낮음":
            tips.append(f"{r['cls']}인데 전방 딜이 {front:.0f}%예요. 전방에서 딜하세요.")
    elif pos == "후방" and qb[0] is not None:
        pg = "낮음" if back < qb[0] else "좋음"
        if pg == "낮음":
            tips.append(f"{r['cls']}인데 후방 딜이 {back:.0f}%예요. 후방에서 딜하세요.")
    rows.append({"key": "pos", "label": "전방 / 후방", "front": front, "back": back, "side": round(100 - front - back, 1), "grade": pg,
                 "note": f"{pos}에서 치는 직업" if pos else "위치 기준 없는 직업"})
    return {"rows": rows, "tips": tips, "dungeon": dungeon_name(r.get("dg")), "no": BOSS_NO.get(r.get("mob"))}


class DealCheck:
    def __init__(self, on_result=None, clock=time.time):
        self.on_result = on_result
        self.now = clock
        self.lock = threading.Lock()
        self.me = None
        self.me_wait = None           # 마지막 0x364A 번호
        self.cd_skills = set()        # 0x3847 에 나온 내 스킬 (앞 4자리)
        self.cast_by = Counter()      # 내 스킬을 쓴 사람
        self.fights = {}              # 대상 → 전투
        self.char = None              # 접속한 캐릭터 (0x3633)
        self.dg = None                # 지금 던전 번호
        self.mob = {}                 # 개체 → 몬스터 번호
        self.last = None              # 마지막 결과
        self.seq = 0
        self.status = "보스 전투 기다리는 중"

    def start(self):
        from packet_hub import hub
        hub().subscribe(OPS, self.on_op, "deal_check")
        threading.Thread(target=self._loop, daemon=True, name="deal_check").start()

    def reset(self):
        """기능을 끔 → 진행 중이던 전투와 내 번호를 버림 (다시 켜면 스킬 몇 번 쓰면 다시 찾음)"""
        with self.lock:
            self.me = self.me_wait = None
            self.cd_skills.clear()
            self.cast_by.clear()
            self.fights.clear()
            self.char = self.dg = None
            self.mob.clear()

    def _loop(self):
        while True:
            time.sleep(1)
            try:
                self.tick()
            except Exception:
                log_error("deal_check.tick")

    # ----- 패킷 -----
    def on_op(self, op, body):
        with self.lock:
            if op == 0x3804:
                self.on_hit(body)
            elif op == 0x8D00:
                r = parse_hp(body)
                if r and r[0] in self.fights:
                    f = self.fights[r[0]]
                    if r[1] == 0:
                        f["kill"] = self.now()
                    elif f.get("hp") is not None and f["hp"] < f["hp_max"] * 0.95 and r[1] >= f["hp_max"] * 0.99 \
                            and f["total"] < f["hp_max"] * 1.2:
                        f["reset"] = True
                    if f.get("hp") is not None and r[1] < f["hp"]:
                        f["down"] = self.now()     # 누가 치든 체력이 깎이는 중 = 전투가 안 끝남
                    f["hp"] = r[1]
                    f["hp_max"] = max(f.get("hp_max", 0), r[1])
            elif op == 0x3641:
                e, i = rv(body, 0)
                self.mob[e] = int.from_bytes(body[i + 5:i + 9], "little")
            elif op in (0x4001, 0x6100):
                self._place(op, bytes(body))
            elif op == 0x3633:
                import cp_watch
                from char_watch import CharWatch
                self.char = CharWatch._name(body, cp_watch) or self.char
            elif op == 0x364A:
                ent = rv(body[0:2], 0)[0]
                if ent and (self.me is None or ent == self.me_wait):
                    self.me = ent
                self.me_wait = ent                     # 지역 이동 = 번호가 바뀜 → 같은 새 번호가 두 번 오면 바꿈
            elif op == 0x3847:
                n, i = body[0], 1
                for _ in range(min(n, 40)):
                    self.cd_skills.add(int.from_bytes(body[i:i + 4], "little") // 10000)
                    i += 4
                    _, i = rv(body, i)
            elif op == 0x3802 and self.cd_skills:
                a, i = rv(body, 0)
                if int.from_bytes(body[i + 1:i + 5], "little") // 10000 in self.cd_skills:
                    self.cast_by[a] += 1
                    if self.me is None and self.cast_by[a] >= 5 and self.cast_by.most_common(1)[0][0] == a:
                        self.me = a

    def _place(self, op, b):
        """지금 던전 번호. 0x4001 = 지도 (마을·필드면 던전 밖), 0x6100 = [던전][단계 1 대기 · 2 진행 · 3 클리어 · 4 퇴장]"""
        n = int.from_bytes(b[:4], "little") if len(b) >= 4 else 0
        if op == 0x4001 and 0 < n < 10_000_000:
            if n < 600_000 or n >= 700_000 or str(n) in names() or not self.dg:      # 이름 없는 지도 번호는 같은 던전의 다른 구역일 수 있음 (타락한 데바의 성 600145)
                self.dg = n if n >= 200_000 else None
            if len(self.mob) > 5000:               # 등장(0x3641)이 지도보다 먼저 오기도 해서 매번 비우지 않음
                self.mob.clear()
        elif op == 0x6100 and len(b) >= 5 and b[4] in (1, 2, 3):
            self.dg = n if n >= 200_000 else None

    def on_hit(self, b):
        i = 0
        tgt, i = rv(b, i)
        flag = b[i]
        att, j = rv(b, i + 2)
        if self.me is None or att != self.me or tgt == att:
            return
        _, _, skill, dmg, extra, crit, strong, back = parse_3804(b)
        now = self.now()
        f = self.fights.get(tgt)
        if f is None:
            f = self.fights[tgt] = {"start": now, "last": now, "total": 0, "rated": 0, "crit": 0, "strong": 0,
                                    "back": 0, "front": 0, "blocked": 0, "evaded": 0, "zero": 0, "bits": Counter(), "skills": Counter(),
                                    "char": self.char, "dg": self.dg, "mob": self.mob.get(tgt)}
        f["last"] = now
        f["total"] += dmg
        if skill:
            f["skills"][skill // 10000] += 1
        if back is None or not flag & 0x02:
            return
        k = j + 4 + 2
        st = int.from_bytes(b[k:k + 2], "little")
        f["rated"] += 1
        f["crit"] += crit
        f["strong"] += strong
        f["back"] += back
        f["front"] += bool(b[k + 2] & 2)
        if st & 0x02:
            f["blocked"] += 1
        if st & 0x01:
            f["evaded"] += 1
        if not dmg:
            f["zero"] += 1
        for bit in range(16):
            if st >> bit & 1:
                f["bits"][bit] += 1

    # ----- 전투 끝 -----
    def tick(self):
        now = self.now()
        done = []
        with self.lock:
            for tgt, f in list(self.fights.items()):
                if now - max(f["last"], f.get("down", 0)) > IDLE_END or now - f["last"] > AWAY_END or f.get("reset") or (f.get("kill") and now - f["kill"] > KILL_WAIT):
                    done.append((tgt, self.fights.pop(tgt)))
        for tgt, f in done:
            self.close(tgt, f)

    def close(self, tgt, f):
        dur = f["last"] - f["start"]
        if dur < MIN_SEC or f["rated"] < MIN_HITS:
            return
        if self.last and self.last["target"] != tgt and now_gap(self.last, f) and self.last["rated"] >= f["rated"]:
            return                                     # 같은 때 끝난 쫄 전투 (보스보다 덜 친 것) 은 안 띄움
        top = Counter(str(s)[:2] for s in f["skills"].elements()).most_common(1)
        cls = CLASSES.get(top[0][0]) if top else None
        n = f["rated"]
        r = {"time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f["last"])), "target": tgt, "cls": cls,
             "char": f["char"], "dg": f["dg"], "mob": f["mob"],
             "duration": round(dur, 1), "end_t": f["last"], "kill": bool(f.get("kill")), "total": f["total"],
             "rated": n, "crit_rate": round(f["crit"] / n * 100, 1), "strong_rate": round(f["strong"] / n * 100, 1),
             "back_rate": round(f["back"] / n * 100, 1), "front_rate": round(f["front"] / n * 100, 1),
             "hit_rate": round((n - f["blocked"] - f["evaded"]) / n * 100, 1),
             "dps": round(f["total"] / max(dur, 1)), "raw": {"blocked": f["blocked"], "evaded": f["evaded"], "zero": f["zero"],
                                                             "bits": dict(sorted(f["bits"].items()))}}
        r.update(judge(r, load_baseline()))
        self.last = r
        self.seq += 1
        try:
            OUT.mkdir(parents=True, exist_ok=True)
            save_json(OUT / f"{time.strftime('%Y%m%d_%H%M%S', time.localtime(f['last']))}_{tgt}.json", r, indent=1)
        except Exception:
            log_error("deal_check.save")
        if self.on_result:
            try:
                self.on_result(r)
            except Exception:
                log_error("deal_check.on_result")

    def snapshot(self):
        return {"seq": self.seq, "last": self.last, "me": self.me, "char": self.char}


def now_gap(last, f):
    return abs(last.get("end_t", 0) - f["last"]) < 40


_hist = {}


def history(n=20, files=300):
    """지난 보스 결과 (최근 것 먼저), 캐릭터마다 n개까지. 낮음/보통/높음 붙여서. 읽은 파일은 기억해 둠 (화면이 자주 부름)"""
    cnt = Counter()
    out = []
    try:
        base = load_baseline()
        for f in sorted(OUT.glob("*.json"))[::-1][:files]:
            try:
                r = _hist.get(f.name)
                if r is None:
                    r = _hist[f.name] = json.loads(f.read_text(encoding="utf-8"))
                cnt[r.get("char")] += 1
                if cnt[r.get("char")] > n:
                    continue
                r = {**r, **judge(r, base)}
                out.append({k: r.get(k) for k in ("time", "cls", "char", "dungeon", "no", "duration", "kill", "rows")})
            except Exception:
                pass
    except Exception:
        log_error("deal_check.history")
    return out


def latest_saved():
    """프로그램을 다시 켰을 때 마지막 결과 (기록 폴더에서)"""
    try:
        fs = sorted(OUT.glob("*.json"))
        if fs:
            r = json.loads(fs[-1].read_text(encoding="utf-8"))
            r.update(judge(r, load_baseline()))
            return r
    except Exception:
        log_error("deal_check.latest")
    return None

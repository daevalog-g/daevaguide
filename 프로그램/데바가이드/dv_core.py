"""
게임에 입력을 보내지 않음.
"""
import json
import math
from collections import defaultdict

CLASS_NAMES = {1: "검성", 2: "수호성", 3: "궁성", 4: "살성", 5: "정령성",
               6: "마도성", 7: "치유성", 8: "호법성", 9: "권성"}
POOL_NAMES = {"DaevanionCrystal": "데바니온", "ConquestCrystal": "정복",
              "BattleCrystal": "전투", "Season02Crystal01": "시즌2",
              "Season03Crystal01": "시즌3"}
POINT_TYPES = ["DaevanionCrystal", "ConquestCrystal", "BattleCrystal",
               "Season02Crystal01", "Season03Crystal01"]

KOR = {
    "CombatSpeed": "전투 속도%", "CriticalResist": "치명타 저항", "Critical": "치명타", "MPMax": "정신력",
    "FixingDamage": "추가 공격력", "HPMax": "생명력", "CoolTimeDecrease": "재시전 시간 감소%",
    "Defense": "추가 방어력", "DecreaseDamage": "피해 내성%", "Evasion": "추가 회피",
    "AmplifyAllDamage": "피해 증폭%", "Accuracy": "추가 명중", "AmplifyCriticalDamage": "치명타 피해 증폭%",
    "DecreaseCriticalDamage": "치명타 피해 내성%", "AdditionalHitResistRate": "다단 히트 저항%",
    "AdditionalHitRate": "다단 히트 적중%", "PvEAmplifyDamage": "PVE 피해 증폭%", "BossNpcAddDamage": "보스 공격력",
    "PvEAddDamage": "PVE 공격력", "PvEAccuracy": "PVE 명중", "BossNpcDefense": "보스 방어력", "PvEEvasion": "PVE 회피",
    "PvEDecreaseDamage": "PVE 피해 내성%", "PvEDamageDefense": "PVE 방어력", "BossNpcDecreaseDamage": "보스 피해 내성%",
    "BossNpcAmplifyDamage": "보스 피해 증폭%", "PvPDecreaseDamage": "PVP 피해 내성%", "PvPAddDamage": "PVP 공격력",
    "PvPDamageDefense": "PVP 방어력", "AbnormalAccuracy": "상태이상 적중%", "PvPCritical": "PVP 치명타",
    "PvPAccuracy": "PVP 명중", "PvPEvasion": "PVP 회피", "AbnormalResistance": "상태이상 저항%",
    "PvPCriticalResist": "PVP 치명타 저항", "PvPAmplifyDamage": "PVP 피해 증폭%", "AmplifyWeaponDamage": "무기 피해 증폭%",
    "IronWall": "철벽%", "Block": "막기", "DecreaseWeaponDamage": "무기 피해 내성%", "IgnoreIronWall": "철벽 관통%",
    "IgnoreRestoration": "재생 관통%", "MaxHPRatio": "생명력 증가%", "Restoration": "재생%", "DefenseRatio": "방어력 증가%",
    "DamageRatio": "공격력 증가%", "BlockPierce": "막기 관통", "WeaponDamage": "최대 공격력",
    "PerfectResist": "완벽 저항%", "Perfect": "완벽%", "SkillLevel": "스킬 레벨",
}


_LEVEL_POINTS = None


def ref_path(name):
    """(설명 생략)"""
    import sys
    from pathlib import Path
    from paths import DATA
    p = DATA / "참고자료" / name
    if p.exists():
        return p
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "data" / name


def _level(body):
    """0x3633 앞부분: [번호 varint][5바이트][이름 길이 varint][이름][서버 u16][직업 u32][종족 u8][레벨 u32] (daevanion_check login.rs)."""
    def vi(p):
        n = s = 0
        while True:
            x = body[p]
            p += 1
            n |= (x & 127) << s
            s += 7
            if x < 128:
                return n, p
    try:
        _, p = vi(0)
        ln, p = vi(p + 5)
        p += ln + 2 + 4 + 1
        return int.from_bytes(body[p:p + 4], "little")
    except Exception:
        return None


def parse_points(body):
    """0x3633 본문의 포인트 5종류. 목록이 2개 붙어 나옴: [쓴 포인트][보너스 포인트], 각 [05] {[종류 u8][값 u16 LE]} × 5.
    데바니온 전체 = 레벨 기본 포인트(daevanion_level_points.json) + 보너스 (daevanion_check 와 같은 계산, 2026-12-04 덤프로 확인).
    나머지 종류는 레벨 기본이 없어서 종류별 큰 값."""
    global _LEVEL_POINTS
    matches = []
    for p in range(len(body) - 15):
        if body[p] != 5:
            continue
        if all(body[p + 1 + 3 * i] == i + 1 for i in range(5)):
            vals = [body[p + 2 + 3 * i] | (body[p + 3 + 3 * i] << 8) for i in range(5)]
            if all(v <= 100000 for v in vals):
                matches.append(vals)
    if not matches:
        return None
    out = dict(zip(POINT_TYPES, [max(m[i] for m in matches) for i in range(5)]))
    if len(matches) >= 2:
        try:
            if _LEVEL_POINTS is None:
                _LEVEL_POINTS = json.load(open(ref_path("daevanion_level_points.json"), encoding="utf-8"))
            base = _LEVEL_POINTS.get(str(_level(body)))
            if base is not None and base + matches[1][0] >= matches[0][0]:
                out["DaevanionCrystal"] = base + matches[1][0]
        except Exception:
            pass
    return out


# ───────────────────────── 보드 데이터 ─────────────────────────
class Data:
    def __init__(self, path):
        raw = json.load(open(path, encoding="utf-8"))
        self.nodes = {n["id"]: n for n in raw["nodes"]}
        self.boards = {b["id"]: b for b in raw["boards"]}
        self.stat_names = raw["stat_names"]
        self.by_board = defaultdict(dict)  # board → {(r,c): node}
        self.start = {}
        for n in raw["nodes"]:
            self.by_board[n["b"]][(n["r"], n["c"])] = n
            if n["k"] == "Start":
                self.start[n["b"]] = n["id"]
        self.adj = {}
        for b, cells in self.by_board.items():
            for (r, c), n in cells.items():
                self.adj[n["id"]] = [cells[(r + dr, c + dc)]["id"]
                                     for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                                     if (r + dr, c + dc) in cells]

    def class_boards(self, class_id):
        return sorted((b for b in self.boards.values() if b["class_id"] == class_id), key=lambda b: b["order"])

    def pools(self, class_id):
        pools = defaultdict(list)
        for b in self.class_boards(class_id):
            pools[b["point_type"]].append(b["id"])
        return dict(pools)

    def class_of(self, opened):
        classes = {self.nodes[n]["b"] // 10 for n in opened if n in self.nodes}
        return classes.pop() if len(classes) == 1 else None

    def spent(self, opened, class_id, pool):
        bids = set(self.pools(class_id).get(pool, []))
        return sum(self.nodes[n]["cost"] for n in opened if n in self.nodes and self.nodes[n]["b"] in bids)


# ───────────────────────── 가치 (스탯 1당 전투력) ─────────────────────────
class Weights:
    """(설명 생략)"""

    def __init__(self, path):
        self.path = path
        self.anchors, self.manual, self.skill_values = [], {}, {}
        self.lab = {}
        self.cp = None
        self._cur = {}
        try:
            d = json.load(open(path, encoding="utf-8"))
            self.anchors = sorted(d.get("anchors", []), key=lambda a: a["cp"])
            self.manual = d.get("manual", {})
            self.skill_values = d.get("skill_values", {})
        except Exception:
            pass
        self._update()

    def set_cp(self, cp):
        if cp != self.cp:
            self.cp = cp
            self._update()

    def _update(self):
        a = self.anchors
        if not a:
            self._cur = {}
            return
        if len(a) == 1 or not self.cp:
            self._cur = dict(a[len(a) // 2]["w"])
            return
        lo, hi = a[0], a[-1]
        for i in range(len(a) - 1):
            if a[i]["cp"] <= self.cp <= a[i + 1]["cp"]:
                lo, hi = a[i], a[i + 1]
                break
        else:
            lo, hi = (a[0], a[1]) if self.cp < a[0]["cp"] else (a[-2], a[-1])
        t = math.log(self.cp / lo["cp"]) / math.log(hi["cp"] / lo["cp"])
        t = max(-0.6, min(1.6, t))
        cur = {}
        for k in set(lo["w"]) | set(hi["w"]):
            w0, w1 = lo["w"].get(k), hi["w"].get(k)
            cur[k] = (w0 if w1 is None else w1) if w0 is None or w1 is None else max(0.0, w0 + t * (w1 - w0))
        self._cur = cur

    def source(self, key):
        if key in self.manual:
            s = "직접"
        elif key in self._cur:
            s = "기본값"
        elif key in self.lab:
            s = f"기록 실측 {getattr(self, 'counts', {}).get(key, 0)}번"
        else:
            return "없음"
        m = getattr(self, "corr", {}).get(key)
        if m is not None and abs(m - 1) >= 0.02:
            s += f" · 보정 ×{m:.2f} ({self.corr_n.get(key, 0)}번)"
        return s

    def base(self, key):
        if key in self.manual:
            return float(self.manual[key])
        if key in self._cur:
            return float(self._cur[key])
        return float(self.lab.get(key, 0.0))

    def get(self, key):
        return self.base(key) * getattr(self, "corr", {}).get(key, 1.0)

    def calibrate(self, data, trials, char, tau=0.3, sigma=4.0):
        """바꿔 보기 결과(daevanion_trials.jsonl)로 스탯 가치 보정 배수를 자동 계산.
        1) 모든 캐릭터 기록 → 공통 배수, 2) 이 캐릭터 기록 → 공통 배수 근처에서 한 번 더 (릿지, 기본 1배 쪽으로 당김).
        식: 실제 전투력 변화 = Σ 배수_k × (그때 전투력 기준 기본 가치_k × 스탯 변화_k). 배수는 0.3~2배로 제한.
        2026-12-04 21번으로 하나 빼고 맞히기: 평균 오차 11.5 → 6.2."""
        import numpy as np
        saved_cp, eqs = self.cp, []
        try:
            for r in trials:
                real = r["cp"] - r["cp0"]
                if abs(real) > 2000:      # 버프·장비가 같이 바뀐 것
                    continue
                f = defaultdict(float)
                for n in r.get("add", []):
                    for k, v in data.nodes.get(n, {}).get("f", {}).items():
                        f[k] += v
                for n in r.get("remove", []):
                    for k, v in data.nodes.get(n, {}).get("f", {}).items():
                        f[k] -= v
                self.set_cp(r["cp0"])
                x = {k: self.base(k) * v for k, v in f.items() if abs(v) > 1e-9 and k != "SkillLevel" and self.base(k) > 0}
                if x:
                    eqs.append((r.get("char"), x, real))
        finally:
            self.set_cp(saved_cp)
        keys = sorted({k for _, x, _ in eqs for k in x})
        self.corr, self.corr_n, self.corr_info = {}, {}, ""
        if not keys:
            return ""

        def fit(rows, prior):
            A = np.array([[x.get(k, 0.0) for k in keys] for _, x, _ in rows])
            y = np.array([v for *_, v in rows], float)
            M = A.T @ A / sigma ** 2 + np.eye(len(keys)) / tau ** 2
            return np.linalg.solve(M, A.T @ y / sigma ** 2 + prior / tau ** 2)
        m = fit(eqs, np.ones(len(keys)))
        mine = [e for e in eqs if e[0] == char]
        if mine:
            m = fit(mine, m)
        self.corr = {k: float(min(2.0, max(0.3, v))) for k, v in zip(keys, m)}
        self.corr_n = {k: sum(1 for _, x, _ in mine if k in x) for k in keys}
        self.corr_info = f"바꿔 보기 보정: 전체 {len(eqs)}번 + 이 캐릭터 {len(mine)}번"
        return self.corr_info

    def keys(self):
        return set(self.manual) | set(self.lab) | set(self._cur)

    def node_value(self, node):
        if node.get("k") == "SkillLevel" and self.skill_values:
            name = str(node.get("n", "")).replace("스킬 레벨 상승 - ", "").strip()
            if name in self.skill_values:
                return float(self.skill_values[name]) * node["f"].get("SkillLevel", 1)
        return sum(self.get(k) * v for k, v in node["f"].items())


def _connected_without(data, selected, node_id, root):
    rest = selected - {node_id}
    seen = {root}
    stack = [root]
    while stack:
        u = stack.pop()
        for v in data.adj[u]:
            if v in rest and v not in seen:
                seen.add(v)
                stack.append(v)
    return len(seen) == len(rest)


def layout_target(data, class_id, nodes):
    """저장해 둔 배치를 목표로: {board: [노드 (시작 칸에서 이어지는 순서)]} — 번호대로 찍으면 연결이 안 끊김."""
    nodes = {n for n in nodes if n in data.nodes and data.nodes[n]["b"] // 10 == class_id}
    out = {}
    for b in data.class_boards(class_id):
        bid = b["id"]
        start = data.start.get(bid)
        sel = {n for n in nodes if data.nodes[n]["b"] == bid}
        seq, seen, frontier = [], {start}, [start]
        while frontier:
            u = frontier.pop(0)
            if u != start:
                seq.append(u)
            for v in data.adj.get(u, []):
                if v in sel and v not in seen:
                    seen.add(v)
                    frontier.append(v)
        out[bid] = seq
    return out

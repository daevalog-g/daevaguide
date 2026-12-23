"""데바가이드 데바니온 안내.
1단계 = 정해진 순서(데바니온 순서 파일)대로 찍을 칸을 고름: 위 단계 칸부터, 시작 칸에서 이어지는 길 비용까지 계산해 포인트가 닿는 데까지.
2단계 = 하나씩 찍어 보기: 지금 배치에서 흰 칸 1~3개 맞바꿈 후보를 하나씩 → 사용자가 찍고 전투력이 오르면 유지, 내리면 되돌리기.
패킷(packet_hub): 0x3633 접속(이름·포인트) · 0xE226 전체 보드 · 0xE228 열기 · 0xE22B 닫기 · 0xE22D 보드 초기화 · 0xE229/0xE501/0xE503 여러 칸 열기 · 0x3656 전투력.
"""
import json
import sys
import threading
import time
import heapq
from collections import Counter
from pathlib import Path

import paths
from paths import load_json, log_error, save_json

import dv_core as DV
import dv_trial as DVT

DT = paths.DATA / "데바가이드"
STATE = DT / "daevanion_state.json"           # 캐릭터별 마지막 포인트·열린 칸·전투력
TRIALS = DT / "daevanion_trials.jsonl"         # 하나씩 찍어 보기 결과
ORDER_DIR = DT / "데바니온순서"                  # 사용자가 고친 순서 (파일 하나 = 순서 하나)
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
OPS = (0x3633, 0xE226, 0xE228, 0xE22B, 0xE22D, 0xE229, 0xE501, 0xE503, 0x3656)
COLOR = {"Unique": "주황", "Legend": "파랑", "Rare": "초록", "Common": "흰"}
COLORS = ("주황", "파랑", "초록", "흰")
SKIP = 10_000


def _read(p, default):
    try:
        return load_json(p, default)
    except Exception:
        log_error(f"daevanion_guide.read {Path(p).name}")
        return default


def _first(*ps):
    for p in ps:
        if Path(p).exists():
            return p
    return ps[0]


def skill_name(n):
    return str(n.get("n", "")).replace("스킬 레벨 상승 - ", "").strip()


def label(n):
    """칸 이름 = '색 스탯 이름' (스킬 칸은 '색 스킬')"""
    c = COLOR.get(n.get("g"), "")
    return f"{c} 스킬" if n.get("k") == "SkillLevel" else f"{c} {n.get('n', '')}"


# ───────────────────────── 1단계: 순서대로 고르기 ─────────────────────────
class Order:
    def __init__(self, d):
        self.d = d or {}
        self.tiers = [t for t in self.d.get("tiers", []) if isinstance(t, dict)]
        rest = [i for i, t in enumerate(self.tiers) if t.get("rest")]
        self.rest = rest[0] if rest else len(self.tiers)
        self.items = [[self._parse(x) for x in t.get("items", [])] for t in self.tiers]
        self.skip = [self._parse(x) for x in self.d.get("skip", [])]
        self.skip_skills = {str(x).strip() for x in self.d.get("skip_skills", []) if str(x).strip()}

    @staticmethod
    def _parse(item):
        s = str(item).strip()
        head, _, rest = s.partition(" ")
        return (head, rest.strip()) if head in COLORS and rest.strip() else (None, s)

    @staticmethod
    def _match(it, n):
        color, name = it
        if color and COLOR.get(n.get("g")) != color:
            return False
        if name == "스킬":
            return n.get("k") == "SkillLevel"
        return n.get("k") == "Stat" and n.get("n") == name

    def rank(self, n):
        """단계 번호 (작을수록 먼저). 시작 칸 = None, 안 찍기 = SKIP"""
        if n.get("k") == "Start":
            return None
        if n.get("k") == "SkillLevel" and skill_name(n) in self.skip_skills:
            return SKIP
        for i, its in enumerate(self.items):
            if any(self._match(it, n) for it in its):
                return i
        if any(self._match(it, n) for it in self.skip):
            return SKIP
        return self.rest


def _cheapest(data, boards, sel, remaining, rank, targets, keep=()):
    """지금 찍힌 칸에서 targets 중 가장 싸게 닿는 칸까지의 길 (비용, 길).
    같은 비용이면 길 칸 단계가 높은 쪽, 그다음 지금 열려 있는 칸 쪽 (쓸데없이 바꾸지 않게)."""
    dist, heap, parent = {}, [], {}
    pen = lambda v: (rank.get(v, SKIP) + 1) * 2 + (0 if v in keep else 1)
    for b in boards:
        for u in sel[b]:
            for v in data.adj[u]:
                if v in sel[b]:
                    continue
                key = (data.nodes[v]["cost"], pen(v))
                if key[0] <= remaining and (v not in dist or key < dist[v]):
                    dist[v], parent[v] = key, None
                    heapq.heappush(heap, (key, v))
    done = set()
    while heap:
        key, u = heapq.heappop(heap)
        if u in done or key != dist[u]:
            continue
        done.add(u)
        if u in targets:
            path = []
            while u is not None:
                path.append(u)
                u = parent[u]
            return key[0], path[::-1]
        b = data.nodes[u]["b"]
        for v in data.adj[u]:
            if v in sel[b] or v in done:
                continue
            nk = (key[0] + data.nodes[v]["cost"], key[1] + pen(v))
            if nk[0] <= remaining and (v not in dist or nk < dist[v]):
                dist[v], parent[v] = nk, u
                heapq.heappush(heap, (nk, v))
    return None


def _fill(data, boards, sel, seq, remaining, rank, tier_nodes, keep):
    """남은 포인트로 위 단계 칸부터, 가장 싸게 닿는 칸까지의 길을 이어 찍음. 반환: 남은 포인트"""
    for t, nodes in tier_nodes:
        while remaining > 0:
            targets = {n for n in nodes if n not in sel[data.nodes[n]["b"]]}
            got = _cheapest(data, boards, sel, remaining, rank, targets, keep) if targets else None
            if not got:
                break
            cost, path = got
            for nid in path:
                b = data.nodes[nid]["b"]
                sel[b].add(nid)
                seq[b].append(nid)
            remaining -= cost
    return remaining


def rule_plan(data, cid, budgets, order, keep=()):
    """순서대로 찍을 칸. 반환 {보드: [칸 (찍는 순서, 시작 칸에서 이어짐)]}
    지금 찍힌 칸(시작 칸에 이어진 것)에서 출발 → 남은 포인트를 위 단계부터 채움 →
    '칸 하나 빼고 다시 채우기'로 점수가 오르면 바꿈. 단, 뺀 칸보다 아래 단계 칸은 새로 찍지 않음
    점수 = 칸 포인트 × 단계마다 1000배 + 지금 찍힌 칸 1점 → 같으면 덜 바꾸는 쪽."""
    rank = {}
    for b in data.class_boards(cid):
        for n in data.by_board[b["id"]].values():
            rank[n["id"]] = order.rank(n)
    tiers = sorted({r for r in rank.values() if r is not None and r != SKIP})
    top = (tiers[-1] + 1) if tiers else 1
    raw = {n: (10 * 1000 ** (top - r) * data.nodes[n]["cost"] if r is not None and r != SKIP else 0) for n, r in rank.items()}
    val = {n: v + (1 if n in keep else 0) for n, v in raw.items()}
    out = {}
    for pool, boards in data.pools(cid).items():
        budget = int(budgets.get(pool, 0) or 0)
        tier_nodes = [(t, [n for b in boards for n in (x["id"] for x in data.by_board[b].values()) if rank.get(n) == t])
                      for t in tiers]
        tries = []
        # 지금 찍힌 칸에서 (시작 칸에 이어진 것만)
        sel = {b: {data.start[b]} for b in boards}
        seq = {b: [] for b in boards}
        for b in boards:
            frontier = [data.start[b]]
            while frontier:
                u = frontier.pop(0)
                for v in data.adj[u]:
                    if v in keep and v not in sel[b]:
                        sel[b].add(v)
                        seq[b].append(v)
                        frontier.append(v)
        spent = sum(data.nodes[n]["cost"] for b in boards for n in seq[b])
        if spent <= budget:
            tries.append((sel, seq, _fill(data, boards, sel, seq, budget - spent, rank, tier_nodes, keep)))
        else:                                   # 포인트보다 많이 찍혀 있음 (읽기 오류 등) → 빈 보드에서
            sel = {b: {data.start[b]} for b in boards}
            seq = {b: [] for b in boards}
            tries.append((sel, seq, _fill(data, boards, sel, seq, budget, rank, tier_nodes, keep)))
        best = None
        for sel, seq, rem in tries:
            rem = _improve(data, boards, sel, seq, rem, rank, tier_nodes, keep, val, raw)
            score = sum(val[n] for b in boards for n in sel[b])
            if best is None or score > best[0]:
                best = (score, seq)
        out.update(best[1])
    return out


def _improve(data, boards, sel, seq, remaining, rank, tier_nodes, keep, val, raw, rounds=300, width=12):
    """낮은 점수 칸 하나 빼고(연결이 안 끊기는 것만) 다시 채워서 점수가 오르면 바꿈 — 더 안 오를 때까지"""
    def score():
        return sum(val[n] for b in boards for n in sel[b])
    for _ in range(rounds):
        unsel = [raw[n] for _, ns in tier_nodes for n in ns if n not in sel[data.nodes[n]["b"]]]
        bound = max(unsel, default=0)
        if not bound:
            break
        cands = sorted((val[n], -data.nodes[n]["cost"], n) for b in boards for n in sel[b]
                       if n != data.start[b] and raw[n] < bound)
        cur, done = score(), False
        tested = 0
        for _, _, n in cands:
            if tested >= width:
                break
            b = data.nodes[n]["b"]
            if not DV._connected_without(data, sel[b], n, data.start[b]):
                continue
            tested += 1
            snap = ({k: set(v) for k, v in sel.items()}, {k: list(v) for k, v in seq.items()})
            sel[b].discard(n)
            seq[b].remove(n)
            before = {x for v in snap[0].values() for x in v}
            rem = _fill(data, boards, sel, seq, remaining + data.nodes[n]["cost"], rank, tier_nodes, keep)
            low = lambda x: SKIP + 1 if rank.get(x) is None else rank[x]
            added = [x for v in sel.values() for x in v if x not in before]
            if score() > cur and all(low(x) <= low(n) for x in added):     # 뺀 칸보다 아래 단계는 안 찍음
                remaining, done = rem, True
                break
            sel.clear(); sel.update(snap[0]); seq.clear(); seq.update(snap[1])
        if not done:
            break
    return remaining


# ───────────────────────── 패킷·상태 ─────────────────────────
class DvGuide:
    def __init__(self, cfg, save_cfg, overlay=None):
        self.cfg, self.save_cfg, self.ov = cfg, save_cfg, overlay
        self.lock = threading.Lock()
        self.data = None
        self.w = None
        self.name = None            # 지금 게임 캐릭터
        self.points = None
        self.opened = set()
        self.cp = None
        self._cp_prev = None        # (시각, 바뀌기 전 전투력)
        self._login = None          # 접속 중: 이름(0x3633)보다 먼저 온 새 캐릭터의 {opened, cp}
        self.live = False           # 이번에 게임에서 보드를 읽었는지
        self.status = "게임 접속을 기다리는 중"
        self.states, self.bad = {}, True           # bad = 저장된 것을 못 읽음 → 다시 읽힐 때까지 덮어쓰지 않음
        self._load_states()
        self.trial = None
        self._timer = None
        self._save_timer = None
        self.dov = None             # 게임 위 오버레이 (tk 스레드에서 만듦)
        self.ov_on = False
        self.ov_align = False
        self.board = None           # 지금 보는 보드
        self.follow = None          # 찍어 보기 중 지금 손댈 보드 (뺄 보드 → 다 빼면 찍을 보드)
        self._plan_cache = None

    def _load_states(self):
        try:
            self.states = {**load_json(STATE, {}), **self.states}
            self.bad = False
        except OSError:
            log_error("daevanion_guide.load_states")

    # ---- 준비 ----
    def load(self):
        if self.data is None:
            self.data = DV.Data(_first(DV.ref_path("daevanion.json")))
            self.w = DV.Weights(_first(DT / "daevanion_weights.json", BUNDLE / "data" / "daevanion_weights.json",
                                     paths.DATA / "daevanion_weights.json"))
        return self.data

    def start(self):
        threading.Thread(target=self._start, daemon=True, name="daevanion_guide").start()

    def _start(self):
        try:
            self.load()
            self._drop_mixed()
        except Exception:
            log_error("daevanion_guide.load")
        try:
            import cp_watch as cw
            import packet_hub
        except Exception:
            log_error("daevanion_guide import")
            return
        packet_hub.hub().subscribe(OPS, lambda op, body: self.on_op(op, body, cw), "daevanion_guide")

    def _drop_mixed(self):
        """한 번만 (12-20): 캐릭터를 바꿀 때 다음 캐릭터 보드가 앞 캐릭터에 저장되던 기록 정리.
        직업이 세팅 기록과 다르거나, 찍은 칸이 가진 포인트보다 많은 게임 기록 = 다른 캐릭터 것 → 백업하고 지움 (다시 접속하면 채워짐)"""
        if self.cfg.get("dv_state_v2") or self.bad:
            return
        from char_watch import load as load_char
        from deal_check import CLASSES
        with self.lock:
            bad = []
            for name, st in self.states.items():
                if st.get("src") != "게임" or not st.get("opened"):
                    continue
                opened, pts = set(st["opened"]), st.get("points") or {}
                cid = self.data.class_of(opened)
                cls = CLASSES.get(str((load_char(name) or {}).get("cls")))
                over = cid and any(pts.get(p) and self.data.spent(opened, cid, p) > int(pts[p]) for p in self.data.pools(cid))
                if over or (cid and cls and DV.CLASS_NAMES.get(cid) != cls):
                    bad.append(name)
            if bad:
                save_json(STATE.with_name("daevanion_state_백업_섞임정리전.json"), self.states, indent=1)
                for name in bad:
                    del self.states[name]
                save_json(STATE, self.states, indent=1)
        self.cfg["dv_state_v2"] = True
        self.save_cfg()

    def power(self, on):
        """기능 켜기/끄기: 끄면 접속 캐릭터를 잊고(저장된 기록은 그대로) 게임 위 표시·찍어 보기도 멈춤"""
        if on:
            if getattr(self, "_ov_back", False):
                self.set_overlay(True)
            return
        if self._timer:
            self._timer.cancel()
        with self.lock:
            self.trial = self.name = self.points = self.cp = self._cp_prev = self._login = None
            self.opened, self.live = set(), False
            self.status = "꺼짐"
        self._plan_cache = None
        self._ov_back = self.ov_on
        if self.ov_on:
            self.set_overlay(False)

    def on_op(self, op, body, cw):
        u32 = lambda i: int.from_bytes(body[i:i + 4], "little")
        ok = lambda: int.from_bytes(body[0:2], "little") == 0
        changed = False
        with self.lock:
            if op == 0x3633:
                name = self._name(body, cw)
                if name:
                    new = self.name is not None and name != self.name
                    if new and self.trial:
                        self.trial = None
                    if new:                      # 앞 캐릭터 것이 새 캐릭터로 넘어가지 않게
                        self.opened, self.live, self.cp, self.points = set(), False, None, None
                    if self._login:              # 이름보다 먼저 온 보드·전투력 = 이 캐릭터 것
                        self.opened, self.live = self._login["opened"], True
                        self.cp = self._login["cp"] or self.cp
                        self._login = None
                    self._cp_prev = None
                    self.name = name
                    self.status = f"{name} 접속 확인"
                pts = DV.parse_points(body)
                if pts:
                    self.points = pts
                changed = True
            elif op == 0x3656 and len(body) >= 8:
                cp = int.from_bytes(body[0:8], "little", signed=True)
                if self._login:                  # 접속 중 = 아직 이름을 모르는 새 캐릭터의 전투력
                    if 0 < cp < 100_000_000:
                        self._login["cp"] = cp
                elif 0 < cp < 100_000_000 and cp != self.cp:
                    self._cp_prev = (time.time(), self.cp)
                    self.cp = cp
                    changed = True
            elif op == 0xE226:
                cnt, p = cw.read_varint(body, 0)
                if not cnt or cnt > 9:
                    return
                ids = set()
                for _ in range(cnt):
                    p += 4
                    n, k = cw.read_varint(body, p)
                    p += k
                    ids.update(u32(p + 4 * j) for j in range(n or 0))
                    p += 4 * (n or 0)
                # 0xE226 은 접속 때만, 이름(0x3633)보다 2~12초 먼저 옴 (녹화 39번 전부) → 이름이 올 때까지 들고만 있음.
                # 바로 앞(0.5초 안)에 온 전투력도 새 캐릭터 것이라 앞 캐릭터에서 되돌림
                cp = None
                if self._cp_prev and time.time() - self._cp_prev[0] < 3:
                    cp, self.cp = self.cp, self._cp_prev[1]
                    if self.name in self.states:
                        if self.cp:
                            self.states[self.name]["cp"] = self.cp
                        else:
                            self.states[self.name].pop("cp", None)
                self._cp_prev = None
                self._login = {"opened": ids, "cp": cp}
                self.status = f"데바니온 보드 읽음 (열린 칸 {len(ids)}개)"
            elif op in (0xE228, 0xE22B) and ok():
                (self.opened.add if op == 0xE228 else self.opened.discard)(u32(2))
                changed = True
            elif op == 0xE22D and ok():
                board = u32(2)
                self.opened = {x for x in self.opened if x // 10000 != board}
                changed = True
            elif op == 0xE229:
                n, k = cw.read_varint(body, 0)
                self.opened.update(u32(k + 4 * j) for j in range(n or 0))
                changed = bool(n)
            elif op in (0xE501, 0xE503) and ok():
                n, k = cw.read_varint(body, 6)
                self.opened.update(u32(6 + k + 4 * j) for j in range(n or 0))
                changed = bool(n)
        if changed:
            self._plan_cache = None
            self._remember()
            if self.trial:
                self._schedule_check()
            self.redraw_overlay()

    @staticmethod
    def _name(body, cw):
        _, k = cw.read_varint(body, 0)
        p = k + 5
        ln, k = cw.read_varint(body, p)
        p += k
        if ln and 0 < ln <= 72:
            try:
                return body[p:p + ln].decode("utf-8")
            except UnicodeDecodeError:
                return None
        return None

    def _remember(self):
        """캐릭터별 마지막 상태 저장 (2초 모아서)"""
        if not self.name:
            return
        with self.lock:
            st = self.states.setdefault(self.name, {})
            if self.points:
                st["points"] = self.points
            if self.live and self.opened and self.load().class_of(self.opened):
                st["opened"] = sorted(self.opened)
            if self.cp:
                st["cp"] = self.cp
            st["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
            st["src"] = "게임"
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(2.0, self._save_states)
        self._save_timer.daemon = True
        self._save_timer.start()

    def _save_states(self):
        try:
            with self.lock:
                if self.bad:
                    self._load_states()
                    if self.bad:
                        return
                d = json.loads(json.dumps(self.states))
            save_json(STATE, d, indent=1)
        except Exception:
            log_error("daevanion_guide.save_states")

    # ---- 보는 캐릭터 ----
    def view(self):
        """(이름, 직업 번호, 포인트, 열린 칸, 전투력, 게임 중인지)"""
        data = self.load()
        pick = self.cfg.get("dv_char")
        with self.lock:
            live = self.name and self.live and (not pick or pick == self.name)
            if live:
                return self.name, data.class_of(self.opened), self.points or self.states.get(self.name, {}).get("points"), \
                    set(self.opened), self.cp, True
            name = pick if pick in self.states else (self.name if self.name in self.states else
                                                     max(self.states, key=lambda k: self.states[k].get("ts", ""), default=None))
            st = self.states.get(name) or {}
        opened = set(st.get("opened", []))
        return name, data.class_of(opened) if opened else None, st.get("points"), opened, st.get("cp"), False

    def budgets(self, cid, points, opened):
        data = self.load()
        return {pool: max(int((points or {}).get(pool) or 0), data.spent(opened, cid, pool)) for pool in data.pools(cid)}

    # ---- 순서 파일 ----
    def order_name(self):
        n = self.cfg.get("dv_order") or ""
        return n if n and (ORDER_DIR / f"{n}.json").exists() else ""

    def base_order(self):
        return _read(_first(DT / "daevanion_order.json", BUNDLE / "data" / "daevanion_order.json"), {})

    def order_data(self, name=None):
        name = self.order_name() if name is None else name
        return (_read(ORDER_DIR / f"{name}.json", None) if name else None) or self.base_order()

    # ---- 목표 배치 ----
    def plan(self):
        """지금 보는 캐릭터의 목표 (하나씩 찍어 보기 중이면 그 후보, 아니면 순서 안내)"""
        name, cid, points, opened, cp, live = self.view()
        if not cid:
            return None
        data = self.load()
        key = (name, cid, json.dumps(points, sort_keys=True), frozenset(opened), self.order_name(), self.cfg.get("dv_order_rev", 0))
        if self.trial and self.trial["char"] == name:
            goal = self.trial_goal()
            target = DV.layout_target(data, cid, goal)
            mode = "trial"
        elif self._plan_cache and self._plan_cache[0] == key:
            target, mode = self._plan_cache[1], "rule"
        else:
            target = rule_plan(data, cid, self.budgets(cid, points, opened), Order(self.order_data()), opened)
            self._plan_cache = (key, target)
            mode = "rule"
        tset = {n for q in target.values() for n in q}
        return {"name": name, "cid": cid, "points": points, "opened": opened, "cp": cp, "live": live,
                "target": target, "set": tset, "mode": mode}

    def snapshot(self):
        data = self.load()
        p = None
        try:
            p = self.plan()
        except Exception:
            log_error("daevanion_guide.plan")
        chars = sorted(self.states, key=lambda k: self.states[k].get("ts", ""), reverse=True)
        out = {"status": self.status, "chars": chars, "pick": self.cfg.get("dv_char") or "", "game": self.name or "",
               "order": self.order_name(), "overlay": self.ov_on, "align": self.ov_align}
        if not p:
            return out
        cid, opened, tset = p["cid"], p["opened"], p["set"]
        order = Order(self.order_data())
        boards = []
        for b in data.class_boards(cid):
            bid = b["id"]
            mine = {n for n in opened if n in data.nodes and data.nodes[n]["b"] == bid}
            seq = p["target"].get(bid, [])
            add = [n for n in seq if n not in mine]
            rem = [n for n in mine if n not in tset and data.nodes[n]["k"] != "Start"]
            boards.append({"id": bid, "name": b["name"], "pool": DV.POOL_NAMES.get(b["point_type"], ""),
                           "add": len(add), "remove": len(rem), "ok": sum(1 for n in seq if n in mine)})
        if self.board not in [b["id"] for b in boards]:
            self.board = boards[0]["id"] if boards else None
        bud = self.budgets(cid, p["points"], opened)
        pools = [{"name": DV.POOL_NAMES.get(k, k), "have": v, "plan": sum(data.nodes[n]["cost"] for n in tset if data.nodes[n]["b"] in bs),
                  "now": data.spent(opened, cid, k)} for k, v in bud.items() for bs in [set(data.pools(cid)[k])]]
        # 단계별로 몇 칸 고름 / 전체
        tiers = []
        cnt_all, cnt_pick = Counter(), Counter()
        for b in data.class_boards(cid):
            for n in data.by_board[b["id"]].values():
                r = order.rank(n)
                if r is None:
                    continue
                cnt_all[r] += 1
                if n["id"] in tset:
                    cnt_pick[r] += 1
        for i, t in enumerate(order.tiers):
            tiers.append({"name": t.get("name") or f"{i + 1}단계", "pick": cnt_pick[i], "all": cnt_all[i]})
        if cnt_all[SKIP]:
            tiers.append({"name": "안 찍기", "pick": cnt_pick[SKIP], "all": cnt_all[SKIP], "skip": True})
        out.update({"name": p["name"], "cls": DV.CLASS_NAMES.get(cid, "?"), "cp": p["cp"], "live": p["live"],
                    "mode": p["mode"], "boards": boards, "board": self.board, "follow": self.trial_board(p), "pools": pools, "tiers": tiers,
                    "has_points": bool(p["points"]), "ts": (self.states.get(p["name"]) or {}).get("ts", "")})
        out["trial"] = self.trial_view(p)
        return out

    def board_cells(self, bid=None):
        """웹 화면 보드 그림: 칸마다 색·이름·상태(add 찍기/remove 빼기/ok 맞음/open 열림/no)·순서"""
        p = self.plan()
        if not p:
            return None
        data = self.load()
        bid = bid or self.board
        self.board = bid
        mine = {n for n in p["opened"] if n in data.nodes and data.nodes[n]["b"] == bid}
        seq = p["target"].get(bid, [])
        step = {n: i + 1 for i, n in enumerate([n for n in seq if n not in mine])}
        order = Order(self.order_data())
        cells = []
        for (r, c), n in data.by_board.get(bid, {}).items():
            nid = n["id"]
            if n["k"] == "Start":
                st = "start"
            elif nid in step:
                st = "add"
            elif nid in mine and nid not in p["set"]:
                st = "remove"
            elif nid in mine:
                st = "ok"
            else:
                st = "no"
            rk = order.rank(n)
            cells.append({"r": r, "c": c, "g": COLOR.get(n["g"], ""), "t": label(n) if n["k"] != "SkillLevel" else f"{COLOR.get(n['g'])} 스킬 {skill_name(n)}",
                          "e": ", ".join(n.get("e", [])), "s": st, "n": step.get(nid), "cost": n["cost"],
                          "tier": None if rk is None else ("안 찍기" if rk == SKIP else (order.tiers[rk].get("name") if rk < len(order.tiers) else "나머지"))})
        self.redraw_overlay()
        return {"board": bid, "cells": cells}

    def names(self):
        """순서 편집 자동완성: 이 데이터에 있는 '색 이름' 전부 + 스킬 이름"""
        data = self.load()
        labs, skills = set(), set()
        for n in data.nodes.values():
            if n["k"] == "Stat":
                labs.add(label(n))
            elif n["k"] == "SkillLevel":
                skills.add(skill_name(n))
        labs.update({"스킬", "파랑 스킬", "초록 스킬"})
        return {"items": sorted(labs), "skills": sorted(skills)}

    # ---- 게임 위 오버레이 ----
    def _ov_call(self, fn):
        if self.ov:
            self.ov.call(fn)

    def set_overlay(self, on):
        self.ov_on = bool(on)

        def run(root):
            if self.dov is None:
                from dv_overlay import DaevOverlay
                self.dov = DaevOverlay(root, self.cfg, self.save_cfg)
            self.dov.set_shown(self.ov_on)
            if not self.ov_on and self.dov.aligning:
                self.dov.toggle_align()
        self._ov_call(run)
        if not on:
            self.ov_align = False
        self.redraw_overlay()

    def toggle_align(self):
        self.ov_align = not self.ov_align
        if self.ov_align:
            self.ov_on = True
        want = self.ov_align

        def run(root):
            if self.dov is None:
                from dv_overlay import DaevOverlay
                self.dov = DaevOverlay(root, self.cfg, self.save_cfg)
            if self.dov.aligning != want:
                self.dov.toggle_align()
        self._ov_call(run)
        self.redraw_overlay()
        return self.ov_align

    def redraw_overlay(self):
        if not (self.ov_on and self.ov):
            return
        try:
            p = self.plan()
        except Exception:
            log_error("daevanion_guide.overlay plan")
            return
        if not p or not self.board:
            return
        data, board = self.load(), self.trial_board(p) or self.board
        args = (data, board, set(p["opened"]), p["target"], p["set"], True)

        def run(root):
            if self.dov:
                self.dov.show_board(*args)
        self._ov_call(run)

    # ───────────────────────── 2단계: 하나씩 찍어 보기 ─────────────────────────
    def _trials(self):
        out = _read_jsonl(TRIALS)
        return out

    def _calibrate(self, name):
        try:
            self.w.calibrate(self.data, self._trials(), name)
        except Exception:
            log_error("daevanion_guide.calibrate")

    def trial_start(self):
        name, cid, points, opened, cp, live = self.view()
        if not (live and cid and cp):
            return "게임에서 캐릭터로 접속해 있어야 해요 (전투력·데바니온을 읽어야 해서)"
        data = self.load()
        self.w.set_cp(cp)
        self._calibrate(name)
        tried = set()
        for r in _read_jsonl(TRIALS):
            if r.get("char") == name and r.get("sig") and r["cp"] <= r["cp0"]:     # 안 오른 맞바꿈만 다시 안 시킴
                tried.add(r["sig"])
        self.trial = {"char": name, "cid": cid, "base": set(opened), "cp": cp, "start_cp": cp,
                      "budgets": self.budgets(cid, points, opened), "tried": tried, "cand": None,
                      "revert": False, "msg": "", "rows": []}
        self._trial_next()
        self.redraw_overlay()
        return ""

    def trial_stop(self):
        self.trial = None
        self.redraw_overlay()

    def _trial_next(self):
        t = self.trial
        t["revert"] = False
        t["cand"] = DVT.next_candidate(self.data, self.w, t["cid"], t["base"], t["budgets"], t["tried"])
        if t["cand"]:
            self.board = self.data.nodes[(t["cand"]["remove"] or t["cand"]["add"])[0]]["b"]

    def trial_board(self, p):
        """
        한 보드를 끝내기 전에는 안 바꿈. 다 했으면(판정 기다리는 중) 마지막 보드 그대로. 찍어 보기가 아니면 None"""
        if not p or p["mode"] != "trial":
            self.follow = None
            return None
        nodes = self.data.nodes
        real = lambda s: [nodes[n]["b"] for n in sorted(s) if n in nodes and nodes[n]["k"] != "Start"]
        left = real(p["opened"] - p["set"]) or real(p["set"] - p["opened"])
        if left and self.follow not in left:
            self.follow = left[0]
        return self.follow

    def trial_goal(self):
        t = self.trial
        c = t["cand"]
        if t["revert"] or not c:
            return set(t["base"])
        return (t["base"] - set(c["remove"])) | set(c["add"])

    def trial_skip(self):
        t = self.trial
        if t and t["cand"] and not t["revert"]:
            t["tried"].add(t["cand"]["sig"])
            t["msg"] = "건너뛰었어요."
            with self.lock:
                opened = set(self.opened)
            if opened != t["base"]:
                t["revert"] = True
            else:
                self._trial_next()
            self.redraw_overlay()

    def _schedule_check(self):
        """칸·전투력 패킷이 다 올 때까지 2초 조용하면 판정"""
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(2.0, self._trial_check_safe)
        self._timer.daemon = True
        self._timer.start()

    def _trial_check_safe(self):
        try:
            self._trial_check()
        except Exception:
            log_error("daevanion_guide.trial_check")

    def _trial_check(self):
        t = self.trial
        if not t:
            return
        if self.name != t["char"]:
            self.trial = None
            return
        with self.lock:
            opened, cp = set(self.opened), self.cp
        c = t["cand"]
        if not c or opened != self.trial_goal():
            return
        if t["revert"]:
            moved = cp - t["cp"]
            t["cp"] = cp
            t["msg"] = f"되돌렸는데 전투력이 {moved:+,} 달라요 (버프·장비 확인)." if abs(moved) > 5 else ""
            self._trial_next()
            self.redraw_overlay()
            return
        d = cp - t["cp"]
        if d <= 0:                  # 오른 맞바꿈은 다른 자리에서 또 해 볼 수 있게 남겨 둠
            t["tried"].add(c["sig"])
        t["rows"].append({"time": time.strftime("%H:%M"), "ok": d > 0, "d": d, "cp": cp,
                          "add": self._names(c["add"]), "remove": self._names(c["remove"])})
        try:
            DT.mkdir(parents=True, exist_ok=True)
            with open(TRIALS, "a", encoding="utf-8") as fp:
                fp.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "char": t["char"], "cp0": t["cp"],
                                     "cp": cp, "pred": round(c["gain"]), "remove": c["remove"], "add": c["add"],
                                     "sig": c["sig"]}, ensure_ascii=False) + "\n")
        except Exception:
            log_error("daevanion_guide.trial 기록")
        self._calibrate(t["char"])            # 방금 결과까지 넣어 스탯 가치 다시 보정 → 다음 후보부터 반영
        if d > 0:
            t["base"], t["cp"] = opened, cp
            t["msg"] = f"올랐어요 {d:+,} — 이 배치를 유지해요."
            self._trial_next()
        else:
            t["msg"] = f"{d:+,} 라서 되돌려요." if d < 0 else "그대로라서 되돌려요."
            t["revert"] = True
        self.redraw_overlay()

    def _names(self, nodes):
        data = self.data
        cnt = Counter(f"{data.boards[data.nodes[n]['b']]['name']} {data.nodes[n]['n']}" for n in nodes)
        return ", ".join(f"{k} ×{v}" if v > 1 else k for k, v in cnt.items()) or "없음"

    def trial_view(self, p):
        t = self.trial
        if not t:
            n = sum(1 for r in _read_jsonl(TRIALS) if r.get("char") == p["name"])
            return {"on": False, "done": n}
        c = t["cand"]
        v = {"on": True, "cp": t["cp"], "start": t["start_cp"], "msg": t["msg"], "rows": t["rows"][::-1][:20]}
        if t["revert"]:
            v["step"] = "revert"
        elif c:
            v.update({"step": "try", "add": self._names(c["add"]), "remove": self._names(c["remove"])})
        else:
            v["step"] = "end"
        return v


def _read_jsonl(p):
    out = []
    try:
        if Path(p).exists():
            for line in Path(p).read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except Exception:
        log_error("daevanion_guide.jsonl")
    return out

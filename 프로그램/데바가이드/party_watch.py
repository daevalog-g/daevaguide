"""방장툴 — 지금 파티·포스 명단 (번호·이름·직업) 읽기. 읽기만, 게임 입력 없음.
0x9702 = 파티 정보. 한 사람 = [포스 번호 1~10][u32 캐릭터 번호][00 00][u16 서버][길이][UTF-8 이름][u32 직업][u32 레벨]…
  (12-21 확인: 성역 녹화 10개에서 1~5 = 1파티, 6~10 = 2파티. 빠진 사람은 번호가 비고, 자리를 바꾸면 번호도 바뀜)
0x972D = 자리 옮김 (같은 모양, 옮긴 사람 한 명) — 12-23 녹화: 2→3→2 번 옮길 때 바로 옴, 0x9702 는 안 오거나 늦게 옴
0x971E = 나간 사람 [u32 캐릭터 번호][00 00][u16 서버] (파티에서 확인. 포스 모집 중엔 0x9702 만 다시 옴). 전체 명단 0x9702 가 오면 그게 정답
0x971D 0000 = 내가 파티에서 나감 (녹화 6개: 던전 끝나고 나가기 직전마다 옴, 그 뒤로 명단이 안 옴) → 명단 비움
0x4001 [u32 맵] = 던전 입장·퇴장, 0x6100 [u32 던전][u8 단계] = 던전 상태 (비탄 녹화 7개 확인. 무스펠 620021~620024 는 녹화가 없어 번호표 기준)
  → 성역에 들어가면 게임 위 창이 기믹 배정으로, 나오면 파티원으로 바뀜 (view)
0x8D00 = 체력 → 보스 전투 중인지 (fight): 체력 5천만 넘는 것이 깎이는 동안 (녹화 9개: 보스 8천5백만~24억, 성역 잡몹 5~7백만)
  끝 = 처치(0)·전멸(체력이 다시 가득)·지도 다시 읽음·45초 동안 안 깎임 (기믹 무적 최대 38초). 던전 밖(마을 허수아비·필드 보스)은 안 봄
0x3641 = 개체 등장 [varint 개체][5바이트][u32 몬스터 번호] → 몇 번째 보스인지 (boss). 보스는 그 전투 직전에 등장함
확인한 사람·새로 온 사람·고른 자리도 여기 둠 → 방장툴 화면과 게임 위 창(party.html)이 같은 것을 봄
마지막 명단은 파일에 저장 → 프로그램을 껐다 켜도 3시간까지는 그대로 보임 (게임이 다시 보내 주기 전까지)
"""
import threading
import time

from hit_parse import parse_hp, rv
from paths import DATA, load_json, log_error, save_json

OP, JOIN, LEAVE, MOVE, OUT = 0x9702, 0x970B, 0x971E, 0x972D, 0x971D
MAP, DUN, HP, SPAWN = 0x4001, 0x6100, 0x8D00, 0x3641
# 몬스터 번호 → 몇 번째 보스 (무스펠 = 12-16 전투 기록 21개, 비탄 = 12-02~03 녹화. 비탄 보통 1넴 번호는 못 봄 → 들어가면 1부터라 괜찮음)
BOSS = {2301059: 1, 2301060: 2, 2301089: 1, 2301090: 2, 2301179: 1, 2301180: 2,
        2301112: 1, 2301113: 2, 2301115: 2, 2301143: 2, 2301145: 2,           # 비탄 어려움, 보통 (2넴은 1·2페이즈가 다른 번호)
        2301162: 1, 2301163: 2, 2301165: 2}                                   # 비탄 쉬움
BOSS_HP, IDLE, CALM = 50_000_000, 45, 3            # 보스로 볼 체력, 안 깎여도 전투로 보는 초, 끝난 뒤 이 초가 지나야 끝으로 봄 (깜빡임 막기)
RAID = {**dict.fromkeys(range(620021, 620025), "muspel"), **dict.fromkeys(range(620025, 620028), "bitan")}
FRESH = 1800                                       # 프로그램을 켠 뒤 명단을 새로 못 받았으면 게임 위 창은 이 초까지만 옛 명단을 믿음
NEW = 60                                           # 새로 온 사람을 "방금 들어옴"으로 보여 주는 초
FILE = DATA / "데바가이드" / "party.json"
KEEP = 3 * 3600
JOBS = {1: "검성", 2: "수호성", 3: "궁성", 4: "살성", 5: "정령성", 6: "마도성", 7: "치유성", 8: "호법성", 11: "권성"}


def cp_of(b, e):
    """(설명 생략)"""
    for i in (e + 12, e + 13):
        if 1000 <= int.from_bytes(b[i:i + 2], "little") < 2100 and i + 9 <= len(b):
            v = int.from_bytes(b[i + 5:i + 9], "little")
            return v if 1000 <= v < 10_000_000 else 0
    return 0


def parse(b):
    """0x9702·0x970B → [{"no", "name", "job", "id"}] (번호 순서, id = 캐릭터 번호 + 서버)"""
    out, i, last = [], 0, 0
    while i + 18 <= len(b):
        n = b[i + 9]
        e = i + 10 + n
        if last < b[i] <= 10 and not b[i + 5] and not b[i + 6] and any(b[i + 1:i + 5]) and 2 <= n <= 36 and e + 8 <= len(b):
            job = int.from_bytes(b[e:e + 4], "little")
            lv = int.from_bytes(b[e + 4:e + 8], "little")
            if 1 <= job <= 60 and 1 <= lv <= 100:
                try:
                    name = b[i + 10:e].decode("utf-8")
                except UnicodeDecodeError:
                    name = ""
                if name.isalnum():
                    last = b[i]
                    out.append({"no": last, "name": name, "job": JOBS.get((job - 1) // 4, ""), "id": b[i + 1:i + 9].hex(), "cp": cp_of(b, e)})
                    i = e + 8
                    continue
        i += 1
    return out


def copy_text(text):
    """글을 윈도우 클립보드에 넣음 (붙여넣기는 사용자가 직접). 다른 프로그램이 잡고 있으면 잠깐 다시 시도"""
    import ctypes
    from ctypes import wintypes as w
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.OpenClipboard.argtypes = [w.HWND]
    u.SetClipboardData.argtypes, u.SetClipboardData.restype = [w.UINT, w.HANDLE], w.HANDLE
    k.GlobalAlloc.argtypes, k.GlobalAlloc.restype = [w.UINT, ctypes.c_size_t], w.HGLOBAL
    k.GlobalLock.argtypes, k.GlobalLock.restype = [w.HGLOBAL], ctypes.c_void_p
    k.GlobalUnlock.argtypes = k.GlobalFree.argtypes = [w.HGLOBAL]
    raw = str(text).encode("utf-16-le") + b"\0\0"
    for _ in range(10):
        if u.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return False
    try:
        h = k.GlobalAlloc(2, len(raw))             # GMEM_MOVEABLE
        p = h and k.GlobalLock(h)
        if not p:
            return False
        ctypes.memmove(p, raw, len(raw))
        k.GlobalUnlock(h)
        u.EmptyClipboard()
        if u.SetClipboardData(13, h):              # CF_UNICODETEXT (넣은 뒤엔 윈도우가 관리)
            return True
        k.GlobalFree(h)
        return False
    finally:
        u.CloseClipboard()


def sig(l):
    return [(p["no"], p["name"], p["job"]) for p in l]


class PartyWatch:
    def __init__(self):
        self.lock = threading.RLock()
        self.list, self.ts, self.rev = [], 0, 0
        self.hand = False                          # 직접 적은 명단인지
        self.fresh, self.pick = {}, {}             # 방금 들어온 사람 {이름: 때}, 고른 자리 {카드: {자리: 이름}}
        self.sent, self.own = [], {}
        self.raid, self.inside, self.view = "muspel", "", "party"     # 고른 성역, 지금 들어가 있는 성역, 게임 위 창 화면(party·raid)
        self.demo = None                           # 예시로 보기 중이면 진짜 상태를 여기 넣어 둠
        self.live = False                          # 켠 뒤에 게임에서 명단을 받았는지
        self.now = time.time
        self.map, self.hp, self.hits = None, {}, {}    # 지금 지도, 보스 {개체: [최대, 지금]}, 깎이는 중인 보스 {개체: 마지막 시각}
        self.fight, self.fight_t = False, 0
        self.boss, self.mob = 0, {}                # 지금(다음) 보스 1·2, 0 = 성역 밖. 등장한 보스 {개체: 몇 번째}
        self.run = {}                              # 하던 판 {"map", "boss", "t"} (나갔다 오거나 껐다 켜도 이어서)
        self.allow = {"party": True, "raid": True}      # 게임 위 창에 보일 화면: party = 한국어 인증 탭, raid = 방장툴 탭에서 켜고 끔
        self.on_change = None                      # 바뀌면 부름 (게임 위 창을 바로 새로 그리려고)
        try:
            d = load_json(FILE)
            if d is None:
                raise FileNotFoundError
            self.raid = d.get("raid") if d.get("raid") in RAID.values() else "muspel"
            self.run = d.get("run") or {}
            if time.time() - d["ts"] < KEEP:
                self.list, self.ts, self.rev = d["list"], d["ts"], 1
                self.hand, self.pick = bool(d.get("hand")), d.get("pick", {})
        except FileNotFoundError:
            pass
        except Exception:
            log_error("party_watch.load")

    def start(self):
        from packet_hub import hub
        hub().subscribe((OP, JOIN, LEAVE, MOVE, OUT, MAP, DUN, HP, SPAWN), self.on_op, "party_watch")

    def _changed(self):
        self.rev += 1
        if self.demo is None:
            try:
                save_json(FILE, {"ts": self.ts, "list": self.list, "hand": self.hand, "pick": self.pick, "raid": self.raid, "run": self.run}, indent=1)
            except Exception:
                log_error("party_watch.save")
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                log_error("party_watch.on_change")

    def _set_list(self, got):
        """명단 바꿈 + 새로 온 사람 찾기, 다른 파티면 고른 자리도 지움"""
        old, now = [p["name"] for p in self.list], [p["name"] for p in got]
        same = any(n in now for n in old)
        if same:                                   # 같은 파티에 사람이 더 들어옴
            self.fresh.update((n, time.time()) for n in now if n not in old)
        elif old:
            self.pick, self.own = {}, {}
        if sig(got) != sig(self.list):             # 명단이 바뀌면 다시 복사할 때까지 내 자리를 숨김
            self.sent = []
        self.fresh = {n: t for n, t in self.fresh.items() if n in now}
        cps = {p.get("id"): p["cp"] for p in self.list if p.get("cp")}
        self.list = [p if p.get("cp") else dict(p, cp=cps.get(p.get("id"), 0)) for p in got]      # 이번에 못 읽은 전투력은 앞에 읽은 것으로

    def _on_map(self, raid):
        if raid == self.inside:                    # 전멸하고 다시 시작할 때도 같은 번호가 옴 → 손으로 바꾼 화면을 그대로 둠
            return
        if self.inside:                            # 나왔거나 다른 성역 = 그 판의 자리는 끝
            self.sent, self.own = [], {}
        self.inside = raid
        self.view = "raid" if raid else "party"
        self.mob.clear()
        self.boss = 0
        if raid:
            r = self.run
            self.boss = r["boss"] if r.get("map") == self.map and self.now() - r.get("t", 0) < KEEP else 1
            self.run = {"map": self.map, "boss": self.boss, "t": self.now()}
        self.raid = raid or self.raid
        self._changed()

    def _set_boss(self, n):
        if self.boss and n != self.boss:
            self.boss = n
            self.run = {"map": self.map, "boss": n, "t": self.now()}
            self._changed()

    def _on_spawn(self, b):
        e, i = rv(b, 0)
        n = BOSS.get(int.from_bytes(b[i + 5:i + 9], "little"))
        if n and self.inside:
            self.mob[e] = n
            self._set_boss(n)

    def _on_hp(self, b):
        r = parse_hp(b)
        if not r or self.map is not None and self.map < 600000:
            return
        e, v = r
        h = self.hp.get(e)
        if h is None:
            if v >= BOSS_HP:
                self.hp[e] = [v, v]
            return
        old, h[0], h[1] = h[1], max(h[0], v), v
        if v == 0:
            self.hits.pop(e, None)
            if self.mob.get(e) == 1 or e not in self.mob and 0 < old < h[0] * 0.5:     # 1보스 처치 → 다음은 2보스. 번호를 모르면 순서로 (많이 남았는데 0 = 처치가 아니라 사라진 것)
                self._set_boss(2)
        elif v >= h[0] * 0.999 and old < h[0] * 0.99:      # 다시 가득 = 전멸
            self.hits.clear()
        elif v < old:
            self.hits[e] = self.now()
        was = self.fight
        if self.fighting() and not was and self.on_change:
            self.on_change()

    def fighting(self):
        t = self.now()
        self.hits = {e: x for e, x in self.hits.items() if t - x < IDLE}
        if self.hits:
            self.fight, self.fight_t = True, t
        elif self.fight and t - self.fight_t > CALM:
            self.fight = False
        return self.fight

    def on_op(self, op, body):
        if op in (HP, SPAWN):
            with self.lock:
                try:
                    (self._on_hp if op == HP else self._on_spawn)(body)
                except IndexError:                 # 잘린 패킷
                    pass
            return
        b = bytes(body)
        with self.lock:
            if op in (MAP, DUN):
                n = int.from_bytes(b[:4], "little") if len(b) >= 4 else 0
                if op == MAP and 0 < n < 10_000_000 or n in RAID:      # 0x6100 은 들어간 것만 봄 (나간 건 맵으로)
                    if op == MAP or n != self.map or b[4:5] == b"\3":      # 3 = 던전 클리어
                        self.hits.clear()          # 전멸·처치 뒤 다시 읽음. 아직 싸우는 중이면 다음 타격에 바로 다시 켜짐
                        self.hp.clear() if n != self.map else None
                    self.map = n
                    self._on_map(RAID.get(n, ""))
                    if op == DUN and b[4:5] == b"\1":      # 1 = 새 판 (대기 중)
                        self._set_boss(1)
                    elif op == DUN and b[4:5] == b"\3":    # 클리어 → 다음에 들어가면 1보스부터
                        self.run = {}
                return
            if op == OUT:
                if b != b"\0\0" or self.live and not (self.demo or self.list):
                    return
                self.live = True
                self._demo_end()
                self._set_list([])
                self.ts, self.hand = time.time(), False
                self._changed()
                return
            got = parse(b) if op != LEAVE else []
            if not got and op != LEAVE:
                return
            cur = self.demo["list"] if self.demo else self.list
            if op == JOIN:                         # 그 자리·같은 사람을 바꿔 넣음
                new = got[0]
                got = sorted([p for p in cur if p["no"] != new["no"] and p["name"] != new["name"]] + [new], key=lambda p: p["no"])
            elif op == MOVE:                       # 그 사람만 새 자리로. 새 자리에 있던 사람은 옮긴 사람의 옛 자리로 (맞바꿈)
                new = got[0]
                old = next((p["no"] for p in cur if p.get("id") == new["id"] or p["name"] == new["name"]), None)
                got = []
                for p in cur:
                    if p.get("id") == new["id"] or p["name"] == new["name"]:
                        continue
                    if p["no"] == new["no"]:
                        if old is None:
                            continue
                        p = dict(p, no=old)
                    got.append(p)
                got = sorted(got + [new], key=lambda p: p["no"])
            elif op == LEAVE:
                got = [p for p in cur if p.get("id") != b[:8].hex()]
                if len(got) == len(cur):
                    return
            was, self.live = self.live, True
            self._demo_end()                       # 진짜 명단이 오면 예시는 끝
            self.ts = time.time()
            if got == self.list:
                if not was or self.hand:
                    self.hand = False
                    self._changed()
                return
            self._set_list(got)
            self.hand = False
            self._changed()

    # ---- 화면에서 부름 ----
    def set_hand(self, items):
        """직접 고치기: 적은 명단으로 바꿈 (다음에 게임에서 명단이 오면 그걸로 다시 바뀜)"""
        with self.lock:
            self._demo_end()
            ids = {p["name"]: p.get("id") for p in self.list}
            got = [{"no": int(p["no"]), "name": str(p["name"])[:12], "job": str(p.get("job") or ""), "id": ids.get(p["name"])} for p in items]
            self._set_list(got)
            self.ts, self.hand, self.live = time.time(), True, True
            self._changed()

    def set_demo(self, items):
        """예시로 보기: 지어낸 명단. None = 끝"""
        with self.lock:
            self._demo_end()
            if items:
                self.demo = {k: getattr(self, k) for k in ("list", "fresh", "pick", "raid", "view", "hand", "ts", "sent", "own")}
                self.sent, self.own = [], {}
                self.list, self.fresh, self.pick, self.view, self.hand = items, {}, {}, "party", False
            self._changed()

    def _demo_end(self):
        if self.demo:
            for k, v in self.demo.items():
                setattr(self, k, v)
            self.demo = None
            if self.inside:                        # 예시를 보는 사이에 성역에 들어갔을 수도 있음
                self.raid, self.view = self.inside, "raid"

    def set_state(self, d):
        """자리 {"card", "pick"}, 복사한 기믹 {"copied", "names"}, 직접 고른 내 자리 {"own", "at"}, 성역 {"raid"}, 게임 위 창 화면 {"view"}, 손으로 바꾼 보스 {"boss"}"""
        with self.lock:
            if "card" in d:
                self.pick = {**self.pick, str(d["card"]): {str(k): str(v) for k, v in (d.get("pick") or {}).items()}}
                self.sent = [c for c in self.sent if c != d["card"]]      # 복사한 뒤 자리를 바꿈 → 다시 복사해야 믿음
            if "copied" in d and not self.demo and d.get("names") == [p["name"] for p in self.list]:      # 복사하는 사이에 명단이 바뀌었으면 안 믿음
                self.sent = [c for c in self.sent if c != d["copied"]] + [str(d["copied"])]
                self.own = {c: i for c, i in self.own.items() if c != d["copied"]}
            if "own" in d:
                self.own = {c: i for c, i in self.own.items() if c != d["own"]}
                if d.get("at") is not None:
                    self.own[str(d["own"])] = int(d["at"])
            if d.get("raid") in RAID.values():
                self.raid = d["raid"]
            if d.get("view") in ("party", "raid"):
                self.view = d["view"]
            if d.get("boss") in (1, 2):
                self._set_boss(d["boss"])
            self._changed()

    def lost(self):
        """기능을 꺼서 패킷을 안 받는 동안은 명단이 바뀌어도 모름"""
        with self.lock:
            self._demo_end()
            self.live, self.inside, self.view = False, "", "party"
            self.sent, self.own = [], {}
            self.map, self.fight = None, False
            self.hp.clear()
            self.hits.clear()
            self._changed()

    def real(self):
        """진짜 명단 (예시로 보기 중에도). 켠 뒤에 못 받은 오래된 명단이면 빔"""
        with self.lock:
            l, ts = (self.demo["list"], self.demo["ts"]) if self.demo else (self.list, self.ts)
            return list(l) if self.live or time.time() - ts < FRESH else []

    def shown(self):
        """게임 위 창을 띄울지. 파티에서 나간 게 확실할 때와 혼자 던전에 있을 때만 숨김"""
        if not any(self.allow.values()):
            return False
        return not self.waiting() or not (self.live and (not self.list or (self.map or 0) >= 600000))

    def waiting(self):
        """(설명 생략)"""
        return not self.demo and not (len(self.list) > 1 and (self.live or time.time() - self.ts < FRESH))

    def snapshot(self, me=""):
        with self.lock:
            new = [n for n, t in self.fresh.items() if n != me and 0 <= time.time() - t < NEW]
            at = "" if self.hand or self.demo or not self.ts else time.strftime("%H:%M", time.localtime(self.ts))
            view = self.view if self.allow[self.view] else "raid" if self.view == "party" else "party"
            raid = self.allow["raid"]              # 방장툴을 끄면 성역·보스는 모르는 척 (인증 표시만)
            return {"list": self.list, "rev": self.rev, "at": at, "fresh": new, "pick": self.pick, "sent": self.sent, "own": self.own,
                    "raid": self.raid, "inside": self.inside if raid else "", "view": view, "allow": self.allow, "fight": self.fighting(), "me": me, "wait": self.waiting(), "boss": self.boss if raid else 0, "demo": bool(self.demo), "hand": self.hand}

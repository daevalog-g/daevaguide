"""딜미터기: 보스에게 준 딜을 파티원마다 셈. 게임 패킷을 읽기만 함 (게임 입력 없음). packet_hub 에 필요한 번호만 구독.
- 0x3804 직접 피해, 0x3805 지속 피해, 0x3802 스킬 사용, 0x3645 주변 캐릭터(번호 → 이름·직업), 0x3641 등장(몬스터 번호·소환물 주인), 0x8D00 체력
- 내 번호: 0x364A (같은 번호 2번 연속이면 바꿈). 못 잡았으면 0x3847(내 스킬 재사용 대기)의 스킬을 쓴 사람. 나는 0x3645 가 안 와서 이름은 name() 으로
- 한 판(self.f) = 보스 하나. 2페이즈에서 다른 개체로 바뀌는 보스는 이어서 셈 (체력이 많이 남았는데 0 = 처치가 아니라 사라진 것)
- 맞는지 확인: 보스 체력이 줄어든 양과 딜 합계가 3% 넘게 다르면 bad → 화면이 순위·몫을 숨김
- 이름을 못 받은 사람: 파티 명단에 남은 같은 직업이 딱 한 명이면 그 사람, 아니면 "이름 모름"으로 둠
- 결과: 기록\\데바가이드\\dps\\날짜_시각.json (20초 넘은 판, 최근 KEEP 개)"""
import bisect
import json
import sys
import threading
import time
from pathlib import Path

import paths
import deal_check as DC
from deal_check import BOSS_NO, CLASSES, dungeon_name
from hit_parse import parse_3804, parse_3805, parse_hp, parse_player, parse_summon, rv
from paths import load_json, log_error, save_json

OPS = (0x3804, 0x3805, 0x3802, 0x3645, 0x3641, 0x8D00, 0x364A, 0x3847, 0x4001, 0x6100, 0x3633, 0x382A, 0x382B, 0x382C)
BOSS_HP = 50_000_000      # 번호를 모르는 몬스터는 체력이 이만큼 넘으면 보스 (성역 잡몹 5~7백만)
IDLE_END = 45.0           # 이 시간 동안 아무도 안 치면 끝 (기믹 무적 최대 38초)
GIMMICK = (180, 181)      # 기믹이 주는 가짜 딜 (비탄 수정·정화소 기믹 개체를 수억씩 깎음, 12-02~03 녹화). 사람이 친 것이 아님
KILL_WAIT = 3.0           # 처치 뒤 이만큼 지나면 끝
OFF = 0.03                # 보스 체력과 이만큼 넘게 다르면 못 믿는 판
SHORT = 20.0
FEW = 30                  # 직접 친 것이 이보다 적으면 치·강·위치 비율을 안 보여 줌
FAST = 0.15               # 싸우는 중 숫자를 새로 계산하는 가장 짧은 간격 (게임 위 창이 0.2초마다 물어봄)
BIG, BIG_GAP = 8, 4.0      # 큰 한 방 = 직접 친 한 대가 그 사람 평균 한 대의 몇 배 넘음, 한 사람에게 몇 초에 한 번만 (게임 위 창 효과)
PHASE = {2301113: 1, 2301115: 2, 2301143: 1, 2301145: 2, 2301163: 1, 2301165: 2}
DUMMY = {2400032, 2400035}
DUM_SEC, DUM_STOP, DUM_REST = 60, 10, 5
STRAY = 5                 # 모두 합쳐 이만큼도 안 친 것은 전투로 안 봄
KEEP = 300                # 캐릭터마다 남기는 판 수
SOLO = (200003,)          # 혼자 하는 던전도 보여 줌: 악몽 (보스 몬스터 번호 298xxxx, 체력 800만부터)
OUT = paths.REC / "데바가이드" / "dps"
ME = paths.DATA / "데바가이드" / "dps_me.json"      # 마지막으로 본 [내 번호, 이름, 시각]: 게임 중에 껐다 켜도 이름을 앎
NAME_FILES = [paths.DATA / "데바가이드" / "setting_guide.json", Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "data" / "setting_guide.json"]
ITEM_FILES = [p.with_name("buff_items.json") for p in NAME_FILES]      # 음식·주문서 효과 번호 앞 7자리 → 이름
# 유지 = (이름, 버프 번호, 필요한 중첩, 설명), 비율 = (이름, 버프 번호, 필요한 중첩, 설명, 스킬 앞 4자리들) = 그 스킬을 효과가 켜져 있을 때 쓴 몫
KEYS = {
    "검성": [("광분 2중첩 유지", 111000071, 2, "광분이 두 번 겹쳐 있으면 피해가 늘고, 특화를 켰다면 올려치기·내려찍기에 추가타가 붙어요")],
    "수호성": [("심판의 권능 유지", 122400502, 1, "심판을 3초 안에 이어서 3번 치면 10초 동안 공격력과 전방 피해가 올라요"),
             # 122400301 (3번 특화, 3초) 이 겹친 개수 1·2·3·4 = 추가 피해 25·50·75·100%. 6번째부터도 100% 그대로, 사이에 방패 강타 등을 써도 안 끊김 (12-02 밤~03 녹화 2,400여 번)
             ("추가 피해 100%로 친 심판", 122400301, 4, "심판을 3초 안에 이어 칠수록 추가 피해가 커지고, 5번째부터 100%예요", (1224,))],
    "살성": [("살의 중에 쓴 심장 찌르기", 130000021, 1, "기습을 쓰면 7초 동안 살의가 켜지고, 그때 쓴 심장 찌르기가 훨씬 세요", (1335,)),
             ("문양 5개로 쓴 문양 폭발", 130000011, 5, "문양을 5개 다 모으고 쓴 문양 폭발이 훨씬 세요", (1313,))],
    "궁성": [("감응 유지", 140800071, 1, "파열 화살을 쓰면 감응이 켜지고 피해가 늘어요"),
             ("감응 중에 쓴 폭발 화살", 140800071, 1, "파열 화살을 먼저 쓰고 감응이 켜진 동안 쓴 폭발 화살이 훨씬 세요", (1436,))],
    "마도성": [("화기를 살려 쓴 비율", 150600071, 0, "지옥의 화염을 쓰면 7초 동안 화기가 켜져요. 그 안에 지옥의 화염을 한 번 더 써야 세져요", (1506,))],      # 0 = 켜진 화기마다 그 안에 썼는지
    "정령성": [("정령 강림 유지", 167300011, 1, "정령을 소환하면 10초 동안 켜지고 피해가 늘어요"),
             ("1분에 쓴 원소 융합", "번", 0, "네 원소가 모일 때마다 바로 쓸수록 많아져요", (1630,))],
    "권성": [("투기 중에 쓴 승천타·폭렬권", 190900001, 1, "지면 강타나 회전각을 쓰면 3초 동안 투기가 켜지고, 그때 쓴 승천타·폭렬권이 훨씬 세요", (1915, 1916, 1919, 1920)),
             ("1분에 쓴 승천타·폭렬권", "번", 0, "승천타와 폭렬권을 더한 횟수예요. 다시 쓸 수 있을 때 바로 쓸수록 많아져요", (1915, 1916, 1919, 1920))],
    "호법성": [("회전격 2중첩 유지", (182900071, 182900081), 2, "회전격을 쓰면 30초 동안 치명타 피해가 늘고, 두 번까지 겹쳐요")],      # 끝 두 자리는 켠 특화에 따라 다름
    # "번" = 1분에 쓴 횟수, "초" = 쓴 간격. 둘 다 보스를 맞힌 것만
    "치유성": [("1분에 쓴 단죄", "번", 0, "약화의 낙인이나 고통의 연쇄를 쓴 뒤 2~3초 안에만 쓸 수 있어요", (1735,)),
             ("벽력을 쓴 간격", "초", 0, "짧을수록 자주 쓴 거예요", (1706,))],
}
BUFFS = {111000071: "광분", 122400502: "심판의 권능", 130000021: "살의", 130000011: "문양", 140800071: "감응", 140900171: "정밀", 150600071: "화기", 167300011: "정령 강림", 190900001: "투기"}      # 스킬과 이름이 다른 효과
FOREVER = 0xFFFFFFFF      # 버프 지속 시간 = 풀릴 때까지
_skills = _items = None


def skill_name(base):
    """스킬 번호 앞 4자리 → 이름"""
    global _skills
    if _skills is None:
        _skills = {}
        for p in NAME_FILES:
            try:
                _skills = (load_json(p, {}) or {}).get("names") or {}
            except Exception:
                log_error("dps_meter.skills")
            if _skills:
                break
    return _skills.get(str(base)) or ("신석" if base == 300 else "기타")


def buff_name(code):
    """버프 번호 → (이름, 그림 번호) 또는 None. 9자리 = 스킬(앞 4자리), 8자리 2로 시작 = 음식·주문서"""
    global _items
    if code in BUFFS:
        return BUFFS[code], str(code // 100_000)
    if 110_000_000 <= code < 200_000_000:
        n = skill_name(code // 100_000)
        return None if n == "기타" else (n, str(code // 100_000))
    if _items is None:
        _items = next((d for p in ITEM_FILES if (d := load_json(p, {}))), {})
    k = str(code // 10)
    return (_items[k], k) if 20_000_000 <= code < 30_000_000 and k in _items else None


def used(code):
    """0x3802 스킬 번호가 "직접 쓴 것"인지. 끝자리 7·8·9 = 한 번 쓴 스킬의 속 단계·저절로 나가는 것, 1~3 = 모으기 단계(특화 칸이 있을 때만 그렇게 봄)"""
    return 11_000_000 <= code < 20_000_000 and code // 10000 % 100 < 70 and (code % 10 == 0 or code % 10 < 4 and code // 100 % 100 > 0)


def hit_state(b):
    """0x3804 → (막히거나 빗나감, 전방에서 침, 완벽, 다단 히트). 앞 표시가 0 = 피해 1~3짜리 딸린 것, 타수에 안 넣음 (완벽 = None). 상태 칸이 없는 타격 = 모두 아님 (칸이 있는 타격엔 상태·위치가 둘 다 0 인 것이 한 번도 없음, 12-02 녹화) (자리는 deal_check.on_hit 과 같음)"""
    _, i = rv(b, 0)
    multi = bool(b[i] & 0x20)
    if not b[i]:
        return False, False, None, False
    if not b[i] & 0x02:
        return False, False, False, multi
    _, i = rv(b, i + 2)
    return bool(b[i + 6] & 3), bool(b[i + 8] & 2), bool(b[i + 6] & 4), multi


class DpsMeter:
    def __init__(self, name=lambda: "", party=lambda: [], on_change=None, clock=time.time):
        self.name, self.party, self.on_change, self.now = name, party, on_change, clock
        self.my_lv = lambda: {}       # 내 스킬 레벨 {4자리 번호: 레벨}
        self.my_cp = lambda: 0        # 내 전투력 (파티 명단이 없는 혼자 하는 판에서 씀)
        self.lock = threading.RLock()
        self.me = self.me_wait = None
        self.login, self.keep = None, False            # [내 번호, 이름, 시각] (접속·지역 이동 때 0x3633), 파일에 적을지
        self.cd_skills, self.cast_by = set(), {}
        self.names = {}               # 캐릭터 번호 → (이름, 직업, 이름 뒤 부분)
        self.spawn = {}               # 개체 → (몬스터 번호, 등장 시각, 주인 번호, 주인 값)
        self.casts = {}
        self.uses = {}
        self.buf = {}                 # 캐릭터 → {버프 번호표: [버프 번호, 시작, 끝날 시각]} 지금 걸린 것
        self.old = {}                 # 캐릭터 → [(버프 번호, 시작, 끝)] 풀린 것
        self.off = None               # 게임 시계 − 내 시계 (초)
        self.hp = {}                  # 개체 → [최대, 지금]
        self.wait = {}                # 아직 보스인지 모르는 대상 → 딜 (체력을 보면 정해짐)
        self.dg = self.map = None
        self.f = None                 # 지금 판
        self.last = None              # 마지막 결과
        self.show = False             # 게임 위 창에 결과를 남겨 둘지 (던전을 나가면 지움)
        self.seq = 0
        self.dum, self.rest = set(), 0                 # 번호를 모르고 알아낸 허수아비, 1분을 다 잰 뒤 마지막으로 친 시각
        self.cache = (0, None)

    def start(self):
        from packet_hub import hub
        self.last = latest()
        self.login, self.keep = load_json(ME, None), True
        threading.Thread(target=_all, daemon=True, name="dps_history").start()      # 기록을 미리 읽어 둠 (탭을 열 때 안 기다리게)
        hub().subscribe(OPS, self.on_op, "dps_meter")
        threading.Thread(target=self._loop, daemon=True, name="dps_meter").start()

    def reset(self):
        """기능을 끔 → 하던 판을 버림"""
        with self.lock:
            self.me = self.me_wait = self.f = self.dg = self.map = None
            self.show = False
            self.cache, self.rest = (0, None), 0
            self.dum.clear()
            self.off = None
            for d in (self.uses, self.buf, self.old, self.cd_skills, self.cast_by, self.names, self.spawn, self.casts, self.hp, self.wait):
                d.clear()

    def my_login(self):
        """접속 패킷을 못 봤을 때 내 이름: 지금 내 번호가 마지막으로 본 번호와 같으면 그 이름 (번호는 지역을 옮길 때만 바뀜)"""
        n = self.login
        return n[1] if n and self.me == n[0] and 0 <= self.now() - n[2] < 86400 else ""

    def _loop(self):
        while True:
            time.sleep(1)
            try:
                self.tick()
            except Exception:
                log_error("dps_meter.tick")

    def _tell(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                log_error("dps_meter.on_change")

    # ----- 패킷 -----
    def on_op(self, op, b):
        with self.lock:
            try:
                self._op(op, b)
            except IndexError:                         # 잘린 패킷
                pass

    def _op(self, op, b):
        now = self.now()
        if op == 0x3804:
            tgt, att, skill, dmg, _, crit, strong, back = parse_3804(b)
            st = hit_state(b) if dmg or back is not None else (False, False, None, False)
            if not dmg and st[0]:               # 피해 0으로 빗나간 것 = 명중에만 셈
                a = self.f and self.f["t"].get(tgt, {}).get("att", {}).get(att)
                if a:
                    a["zero"] += 1
            self._hit(now, tgt, att, skill, dmg, crit, strong, back, *st)
        elif op == 0x3805:
            tgt, att, skill, dmg = parse_3805(b)
            self._hit(now, tgt, att, skill, dmg, False, False, None, dot=True)
        elif op == 0x3802:
            a, i = rv(b, 0)
            code = int.from_bytes(b[i + 1:i + 5], "little")
            base = code // 10000
            if used(code):
                self.uses[a, base] = now
            self.casts.setdefault(base, []).append((now, a))
            if base in self.cd_skills:
                n = self.cast_by[a] = self.cast_by.get(a, 0) + 1
                if self.me is None and n >= 5 and n == max(self.cast_by.values()):
                    self.me = a
        elif op == 0x3645:
            r = parse_player(b)
            if r:
                if r[0] in self.buf and self.names.get(r[0], (r[1],))[0] != r[1]:      # 번호를 다른 사람이 씀
                    self.buf.pop(r[0], None)
                    self.old.pop(r[0], None)
                self.names[r[0]] = r[1:]
                self.spawn.pop(r[0], None)             # 번호는 다시 쓰임 → 나중에 온 것이 맞음
        elif op == 0x3641:
            e, i = rv(b, 0)
            if len(b) >= i + 9:
                self.spawn[e] = (int.from_bytes(b[i + 5:i + 9], "little"), now, *parse_summon(b))
                self.names.pop(e, None)
                self.buf.pop(e, None)
                self.old.pop(e, None)
                self.hp.pop(e, None)
                self.wait.pop(e, None)
        elif op == 0x8D00:
            r = parse_hp(b)
            if r:
                self._hp(now, *r)
        elif op == 0x3633:                             # [번호 varint][5바이트][이름 길이 varint][이름]
            e, i = rv(b, 0)
            ln, i = rv(b, i + 5)
            try:
                nm = b[i:i + ln].decode("utf-8")
            except UnicodeDecodeError:
                return
            if e and 0 < ln <= 72:
                if self.login and self.login[1] != nm:  # 다른 캐릭터로 접속 → 앞 캐릭터의 버프는 버림
                    self.buf.pop(e, None)
                    self.old.pop(e, None)
                self.login = [e, nm, now]
                if self.keep:
                    save_json(ME, self.login)
        elif op == 0x364A:
            e = rv(b[0:2], 0)[0]
            if e and (self.me is None or e == self.me_wait):
                if self.me not in (None, e):           # 지역을 옮겨 내 번호가 바뀜 → 걸린 버프를 이어받음 (주문서 등은 다시 안 옴)
                    for k, v in self.buf.pop(self.me, {}).items():
                        self.buf.setdefault(e, {}).setdefault((self.me, k), v)
                    self.old.setdefault(e, [])[:0] = self.old.pop(self.me, [])
                self.me = e
            self.me_wait = e
        elif op in (0x382A, 0x382B):
            self._buff(now, op, b)
        elif op == 0x382C:                             # [대상][개수]{[u8 표시][번호표 varint][u8 이유] + 표시 1 = 누가 varint, 2 = 스킬 u32, 4 = 4바이트}
            e, i = rv(b, 0)
            L = self.buf.get(e)
            if L:
                n = b[i]
                i += 1
                for _ in range(n):
                    fl = b[i]                          # 표시 7 = 스킬이 써 버린 버프 (문양·원소 등)
                    k, i = rv(b, i + 1)
                    i += 1
                    if fl & 1:
                        _, i = rv(b, i)
                    i += (4 if fl & 2 else 0) + (4 if fl & 4 else 0)
                    x = L.pop(k, None)
                    if x:
                        self.old.setdefault(e, []).append((x[0], x[1], now))
        elif op == 0x3847:
            i = 1
            for _ in range(min(b[0], 40)):
                self.cd_skills.add(int.from_bytes(b[i:i + 4], "little") // 10000)
                _, i = rv(b, i + 4)
        elif len(b) >= 4:                              # 0x4001 지도, 0x6100 던전
            n = int.from_bytes(b[:4], "little")
            if op == 0x6100:
                if len(b) >= 5 and b[4] in (1, 2, 3) and 600_000 <= n < 700_000:
                    self.dg = n
                return
            if not 0 < n < 10_000_000:
                return
            if n != self.map and self.map is not None:
                self._end("나감")
                self.show = False                      # 다른 곳으로 가면 게임 위 창의 결과는 지움 (탭에는 남음)
                self.wait.clear()
            if n != self.map:
                self.dum.clear()
            self.map = n
            if n < 600_000 or n >= 700_000 or dungeon_name(n) != "이름 모르는 던전" or not self.dg:
                self.dg = n if n >= 600_000 or n in SOLO else None

    def _boss(self, e):
        s, h = self.spawn.get(e), self.hp.get(e)
        if s and s[0] // 10_000 == 298 and self.map in SOLO:
            return bool(h)
        if s and s[0] // 100_000 == 29:                # 292xxxx = 기믹 개체 (수정 등, 체력은 보스와 같게 보임)
            return False
        return bool(h) and (h[0] >= BOSS_HP or bool(s) and s[0] in BOSS_NO)

    def _buff(self, now, op, b):
        """버프 걸림 0x382A [대상][u8][u8][번호표][u32 번호][u32 지속 ms][u32][u64 끝나는 게임 시각 ms][건 사람] / 갱신 0x382B = 앞 [u8] 하나 없음. 캐릭터에게 걸린 것만"""
        e, i = rv(b, 0)
        if e != self.me and e not in self.names and e in self.spawn:      # 몬스터. 이름을 아직 못 읽은 파티원 것은 받아 둠
            return
        k, i = rv(b, i + (2 if op == 0x382A else 1))
        if len(b) < i + 20:
            return
        code, dur, end = int.from_bytes(b[i:i + 4], "little"), int.from_bytes(b[i + 4:i + 8], "little"), int.from_bytes(b[i + 12:i + 20], "little") / 1000
        if op == 0x382A and 0 < dur < FOREVER:
            self.off = end - dur / 1000 - now
        if not buff_name(code) or dur == FOREVER and (code // 100_000 % 100 >= 70 or code % 100 == 71):      # 풀리지 않는 패시브·특화(끝 71, 구원 172702471 등) = 배운 표시일 뿐
            return
        till = float("inf") if not 0 < dur < FOREVER else end - self.off if self.off is not None else now + dur / 1000
        L = self.buf.setdefault(e, {})
        x = L.get(k)
        if x and x[0] == code and x[2] >= now - 1:
            x[2] = till
        else:
            if x:
                self.old.setdefault(e, []).append((x[0], x[1], min(x[2], now)))
            L[k] = [code, now, till]

    def _buffs(self, e, t0, t1):
        """t0~t1 동안 버프마다 켜져 있던 몫 → [[이름, 그림 번호, %]] (같은 이름은 합침)"""
        by = {}
        for c, a, z in [*self.old.get(e, ()), *self.buf.get(e, {}).values()]:
            if z > t0 and a < t1:
                n, ic = buff_name(c)
                by.setdefault(n, [ic, []])[1].append((max(a, t0), min(z, t1)))
        out = []
        for n, (ic, L) in by.items():
            up, last = 0, t0
            for a, z in sorted(L):
                if z > last:
                    up += z - max(a, last)
                    last = z
            p = round(up / max(1, t1 - t0) * 100)
            if p:
                out.append([n, ic, p])
        return sorted(out, key=lambda x: -x[2])

    def _keys(self, e, job, sd, t0, t1):
        """직업 핵심 효과 → [[이름, %, 설명, [맞은 수, 전체] 또는 None, 단위(없으면 %)]]. 그 효과가 한 번도 안 켜졌으면 (스킬·특화가 없음) 뺌. sd = 이 사람의 [(스킬 앞 4자리, 딜, sd)]"""
        out = []
        for name, code, need, why, *sk in KEYS.get(job, ()):
            if code in ("번", "초"):
                T = sorted({t for x in sd if x[0] in sk[0] for t in x[2][9]})
                if code == "번" and T and t1 - t0 >= 30:                          # 짧은 판은 몇 번만 써도 1분 값이 엉뚱하게 커짐
                    out.append([name, round(len(T) / (t1 - t0) * 60), why, None, "번"])
                elif code == "초" and len(T) > 2:
                    out.append([name, round((T[-1] - T[0]) / (len(T) - 1), 1), why, None, "초"])
                continue
            code = code if isinstance(code, tuple) else (code,)
            L = [(s, min(z, t1)) for c, s, z in [*self.old.get(e, ()), *self.buf.get(e, {}).values()] if c in code and z > t0 and s < t1]
            if not L:
                continue
            if not sk:                                 # 중첩 = 같은 버프가 따로 걸린 개수
                ev = sorted([(max(s, t0), 1) for s, _ in L] + [(z, -1) for _, z in L])
                up = n = 0
                for (t, d), (nt, _) in zip(ev, ev[1:] + [(t1, 0)]):
                    n += d
                    up += (nt - t) * (n >= need)
                out.append([name, round(up / max(1, t1 - t0) * 100), why, None])
                continue
            T = sorted({t for x in sd if x[0] in sk[0] for t in x[2][9]})      # 보스를 맞힌 사용 시각. 쓰는 순간 효과를 써 버리므로 조금 앞을 봄
            if need:
                ok, n = sum(sum(s < t - 0.05 < z for s, z in L) >= need for t in T), len(T)
            else:
                # 꺼지기 0.2초 전까지 쓴 것은 화기를 쓰고 새로 안 켜짐, 0.1초 전부터는 화기 없이 나가고 새로 켜짐 (12-02~15 녹화 6개·12-30 허수아비)
                L = [(s, z) for s, z in L if s < t1 - 7]                        # 끝날 때까지 7초가 안 남은 것은 못 쓴 것으로 안 침
                ok, n = sum(any(s + 0.3 < t < z - 0.15 for t in T) for s, z in L), len(L)
            if n:
                out.append([name, round(ok / n * 100), why, [ok, n]])
        return out

    def _dummy(self, e):
        s = self.spawn.get(e)
        return s[0] in DUMMY if s else e in self.dum

    def _hit(self, now, tgt, att, skill, dmg, crit, strong, back, miss=False, front=False, perf=None, multi=False, dot=False):
        if not dmg or skill // 10000 in GIMMICK or tgt == att or tgt in self.names or tgt == self.me:
            return
        dum, town = self._dummy(tgt), self.map is not None and self.map < 600_000 and self.map not in SOLO
        unk = not dum and tgt not in self.spawn and att == self.me and (town or self.map is None)      # 허수아비 앞에서 프로그램을 켬 → 번호를 모름
        if town and not (dum or unk):
            return
        f = self.f
        if dum:                                        # 허수아비 = 나(와 내 소환물)만
            if att != self.me and (att in self.names or not (f and f.get("dum"))):
                return
            if f and f.get("dum") and now - f["start"] >= DUM_SEC:
                self._end("1분")
                f = None
            if not f and now - self.rest < DUM_REST:
                if att == self.me:
                    self.rest = now
                return
        t = f["t"].get(tgt) if f else None
        if t is None:
            t = self.wait.get(tgt)
            if t is None:
                h = self.hp.get(tgt)
                t = self.wait[tgt] = {"start": now, "att": {}, "dmg": 0, "drop": 0, "hp0": h[1] if h else None}
        t["last"] = now
        t["dmg"] += dmg
        t["since"] = t.get("since", 0) + dmg           # 마지막 체력 패킷 뒤의 딜
        a = t["att"].get(att)
        if a is None:
            a = t["att"][att] = {"first": now, "dmg": 0, "n": 0, "crit": 0, "strong": 0, "back": 0, "front": 0, "miss": 0, "zero": 0, "sk": {}, "sd": {}}
        a["dmg"] += dmg
        if back is not None:
            a["n"] += 1
            a["own"] = a.get("own", 0) + dmg
            if a["n"] > 20 and dmg > BIG * a["own"] / a["n"] and now - a.get("big", (0,))[0] > BIG_GAP:
                a["big"] = (now, dmg)
            a["crit"] += crit
            a["strong"] += strong
            a["back"] += back
            a["front"] += front
            a["miss"] += miss
        s = a["sk"].setdefault(skill // 10000, [0, 0])
        s[0] += dmg
        s[1] += dot or perf is not None
        d = a["sd"].get(skill // 10000)
        if d is None:                                  # 스킬마다 자세히: 직접 친 수·치명·강타·완벽·다단·전방·후방 수, 최고 한 대, {스킬 번호: 수}, [이 대상을 맞힌 사용 시각]
            d = a["sd"][skill // 10000] = [0, 0, 0, 0, 0, 0, 0, 0, {}, []]
        if perf is not None:                           # 0x3804 로 온 것 전부 (위의 비율과 달리 상태 칸이 없는 것도 셈)
            d[0] += 1
            d[1] += crit
            d[2] += bool(strong)
            d[3] += perf
            d[4] += multi
            d[5] += front
            d[6] += bool(back)
        if dmg > d[7]:
            d[7] = dmg
        d[8][skill] = d[8].get(skill, 0) + 1
        u = self.uses.get((att, skill // 10000))       # 맞기 바로 전에 쓴 것 = 이 타격을 낸 사용 (헛친 것·다른 몬스터에게 쓴 것은 안 셈)
        if u is not None and (not d[9] or d[9][-1] != u) and (not dot or not d[0]):      # 지속 피해는 앞에 쓴 것이 남긴 것일 수 있음 → 직접 치는 타격이 없는 스킬만 이걸로 셈
            d[9].append(u)
        if unk and a["n"] >= 20 and (h := self.hp.get(tgt)) and 50_000 < h[0] < 1_000_000 and t["dmg"] > 5 * h[0]:
            self.dum.add(tgt)                          # 전체 체력의 몇 배를 맞아도 안 죽음 = 허수아비
            dum = True
        if tgt in self.wait and (dum or self._boss(tgt)):
            self._join(now, tgt, dum)

    def _join(self, now, tgt, dum=False):
        """보스로 밝혀진 대상을 지금 판에 넣음. 처치가 끝난 판이면 새 판"""
        t, mob = self.wait.pop(tgt), (self.spawn.get(tgt) or [None])[0]
        if self.f and (self.f.get("kill") or PHASE.get(mob, 0) > 1 and mob not in [(self.spawn.get(e) or [None])[0] for e in self.f["t"]]):
            self._end("처치")                          # 다음 페이즈 몬스터 = 앞 페이즈는 여기까지
        if self.f and bool(self.f.get("dum")) != dum:
            self._end("끝")
        if not self.f:
            self.seq += 1
            self.f = {"dum": dum, "start": t["start"], "t": {}, "dg": self.dg, "mob": mob, "was": self.show}
            self.cache = (0, None)
            self.show = True
        self.f["t"][tgt] = t
        self.f.pop("gone", None)

    def _hp(self, now, e, v):
        h = self.hp.get(e)
        old = h[1] if h else None
        if h is None:
            h = self.hp[e] = [v, v]
        h[0], h[1] = max(h[0], v), v
        t = self.f["t"].get(e) if self.f else None
        if self._dummy(e):                             # 체력이 늘 다시 차서 처치·전멸을 안 봄
            return
        if t is None:
            t = self.wait.get(e)
            if t is None:
                return
            if t["hp0"] is None:                       # 체력을 모르고 친 딜 = 이 체력이 되기 전에 깎인 것
                t["hp0"] = v + t["dmg"]
                t["drop"], t["since"] = t["dmg"], 0
                h[0] = max(h[0], min(t["hp0"], int(v * 1.05)))
            elif v < (old if old is not None else v):
                t["drop"], t["since"] = t["drop"] + old - v, 0
            if v and self._boss(e):
                self._join(now, e)
                self._tell()
            return
        if old is None:
            return
        if v == 0:
            if old > h[0] * 0.05 and t.get("since", 0) < old * 0.5:      # 체력이 많이 남았는데 0 = 다음 페이즈로 넘어가며 사라짐
                t["drop"] += t.get("since", 0)
                self.f["gone"] = now
            else:
                t["drop"] += old
                t["dead"] = True
                if all(x.get("dead") or k not in self.hp or not self.hp[k][1] for k, x in self.f["t"].items()):
                    self.f["kill"] = now
            t["since"] = 0
        elif t["drop"] > h[0] * 0.05 and v >= h[0] * 0.99 and old < h[0] * 0.95:      # 다시 가득 = 전멸
            self._end("전멸")
        elif v < old:
            t["drop"] += old - v
            t["since"] = 0

    # ----- 전투 끝 -----
    def tick(self):
        now = self.now()
        with self.lock:
            for k, L in list(self.casts.items()):
                if L[0][0] < now - 900:
                    L = [x for x in L if x[0] > now - 600]
                    if L:
                        self.casts[k] = L
                    else:
                        del self.casts[k]
            for k in [k for k, t in self.uses.items() if t < now - 1200]:
                del self.uses[k]
            for e, L in self.old.items():
                if L and L[0][2] < now - 1500:
                    L[:] = [x for x in L if x[2] > now - 1200]
            for e in [e for e, t in self.wait.items() if now - t["last"] > IDLE_END]:
                del self.wait[e]
            if len(self.spawn) > 6000:
                for e in sorted(self.spawn, key=lambda e: self.spawn[e][1])[:3000]:
                    if not (self.f and e in self.f["t"]):
                        self.spawn.pop(e)
                        self.hp.pop(e, None)
            f = self.f
            if f:
                last = max(t["last"] for t in f["t"].values())
                if f.get("dum"):
                    if now - f["start"] >= DUM_SEC:
                        self._end("1분")
                    elif now - last > DUM_STOP:
                        self._end("멈춤")
                elif f.get("kill") and now - f["kill"] > KILL_WAIT:
                    self._end("처치")
                elif now - last > IDLE_END:
                    self._end("끝")

    def _end(self, why):
        f = self.f
        if not f:
            return
        r = self._result(f, "처치" if f.get("kill") else why)
        self.f, self.cache = None, (0, None)
        if sum(x["n"] for x in r["rows"]) < STRAY:     # 전멸 뒤에 늦게 들어간 한두 대 = 전투가 아님 → 앞 판 결과를 그대로 둠
            self.show = f["was"]
            return
        if f.get("dum"):
            self.rest = max(t["last"] for t in f["t"].values()) if why == "1분" else 0
        r["time"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f["start"]))
        self.last = r

        def save():
            try:
                OUT.mkdir(parents=True, exist_ok=True)
                save_json(OUT / f"{r['time'].translate({45: None, 58: None, 32: '_'})}.json", r)
                prune(next((x["name"] for x in r["rows"] if x["me"]), ""))
            except Exception:
                log_error("dps_meter.save")
        if not f.get("dum") or why == "1분":           # 허수아비는 1분을 채운 것만 기록에 남김
            threading.Thread(target=save, daemon=True).start()    # 패킷 받는 스레드를 안 막게
        self._tell()

    # ----- 계산 -----
    def _owners(self, t):
        """소환물 개체 → 주인. 정확한 것부터: 1) 패킷에 적힌 주인 번호 (정령) 2) 주인 값이 같은 것끼리 묶어서 한 사람에게 (장판류)
        3) 나타나기 직전(0~4초)에 그 스킬을 쓴 사람, 시전 하나 = 소환물 하나로 먼저 짝지음 4) 다수결"""
        spawn, t0 = self.spawn, t["start"] - 15
        known = set(self.names) | {self.me}

        def person(a):
            return a in known or a not in spawn
        S = {e: a for e, a in t["att"].items() if e not in known and e in spawn}
        by, owner, used, near, groups = {}, {}, set(), {}, {}
        for b in {b for a in S.values() for b in a["sk"]}:
            for ct, a in self.casts.get(b, ()):
                if ct >= t0 and ct <= t["last"] + 1 and a in known:
                    by.setdefault(b, {})
                    by[b][a] = by[b].get(a, 0) + 1
        for e in sorted(S, key=lambda e: spawn[e][1]):
            _, ts, own, val = spawn[e]
            sk, first = S[e]["sk"], S[e]["first"]
            if own is not None and person(own):
                owner[e] = own
                continue
            if val is not None:
                groups.setdefault(val, []).append(e)
            base = max(sk, key=lambda b: sk[b][1])
            if not first - 10 <= ts <= first:
                ts = first
            c = [(ts - ct, (base, i), a) for i, (ct, a) in enumerate(self.casts.get(base, ())) if ct >= t0 and 0 <= ts - ct <= 4 and person(a)]
            if c:
                _, i, a = min([x for x in c if x[1] not in used] or c)
                used.add(i)
                near[e] = a
                continue
            v = {}
            for b, (_, n) in sk.items():
                for a in by.get(b, ()):
                    v[a] = v.get(a, 0) + n
            if v:
                near[e] = max(v, key=v.get)
        for val, es in groups.items():
            sk, raw = {b for e in es for b in S[e]["sk"]}, val.to_bytes(4, "little")
            who = [a for a, n in self.names.items() if raw in n[2] and any(a in by.get(b, ()) for b in sk)]
            if len(who) != 1:                          # 나(0x3645 없음)·이름 모르는 사람 → 묶음 안에서 다수결
                v = {}
                for e in es:
                    if e in near and (not who or near[e] in who):
                        v[near[e]] = v.get(near[e], 0) + 1
                top = sorted(v.values(), reverse=True)
                if len(who) > 1 or not top or len(top) > 1 and top[0] == top[1]:
                    continue
                who = [max(v, key=v.get)]
            for e in es:
                near[e] = who[0]
        return {**near, **owner}

    def _detail(self, L):
        """스킬 한 줄의 자세한 값: [그림 번호, 직접 친 수, 치명 %, 강타 %, 완벽 %, 다단 %, 전방 %, 후방 %, 최고 한 대, 사용 횟수, 사용 간격(초), 켠 특화 "135"]. L = [(스킬 앞 4자리, 딜, sd)]"""
        b = max(L, key=lambda x: x[1])[0]
        d = [sum(x[2][i] for x in L) for i in range(7)]
        me = [x for x in L if x[3] and x[2][9]]        # 내가 직접 쓴 시각이 있으면 그것만: 혹한의 바람처럼 깔아 둔 것이 때릴 때마다 보내는 신호는 쓴 것이 아님 (12-30: 5번을 63번으로 셈)
        u = sorted({(x[0], t) for x in me or L for t in x[2][9]}, key=lambda v: v[1])
        codes = {}
        for x in L:
            for c, n in x[2][8].items():
                codes[c] = codes.get(c, 0) + n
        if any(11_000_000 <= c < 20_000_000 and c // 10000 % 100 < 70 and c % 10 in (1, 2, 3) and not used(c) for c in codes) and not any(used(c) and c // 10 % 1000 for c in codes):      # 특화가 붙은 번호가 있으면 그것이 직접 쓴 것
            u = []                                     # 쓴 것인지 저절로 나간 것인지 모름 → 횟수를 안 보여 줌
        c = max((c for c in codes if used(c)), key=codes.get, default=0)
        spec = "".join(x for x in str(c)[4:7] if x in "12345") if c else ""
        if spec != "".join(sorted(set(spec))):         # 특화는 늘 135 처럼 커지는 순서. 111 같은 것은 특화가 아님
            spec = ""
        return [str(b), d[0], *(round(x / d[0] * 100) if d[0] else None for x in d[1:]), max(x[2][7] for x in L), len(u),
                round((u[-1][1] - u[0][1]) / (len(u) - 1), 1) if len(u) > 2 else None, spec]

    def _result(self, f, end="", det=False):
        P, drop, total, hp, left = {}, 0, 0, 0, 0
        T, dum = f["t"], f.get("dum")
        if dum:
            e = max(T, key=lambda e: T[e]["dmg"])
            T = {e: T[e]}
        for e, t in T.items():
            own = t.get("own")                         # 소환물 주인 찾기가 제일 오래 걸림 → 싸우는 중엔 1초에 한 번 (새로 때리는 것이 나오면 바로), 끝나면 새로
            if end or not own or self.now() - own[0] > 1 or own[1] != len(t["att"]):
                own = t["own"] = (self.now(), len(t["att"]), self._owners(t))
            own = own[2]
            drop += t["drop"] + (t.get("since", 0) if not end else 0)      # 아직 체력 패킷이 안 온 딜
            h = self.hp.get(e)
            if h and not t.get("dead") and h[1]:
                hp, left = hp + h[0], left + h[1]
            for att, a in t["att"].items():
                w = own.get(att, att)
                p = P.setdefault(w, {"dmg": 0, "n": 0, "crit": 0, "strong": 0, "back": 0, "front": 0, "miss": 0, "zero": 0, "sk": {}, "sd": [], "pm": [0] * 7, "big": (0, 0)})
                for k in ("dmg", "n", "crit", "strong", "back", "front", "miss", "zero") if w == att else ("dmg",):      # 치·강·후 비율은 직접 친 것만 (소환물·장판은 뒤에서 쳐도 후방 표시가 없음)
                    p[k] += a[k]
                if w == att and "big" in a:
                    p["big"] = max(p["big"], a["big"])
                p["sd"] += [(b, a["sk"][b][0], x, w == att) for b, x in a["sd"].items()]
                if w == att:
                    p["pm"] = [v + sum(x[i] for x in a["sd"].values()) for v, i in zip(p["pm"], (0, 3, 4, 1, 2, 6, 5))]
                for b, (d, n) in a["sk"].items():
                    s = p["sk"].setdefault(b, [0, 0])
                    s[0] += d
                    s[1] += n
        whole = sum(p["dmg"] for p in P.values()) or 1
        rows, det = [], det or bool(end)
        t1 = max(t["last"] for t in f["t"].values())
        t1 = f["start"] + DUM_SEC if dum and end == "1분" else t1 if end else self.now()
        for a, p in P.items():
            nm = self.name() if a == self.me else (self.names.get(a) or [""])[0]
            if a != self.me and a not in self.names and (a in self.spawn or p["dmg"] < whole * 0.03):
                continue                               # 주인을 못 찾은 소환물·몬스터, 딜이 거의 없는 모르는 번호
            if dum and a != self.me:
                continue
            total += p["dmg"]
            job = self.names[a][1] if a in self.names else ""
            if not job:                                # 스킬 번호 앞 두 자리 = 직업
                c = {}
                for b, (d, _) in p["sk"].items():
                    c[str(b)[:2]] = c.get(str(b)[:2], 0) + d
                job = CLASSES.get(max(c, key=c.get), "")
            n = p["n"] or 1
            sk = {}
            for b, (d, k) in p["sk"].items():          # 이름이 같은 스킬(특화 등)은 한 줄로
                s = sk.setdefault(skill_name(b), [0, 0])
                s[0] += d
                s[1] += k
            rows.append({"_a": a, **({} if end else {"id": a, "big": p["big"]}), "name": nm, "job": job, "me": a == self.me, "dmg": p["dmg"],
                         **{k: round(v / (p["pm"][0] or 1) * 100, 1) for k, v in zip(("crit", "strong", "back", "front"), p["pm"][3:])},      # 스킬 표와 같은 셈법 (상태 칸이 없는 타격 = 아님)
                         "rt": [round(p[k] / n * 100, 1) for k in ("crit", "strong", "back", "front")],      # 상태 칸이 있는 타격만 = 낮음/높음 기준(deal_baseline)과 같은 셈법
                         "n": p["n"], "hit": round(100 - (p["miss"] + p["zero"]) / (n + p["zero"]) * 100, 1),
                         "sk": [[k, *v] for k, v in sorted(sk.items(), key=lambda x: -x[1][0])]})
            if det:                                    # 자세한 값 (끝난 판과 탭에서 볼 때만: 게임 위 창엔 필요 없음)
                r, by = rows[-1], {}
                for x in p["sd"]:
                    by.setdefault(skill_name(x[0]), []).append(x)
                for x in r["sk"]:
                    x += self._detail(by[x[0]])
                r["perf"], r["multi"] = (round(x / (p["pm"][0] or 1) * 100, 1) for x in p["pm"][1:3])
                r["bf"] = self._buffs(a, f["start"], t1)
                r["key"] = self._keys(a, job, p["sd"], f["start"], t1)
                if a == self.me:
                    lv = self.my_lv() or {}
                    r["lv"] = {x[3]: lv[x[3]] for x in r["sk"] if x[3] in lv}
        self._fill(rows)
        un = {}                                        # 이름을 못 읽은 같은 직업이 둘 이상이면 번호 ("마도성 1·2"). 게임 번호 순이라 순위가 바뀌거나 판이 끝나도 그대로
        for r in sorted(rows, key=lambda r: r.pop("_a")):
            if not r["name"]:
                un.setdefault(r["job"], []).append(r)
        for L in un.values():
            for i, r in enumerate(L if len(L) > 1 else []):
                r["no"] = i + 1
        cps = {}                                       # 전투력 = 파티 명단에서 (이름·직업이 같을 때). 같은 이름이 둘이면 모름. 혼자면 내 전투력
        for p in self.party():
            k = p["name"], p["job"]
            cps[k] = 0 if k in cps else p.get("cp") or 0
        for r in rows:
            r["cp"] = cps.get((r["name"], r["job"])) or (self.my_cp() if r["me"] else 0) or 0
        rows.sort(key=lambda r: -r["dmg"])
        full = {}                                      # 보스 전체 체력 = 몫의 기준. 사라졌다가 같은 몬스터로 다시 나온 것은 한 번만
        for e, t in f["t"].items():
            h = self.hp.get(e)
            if h:
                g = full.setdefault((self.spawn.get(e) or [f"?{e}"])[0], [0, 0])
                if h[1] or t.get("dead"):
                    g[0] += h[0]
                g[1] = max(g[1], h[0])
        full = sum(max(g) for g in full.values())
        sec = max(1.0, max(t["last"] for t in f["t"].values()) - f["start"])
        if dum:
            sec = DUM_SEC if end == "1분" else min(DUM_SEC, max(1.0, (self.now() if not end else max(t["last"] for t in f["t"].values())) - f["start"]))
            full = 0
        for r in rows:
            r["dps"], r["pct"] = round(r["dmg"] / sec), round(r["dmg"] / full * 100, 1) if full else None
        gap = (total - drop) / drop if drop else 0
        # 막 시작했을 때는 체력 패킷이 조금 늦어도 크게 달라 보임 → 체력이 5% 깎인 뒤부터 봄 (잡지 못한 아주 짧은 판도)
        bad = round(gap * 100) if abs(gap) > OFF and (end == "처치" or drop > max((h[0] for h in map(self.hp.get, f["t"]) if h), default=0) * 0.05) else 0
        if dum:                                        # hp = 남은 시간 (막대)
            return {"rows": rows, "sec": round(sec, 1), "end": end, "bad": 0, "gap": 0, "drop": 0, "total": total, "hp": round(100 - sec / DUM_SEC * 100, 1), "dg": None, "mob": f["mob"], "dum": True}
        return {"rows": rows, "sec": round(sec, 1), "end": end, "bad": bad, "gap": round(gap, 4), "drop": drop, "total": total,
                "hp": round(left / hp * 100, 1) if hp else 0, "dg": f["dg"], "mob": f["mob"]}

    def _fill(self, rows):
        """이름 모르는 사람 채우기: 파티 명단에 아직 안 나온 같은 직업이 딱 한 명이고 이름 모르는 같은 직업도 한 명일 때만"""
        un = [r for r in rows if not r["name"]]
        if not un:
            return
        seen = {r["name"] for r in rows}
        left = [p for p in self.party() if p["name"] not in seen]
        for r in un:
            c = [p for p in left if p["job"] == r["job"]]
            if r["job"] and len(c) == 1 and sum(x["job"] == r["job"] for x in un) == 1:
                r["name"] = c[0]["name"]
                r["me"] = r["me"] or r["name"] == self.name()

    # ----- 화면에서 부름 -----
    def view(self, det=False):
        """지금 판 (없으면 게임 위 창에 남겨 둔 마지막 결과). 없으면 None. det = 스킬별 자세한 값까지 (탭에서 볼 때)"""
        with self.lock:
            if self.f and det:
                return {**self._result(self.f, det=True), "live": True, "seq": self.seq}
            if self.f:
                t, v = self.cache
                if not v or self.now() - t >= FAST:
                    v = {**self._result(self.f), "live": True, "seq": self.seq}
                    self.cache = (self.now(), v)
                return v
            return {**self.last, "live": False, "seq": self.seq} if self.show and self.last else None


def label(r):
    if r.get("dum"):
        return {"dungeon": "허수아비", "no": None, "ph": 0}
    return {"dungeon": dungeon_name(r.get("dg")), "no": BOSS_NO.get(r.get("mob")), "ph": PHASE.get(r.get("mob"), 0)}


_base = None


def mine(x, sec):
    """내 줄 → 치명·강타·위치 (명중은 떨어진 판만) + 조언. 낮음/높음은 30초·100타 넘는 판만 (deal_check.judge)"""
    global _base
    if not x or "crit" not in x or (x.get("n") or 0) < FEW:
        return None
    if _base is None:
        _base = DC.load_baseline()
    side = "전방" if DC.POSITION.get(x["job"]) == "전방" and x.get("front") is not None else "후방"
    out = [["치명", x["crit"], ""], ["강타", x["strong"], ""], [side, x["front" if side == "전방" else "back"], ""]]
    if x.get("front") is None or sec < DC.MIN_SEC or x.get("n", 0) < DC.MIN_HITS:
        return {"c": out, "tips": []}
    j = DC.judge({"cls": x["job"], "hit_rate": x["hit"], **{k + "_rate": v for k, v in zip(("crit", "strong", "back", "front"), x.get("rt") or [x[k] for k in ("crit", "strong", "back", "front")])}}, _base)
    g = {r["key"]: r["grade"] for r in j["rows"]}
    out[0][2], out[1][2] = g["crit"], g["strong"]
    if g["hit"] != "충분":
        out.insert(0, ["명중", x["hit"], g["hit"]])
    return {"c": out, "tips": j["tips"]}


def show(r):
    """화면에 보낼 결과: 던전 이름 + 끝난 판이면 내 명·치·강"""
    return r and {**r, **label(r), "mine": None if r.get("live") else mine(next((x for x in r["rows"] if x["me"]), None), 0 if r.get("dum") else r["sec"])}      # 허수아비는 등급 없이 숫자만 (기준이 보스전이라)


def _when(s):
    return time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S"))


def _old(r):
    """명,치,강 기록(deal_check) → 딜미터기 결과 모양 (나 한 줄, 딜은 내가 준 만큼만)"""
    return {"time": r["time"], "sec": r["duration"], "end": "처치" if r.get("kill") else "끝", "bad": 0, "dg": r.get("dg"), "mob": r.get("mob"), "solo": True,
            "rows": [{"name": r.get("char") or "", "job": r.get("cls") or "", "me": True, "dmg": r["total"], "dps": r["dps"], "pct": None, "sk": [], "n": r["rated"],
                      **{k: r.get(k + "_rate") for k in ("hit", "crit", "strong", "back", "front")}}]}


_hist = {}


def _all(sec=None):
    """기록 전부 [(번호·요약, 내 줄, 시작, 끝)]. 한 번 읽은 파일은 기억해 둠. sec = 이 시간만 읽고 나머지는 다음에 (몇천 판이면 처음 읽는 데 몇 초 걸림)
    → (목록, 다 읽었는지). 최근 것부터 읽음"""
    out, seen, end, full = [], set(), time.time() + (sec or 9e9), True
    for d, pre, fix in ((OUT, "", lambda r: r), (DC.OUT, "d", _old)):
        for p in sorted(d.glob("*.json"), reverse=True):
            k = pre + p.stem
            seen.add(k)
            if k not in _hist:
                if time.time() > end:
                    full = False
                    continue
                try:
                    r = fix(json.loads(p.read_text(encoding="utf-8")))
                    t = _when(r["time"])                  # 딜미터기 = 시작 시각, 명,치,강 = 끝 시각
                    a, b = (t - r["sec"], t) if pre else (t, t + r["sec"])
                    i = next((i for i, x in enumerate(r["rows"]) if x["me"]), None)
                    me = r["rows"][i] if i is not None else {}
                    _hist[k] = ({"id": k, "time": r["time"], "sec": r["sec"], "end": r["end"], "bad": r["bad"], "dg": r["dg"], "mob": r["mob"], "dum": r.get("dum", False), "char": me.get("name", ""),
                                 "rank": 0 if r.get("solo") or i is None else i + 1, "alone": len(r["rows"]) == 1 and not r.get("solo"), "dps": me.get("dps", 0)},
                                {k: v for k, v in me.items() if k != "sk"}, a, b)
                except Exception:
                    _hist[k] = None
            h = _hist.get(k)
            if h:
                out.append(h)
    for k in [k for k in list(_hist) if k not in seen]:
        _hist.pop(k, None)
    return out, full


def _split(L):
    """(딜미터기 기록, 딜미터기에 없는 명,치,강 기록, 같은 판이라 숨기는 명,치,강 기록 [(기록, 딜미터기 번호)])"""
    new = sorted((h for h in L if h[0]["id"][0] != "d"), key=lambda h: h[2])
    st, old, dup = [h[2] for h in new], [], []
    for h in L:
        if h[0]["id"][0] == "d":
            i = bisect.bisect_left(st, h[3]) - 1        # 딜미터기 판끼리는 안 겹침 → 바로 앞에 시작한 두 판만 보면 됨
            m = next((x for x in new[max(0, i - 1):i + 1] if x[3] > h[2]), None)
            dup.append((h, m[0]["id"])) if m else old.append(h)
    return new, old, dup


def history(n=20):
    """(지난 판 목록 (최근 것 먼저), {캐릭터: 모두 몇 판}, 아직 다 못 읽었으면 빈 것). 목록은 캐릭터마다 n개까지, 짧은 판은 따로 셈 (긴 판을 밀어내지 않게)"""
    out, cnt, tot = [], {}, {}
    try:
        L, full = _all(0.3)
        new, old, _ = _split(L)
        for h, me, _, _ in sorted(new + old, key=lambda h: -h[2]):
            k = h["char"], h["sec"] < SHORT
            tot[k[0]] = tot.get(k[0], 0) + 1
            cnt[k] = cnt.get(k, 0) + 1
            if cnt[k] <= n:
                out.append({**h, **label(h), "short": k[1], "mine": mine(me, 0 if h["dum"] else h["sec"])})
    except Exception:
        log_error("dps_meter.history")
    return out, tot if full else {}


def _unlink(i):
    ((DC.OUT if i[0] == "d" else OUT) / f"{i.lstrip('d')}.json").unlink(missing_ok=True)
    _hist.pop(i, None)


def prune(char):
    """(설명 생략)"""
    L = sorted((h for h in _all()[0] if h[0]["id"][0] != "d" and h[0]["char"] == char), key=lambda h: -h[2])
    for h in L[KEEP:]:
        _unlink(h[0]["id"])


def delete(i=None, char=None):
    """기록 지우기: 한 판(i) 또는 한 캐릭터 전부(char). 같은 판의 숨은 명,치,강 기록도 같이 (안 그러면 지운 판이 다시 나옴) → 지운 번호들"""
    new, old, dup = _split(_all()[0])
    ids = {h[0]["id"] for h in new + old if (h[0]["id"] == i if i else h[0]["char"] == char)}
    ids |= {h[0]["id"] for h, m in dup if m in ids}
    for k in ids:
        _unlink(k)
    return ids


def load(i):
    try:
        i = str(i)
        if i.lstrip("d").replace("_", "").isdigit():
            r = json.loads(((DC.OUT if i[0] == "d" else OUT) / f"{i.lstrip('d')}.json").read_text(encoding="utf-8"))
            return _old(r) if i[0] == "d" else r
    except Exception:
        log_error("dps_meter.load")
    return None


def latest():
    fs = sorted(OUT.glob("*.json")) if OUT.is_dir() else []
    return load(fs[-1].stem) if fs else None

"""히든큐브 열쇠 개수 (캐릭터별) — 게임 패킷 읽기만, 게임 입력 없음.
- 0x5611 접속 인벤토리 / 0x561B 아이템 변화: 기록 [uid 7][00][u32 번호][u64 수량][u8 칸]
- 0x5611 은 접속 때 0x3633(이름)보다 6초쯤 먼저 와서 잠깐 들고 있다가 이름이 오면 붙임.
저장: 데이터\\데바가이드\\cube_keys.json {"chars": {이름: {"bag","wh","ts"}}, "acct": 서버 창고 개수}"""
import threading
import time

import paths
from paths import load_json, log_error, save_json

KEY = 630900003
OPS = (0x3633, 0x5611, 0x561B)
FILE = paths.DATA / "데바가이드" / "cube_keys.json"
PEND = 30
LATE = 12                         # 0x5611 뒤 이 초 안에 0x3633 이 안 오면 게임 중 갱신 (접속 땐 6초 뒤 옴, 12-18 녹화)


def key_records(body):
    """본문 안 열쇠 기록 → [(uid, 수량, 칸)]"""
    out, pat = [], KEY.to_bytes(4, "little")
    i = body.find(pat)
    while i >= 8:
        if body[i - 1] == 0 and i + 13 <= len(body):
            cnt = int.from_bytes(body[i + 4:i + 12], "little")
            cont = body[i + 12]
            if cnt < 10 ** 6 and cont in (1, 2, 15):
                out.append((body[i - 8:i - 1].hex(), cnt, cont))
        i = body.find(pat, i + 1)
    return out


class CubeKeys:
    def __init__(self):
        self.lock = threading.Lock()
        self.cur = None
        self.stacks = {}                  # {uid: (수량, 칸)} 지금 캐릭터
        self.pend = None                  # (시각, 0x5611 열쇠 기록) 이름 오기 전
        self.data, self.bad = {"chars": {}}, True  # bad = 저장된 것을 못 읽음 → 다시 읽힐 때까지 덮어쓰지 않음
        self._load()

    def _load(self):
        try:
            d = load_json(FILE, {})
        except OSError:
            log_error("cube_keys.load")
            return
        self.data = {**d, **self.data, "chars": {**d.get("chars", {}), **self.data["chars"]}}
        self.bad = False

    def start(self):
        try:
            import cp_watch as cw
            import packet_hub
            from char_watch import CharWatch
        except Exception:
            log_error("cube_keys import")
            return
        packet_hub.hub().subscribe(OPS, lambda op, body: self.on_op(op, body, cw, CharWatch._name), "cube_keys")

    def reset(self):
        """기능을 끔 → 지금 캐릭터를 잊음 (다음 접속 때 다시 읽음)"""
        with self.lock:
            self.cur, self.stacks, self.pend = None, {}, None

    def on_op(self, op, body, cw, name_of):
        now = time.time()
        if op == 0x3633:
            name = name_of(body, cw)
            if not name:
                return
            with self.lock:
                self.cur = name
                if self.pend and now - self.pend[0] < PEND:
                    self.stacks = {u: (n, c) for u, n, c in self.pend[1]}
                    self.pend = None
                    self._save()
                else:
                    self.stacks = {}
            return
        recs = key_records(body)
        with self.lock:
            if op == 0x5611:
                if len(body) < 200:
                    return
                self.pend = (now, recs)          # 열쇠 없으면 빈 목록 = 0개
                threading.Timer(LATE, self._late, args=(self.pend,)).start()
                return
            if not recs:
                return
            for u, n, c in recs:                 # 0x561B: 그 묶음의 새 수량·칸
                if n:
                    self.stacks[u] = (n, c)
                else:
                    self.stacks.pop(u, None)
            if self.cur:
                self._save()

    def _late(self, pend):
        """게임 중에 온 0x5611 (뒤에 접속 0x3633 이 없음) → 지금 캐릭터 것으로"""
        with self.lock:
            if self.pend is pend and self.cur:
                self.stacks = {u: (n, c) for u, n, c in pend[1]}
                self.pend = None
                self._save()

    def _save(self):
        bag = sum(n for n, c in self.stacks.values() if c == 1)
        wh = sum(n for n, c in self.stacks.values() if c == 15)
        acct = [n for n, c in self.stacks.values() if c == 2]
        self.data["chars"][self.cur] = {"bag": bag, "wh": wh, "ts": time.strftime("%m-%d %H:%M")}
        self.data["acct"] = sum(acct)
        if self.bad:
            self._load()
            if self.bad:
                return
        try:
            save_json(FILE, self.data, indent=1)
        except Exception:
            log_error("cube_keys.save")

    def snapshot(self):
        with self.lock:
            chars = [{"name": k, **v, "total": v["bag"] + v["wh"], "now": k == self.cur}
                     for k, v in self.data["chars"].items()]
            chars.sort(key=lambda c: (not c["now"], -c["total"], c["name"]))
            return {"chars": chars, "acct": self.data.get("acct")}

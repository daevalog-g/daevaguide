"""방장툴 — 지금 파티·포스 명단 (번호·이름·직업) 읽기. 읽기만, 게임 입력 없음.
0x9702 = 파티 정보. 한 사람 = [포스 번호 1~10][u32 캐릭터 번호][00 00][u16 서버][길이][UTF-8 이름][u32 직업][u32 레벨]…
  (12-21 확인: 성역 녹화 10개에서 1~5 = 1파티, 6~10 = 2파티. 빠진 사람은 번호가 비고, 자리를 바꾸면 번호도 바뀜)
0x971E = 나간 사람 [u32 캐릭터 번호][00 00][u16 서버] (파티에서 확인. 포스 모집 중엔 0x9702 만 다시 옴). 전체 명단 0x9702 가 오면 그게 정답
마지막 명단은 파일에 저장 → 프로그램을 껐다 켜도 3시간까지는 그대로 보임 (게임이 다시 보내 주기 전까지)
"""
import json
import threading
import time

from paths import DATA, log_error, save_json

OP, JOIN, LEAVE = 0x9702, 0x970B, 0x971E
FILE = DATA / "데바가이드" / "party.json"
KEEP = 3 * 3600
JOBS = {1: "검성", 2: "수호성", 3: "궁성", 4: "살성", 5: "정령성", 6: "마도성", 7: "치유성", 8: "호법성", 11: "권성"}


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
                    out.append({"no": last, "name": name, "job": JOBS.get((job - 1) // 4, ""), "id": b[i + 1:i + 9].hex()})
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


class PartyWatch:
    def __init__(self):
        self.lock = threading.Lock()
        self.list, self.ts, self.rev = [], 0, 0
        try:
            d = json.loads(FILE.read_text(encoding="utf-8"))
            if time.time() - d["ts"] < KEEP:
                self.list, self.ts, self.rev = d["list"], d["ts"], 1
        except FileNotFoundError:
            pass
        except Exception:
            log_error("party_watch.load")

    def start(self):
        from packet_hub import hub
        hub().subscribe((OP, JOIN, LEAVE), self.on_op, "party_watch")

    def on_op(self, op, body):
        b = bytes(body)
        got = parse(b) if op != LEAVE else []
        if not got and op != LEAVE:
            return
        with self.lock:
            if op == JOIN:                         # 그 자리·같은 사람을 바꿔 넣음
                new = got[0]
                got = sorted([p for p in self.list if p["no"] != new["no"] and p["name"] != new["name"]] + [new], key=lambda p: p["no"])
            elif op == LEAVE:
                got = [p for p in self.list if p.get("id") != b[:8].hex()]
                if len(got) == len(self.list):
                    return
            self.ts = time.time()
            if got == self.list:
                return
            self.list = got
            self.rev += 1
            try:
                save_json(FILE, {"ts": self.ts, "list": got}, indent=1)
            except Exception:
                log_error("party_watch.save")

    def snapshot(self):
        with self.lock:
            return {"list": self.list, "rev": self.rev, "at": time.strftime("%H:%M", time.localtime(self.ts)) if self.ts else ""}

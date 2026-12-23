"""한국어 인증 — 문제를 풀면 내 캐릭터에 표시가 붙고, 파티원이 인증했는지도 보여 줌. 읽기만, 게임 입력 없음.
- 문제 내기·채점·시간·하루 제한은 모두 서버(홈페이지)가 함. 정답은 프로그램에 없음
- 서버로 보내는 것 = 내 캐릭터와 지금 파티원의 서버 번호·이름. 처음에 안내를 보고 시작한 뒤에만 보냄 (cfg "kr_agree")
- 내 캐릭터 = 게임이 보낸 접속(0x3633)만 믿음. 서버 번호 = 이름 바로 뒤 u16 (녹화: 파티 명단 0x9702 의 서버 번호와 같음)
- 열쇠(korean_key.json) = 하루 9명을 세려고 이 PC 에 만든 번호. 세팅 공유 열쇠와 따로 둠 → 랜덤 이름으로 올린 세팅과 이어지지 않음
- PC 번호 = 메인보드 번호 + 윈도우 번호를 알아볼 수 없게 바꾼 것 → 열쇠를 지우거나 다른 PC 로 옮겨도 하루 제한·신고를 피하지 못함
- 서버가 멈추면 표시만 안 보임 (파티원 명단은 그대로)
"""
import ctypes
import hashlib
import secrets
import threading
import time
import winreg
from email.utils import parsedate_to_datetime

import web_share as WS
from hit_parse import rv
from paths import DATA, load_json, log_error, save_json

try:                                               # 설치판에만 있음
    from dg_ext import korean_headers
except ImportError:
    korean_headers = None

LOGIN = 0x3633
KEY_FILE = DATA / "데바가이드" / "korean_key.json"
AGAIN, IDLE, ALONE = 180, 900, 1800                # 다시 물어보는 초: 인증 안 한 파티원이 있을 때(물어볼 때마다 두 배, IDLE 까지) / 모두 인증 / 혼자
site = None                                        # None = 홈페이지


def server_of(p):
    """파티 명단 한 사람 → 서버 번호 (직접 적은 이름은 모름)"""
    try:
        return int.from_bytes(bytes.fromhex(p.get("id") or "")[6:8], "little") or None
    except ValueError:
        return None


def pc_id():
    """이 PC 의 번호 (sha-256). 진짜 번호는 PC 밖으로 안 나감"""
    a = b = ""
    try:
        k32, sig = ctypes.windll.kernel32, int.from_bytes(b"RSMB", "big")
        n = k32.GetSystemFirmwareTable(sig, 0, None, 0)
        buf = ctypes.create_string_buffer(n)
        k32.GetSystemFirmwareTable(sig, 0, buf, n)
        t, i = buf.raw[8:n], 0
        while i + 4 <= len(t):                     # SMBIOS 표: 1번 = 시스템, 8번째부터 16바이트가 UUID
            if t[i] == 1 and t[i + 1] >= 24:
                a = t[i + 8:i + 24].hex()
                break
            e = t.find(b"\0\0", i + t[i + 1])
            if e < 0:
                break
            i = e + 2
    except Exception:
        log_error("korean.pc_id")
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            b = str(winreg.QueryValueEx(k, "MachineGuid")[0])
    except OSError:
        pass
    return hashlib.sha256(f"daevaguide-korean|{a}|{b}".encode()).hexdigest()


class Korean:
    def __init__(self, cfg, party, my_name, fresh=lambda: True):
        self.cfg, self.party, self.my_name, self.fresh = cfg, party, my_name, fresh      # fresh() = 게임 패킷이 오는 중
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.login = None                          # (서버, 이름) 이번 접속
        self.me, self.mine, self.full = {}, 0, False      # 서버가 알려 준 내 상태, 내 캐릭터 인증이 끝나는 때, 9명을 다 씀
        self.marks = {}                            # {(서버, 이름): 인증이 끝나는 때, 0 = 안 함}
        self.sent = set()                          # 오늘 내가 신고한 캐릭터
        self.err, self.asked, self.next, self.wait, self.gap = "", None, 0, 0, AGAIN
        self.pc = None
        self.skew = 0                              # 서버 시계 − 이 PC 시계
        self.on_change = None
        self.running = False

    def start(self):
        from packet_hub import hub
        hub().subscribe((LOGIN,), self.on_op, "korean")
        self.running = True
        threading.Thread(target=self._loop, daemon=True, name="korean").start()

    def on(self):
        return bool(self.cfg.get("korean_on", True) and self.cfg.get("kr_agree"))

    def on_op(self, op, body):
        try:
            _, i = rv(body, 0)
            n, i = rv(body, i + 5)
            name, srv = bytes(body[i:i + n]).decode("utf-8"), int.from_bytes(body[i + n:i + n + 2], "little")
        except (IndexError, UnicodeDecodeError):
            return
        if name.isalnum() and 1000 <= srv < 3000:
            self.login = (srv, name)
            self.wake.set()

    def who(self):
        """내 캐릭터 (서버, 이름). 게임이 보낸 접속만 믿음 (저장된 파일이나 파티 명단으로 짐작하면 남의 이름도 인증할 수 있음)
        게임 중에 켰으면 다음에 접속하거나 던전에 들어갈 때 알게 됨"""
        return self.login

    # ---- 서버와 주고받기 ----
    def _key(self):
        with self.lock:
            k = load_json(KEY_FILE, {}).get("key")
            if not k:
                k = secrets.token_hex(32)
                save_json(KEY_FILE, {"설명": "한국어 인증에서 이 PC를 구별하는 번호예요. 남에게 주지 마세요.", "key": k})
            return k

    def call(self, path, body):
        key, path = self._key(), "/api/k/" + path
        self.pc = self.pc or pc_id()

        def head(data):
            return korean_headers(path, key, self.pc, data, self.now()) if korean_headers else {"X-Key": key}
        try:
            return WS._call(path, body, site=site, head=head)
        except WS.SiteError as e:
            if e.status != 425 or not e.date:
                raise
            self.skew = parsedate_to_datetime(e.date).timestamp() - time.time()      # 이 PC 시계가 틀림 → 서버 시계에 맞춰 한 번 더
            return WS._call(path, body, site=site, head=head)

    def _take(self, me):
        self.me = me or self.me
        self.next = 0
        self.wake.set()

    def now(self):
        return time.time() + self.skew

    def sync(self):
        """내 캐릭터 인증 + 파티원이 인증했는지"""
        me = self.who()
        ps = list(dict.fromkeys((s, p["name"]) for p in self.party.real() if (s := server_of(p))))[:10]
        ps = [p for p in ps if p != me]
        t = time.time()                            # 이미 인증한 사람도 신고로 풀릴 수 있어서 가끔 같이 물어봄
        new = not self.asked or me != self.asked[0] or any(p not in self.asked[1] for p in ps)
        if not new and t < self.next:                # 나간 사람만 있으면 다시 안 물어봄
            return
        r = self.call("sync", {"me": me and {"s": me[0], "n": me[1]}, "list": [{"s": s, "n": n} for s, n in ps]})
        self.skew = r["now"] - time.time()
        self.asked, self.me, self.mine, self.full = (me, ps), r["me"], r["mine"], r["full"]
        self.marks = dict(zip(ps, r["list"]))
        need = [p for p in ps if self.marks[p] <= self.now()]
        self.gap = AGAIN if new else min(self.gap * 2, IDLE)
        self.next = t + (min(self.gap, IDLE) if need else IDLE if ps else ALONE)
        if self.me.get("ok"):
            self.next = min(self.next, t + max(5, self.me["until"] - self.now() + 2))      # 인증이 끝나는 순간에 바로

    def _loop(self):
        while self.running:
            self.wake.wait(2)
            self.wake.clear()
            if not self.on() or time.time() < self.wait:
                continue
            if self.asked and not self.fresh() and self.next:      # 게임이 꺼져 있으면 안 물어봄
                continue
            was = self.view()
            try:
                self.sync()
                self.err = ""
            except WS.SiteError as e:
                self._fail(str(e))
            except Exception:
                log_error("korean.sync")
                self._fail("잠시 문제가 생겼어요")
            if self.on_change and self.view() != was:
                self.on_change()

    def _fail(self, msg):
        self.fails = getattr(self, "fails", 0) + 1 if self.err else 1
        self.err, self.wait = msg, time.time() + min(300, 15 * 2 ** (self.fails - 1))

    def off(self):
        """기능을 끔 → 다시 켜면 새로 물어봄"""
        self.asked, self.next, self.marks, self.err, self.wait = None, 0, {}, "", 0

    # ---- 화면에서 부름 ----
    def agree(self):
        self.cfg["kr_agree"] = True
        self.off()
        self.wake.set()

    def retry(self):
        self.wait = self.next = 0
        self.wake.set()

    def quiz(self, step, d=None):
        """문제 풀기: start → q(문제 받기) → a(답) …, bad(끝난 뒤 이상한 문제 신고, i = 몇 번째) → 서버가 준 것 또는 {"error"}"""
        if step not in ("start", "q", "a", "bad") or not self.on():
            return {"error": "처음부터 다시 해 주세요"}
        try:
            r = self.call(step, {k: d[k] for k in ("try", "pick", "i") if k in (d or {})})
            if r.get("me"):
                self._take(r["me"])
            return r
        except WS.SiteError as e:
            return {"error": str(e)}
        except Exception:
            log_error("korean.quiz")
            return {"error": "잠시 문제가 생겼어요. 조금 뒤에 다시 해 주세요"}

    def report(self, name):
        """말이 안 통해요: 지금 같은 파티에 있는, 인증한 사람에게만"""
        p = next((p for p in self.party.real() if p["name"] == name), None)
        s = p and server_of(p)
        if not s or not self.marks.get((s, name)):
            return {"error": "지금 파티에 있는 인증한 사람에게만 할 수 있어요"}
        try:
            self.call("report", {"s": s, "n": name})
            self.sent.add((int((self.now() + 4 * 3600) // 86400), s, name))      # 하루 = 새벽 5시부터
            self.retry()
            return {"ok": True}
        except WS.SiteError as e:
            return {"error": str(e)}

    def view(self):
        ok = bool(self.me.get("ok") and self.me["until"] > self.now())
        locked = self.me.get("locked") or 0
        return {"agree": bool(self.cfg.get("kr_agree")), "known": bool(self.me), "err": self.err, "ok": ok, "until": self.me.get("until", 0),
                "locked": locked if locked > self.now() else 0, "off": bool(self.me.get("off")), "used": self.me.get("used", 0), "chars": self.me.get("chars", 9),
                "qn": self.me.get("qn", 5), "miss": self.me.get("miss", 0), "left": self.me.get("left", 0), "tries": self.me.get("tries", 0), "next": self.me.get("next", 0), "old": bool(self.me.get("old")), "sec": self.me.get("sec", 5), "daily": self.me.get("daily", True), "me": self.who(), "mine": self.mine > self.now(), "full": self.full}

    def mark(self, items, me):
        """명단에 표시를 붙임: cert = 인증함, sent = 오늘 내가 신고함"""
        w, day = self.who(), int((self.now() + 4 * 3600) // 86400)
        out = []
        for p in items:
            k = (server_of(p), p["name"])
            mine = p["name"] == me and (not w or w == k)
            out.append({**p, "mine": mine, "cert": self.on() and (self.mine if mine and w else self.marks.get(k, 0)) > self.now(), "sent": (day, *k) in self.sent})
        return out

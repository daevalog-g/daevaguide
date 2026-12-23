"""게임 위 창 숨기기 단축키 (12-30). 윈도우에 단축키를 등록해 두고 눌렸는지만 받음 — 키를 엿보거나 게임에 키를 보내지 않음"""
import ctypes
import re
import threading
import time
from ctypes import wintypes

from paths import log_error

MODS = {"Ctrl": 2, "Alt": 1, "Shift": 4}


def parse(text):
    """'Ctrl+Alt+H' → (조합키, 가상 키). 글자·숫자는 Ctrl 이나 Alt 와 같이만, F1~F12 는 혼자도 됨. 못 쓰는 것은 None"""
    p = str(text or "").split("+")
    mod = 0
    for m in p[:-1]:
        if m not in MODS:
            return None
        mod |= MODS[m]
    k = p[-1]
    if re.fullmatch(r"F([1-9]|1[0-2])", k):
        return mod, 0x6F + int(k[1:])
    return (mod, ord(k)) if re.fullmatch(r"[A-Z0-9]", k) and mod & 3 else None


class HotKey:
    def __init__(self, fn, want):
        self.fn, self.want = fn, want              # want() = 지금 등록해 둘 단축키 글 (없으면 "")
        self.ok = True                             # False = 다른 프로그램이 이미 쓰는 단축키
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        u, msg, cur, retry = ctypes.WinDLL("user32"), wintypes.MSG(), "", 0
        while True:
            try:
                w = self.want() or ""
                if w != cur or (not self.ok and time.time() > retry):
                    if cur and self.ok:
                        u.UnregisterHotKey(None, 1)
                    k, cur = parse(w), w
                    self.ok = not k or bool(u.RegisterHotKey(None, 1, k[0] | 0x4000, k[1]))      # 0x4000 = 꾹 눌러도 한 번
                    retry = time.time() + 5
                while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == 0x0312:
                        self.fn()
            except Exception:
                log_error("hotkey")
                time.sleep(2)
            time.sleep(0.05)

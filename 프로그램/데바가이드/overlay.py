"""데바가이드 — 게임 위에 떠 있는 히든큐브 아이콘 (클릭 통과).
메인 창(pywebview)이 주 스레드를 쓰므로, 이 아이콘은 자기 스레드에서 tkinter 를 돌림.
다른 스레드는 메서드(set_state·set_size·show·set_moving)만 부르고, 실제 그리기는 이 스레드가 함.
게임에 입력을 보내지 않음 — 화면에 그림만 그림."""
import ctypes
import math
import queue
import threading
from ctypes import wintypes

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HALF = 90                             # icon_pos = 가운데에서 왼쪽 위로 90 (옛 180칸 창 때 저장값 그대로 씀)
# 상태: (크기 배율, 테두리 색, 선물 선 색, 차오른 정도, 빛 세기)
LOOK = {"idle": (0.8, "#9aa3b2", "#c9b98a", 0.0, 0.0), "near": (1.0, "#ffb347", "#ffe3a0", 0.5, 0.45),
        "alert": (1.25, "#ff4d4d", "#fff0b8", 1.0, 0.9), "alert_big": (1.4, "#b77dff", "#fff0b8", 1.0, 1.0)}
STEPS = 6                             # 빛 깜빡임 단계
SS = 3                                # 3배로 그려 줄임 (부드러운 가장자리)


def _font(px):
    for f in ("malgunbd.ttf", "malgun.ttf"):
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    return ImageFont.load_default()


def _bez(*p):
    out = []
    for i in range(13):
        t = i / 12; u = 1 - t
        out.append(tuple(u**3 * a + 3 * u*u*t * b + 3 * u*t*t * c + t**3 * d for a, b, c, d in zip(*p)))
    return out


def badge(state, size, arrow=0, label="", pulse=0.0, moving=False):
    """(설명 생략)"""
    mul, ring, line, fill, glow = LOOK.get(state, LOOK["idle"])
    k = size * mul / 50                                   # 1 단위 = k 픽셀 (배지 반지름 50 단위)
    ak = max(k, 0.55)                                     # 화살표·글자는 작은 크기에서도 읽히게
    fpx = round(max(12, 13.5 * k)); ph = fpx * 1.75
    text = ("대형! " + label).strip() if state == "alert_big" else label
    if moving: text = "끌어서 이동"
    py = 50 * k + 4 + ph / 2 + 4 * k
    half = math.ceil(max(96 * k, 50 * k + 40 * ak, py + ph / 2 + 3, 60))
    n = half * 2 * SS; c = half * SS; u = k * SS
    P = lambda x, y: (c + x * u, c + y * u)
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if moving:
        d.rectangle((0, 0, n, n), fill=(77, 163, 255, 46), outline="#4da3ff", width=2 * SS)
    if glow:
        r = round((80 + 14 * pulse) * u)
        m = Image.radial_gradient("L").resize((2 * r, 2 * r)).point(lambda v: round(max(0, 1 - v / 181) ** 1.3 * 255 * glow * (0.65 + 0.35 * pulse)))
        g = Image.new("RGBA", img.size, ring); a = Image.new("L", img.size, 0); a.paste(m, (c - r, c - r)); g.putalpha(a)
        img.alpha_composite(g)
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).ellipse((*P(-51, -47), *P(51, 55)), fill=150)
    sh = sh.filter(ImageFilter.GaussianBlur(4 * u)); black = Image.new("RGBA", img.size, "#000000"); black.putalpha(sh)
    img.alpha_composite(black)
    r = round(50 * u)                                     # 어두운 유리 (왼쪽 위가 밝음)
    m = Image.radial_gradient("L").resize((4 * r, 4 * r)).crop((round(1.2 * r), round(1.35 * r), round(1.2 * r) + 2 * r, round(1.35 * r) + 2 * r))
    disc = Image.composite(Image.new("RGB", m.size, "#0d1017"), Image.new("RGB", m.size, "#363f50"), m.point(lambda v: min(255, v * 2)))
    dm = Image.new("L", m.size, 0); ImageDraw.Draw(dm).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
    img.paste(disc, (c - r, c - r), dm)
    d = ImageDraw.Draw(img)
    box = (*P(-52.5, -52.5), *P(52.5, 52.5)); w = round(5 * u)
    d.ellipse(box, outline="#3a4252", width=w)
    if fill >= 1:
        d.ellipse(box, outline=ring, width=w)
    elif fill:
        d.arc(box, -90, -90 + 360 * fill, fill=ring, width=w)
        for t in (-90, -90 + 360 * fill):
            x, y = 50 * math.cos(math.radians(t)), 50 * math.sin(math.radians(t))
            d.ellipse((*P(x - 2.5, y - 2.5), *P(x + 2.5, y + 2.5)), fill=ring)

    def stroke(pts, width, color, s=u, ox=0.0):
        q = [(c + ox + x * s, c + y * s) for x, y in pts]
        d.line(q, fill=color, width=max(1, round(width * s)), joint="curve")
        e = width * s / 2
        for x, y in (q[0], q[-1]):
            d.ellipse((x - e, y - e, x + e, y + e), fill=color)
    lw = 4.6 * u
    for bx in ((-22, -1, 22, 25), (-27, -13, 27, -1)):    # 상자·뚜껑
        d.rounded_rectangle((*P(bx[0] - 2.3, bx[1] - 2.3), *P(bx[2] + 2.3, bx[3] + 2.3)), 4 * u, outline=line, width=round(lw))
    stroke([(0, -13), (0, 25)], 4.6, line)
    for q in (-1, 1):                                     # 리본 고리
        stroke(_bez((0, -13), (q * 6, -29), (q * 22, -30), (q * 21, -21)) + _bez((q * 21, -21), (q * 20, -14), (q * 8, -13), (0, -13))[1:], 4.6, line)
    if arrow:
        q = 1 if arrow > 0 else -1; s = ak * SS
        for w_, col in ((9, (0, 0, 0, 170)), (5, "#ffffff" if abs(arrow) > 1 else "#ffd9a0")):
            for i in range(abs(arrow)):
                x = 10 + i * 11
                stroke([(q * x, -12), (q * (x + 11), 0), (q * x, 12)], w_, col, s, q * 52 * u)
    if text:
        f = _font(fpx * SS); tw = d.textlength(text, font=f); y = c + py * SS; hw = tw / 2 + fpx * 0.8 * SS; hh = ph / 2 * SS
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).rounded_rectangle((c - hw, y - hh, c + hw, y + hh), hh, fill=(13, 16, 23, 225), outline="#4da3ff" if moving else ring, width=round(1.5 * SS))
        img.alpha_composite(lay)
        ImageDraw.Draw(img).text((c, y), text, font=f, fill="#ffffff", anchor="mm")
    return img.resize((half * 2, half * 2), Image.BOX)


class _Blend(ctypes.Structure):
    _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_byte)]


class _Bmi(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("w", wintypes.LONG), ("h", wintypes.LONG), ("planes", wintypes.WORD), ("bits", wintypes.WORD),
                ("comp", wintypes.DWORD), ("img", wintypes.DWORD), ("xp", wintypes.LONG), ("yp", wintypes.LONG), ("used", wintypes.DWORD), ("imp", wintypes.DWORD)]


_u, _g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
H = wintypes.HANDLE
_u.GetDC.restype = _g.CreateCompatibleDC.restype = _g.CreateDIBSection.restype = _g.SelectObject.restype = H
_u.GetDC.argtypes = _g.CreateCompatibleDC.argtypes = _g.DeleteDC.argtypes = _g.DeleteObject.argtypes = [H]
_u.ReleaseDC.argtypes = _g.SelectObject.argtypes = [H, H]
_g.CreateDIBSection.argtypes = [H, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, H, wintypes.DWORD]
_u.UpdateLayeredWindow.argtypes = [H, H, ctypes.c_void_p, ctypes.c_void_p, H, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def paint(hwnd, img, x, y):
    """반투명 그림을 창에 그대로 올림 (화면에 그리기만, 입력 없음). 성공하면 True"""
    w, h = img.size
    raw = img.convert("RGBa").tobytes("raw", "BGRa")      # 미리 곱한 알파
    sdc = _u.GetDC(None); dc = _g.CreateCompatibleDC(sdc); bits = ctypes.c_void_p()
    bmi = _Bmi(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bmp = _g.CreateDIBSection(dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    try:
        if not bmp: return False
        ctypes.memmove(bits, raw, len(raw))
        old = _g.SelectObject(dc, bmp)
        ok = _u.UpdateLayeredWindow(hwnd, sdc, ctypes.byref(wintypes.POINT(x, y)), ctypes.byref(wintypes.SIZE(w, h)), dc,
                                    ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(_Blend(0, 0, 255, 1)), 2)
        _g.SelectObject(dc, old)
        return bool(ok)
    finally:
        if bmp: _g.DeleteObject(bmp)
        _g.DeleteDC(dc); _u.ReleaseDC(None, sdc)


class CubeOverlay(threading.Thread):
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg = cfg                     # icon_pos·icon_size·show_icon 를 읽고, 옮기면 icon_pos 를 씀
        self.cmd = queue.Queue()
        self.state, self.pan, self.dist_label = "idle", 0.0, ""
        self.moving = False
        self.shown = cfg.get("show_icon", True)
        self.failed = False

    # --- 다른 스레드에서 부르는 것 ---
    def set_state(self, state, pan, dist):
        self.state, self.pan, self.dist_label = state, float(pan), dist or ""

    def set_size(self, n):
        self.cmd.put(("size", int(n)))

    def show(self, on):
        self.cmd.put(("show", bool(on)))

    def set_moving(self, on):
        self.cmd.put(("move", bool(on)))

    def close(self):
        self.cmd.put(("quit", None))

    def call(self, fn):
        """fn(tk 루트 창) 을 이 스레드에서 실행 (데바니온 안내 오버레이가 같은 tk 를 씀)"""
        self.cmd.put(("call", fn))

    # --- 이 스레드 ---
    def run(self):
        import tkinter as tk
        self.tk = tk
        self.win = tk.Tk()
        self.win.title("데바가이드 아이콘")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        x, y = self.cfg.get("icon_pos", [200, 200])
        self.cx, self.cy = x + HALF, y + HALF      # 아이콘 가운데 (화면 좌표)
        self.win.geometry(f"{2 * HALF}x{2 * HALF}+{x}+{y}")
        self.frames, self.fkey, self.drawn = {}, None, None
        self.size = int(self.cfg.get("icon_size", 36))
        self.phase = 0
        self.win.update_idletasks()
        self.clickthrough(True)
        self.win.after(500, lambda: self.clickthrough(not self.moving))
        self.win.bind("<ButtonPress-1>", self._press)
        self.win.bind("<B1-Motion>", self._drag)
        if not self.cfg.get("show_icon", True): self.win.withdraw()
        self.tick()
        self.win.mainloop()

    def hwnd(self):
        return ctypes.windll.user32.GetAncestor(self.win.winfo_id(), 2)

    def clickthrough(self, on):
        try:
            h = self.hwnd(); GWL_EXSTYLE = -20
            st = ctypes.windll.user32.GetWindowLongW(h, GWL_EXSTYLE)
            st |= 0x80000 | 0x80 | 0x08000000          # LAYERED | TOOLWINDOW | NOACTIVATE
            st = (st | 0x20) if on else (st & ~0x20)   # TRANSPARENT = 클릭 통과
            ctypes.windll.user32.SetWindowLongW(h, GWL_EXSTYLE, st)
        except Exception:
            pass

    def _press(self, e):
        self._dx, self._dy = e.x_root - self.cx, e.y_root - self.cy

    def _drag(self, e):
        if not self.moving: return
        self.cx, self.cy = e.x_root - self._dx, e.y_root - self._dy

    def do_cmds(self):
        while True:
            try:
                k, v = self.cmd.get_nowait()
            except queue.Empty:
                return True
            if k == "size": self.size = v
            elif k == "show":
                self.shown = v
                (self.win.deiconify if v else self.win.withdraw)()
                self.drawn = None
            elif k == "move":
                if v: self.win.deiconify()
                self.moving = v
                self.clickthrough(not v)
                if not v: self.cfg["icon_pos"] = [self.cx - HALF, self.cy - HALF]
            elif k == "call":
                try:
                    v(self.win)
                except Exception:
                    from paths import log_error
                    log_error("overlay.call")
            elif k == "quit":
                self.win.destroy(); return False

    def tick(self):
        if not self.do_cmds(): return
        if not self.shown and not self.moving:      # 숨겨 둔 동안은 안 그림 (명령만 받음)
            self.win.after(200, self.tick)
            return
        try:
            self.draw()
        except Exception:
            if not self.failed:                     # 같은 오류를 계속 적지 않게
                self.failed = True
                from paths import log_error
                log_error("overlay.draw")
        if self.phase % 14 == 0: self.win.attributes("-topmost", True)
        self.win.after(70, self.tick)

    def draw(self):
        self.phase = (self.phase + 1) % 10000
        state = self.state if self.state in LOOK else "idle"
        arrow, label, step = 0, "", 0
        if state != "idle":
            label = self.dist_label
            if abs(self.pan) >= 1.5:                # 좌우 화살표
                arrow = (2 if abs(self.pan) >= 4 else 1) * (1 if self.pan > 0 else -1)
        if state in ("alert", "alert_big"):
            step = round((0.5 + 0.5 * math.sin(self.phase * 0.5)) * (STEPS - 1))
        key = (state, self.size, label, self.moving)
        if key != self.fkey: self.frames, self.fkey = {}, key
        img = self.frames.get((arrow, step))
        if img is None:
            img = self.frames[(arrow, step)] = badge(state, self.size, arrow, label, step / (STEPS - 1), self.moving)
        now = (id(img), self.cx, self.cy)
        if now == self.drawn: return                # 그대로면 다시 안 올림
        h = self.hwnd(); w = img.width // 2
        if not paint(h, img, self.cx - w, self.cy - w):
            # 창 속성이 풀렸거나, 창이 "통째 투명도" 방식으로 바뀌면 그림이 안 올라가고 흰 네모만 보임 (12-21)
            # → LAYERED 를 뗐다가 다시 걸면 처음 상태로 돌아옴. 그 뒤 한 번 더
            u = ctypes.windll.user32
            u.SetWindowLongW(h, -20, u.GetWindowLongW(h, -20) & ~0x80000)
            self.clickthrough(not self.moving)
            if not paint(h, img, self.cx - w, self.cy - w): raise OSError("UpdateLayeredWindow 실패")
        self.drawn, self.failed = now, False

    def pos(self):
        return list(self.cfg.get("icon_pos", [200, 200]))

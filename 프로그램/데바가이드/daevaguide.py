"""데바가이드 — 아이온2 도구 모음. 메인 화면에서 기능을 골라서 봄.
기능: 히든큐브 탐색기(동작) · 캐릭터 세팅(동작, 패킷 읽기 char_watch.py) · 데바니온 안내(동작, daevanion_guide.py: 순서대로 찍을 칸 + 하나씩 찍어 보기) · 보스 패턴 알림 · 공대장 (옛 이름 성역 기믹 도우미) (준비 중).
화면은 web\\ (pywebview), 게임 위 아이콘은 overlay.py, 큐브 감지는 cube_alarm.py.
게임에 입력을 보내지 않음 — 소리 듣기·패킷 읽기·화면 표시만."""
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))           # 프로그램\ (paths.py)

import paths  # noqa: E402
from paths import FROZEN, load_json, log_error, save_json  # noqa: E402

DT = paths.DATA / "데바가이드"                      # 설정·기준 소리
LOGS = paths.REC / "데바가이드"                     # 큐브 분석 로그·소리 조각
BUNDLE = Path(getattr(sys, "_MEIPASS", HERE))  # exe 로 만들면 web·기준 소리가 여기 들어감
WEB = BUNDLE / "web"
SET = DT / "settings.json"
DT.mkdir(parents=True, exist_ok=True)

DEFAULTS = {"threshold": 0.85, "beep": False, "log_on": True, "icon_size": 36, "show_icon": True,
            "icon_pos": [200, 200], "win": {"w": 440, "h": 560}, "cube_on": True, "setting_on": True, "daevanion_on": True, "korean_on": True, "sanctum_on": True, "dps_on": True, "dps_ov": True,
            "ptw_on": True, "kr_ov": True, "kr_agree": False, "ptw_pos": {}, "ptw_clear": 0, "dps_fx": True, "ptw_zoom": 100, "ptw_lock": False, "ptw_hk": "Ctrl+Alt+H",
            "tab_order": [], "tab_hidden": [], "tab_back": {}, "soon_hid": []}               # 옵션에서 숨긴 탭 / 숨기기 전 켜짐·꺼짐 (다시 보일 때 되돌림)


_hwnd = {}


def glass(win, title):
    """창 배경이 비치게 (12-29 딜미터기 투명도, transparent=True 로 만든 창에만). 윈폼 바탕을 검정으로 + DWM 투명 = 검정이 투명이 됨.
    이걸 안 하면 크기가 바뀔 때 회색 바탕이 칠해져서 안 비침. 실패하면 그냥 검은 배경 (글자는 보임)"""
    import ctypes
    from System import Action
    from System.Drawing import Color

    class Blur(ctypes.Structure):
        _fields_ = [("flags", ctypes.c_uint), ("on", ctypes.c_int), ("rgn", ctypes.c_void_p), ("max", ctypes.c_int)]

    def black():
        win.native.BackColor = Color.Black
    win.native.Invoke(Action(black))
    h, g = ctypes.c_void_p(my_window(title)), ctypes.WinDLL("gdi32")
    g.CreateRectRgn.restype = ctypes.c_void_p
    rgn = g.CreateRectRgn(0, 0, -1, -1)            # 빈 영역 = 흐림 효과 없이 투명만
    ctypes.WinDLL("dwmapi").DwmEnableBlurBehindWindow(h, ctypes.byref(Blur(3, 1, rgn, 0)))
    g.DeleteObject(ctypes.c_void_p(rgn))
    ctypes.WinDLL("user32").InvalidateRect(h, None, True)


def my_window(title):
    """이 프로그램이 만든 창 찾기 (없으면 0). 제목만으로 찾으면 안 됨 (12-20): 탐색기가 작업 표시줄용으로 같은 제목의 숨은 창
    (TabProxyWindow)을 만들어 두면 FindWindow 가 그걸 먼저 돌려줘서, 위젯 숨기기·크기 맞추기가 엉뚱한 창에 감"""
    import ctypes
    import os
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    u.IsWindow.argtypes = [wintypes.HWND]
    if _hwnd.get(title) and u.IsWindow(_hwnd[title]):
        return _hwnd[title]
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [proc, wintypes.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.InternalGetWindowText.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    found, pid, buf = [], wintypes.DWORD(), ctypes.create_unicode_buffer(200)

    def each(h, _):
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == os.getpid():
            u.InternalGetWindowText(h, buf, 200)
            if buf.value == title:
                found.append(h)
                return False
        return True
    u.EnumWindows(proc(each), 0)
    _hwnd[title] = found[0] if found else 0
    return _hwnd[title]


def on_screen(x, y, w=40, h=28):
    """창 윗줄(끌어서 옮기는 곳)이 켜져 있는 모니터 안에 보이는지. 최소화한 창은 위치가 -32000 이라 여기서 걸러짐 (12-21)"""
    import ctypes
    from ctypes import wintypes
    try:
        f = ctypes.WinDLL("user32").MonitorFromPoint
        f.argtypes, f.restype = [wintypes.POINT, wintypes.DWORD], ctypes.c_void_p
        m = min(50, w // 2)                        # 왼쪽이나 오른쪽 끝에서 50칸 안쪽이 보이면 잡아서 옮길 수 있음
        return any(f(wintypes.POINT(int(x) + dx, int(y) + min(14, h // 2)), 0) for dx in (m, w // 2, w - m))
    except Exception:
        log_error("daevaguide.on_screen")
        return False


def fix_pos(cfg):
    """저장된 창 자리가 화면 밖이면(최소화한 채 껐거나 모니터를 뺐을 때) 버림 → 화면 가운데에 뜸"""
    g = cfg.get("win") or {}
    if g.get("x") is not None and not on_screen(g["x"], g["y"], g.get("w", 440), g.get("h", 560)):
        small = g["x"] <= -30000                   # 최소화한 채 저장됐으면 크기도 진짜 크기가 아님
        cfg["win"] = dict(DEFAULTS["win"]) if small else {"w": g.get("w", 440), "h": g.get("h", 560)}
    for k in ("stw_pos", "dvw_pos", "ptw_pos"):
        p = cfg.get(k) or {}
        if p.get("x") is not None and not on_screen(p["x"], p["y"]):
            cfg[k] = {}
    p = cfg.get("icon_pos")                        # 큐브 아이콘: 저장값 + 90 = 가운데 (overlay.HALF)
    if p and not on_screen(p[0] + 70, p[1] + 76):
        cfg["icon_pos"] = list(DEFAULTS["icon_pos"])
    return cfg


unread = set()                                     # 있는데 못 읽은 파일 → 다시 읽힐 때까지 덮어쓰지 않음


def load_cfg():
    cfg = dict(DEFAULTS)
    try:
        got = load_json(SET, {})
        got.setdefault("kr_ov", got.get("ptw_on", True))      # 파티원 표시가 방장툴에 있던 때 꺼 둔 사람은 그대로 끔
        cfg.update(got)
    except Exception:
        log_error("daevaguide.load_cfg")
        unread.add(SET)
    if FROZEN:
        cfg["log_on"] = False                      # 설치판은 PC 소리 조각·분석 로그를 저장하지 않음
    return fix_pos(cfg)


_mutex = None


def front():
    """메인 창을 앞으로"""
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    title, cls = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200)

    def each(h, _):
        h = wintypes.HWND(h)
        u.InternalGetWindowText(h, title, 200)
        u.GetClassNameW(h, cls, 200)
        if title.value == "데바가이드" and cls.value.startswith("WindowsForms") and u.IsWindowVisible(h):
            if u.IsIconic(h):
                u.ShowWindow(h, 9)                 # SW_RESTORE
            u.SetForegroundWindow(h)
            return False
        return True
    u.EnumWindows(proc(each), 0)


def already_running():
    """두 번 켜기 막기: 이미 켜져 있으면 그 창을 앞으로 꺼내고 True"""
    global _mutex
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wintypes.HANDLE
    _mutex = k.CreateMutexW(None, False, "Local\\daevaguide_running")     # 끌 때까지 쥐고 있음
    if ctypes.get_last_error() != 183:             # ERROR_ALREADY_EXISTS
        return False
    front()
    return True


def npcap_missing():
    """게임 패킷을 읽는 데 필요한 Npcap 이 없는지"""
    import os
    s = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    return not ((s / "Npcap" / "wpcap.dll").exists() or (s / "wpcap.dll").exists())


def main():
    import web_share as WS
    web_code = [next((WS.code_of(a[11:]) for a in sys.argv[1:] if a.lower().startswith("daevaguide:")), None)]   # 홈페이지의 "데바가이드 열기"로 켜짐
    if already_running():
        if web_code[0]:
            WS.forward(web_code[0])
        return
    import webview
    import updater
    from cube_alarm import CubeDetector, THR_MIN, THR_MAX
    from overlay import CubeOverlay

    had_cfg = SET.exists()                       # 처음 설치한 PC 는 설정 파일이 없음 → "바뀐 것" 창 안 띄움
    cfg = load_cfg()
    news = []                                    # 업데이트하고 처음 켜졌을 때 한 번 보여 줄 [버전, 줄들]
    if cfg.get("seen_ver") != updater.VERSION and SET not in unread:
        if had_cfg and updater.CHANGES.get(updater.VERSION):
            news = [updater.VERSION, updater.CHANGES[updater.VERSION]]
        else:
            cfg["seen_ver"] = updater.VERSION        # 보여 줄 게 있으면 "확인"을 누를 때 적음 (news_done) → 못 보고 꺼도 다음에 다시 뜸 (12-30)
    ov = CubeOverlay(cfg)
    ov.start()
    det = CubeDetector([DT, BUNDLE / "data"], LOGS, cfg, on_overlay=ov.set_state)
    if cfg.get("cube_on", True):
        det.start()
    else:
        det.stop(off=True)
        ov.show(False)
    lock = threading.Lock()
    import packet_hub
    FEAT = {"dps": "dps_meter", "cube": "cube_keys", "setting": "char_watch", "daevanion": "daevanion_guide", "korean": "korean", "sanctum": "party_watch"}   # 기능 → 패킷 구독 이름
    TABS = ("dps", "cube", "setting", "daevanion", "boss", "korean", "sanctum")       # 옵션에서 보이기/숨기기를 고르는 탭 (보스는 준비 중이라 켜고 끌 게 없음)
    SOON = ("boss",)                               # 준비 중인 탭 = 처음엔 숨김, 옵션에서 켜면 보임. 기능이 완성되면 여기서 빼면 저절로 다시 보임
    tab_lock = threading.Lock()

    def soon_hide(cfg):
        """준비 중 탭을 한 번만 숨김 (쓰던 사람도). soon_hid = 이미 숨겨 준 탭 → 그 뒤 옵션에서 켠 사람 것은 다시 안 숨김"""
        done = [k for k in cfg["soon_hid"] if k in SOON]
        hid = [k for k in cfg["tab_hidden"] if k in SOON or k not in cfg["soon_hid"]]
        for k in SOON:
            if k not in done:
                done.append(k)
                if k not in hid and any(t not in hid and t != k for t in TABS):      # 그것만 보이게 해 둔 사람은 빈 화면이 되니 그대로
                    hid.append(k)
        cfg["soon_hid"], cfg["tab_hidden"] = done, hid
    soon_hide(cfg)

    def tab_sort(order):
        """저장된 탭 순서 + 거기 없는 탭(나중에 새로 생긴 것)은 뒤에"""
        o = [k for k in dict.fromkeys(order) if k in TABS]
        if o and "dps" not in o:                   # 순서를 바꿔 둔 사람에게도 딜미터기는 맨 앞
            o.insert(0, "dps")
        return o + [k for k in TABS if k not in o]

    def sub_on(k):
        """이 기능의 패킷을 받을지. 파티 명단은 방장툴·한국어 인증·딜미터기가 같이 씀"""
        return bool(cfg.get(k + "_on", True) or k == "sanctum" and (cfg.get("korean_on", True) or cfg.get("dps_on", True)))

    for k, sub in FEAT.items():                    # 꺼 둔 기능은 처음부터 안 읽음
        if not sub_on(k):
            packet_hub.hub().set_on(sub, False)
    if not sub_on("dps"):                          # 명·치·강 기록은 딜미터기와 같이 켜지고 꺼짐
        packet_hub.hub().set_on("deal_check", False)
    import pet_parse
    import share
    import soul_parse as SP
    import char_watch as CW
    cw_watch = CW.CharWatch()
    cw_watch.start()
    import deal_check as DC
    quitting = [False]

    def win_vis(title, on):
        """위젯 보이기/숨기기 (딜분석기·데바니온 찍어 보기) — 게임 창 활성화를 뺏지 않게"""
        import ctypes
        u = ctypes.windll.user32
        h = my_window(title)
        if not h:
            return
        if on:
            u.ShowWindow(h, 4)                                     # SW_SHOWNOACTIVATE
            u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)   # 맨 위, NOSIZE|NOMOVE|NOACTIVATE
        else:
            u.ShowWindow(h, 0)

    def win_keep_hidden(title, want, sec=15):
        """켜질 때 꺼 둔 위젯 숨기기. 뜬 직후 한 번만 숨기면 창이 덜 만들어져 안 먹는 때가 있어서 (12-20 빈 상자로 남음) 잠깐 지켜봄"""
        import ctypes
        u = ctypes.windll.user32

        def run():
            end = time.time() + sec
            while time.time() < end and not quitting[0]:
                h = my_window(title)
                if h and not want() and u.IsWindowVisible(h):
                    u.ShowWindow(h, 0)
                time.sleep(0.1 if time.time() < end - sec + 5 else 0.5)
        threading.Thread(target=run, daemon=True).start()

    def win_fit(title, w, h):
        """위젯 크기 = 내용 크기, NOACTIVATE 로 직접 (pywebview resize() 는 포커스를 뺏음)"""
        import ctypes
        u = ctypes.windll.user32
        hw = my_window(title)
        if hw:
            sc = (u.GetDpiForWindow(hw) or 96) / 96
            u.SetWindowPos(hw, 0, 0, 0, int(int(w) * sc), int(int(h) * sc), 0x0002 | 0x0004 | 0x0010)  # NOMOVE|NOZORDER|NOACTIVATE

    def win_lock(title, on):
        """클릭이 뒤의 게임으로 그대로 지나가게 (12-30 게임 위 창 잠금). 창 속성만 바꿈"""
        import ctypes
        u = ctypes.WinDLL("user32")
        h = my_window(title)
        if not h:
            return
        old = u.GetWindowLongW(ctypes.c_void_p(h), -20)
        new = old | 0x80020 if on else old & ~0x80020      # WS_EX_LAYERED | WS_EX_TRANSPARENT
        if new != old:
            u.SetWindowLongW(ctypes.c_void_p(h), -20, new)
            if on:
                u.SetLayeredWindowAttributes(ctypes.c_void_p(h), 0, 255, 2)

    DVW = "데바니온 찍어 보기"                        # 찍어 보기 위젯 창 제목
    tw = [None]                                     # 찍어 보기 위젯 창
    STW = "세팅 위젯"                                 # 캐릭터 세팅 위젯 (게임 위, 세팅 화면 버튼으로 켜고 끔)
    sw = [None]
    PTW = "파티원 위젯"                               # 게임 위 창: 한국어 인증 표시, 성역에 들어가면 기믹 배정 (web\party.html)
    pw = [None]


    deal = DC.DealCheck()                          # 명·치·강: 12-29 탭과 게임 위 창은 딜미터기로 들어감. 딜미터기가 안 세는 판(필드 등)도 남게 기록은 계속 쌓음
    deal.last = DC.latest_saved()
    deal.start()
    import cube_keys as CK
    keys = CK.CubeKeys()                           # 히든큐브 열쇠 개수 (캐릭터별, 패킷 0x5611·0x561B)
    keys.start()
    def save():
        with lock:
            if SET in unread:                      # 켤 때 설정을 못 읽었음 → 기본값으로 덮어쓰지 않음
                return
            try:
                save_json(SET, cfg, indent=1)
            except Exception:
                log_error("daevaguide.save")

    import daevanion_guide as DG
    dvg = DG.DvGuide(cfg, lambda: save(), overlay=ov)   # 데바니온 안내 (게임 위 그림은 아이콘 tk 스레드에서)
    dvg.start()
    import party_watch as PW
    party = PW.PartyWatch()                        # 방장툴·한국어 인증: 파티·포스 명단 (패킷 0x9702·0x970B·0x971E)
    party.start()

    def my_name():
        """파티원 중 내 캐릭터: 지금 접속한 캐릭터 → 없으면 저장된 내 캐릭터가 파티에 딱 한 명일 때 그 캐릭터 (게임 중에 켜면 접속 패킷을 못 봐서)"""
        names = {p["name"] for p in party.list}
        if cw_watch.cur or kr.login:               # 세팅을 꺼 뒀으면 한국어 인증이 본 접속
            return cw_watch.cur or kr.login[1]
        if meter.my_login():                       # 게임 중에 껐다 켰을 때 (12-29: 허수아비 기록이 "이름 모름"이 됨)
            return meter.my_login()
        if dvg.name in names:
            return dvg.name
        if my_seen.get("k") != names:
            m = [p.stem for p in (DT / "characters").glob("*.json") if p.stem in names]
            my_seen.update(k=names, v=m[0] if len(m) == 1 else "")
        return my_seen["v"]
    my_seen = {}

    def ptw_allow():
        """게임 위 창에 보일 화면: 파티원 = 한국어 인증 탭, 기믹 = 방장툴 탭의 '게임 위에 표시'"""
        party.allow = {"party": bool(cfg.get("kr_ov", True) and cfg.get("korean_on", True)), "raid": bool(cfg.get("ptw_on", True) and cfg.get("sanctum_on", True))}

    def dps_ov():
        return bool(cfg.get("dps_ov", True) and cfg.get("dps_on", True))

    hid = [False]                                  # 단축키로 숨겨 둠 (껐다 켜면 다시 보임)

    def ptw_want():
        ptw_allow()
        if hid[0]:
            return False
        return party.shown() or dps_ov()

    def ptw_vis():
        """띄울 때·숨길 때만 바꿈 (매번 부르면 다른 위젯 위로 자꾸 올라옴)"""
        import ctypes
        h = my_window(PTW)
        if h and bool(ctypes.windll.user32.IsWindowVisible(h)) != ptw_want():
            win_vis(PTW, ptw_want())
        win_lock(PTW, bool(cfg.get("ptw_lock")))

    def zoom():
        """게임 위 창 크기 70~160 %"""
        v = cfg.get("ptw_zoom")
        return max(70, min(160, int(v))) if isinstance(v, (int, float)) else 100

    def clear():
        """게임 위 창 배경 투명도 0~90 % (글자는 그대로)"""
        v = cfg.get("ptw_clear")
        return max(0, min(90, int(v))) if isinstance(v, (int, float)) else 0

    def slim(r):
        """게임 위 창엔 스킬 목록이 필요 없음"""
        return r and {**r, "rows": [{k: v for k, v in x.items() if k not in ("sk", "bf", "lv", "key")} for x in r["rows"]]}

    def ptw_push():                                # 명단·던전이 바뀌면 바로 (패킷 받는 스레드를 안 막게 따로)
        def run():
            try:
                if pw[0] and not quitting[0]:
                    ptw_vis()
                    pw[0].evaluate_js("window.poll1 && poll1()")
            except Exception:
                if not quitting[0]:
                    log_error("daevaguide.ptw_push")
        threading.Thread(target=run, daemon=True).start()
    import dps_meter
    meter = dps_meter.DpsMeter(my_name, lambda: party.list if party.live and not (party.hand or party.demo) else [], ptw_push)      # 딜미터기: 게임 위 창은 파티원 위젯을 같이 씀
    meter.my_cp = lambda: ((cw_watch.cp_all() or {}).get(my_name()) or {}).get("cp", 0)
    meter.start()
    import korean
    meter.my_lv = lambda: (load_json(DT / "characters" / f"{my_name()}.json", {}) or {}).get("levels") or {} if my_name() else {}
    kr = korean.Korean(cfg, party, my_name, lambda: time.time() - packet_hub.hub().last < 120)
    kr.on_change = ptw_push
    kr.start()
    party.on_change = lambda: (kr.wake.set(), ptw_push())
    PET_PAGES = DT / "pet_pages.json"              # 펫 이해도 페이지별 안 씀 {번호: {"off"}}

    PET_GOAL = DT / "pet_goal.json"
    MANUAL = DT / "setting_manual.json"            # 캐릭터 세팅에서 직접 체크한 칸 {이름: {칸: 값}}
    STD = DT / "기준"                                # 사용자가 고친 기준 (setting_guide.json 과 같은 모양, 파일 하나 = 기준 하나)
    RANK = "랭커 기준"                               # 기본 기준 (ranker_guide.json, 12-22): 못 고치고 못 지움. 고치면 다른 이름으로 저장

    def read_json(p, default):
        try:
            v = load_json(p, default)
            unread.discard(p)
            return v
        except Exception:
            log_error(f"daevaguide.read {p.name}")
            unread.add(p)
            return default

    def _built_in(fname):
        for p in (DT / fname, BUNDLE / "data" / fname):
            g = read_json(p, None)
            if g:
                return g
        return {}

    def _base_guide():
        return _built_in("setting_guide.json")

    def _std_cur():
        """고른 기준 이름. 고른 적이 없으면 랭커 기준, "" = 기준 없음을 직접 고름"""
        v = cfg.get("setting_std")
        return RANK if v is None else v

    def _std_name(name):
        return "".join(ch for ch in str(name or "").strip() if ch not in '\\/:*?"<>|')[:30].strip()

    def _std_read(name):
        n = _std_name(name)
        if n == RANK:
            return _built_in("ranker_guide.json") or None
        return read_json(STD / f"{n}.json", None) if n else None

    if had_cfg:
        save()

    def hk_press():
        hid[0] = not hid[0]
        ptw_push()
    import hotkey
    hk = hotkey.HotKey(hk_press, lambda: cfg.get("ptw_hk") if dps_ov() or any(party.allow.values()) else "")      # 게임 위 창을 다 꺼 뒀으면 단축키도 안 잡음

    no_npcap = npcap_missing()

    def quit_app():
        """업데이트 설치 전에 끄기: 창을 닫아 설정을 저장하고, 안 꺼지면 강제로 끝냄"""
        import os

        def force():
            time.sleep(8)
            os._exit(0)
        threading.Thread(target=force, daemon=True).start()
        win.destroy()

    class Api:
        def state(self):
            s = det.snapshot()
            s["msg_once"] = s.pop("msg", "")
            if s["msg_once"]: det.set(msg="")
            s["cfg"] = {**{k: cfg[k] for k in ("threshold", "beep", "log_on", "icon_size", "show_icon")}, "stw_on": bool(cfg.get("stw_on")), "ptw_on": cfg.get("ptw_on", True), "kr_ov": cfg.get("kr_ov", True), "dps_ov": cfg.get("dps_ov", True), "ptw_clear": clear(), "dps_fx": cfg.get("dps_fx", True), "ptw_zoom": zoom(), "ptw_lock": bool(cfg.get("ptw_lock")), "ptw_hk": cfg.get("ptw_hk") or "", "hk_ok": hk.ok, "hid": hid[0]}
            s["power"] = {k: bool(cfg.get(k + "_on", True)) for k in FEAT}
            s["hidden"] = [k for k in TABS if k in cfg["tab_hidden"]]
            s["order"] = tab_sort(cfg["tab_order"])
            # 세팅·데바니온은 접속할 때만 읽음 → 켜져 있는데 아직 이번 접속을 못 읽었으면 need (안내창용)
            h = packet_hub.hub()
            s["need"] = bool(s["power"]["setting"] and not cw_watch.cur or s["power"]["daevanion"] and not dvg.name)
            s["ingame"] = bool(h.first and time.time() - h.last < 30 and time.time() - h.first > 20)
            s["moving"] = ov.moving
            s["link"] = packet_hub.hub().link()
            s["thr_range"] = [THR_MIN, THR_MAX]
            s["update"] = updater.view()
            s["news"] = news
            s["no_npcap"] = no_npcap
            s["frozen"] = bool(FROZEN)
            return s

        def news_done(self):
            """'바뀐 것' 창을 닫음 → 다음부터 안 뜸"""
            news.clear()
            cfg["seen_ver"] = updater.VERSION
            save()

        def update_start(self):
            """새 버전 버튼: 받아서 설치하고 다시 켬 (소스로 켠 경우엔 다운로드 페이지)"""
            updater.start(quit_app)

        def npcap_open(self):
            import os
            os.startfile("https://npcap.com/#download")

        def set(self, key, value):
            if key == "threshold": value = min(THR_MAX, max(THR_MIN, float(value)))
            elif key == "icon_size": value = int(value); ov.set_size(value)
            elif key in ("beep", "log_on", "show_icon"): value = bool(value)
            else: return False
            cfg[key] = value
            if key == "show_icon" and cfg.get("cube_on", True): ov.show(value)
            save()
            return True

        def power(self, name, on):
            """기능 켜기/끄기. name = dps·cube·setting·daevanion·korean·sanctum 또는 all. 끄면 소리·패킷을 안 읽고 게임 위 창도 숨김"""
            on = bool(on)
            for k in (FEAT if name == "all" else (name,)):
                if k not in FEAT or cfg.get(k + "_on", True) == on:
                    continue
                if on and k in cfg["tab_hidden"]:          # 숨긴 기능은 전체 켜기로도 안 켜짐
                    continue
                cfg[k + "_on"] = on
                try:
                    self._power(k, on)
                except Exception:
                    log_error(f"daevaguide.power {k}")
            save()
            return True

        def tab_show(self, name, on):
            """옵션: 탭 보이기/숨기기. 숨기면 기능도 끄고, 다시 보이면 숨기기 전 켜짐·꺼짐으로. 마지막 한 개는 못 숨김"""
            with tab_lock:
                hid = [k for k in TABS if k in cfg["tab_hidden"]]
                if name not in TABS or (name not in hid) == bool(on):
                    return False
                back = dict(cfg["tab_back"])
                if on:
                    cfg["tab_hidden"] = [k for k in hid if k != name]
                    was = back.pop(name, True)
                    cfg["tab_back"] = back
                    if name in FEAT and was:
                        self.power(name, True)
                else:
                    if len(hid) >= len(TABS) - 1:
                        return False
                    if name in FEAT:
                        back[name] = bool(cfg.get(name + "_on", True))
                        self.power(name, False)
                    cfg["tab_back"] = back
                    cfg["tab_hidden"] = hid + [name]
                save()
                return True

        def tab_order(self, order):
            """옵션: 끌어서 바꾼 탭 순서"""
            with tab_lock:
                cfg["tab_order"] = tab_sort([str(k) for k in order])
                save()
            return True

        def _power(self, k, on):
            if not on and not sub_on(k):
                packet_hub.hub().set_on(FEAT[k], False)      # 먼저 안 받게 하고 나서 상태를 비움
            if k == "cube":
                if on:
                    det.start(); ov.show(cfg.get("show_icon", True))
                else:
                    if ov.moving:
                        ov.set_moving(False)
                    det.stop(off=True); keys.reset(); ov.set_state("idle", 0.0, ""); ov.show(False)
            elif k == "setting":
                if not on:
                    cw_watch.reset()
                win_vis(STW, on and bool(cfg.get("stw_on")))
            elif k == "dps":
                packet_hub.hub().set_on("deal_check", on)
                if not on:
                    meter.reset()
                    deal.reset()
                if not sub_on("sanctum"):
                    packet_hub.hub().set_on("party_watch", False)
                    party.lost()
                elif on:
                    packet_hub.hub().set_on("party_watch", True)
                ptw_push()
            elif k == "sanctum":
                if not on and not sub_on(k):
                    party.lost()
                ptw_vis()
            elif k == "korean":
                kr.off()
                if not sub_on("sanctum"):          # 방장툴·딜미터기도 꺼져 있으면 파티 명단도 안 읽음
                    packet_hub.hub().set_on("party_watch", False)
                    party.lost()
                elif on:
                    packet_hub.hub().set_on("party_watch", True)
                ptw_vis()
            elif k == "daevanion":
                if not on:
                    self.dvw_hide()
                dvg.power(on)
            if on:
                packet_hub.hub().set_on(FEAT[k], True)

        def party_state(self):
            me = my_name()
            ptw_allow()
            s = party.snapshot(me)
            s["clear"] = clear()
            s["zoom"], s["lock"] = zoom(), bool(cfg.get("ptw_lock"))
            s["ptw"] = bool(cfg.get("ptw_on", True))
            s["kr"] = kr.view()
            if not s["demo"]:                            # 예시는 표시까지 지어낸 것
                s["list"] = kr.mark(s["list"], me)
            s["dps"] = slim(dps_meter.show(meter.view())) if dps_ov() else None
            s["fx"] = bool(cfg.get("dps_fx", True))
            s["idle"] = dps_ov() and not party.shown()   # 파티원·기믹 화면이 없을 때 = "보스 기다리는 중"
            return s

        # ----- 딜미터기 (dps_meter.py) -----
        def dps_state(self):
            v = meter.view(True)
            r = v if v and v["live"] else meter.last
            hist, cnt = dps_meter.history()
            return {"now": dps_meter.show(r), "hist": hist, "cnt": cnt, "char": my_name()}

        def dps_load(self, i):
            r = dps_meter.load(i)
            return dps_meter.show(r)

        def dps_delete(self, i, char):
            """기록 지우기 (화면에서 한 번 더 물은 뒤): i = 한 판, 없으면 그 캐릭터 전부 → 지운 수"""
            try:
                ids = dps_meter.delete(str(i)) if i else dps_meter.delete(char=str(char))
                with meter.lock:
                    if meter.last and meter.last["time"].translate({45: None, 58: None, 32: "_"}) in ids:
                        meter.last, meter.show = None, False
                ptw_push()
                return len(ids)
            except Exception:
                log_error("daevaguide.dps_delete")
                return -1

        def dps_live(self):
            """게임 위 창이 싸우는 중에만 0.2초마다: 지금 딜 (끝났으면 None)"""
            v = meter.view() if dps_ov() else None
            return slim(v) if v and v["live"] else None

        def dps_fx(self, on):
            """막대·순위·숫자 움직임 효과. 끄면 숫자가 0.2초마다 바로 바뀜"""
            cfg["dps_fx"] = bool(on)
            save()
            ptw_push()
            return cfg["dps_fx"]

        def dps_toggle(self, on):
            cfg["dps_ov"] = bool(on)
            hid[0] = False
            save()
            ptw_push()
            return cfg["dps_ov"]

        def party_set(self, d):                    # 자리·성역·게임 위 창 화면 (party_watch.set_state)
            party.set_state(d)
            return self.party_state()

        def party_hand(self, items):
            party.set_hand(items)
            return self.party_state()

        def party_demo(self, items):
            party.set_demo(items)
            return self.party_state()

        # ----- 한국어 인증 (korean.py) -----
        def kr_agree(self):
            kr.agree()
            save()
            return self.party_state()

        def kr_retry(self):
            kr.retry()
            return True

        def kr_quiz(self, step, d=None):
            return kr.quiz(step, d)

        def kr_report(self, name):
            return kr.report(str(name))

        def kr_open(self):
            """게임 위 창의 "인증하기" → 데바가이드 창을 앞으로"""
            try:
                front()
                win.evaluate_js("go('korean'); void krStart()")
            except Exception:
                log_error("daevaguide.kr_open")
            return True

        def kr_toggle(self, on):
            """게임 위 창에 파티원 인증 표시"""
            cfg["kr_ov"] = bool(on)
            hid[0] = False
            save()
            ptw_push()
            return cfg["kr_ov"]

        # ----- 게임 위 창 (한국어 인증 · 방장툴) -----
        def ptw_state(self):
            ptw_vis()
            return self.party_state()

        def ptw_clear(self, v):
            """배경 투명도: 끌면 바로 창에 보임"""
            cfg["ptw_clear"] = int(v)
            save()
            ptw_push()
            return clear()

        def ptw_set(self, k, v):
            """게임 위 창 크기(zoom)·잠금(lock)·숨기기 단축키(hk, 빈 글 = 안 씀)·다시 보이기(show)"""
            if k == "zoom":
                cfg["ptw_zoom"] = int(v)
            elif k == "lock":
                cfg["ptw_lock"] = bool(v)
            elif k == "hk":
                if v and not hotkey.parse(v):
                    return False
                cfg["ptw_hk"] = str(v or "")
                hid[0] = hid[0] and bool(v)
            elif k == "show":
                hid[0] = False
            save()
            ptw_push()
            return True

        def ptw_toggle(self, on):
            cfg["ptw_on"] = bool(on)
            hid[0] = False
            save()
            ptw_push()
            return cfg["ptw_on"]

        def ptw_fit(self, w, h):
            try:
                win_fit(PTW, w, h)
            except Exception:
                log_error("daevaguide.ptw_fit")
            return True

        def copy_text(self, text):
            try:
                return PW.copy_text(text)
            except Exception:
                log_error("daevaguide.copy_text")
                return False

        def cube_keys(self):
            return keys.snapshot()

        def cube_history(self):
            """오늘 히든큐브 기록 (cube_log_오늘.jsonl): 감지(alert)·가까움(near)으로 바뀐 순간, 최근 것 먼저 30개"""
            out, who = [], ""
            try:
                f = LOGS / time.strftime("cube_log_%Y%m%d.jsonl")
                if f.exists():
                    for line in f.read_text(encoding="utf-8").splitlines():
                        try:
                            d = json.loads(line)
                        except ValueError:
                            continue
                        who = d.get("who") or who
                        if d.get("event") == "state" and d.get("to") in ("alert", "near"):
                            out.append({"time": d["time"][11:19], "kind": d["to"], "who": who,
                                        "big": d["to"] == "alert" and "대형" in who})
            except Exception:
                log_error("daevaguide.cube_history")
            return out[::-1][:30]

        def move(self, on):
            if on and not cfg.get("cube_on", True):
                return False
            if on and not cfg.get("show_icon", True):
                cfg["show_icon"] = True
            ov.set_moving(on)
            if not on: threading.Timer(0.3, save).start()     # 아이콘 스레드가 위치를 적은 뒤 저장
            return True

        def save_clip(self):
            threading.Thread(target=det.save_clip, daemon=True).start()

        def rebuild(self):
            threading.Thread(target=det.rebuild, daemon=True).start()

        # ----- 캐릭터 세팅 -----
        def setting_list(self):
            return {"chars": CW.list_chars(), "status": cw_watch.status, "error": cw_watch.error,
                    "last": cfg.get("setting_char"), "cur": cw_watch.cur or "",
                    "pet": (lambda p: f"{p.get('ts')}{p.get('act')}{(cw_watch.pet_last or {}).get('seq')}")(cw_watch.pet_all().get(cw_watch.cur or "") or {}),
                    "hc": cw_watch.hc_all().get(cw_watch.cur or ""), "cp": self._cp(cw_watch.cur or "")}

        def _cp(self, name):                       # 전투력: 세팅이 읽은 값, 없으면 데바니온 안내가 전에 읽은 값
            return (cw_watch.cp_all().get(name) or dvg.states.get(name) or {}).get("cp")

        def setting_char(self, name, widget=False):
            d = CW.load(name)
            if not d:
                return None
            base = _base_guide()
            cls = next((c for c, g in (base.get("classes") or {}).items() if g["code"] == d.get("cls")), None)
            cur = _std_cur()
            std = _std_read(cur) if cur else None
            mine, bg = ((std or {}).get("classes") or {}).get(cls), base.get("classes", {}).get(cls)
            other = "" if mine or not std else "·".join(std.get("classes") or {})    # 고른 기준에 이 직업이 없음 → 비교 안 함
            if not mine:
                std = None
            guide = {**(bg or {}), **mine} if mine else None        # bg = 스킬 목록 뼈대만, 기준 편집이 바탕으로 씀
            if not widget and cfg.get("setting_char") != name:   # 위젯이 읽을 땐 세팅 화면 선택을 안 바꿈
                cfg["setting_char"] = name
                save()
            st, pet = SP.names()[0], cw_watch.pet_all().get(name)
            pl = cw_watch.pet_last
            pl = {**{k: pl[k] for k in ("seq", "race", "no", "ch")}, "age": round(time.time() - pl["t"], 1)} if pl and name in pl["names"] else None
            return {"pet": pet and pet.get("r") and {"ts": pet["ts"], "act": pet.get("act"), "last": pl, "r": pet_parse.view(pet["r"], st)},
                    "petGoal": read_json(PET_GOAL, {}), "petPages": read_json(PET_PAGES, {}), "petNames": pet_parse.opt_names(st), "hc": cw_watch.hc_all().get(name), "cp": self._cp(name), "pos": DC.POSITION.get(cls) or "",
                    "char": d, "cls": cls, "guide": guide, "skel": bg, "skn": base.get("names") or {}, "std": cur if std else "", "stdOther": other, "shared": bool(std and std.get("type") == share.TYPE),
                    "source": (std or {}).get("source", ""), "manual": read_json(MANUAL, {}).get(name, {})}

        # ----- 세팅 위젯 -----
        def stw_state(self):                       # 위젯이 보여 줄 캐릭터 = 지금 접속한 캐릭터 (없으면 세팅 화면에서 마지막으로 본 캐릭터)
            on = bool(cfg.get("stw_on") and cfg.get("setting_on", True))
            if not on:
                win_vis(STW, False)                # 안 켰는데 떠 있으면 숨김 (위젯이 3초마다 부름)
            return {"on": on, "name": cw_watch.cur or cfg.get("setting_char") or ""}

        def stw_toggle(self, on):
            cfg["stw_on"] = bool(on)
            if not on:
                self.stw_hide()
            else:
                save()
                win_vis(STW, cfg.get("setting_on", True))
                if sw[0]:                              # 다음 3초 확인을 기다리지 않고 바로 내용 채움
                    threading.Thread(target=lambda: sw[0].evaluate_js("poll1()"), daemon=True).start()
            return cfg["stw_on"]

        def stw_fit(self, w, h):
            try:
                win_fit(STW, w, h)
            except Exception:
                log_error("daevaguide.stw_fit")
            return True

        def stw_hide(self):
            try:
                cfg["stw_on"] = False
                if sw[0]:
                    cfg["stw_pos"] = {"x": sw[0].x, "y": sw[0].y}
                save()
                win_vis(STW, False)
            except Exception:
                log_error("daevaguide.stw_hide")
            return True

        # ----- 기준 (랭커 기준 + 사용자가 만들거나 받은 세팅 파일) -----
        def std_list(self):
            names = [RANK] + (sorted(p.stem for p in STD.glob("*.json") if p.stem != RANK) if STD.exists() else [])
            cur = _std_cur()
            only = {n: list((_std_read(n) or {}).get("classes") or {}) for n in names}      # 한 직업만 든 파일은 목록에 직업도 적음
            return {"list": names, "cur": cur if cur in names else "", "cls": {n: c[0] for n, c in only.items() if len(c) == 1}, "base": RANK}

        # ----- 세팅 공유 (share.py) -----
        def share_out(self, name, what, sets=None):
            """what = 'char' 지금 보는 캐릭터의 세팅 / 'std' 고른 기준 → 저장할 곳을 물어보고 파일 하나로"""
            d, base = CW.load(name), _base_guide()
            cls = next((c for c, g in (base.get("classes") or {}).items() if d and g["code"] == d.get("cls")), None)
            if not cls:
                return {"ok": False, "msg": "직업을 아직 못 읽었어요. 이 캐릭터로 접속해 주세요"}
            if what == "std":
                cur = _std_cur()
                std = _std_read(cur)
                if not std:
                    return {"ok": False, "msg": "고른 기준이 없어요"}
                out, fname = share.from_std(std, base, cls), f"{cur}.json"
            else:
                miss = share.missing(d)
                if miss:
                    return {"ok": False, "msg": f"아직 못 읽은 것이 있어요: {'·'.join(miss)}. 이 캐릭터로 다시 접속한 뒤 해 주세요"}
                out, fname = share.from_char(d, cls, base["classes"][cls], sets, base.get("names")), f"{cls} 세팅.json"
            try:
                p = win.create_file_dialog(webview.FileDialog.SAVE, save_filename=fname, file_types=("세팅 파일 (*.json)",))
                p = p[0] if isinstance(p, (list, tuple)) and p else p
                if not p:
                    return {"ok": True, "msg": ""}
                p = Path(p)
                if p.suffix.lower() != ".json":
                    p = p.with_name(p.name + ".json")
                save_json(p, out, indent=1)
            except Exception:
                log_error("daevaguide.share_out")
                return {"ok": False, "msg": "저장하지 못했어요"}
            return {"ok": True, "msg": f"저장했어요: {p.name} ({'·'.join(out['classes'])})"}

        def share_in(self):
            """받은 파일을 골라 기준 목록에 넣고 바로 고름. 같은 이름이 있으면 뒤에 번호"""
            try:
                p = win.create_file_dialog(webview.FileDialog.OPEN, file_types=("세팅 파일 (*.json)",))
                if not p:
                    return {"ok": True, "msg": ""}
                return self._share_add(p[0])
            except Exception:
                log_error("daevaguide.share_in")
                return {"ok": False, "msg": "불러오지 못했어요"}

        def _share_add(self, path):
            try:
                data = share.load(path, {c: g["code"] for c, g in _base_guide().get("classes", {}).items()})
            except (ValueError, OSError):
                return {"ok": False, "msg": "데바가이드 세팅 파일이 아니에요"}
            return self._share_put(data, Path(path).stem)

        def _share_put(self, data, stem):
            stem = _std_name(stem) or "받은 세팅"
            name, i = stem, 2
            while name == RANK or (STD / f"{name}.json").exists() and _std_read(name) != data:
                name, i = f"{stem[:26]} {i}", i + 1
            STD.mkdir(parents=True, exist_ok=True)
            save_json(STD / f"{name}.json", data, indent=1)
            cfg["setting_std"] = name
            save()
            return {"ok": True, "name": name, "msg": f"불러왔어요: {name} ({'·'.join(data['classes'])})"}

        # ----- 홈페이지 공유 (web_share.py) -----
        def web_info(self):
            """공유 칸을 보일지 + 켜질 때 받은 코드(한 번만)"""
            code, web_code[0] = web_code[0], None
            return {"on": bool(WS.SITE), "code": code}

        def _web_char(self, name):
            d, base = CW.load(name), _base_guide()
            cls = next((c for c, g in (base.get("classes") or {}).items() if d and g["code"] == d.get("cls")), None)
            if not cls:
                raise WS.SiteError("직업을 아직 못 읽었어요. 이 캐릭터로 접속해 주세요")
            miss = share.missing(d)
            if miss:
                raise WS.SiteError(f"아직 못 읽은 것이 있어요: {'·'.join(miss)}. 이 캐릭터로 다시 접속한 뒤 해 주세요")
            return d, cls, base

        def _web(self, fn, where):
            try:
                return {"ok": True, **fn()}
            except WS.SiteError as e:
                return {"ok": False, "msg": str(e)}
            except Exception:
                log_error(f"daevaguide.{where}")
                return {"ok": False, "msg": "잠시 문제가 생겼어요. 조금 뒤에 다시 해 주세요."}

        def web_name(self, name):
            return self._web(lambda: {"random": WS.random_name(self._web_char(name)[1]), "last": WS.last_name(name)}, "web_name")

        def web_share(self, name, kind, shown, extra):
            def run():
                d, cls, base = self._web_char(name)
                pet = cw_watch.pet_all().get(name)
                pet = pet and pet.get("r") and {"act": pet.get("act"), "r": pet_parse.view(pet["r"], SP.names()[0])}
                body = WS.make_body(d, cls, base["classes"][cls], extra.get("sets"), base.get("names"), pet, extra.get("hit"), extra.get("crit"), extra.get("hard"))
                return WS.upload(name, cls, name if kind == "char" else str(shown or ""), kind, self._cp(name), body)
            return self._web(run, "web_share")

        def web_get(self, text):
            """코드 → 물어볼 때 보여 줄 것 (아직 저장 안 함)"""
            def run():
                code, s = WS.fetch(text)
                try:
                    data = share.parse(s["std"], {c: g["code"] for c, g in _base_guide().get("classes", {}).items()})
                    who = share._txt(s["name"], 20)
                    got = {"code": code, "name": who, "cls": next(iter(data["classes"])), "cp": int(s.get("cp") or 0), "votes": int(s.get("votes") or 0),
                           "stigma": [share._txt(x["n"]) for x in s.get("stigma") or []][:12]}
                except (ValueError, KeyError, TypeError, AttributeError):
                    raise WS.SiteError("받은 세팅을 읽지 못했어요. 데바가이드를 새 버전으로 바꿔 주세요") from None
                data["source"] = f"홈페이지 세팅 ({who}, {code})"
                self._web_got = (code, data, f"{who} ({got['cls']})")
                return got
            return self._web(run, "web_get")

        def web_save(self, code):
            got = getattr(self, "_web_got", None)
            if not got or got[0] != code:
                return {"ok": False, "msg": "다시 가져와 주세요"}
            self._web_got = None
            try:
                return self._share_put(got[1], got[2])
            except Exception:
                log_error("daevaguide.web_save")
                return {"ok": False, "msg": "저장하지 못했어요"}

        def web_mine(self):
            return self._web(lambda: {"list": WS.mine()}, "web_mine")

        def web_del(self, code):
            return self._web(lambda: WS.remove(code), "web_del")

        def web_open(self, code=""):
            import webbrowser
            webbrowser.open(WS.SITE + (f"/s/{WS.code_of(code)}" if WS.code_of(code) else "/"))
            return True

        def std_seed(self, name):
            """새 기준의 바탕 = 이 캐릭터의 지금 세팅 (못 읽은 게 있으면 스킬 목록 뼈대만)"""
            d, base = CW.load(name), _base_guide()
            cls = next((c for c, g in (base.get("classes") or {}).items() if d and g["code"] == d.get("cls")), None)
            if not cls:
                return None
            sk = base["classes"][cls]
            try:
                return share.from_char(d, cls, sk, None, base.get("names"))["classes"][cls]
            except Exception:
                log_error("daevaguide.std_seed")
                return sk

        def std_use(self, name):
            cfg["setting_std"] = name or ""
            save()
            return True

        def std_get(self, name):
            return (_std_read(name) if name else None) or {"classes": {}}      # 새 기준 = 빈 파일 (화면이 직업 뼈대를 채움)

        def std_save(self, name, data):
            name = _std_name(name)
            if not name:
                return {"ok": False, "error": "이름을 적어 주세요"}
            if name == RANK:
                return {"ok": False, "error": f"{RANK}은 그대로 두고, 다른 이름으로 저장해 주세요"}
            try:
                STD.mkdir(parents=True, exist_ok=True)
                data = {**data, "source": f"{name} (공유받은 세팅을 고침)" if data.get("type") == share.TYPE else f"{name} (직접 만든 기준)"}
                save_json(STD / f"{name}.json", data, indent=1)
            except Exception:
                log_error("daevaguide.std_save")
                return {"ok": False, "error": "저장하지 못했어요. 다시 해 주세요."}
            cfg["setting_std"] = name
            save()
            return {"ok": True, "name": name}

        def std_delete(self, name):
            if _std_name(name) == RANK:
                return False
            try:
                (STD / f"{_std_name(name)}.json").unlink(missing_ok=True)
            except Exception:
                log_error("daevaguide.std_delete")
                return False
            if cfg.get("setting_std") == name:
                cfg["setting_std"] = RANK
                save()
            return True

        def std_folder(self):
            STD.mkdir(parents=True, exist_ok=True)
            import os
            os.startfile(str(STD))                  # 탐색기로 폴더 열기 (파일 주고받기용)
            return True

        def std_names(self):
            """기준 편집 자동완성·오타 잡기용: 게임 옵션(스탯) 이름 + 스킬 이름 (imprint_ids.json)"""
            import soul_parse as SP
            st, sk = SP.names()
            return {"stats": sorted({v[0] for v in st.values()}), "skills": sorted(set(sk.values()))}

        # ----- 데바니온 안내 -----
        def dv_state(self):
            return dvg.snapshot()

        def dv_board(self, bid=None):
            try:
                return dvg.board_cells(int(bid) if bid else None)
            except Exception:
                log_error("daevaguide.dv_board")
                return None

        def dv_char(self, name):
            cfg["dv_char"] = name or ""
            dvg._plan_cache = None
            save()
            return True

        def dv_overlay(self, on):
            dvg.set_overlay(bool(on) and cfg.get("daevanion_on", True))
            return True

        def dv_align(self):
            return dvg.toggle_align() if cfg.get("daevanion_on", True) else False

        def dv_trial(self, cmd):
            if cmd == "start":
                m = dvg.trial_start()
                if not m:
                    win_vis(DVW, True)               # 찍어 보기 위젯 (항상 위, 게임 포커스 안 뺏음)
                return m
            if cmd == "skip":
                dvg.trial_skip()
            elif cmd == "stop":
                dvg.trial_stop()
                self.dvw_hide()
            return ""

        def dvw_fit(self, w, h):
            try:
                win_fit(DVW, w, h)
            except Exception:
                log_error("daevaguide.dvw_fit")
            return True

        def dvw_hide(self):
            try:
                if tw[0]:
                    cfg["dvw_pos"] = {"x": tw[0].x, "y": tw[0].y}
                    save()
                win_vis(DVW, False)
            except Exception:
                log_error("daevaguide.dvw_hide")
            return True

        def dv_order_list(self):
            names = sorted(p.stem for p in DG.ORDER_DIR.glob("*.json")) if DG.ORDER_DIR.exists() else []
            return {"list": names, "cur": dvg.order_name()}

        def dv_order_get(self, name):
            return dvg.order_data(name or "")

        def dv_order_use(self, name):
            cfg["dv_order"] = name or ""
            dvg._plan_cache = None
            save()
            dvg.redraw_overlay()
            return True

        def dv_order_save(self, name, data):
            name = _std_name(name)
            if not name:
                return {"ok": False, "error": "이름을 적어 주세요"}
            try:
                DG.ORDER_DIR.mkdir(parents=True, exist_ok=True)
                save_json(DG.ORDER_DIR / f"{name}.json", {**data, "source": f"{name} (직접 고친 순서)"}, indent=1)
            except Exception:
                log_error("daevaguide.dv_order_save")
                return {"ok": False, "error": "저장하지 못했어요. 다시 해 주세요."}
            cfg["dv_order"] = name
            cfg["dv_order_rev"] = cfg.get("dv_order_rev", 0) + 1     # 같은 이름으로 고쳐 저장해도 다시 계산
            dvg._plan_cache = None
            save()
            dvg.redraw_overlay()
            return {"ok": True, "name": name}

        def dv_order_delete(self, name):
            try:
                (DG.ORDER_DIR / f"{_std_name(name)}.json").unlink(missing_ok=True)
            except Exception:
                log_error("daevaguide.dv_order_delete")
                return False
            if cfg.get("dv_order") == name:
                cfg["dv_order"] = ""
                save()
            dvg._plan_cache = None
            dvg.redraw_overlay()
            return True

        def dv_order_folder(self):
            DG.ORDER_DIR.mkdir(parents=True, exist_ok=True)
            import os
            os.startfile(str(DG.ORDER_DIR))
            return True

        def dv_names(self):
            return dvg.names()

        def pet_pages_set(self, pages):
            with lock:
                if PET_PAGES in unread:
                    return False
                try:
                    save_json(PET_PAGES, pages, indent=1)
                except Exception:
                    log_error("daevaguide.pet_pages_set")
                    return False
            return True

        def pet_goal_set(self, goal):
            with lock:
                if PET_GOAL in unread:
                    return False
                try:
                    save_json(PET_GOAL, goal, indent=1)
                except Exception:
                    log_error("daevaguide.pet_goal_set")
                    return False
            return True

        def setting_set(self, name, key, value):
            with lock:
                m = read_json(MANUAL, {})
                if MANUAL in unread:
                    return False
                m.setdefault(name, {})[key] = value
                try:
                    save_json(MANUAL, m, indent=1)
                except Exception:
                    log_error("daevaguide.setting_set")
                    return False
            return True

    g = cfg.get("win") or {}
    api = Api()
    win = webview.create_window("데바가이드", str(WEB / "index.html"), js_api=api, width=g.get("w", 440),
                                height=g.get("h", 560), x=g.get("x"), y=g.get("y"), background_color="#0f1115",
                                min_size=(340, 380))

    tg = cfg.get("dvw_pos") or {}               # 데바니온 찍어 보기 위젯 (찍어 보기 중에만 보임)
    tw[0] = webview.create_window(DVW, str(WEB / "dvtrial.html"), js_api=api, width=300, height=160,
                                  x=tg.get("x"), y=tg.get("y"), background_color="#0f1115", frameless=True,
                                  easy_drag=False, on_top=True, focus=False, min_size=(40, 20))

    sg = cfg.get("stw_pos") or {}               # 세팅 위젯 (켜 둔 설정일 때만 보임)
    sw[0] = webview.create_window(STW, str(WEB / "stw.html"), js_api=api, width=260, height=300,
                                  x=sg.get("x"), y=sg.get("y"), background_color="#0f1115", frameless=True,
                                  easy_drag=False, on_top=True, focus=False, min_size=(40, 20))

    pg = cfg.get("ptw_pos") or {}               # 방장툴 게임 위 창 (파티가 있을 때만 보임)
    pw[0] = webview.create_window(PTW, str(WEB / "party.html"), js_api=api, width=336, height=230,
                                  x=pg.get("x"), y=pg.get("y"), background_color="#0f1115", frameless=True, transparent=True,      # 배경 진하기는 party.html 이 정함
                                  easy_drag=False, on_top=True, focus=False, min_size=(40, 20))

    def ptw_closing():                             # Alt+F4 등 = 끄기만 (탭의 '게임 위에 표시'로 다시 켬)
        if quitting[0]:
            return True
        (api.dps_toggle if dps_ov() and (meter.show or not party.shown()) else api.kr_toggle if party.snapshot()["view"] == "party" else api.ptw_toggle)(False)      # 지금 보이던 화면만
        return False
    pw[0].events.closing += ptw_closing
    ptw_t = [None]

    def ptw_moved(*_):                             # 손잡이로 옮기면 1초 뒤 자리 저장
        def run():
            try:
                x, y = pw[0].x, pw[0].y
                if not quitting[0] and on_screen(x, y) and cfg.get("ptw_pos") != {"x": x, "y": y}:
                    cfg["ptw_pos"] = {"x": x, "y": y}
                    save()
            except Exception:
                if not quitting[0]:
                    log_error("daevaguide.ptw_moved")
        if ptw_t[0]:
            ptw_t[0].cancel()
        ptw_t[0] = threading.Timer(1, run)
        ptw_t[0].daemon = True
        ptw_t[0].start()
    pw[0].events.moved += ptw_moved
    pw[0].events.shown += lambda: win_keep_hidden(PTW, ptw_want)

    def ptw_glass():
        try:
            glass(pw[0], PTW)
        except Exception:
            log_error("daevaguide.glass")
    pw[0].events.shown += ptw_glass

    def stw_closing():
        if quitting[0]:
            return True
        api.stw_hide()
        return False
    sw[0].events.closing += stw_closing
    sw[0].events.shown += lambda: win_keep_hidden(STW, lambda: cfg.get("stw_on") and cfg.get("setting_on", True))

    def dvw_closing():
        if quitting[0]:
            return True
        api.dvw_hide()
        return False
    tw[0].events.closing += dvw_closing
    tw[0].events.shown += lambda: win_keep_hidden(DVW, lambda: dvg.trial)

    def live_push(*_):                             # 세팅이 바뀌면 3초 확인을 기다리지 않고 바로 새로 그림 (패킷 받는 스레드를 안 막게 따로)
        def run():
            for w, js in ((win, "window.stLive && stLive()"), (sw[0], "window.poll1 && poll1()")):
                try:
                    if w and not quitting[0]:
                        w.evaluate_js(js)
                except Exception:
                    if not quitting[0]:
                        log_error("daevaguide.live_push")
        threading.Thread(target=run, daemon=True).start()
    cw_watch.on_pet = cw_watch.on_change = live_push

    def web_got(code):                             # 홈페이지 "데바가이드로 가져오기" → 창을 앞으로 꺼내고 저장할지 물어봄
        try:
            front()
            win.evaluate_js(f"window.webGot && void webGot({json.dumps(code)})")
        except Exception:
            log_error("daevaguide.web_got")
    WS.listen(web_got)

    last_win = {}                                  # 최소화하기 직전 자리·크기
    def win_note(*_):
        try:
            if on_screen(win.x, win.y, win.width, win.height):
                last_win.update(w=win.width, h=win.height, x=win.x, y=win.y)
        except Exception:
            pass
    win.events.moved += win_note
    win.events.resized += win_note

    def on_closing():
        try:
            if on_screen(win.x, win.y, win.width, win.height):     # 최소화한 채 끄면 마지막 정상 자리를 그대로 둠
                cfg["win"] = {"w": win.width, "h": win.height, "x": win.x, "y": win.y}
            elif last_win:
                cfg["win"] = dict(last_win)
        except Exception:
            log_error("daevaguide.closing")
        quitting[0] = True
        try:
            cfg["stw_pos"] = {"x": sw[0].x, "y": sw[0].y}
            sw[0].destroy()
        except Exception:
            log_error("daevaguide.stw_destroy")
        try:
            cfg["ptw_pos"] = {"x": pw[0].x, "y": pw[0].y}
            pw[0].destroy()
        except Exception:
            log_error("daevaguide.ptw_destroy")
        try:
            cfg["dvw_pos"] = {"x": tw[0].x, "y": tw[0].y}
            tw[0].destroy()
        except Exception:
            log_error("daevaguide.dvw_destroy")
        if ov.moving:
            ov.set_moving(False); time.sleep(0.25)
        save()

    win.events.closing += on_closing
    # 화면 파일(js·css)을 고쳐도 웹뷰가 예전 걸 캐시에서 꺼내 써서 안 바뀌던 문제 (12-19) → 켤 때 HTTP 캐시만 비움 (localStorage 는 그대로)
    import shutil
    for sub in ("Cache", "Code Cache"):
        shutil.rmtree(DT / "webview_data" / "EBWebView" / "Default" / sub, ignore_errors=True)
    try:                                           # 작업 표시줄에 파이썬이 아니라 데바가이드(DG) 아이콘으로 보이게
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("daevaguide")
    except Exception:
        log_error("daevaguide.appid")
    updater.watch()
    webview.start(gui="edgechromium", storage_path=str(DT / "webview_data"), private_mode=False, icon=str(HERE / "daevaguide.ico"))
    det.stop(); ov.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error("daevaguide.main")
        raise

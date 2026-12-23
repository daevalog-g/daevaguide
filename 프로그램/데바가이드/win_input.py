"""게임 위 창에서 글자를 적는 동안만 키보드를 받음. 평소엔 게임 활성화를 안 뺏는 창(NOACTIVATE)이라 글자가 안 들어감.
take = 이 창을 앞으로 (앞에 있던 창을 기억), give = 기억해 둔 창으로 돌려줌. 게임에 키·클릭을 보내지 않음 (창 순서만 바꿈)
"""
import ctypes
from ctypes import wintypes

NOACT = 0x08000000
_u = ctypes.WinDLL("user32", use_last_error=True)
_u.GetForegroundWindow.restype = wintypes.HWND
for _f in (_u.SetForegroundWindow, _u.IsWindow):
    _f.argtypes = [wintypes.HWND]
_u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]


def _noact(h, on):
    s = _u.GetWindowLongW(h, -20)
    _u.SetWindowLongW(h, -20, ctypes.c_long(s | NOACT if on else s & ~NOACT).value)


def ready(h, on):
    """질문 글 위에 마우스가 있을 때(그리고 고치는 동안) = 누르면 윈도우가 알아서 이 창을 앞으로 가져오게 함.
    SetForegroundWindow 만 쓰면 윈도우가 거절할 수 있음 (12-23 시험). → 지금 앞에 있는 다른 창"""
    fg = _u.GetForegroundWindow()
    _noact(h, not on)
    return fg if fg != h else None


def take(win, h):
    """→ 키보드를 받게 됐는지. win = pywebview 창, h = 그 창 번호. 안 되면 글자 칸을 한 번 더 누르면 됨 (ready 상태로 둠)"""
    if _u.GetForegroundWindow() != h:
        _noact(h, False)
        _u.SetForegroundWindow(h)
    if _u.GetForegroundWindow() != h:
        return False
    from System import Action
    f = win.native
    f.Invoke(Action(lambda: f.browser.webview.Focus()))      # 창 안의 웹 화면까지 키보드를 넘김
    return True


def give(h, prev):
    """끝남 → 앞에 있던 창으로. 그 사이 사용자가 다른 창을 눌렀으면 그대로 둠"""
    _noact(h, True)
    if prev and _u.GetForegroundWindow() == h and _u.IsWindow(prev):
        _u.SetForegroundWindow(prev)

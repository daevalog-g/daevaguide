"""
데바가이드에서는 히든큐브 아이콘(overlay.py)의 tk 스레드 위에서 돌림: 다른 스레드는 overlay.call(함수) 로만 부름.

그리기만 함: 평소에는 클릭 통과(마우스가 그대로 게임으로 감), 게임에 입력을 보내지 않음.
"맞추기" 모드에서만 제목줄 끌기 = 이동, 오른쪽 아래 모서리 끌기 = 크기 조절 → 다시 누르면 고정.
"""
import ctypes
import tkinter as tk

KEY = "#010101"
COLOR_ADD, COLOR_REMOVE, COLOR_OK, COLOR_FRAME = "#4CC9F0", "#FF4D4D", "#8A919C", "#5B8DB8"   # 하늘색 찍기 · 빨강 빼기 · 회색 그대로 (데바가이드 보드 그림과 같은 색)
GRID = 15
TITLE_H = 24
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x8000000


class DaevOverlay:
    def __init__(self, root, settings, save):
        self.root, self.settings, self.save = root, settings, save
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.attributes("-transparentcolor", KEY)
        self.top.configure(bg=KEY)
        self.top.geometry(settings.get("dv_ov_geometry", "700x720+200+100"))
        self.cv = tk.Canvas(self.top, bg=KEY, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._drag_move)
        self.cv.bind("<Configure>", lambda e: self.redraw())
        self.aligning = False
        self._drag = None
        self.state = None          # (data, board, opened, target, target_set, has_target)
        self.top.update_idletasks()
        self._click_through(True)
        self.top.withdraw()

    def _hwnd(self):
        return ctypes.windll.user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()

    def _click_through(self, on):
        try:
            h = self._hwnd()
            st = ctypes.windll.user32.GetWindowLongW(h, GWL_EXSTYLE) | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            st = st | WS_EX_TRANSPARENT if on else st & ~WS_EX_TRANSPARENT
            ctypes.windll.user32.SetWindowLongW(h, GWL_EXSTYLE, st)
        except Exception:
            pass

    # ---- 켜기/끄기 · 맞추기 ----
    @property
    def shown(self):
        return self.top.state() != "withdrawn"

    def set_shown(self, on):
        if on:
            self.top.deiconify()
            self.top.attributes("-topmost", True)
            self.redraw()
        else:
            self.top.withdraw()

    def toggle_align(self):
        self.aligning = not self.aligning
        self._click_through(not self.aligning)
        if self.aligning:
            self.set_shown(True)
        else:
            self.settings["dv_ov_geometry"] = self.top.geometry()
            self.save()
        self.redraw()
        return self.aligning

    def _press(self, e):
        if not self.aligning:
            return
        w, h = self.top.winfo_width(), self.top.winfo_height()
        mode = "resize" if e.x > w - 26 and e.y > h - 26 else "move"
        self._drag = (mode, e.x_root, e.y_root, self.top.winfo_x(), self.top.winfo_y(), w, h)

    def _drag_move(self, e):
        if not (self.aligning and self._drag):
            return
        mode, sx, sy, ox, oy, w, h = self._drag
        dx, dy = e.x_root - sx, e.y_root - sy
        if mode == "move":
            self.top.geometry(f"+{ox + dx}+{oy + dy}")
        else:
            self.top.geometry(f"{max(200, w + dx)}x{max(220, h + dy)}")

    # ---- 그리기 ----
    def show_board(self, data, board, opened, target, target_set, has_target):
        self.state = (data, board, set(opened), target, target_set, has_target)
        self.redraw()

    def redraw(self):
        c = self.cv
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50 or h < 50:
            return
        frame_w = 3 if self.aligning else 1
        c.create_rectangle(1, 1, w - 2, h - 2, outline=COLOR_FRAME, width=frame_w)
        c.create_rectangle(0, 0, w, TITLE_H, fill="#16222c", outline=COLOR_FRAME)
        if self.aligning:
            c.create_polygon(w - 2, h - 24, w - 2, h - 2, w - 24, h - 2, fill=COLOR_FRAME, outline="")
            # 맞추기: 칸 격자를 다 보여서 게임 보드 칸과 겹치게 맞추기 쉽게
            gx0, gy0 = 6, TITLE_H + 6
            cw, ch = (w - 12) / GRID, (h - TITLE_H - 12) / GRID
            for i in range(GRID + 1):
                c.create_line(gx0 + i * cw, gy0, gx0 + i * cw, gy0 + GRID * ch, fill="#2a4a66")
                c.create_line(gx0, gy0 + i * ch, gx0 + GRID * cw, gy0 + i * ch, fill="#2a4a66")
        if not self.state:
            c.create_text(8, TITLE_H // 2, anchor="w", fill="white", font=("Malgun Gothic", 10, "bold"),
                          text="데바니온 안내 — 캐릭터 정보 기다리는 중" + ("  (제목줄 끌기 = 이동 · 모서리 = 크기)" if self.aligning else ""))
            return
        data, board, opened, target, tset, has_target = self.state
        cells = data.by_board.get(board, {})
        seq = target.get(board, [])
        to_add = [n for n in seq if n not in opened]
        step = {n: i + 1 for i, n in enumerate(to_add)}
        removes = {n["id"] for n in cells.values()
                   if has_target and n["id"] in opened and n["id"] not in tset and n["k"] != "Start"}
        ok = sum(1 for n in seq if n in opened)
        name = data.boards[board]["name"] if board in data.boards else "?"
        hint = "   (맞추기: 제목줄 끌기 = 이동 · 모서리 = 크기)" if self.aligning else ""
        c.create_text(8, TITLE_H // 2, anchor="w", fill="white", font=("Malgun Gothic", 10, "bold"),
                      text=f"{name}   새로 찍기 {len(to_add)} · 빼기 {len(removes)} · 그대로 {ok}{hint}")
        gx0, gy0 = 6, TITLE_H + 6
        cw, ch = (w - 12) / GRID, (h - TITLE_H - 12) / GRID
        badge = max(9, min(cw, ch) * 0.22)
        fs = max(8, int(badge * 1.1))
        for (r, col), n in cells.items():
            nid = n["id"]
            x0, y0 = gx0 + (col - 1) * cw + 2, gy0 + (r - 1) * ch + 2
            x1, y1 = x0 + cw - 4, y0 + ch - 4
            if nid in step or nid in removes:
                color = COLOR_ADD if nid in step else COLOR_REMOVE
                c.create_rectangle(x0, y0, x1, y1, outline="#000000", width=9)
                c.create_rectangle(x0, y0, x1, y1, outline=color, width=5)
                bx, by = x0 + badge, y0 + badge
                c.create_oval(bx - badge - 1, by - badge - 1, bx + badge + 1, by + badge + 1, fill="#000000", outline="")
                c.create_oval(bx - badge, by - badge, bx + badge, by + badge, fill=color, outline="")
                c.create_text(bx, by, text=str(step[nid]) if nid in step else "×",
                              fill="#06222c" if nid in step else "white", font=("Malgun Gothic", fs, "bold"))
            elif has_target and nid in opened and (nid in tset or n["k"] == "Start"):
                c.create_rectangle(x0 + 3, y0 + 3, x1 - 3, y1 - 3, outline=COLOR_OK, width=1)

"""데바가이드 패킷 허브 — 게임 패킷을 한 곳에서만 받고 풀어서, 기능마다 등록한 번호만 넘겨줌.
- 쓰는 법: hub().subscribe((0x3633, 0x5100), on_op) → on_op(op, body) 가 패킷 받는 스레드에서 불림
  ops=None 이면 모든 번호 (녹화용). 처음 subscribe 할 때 자동으로 읽기 시작.
- set_on(이름, False) = 그 기능에 안 넘김. 켜진 기능이 하나도 없으면 패킷 읽기 자체를 멈춤 (다시 켜면 다시 읽음)
"""
import threading
import time

from paths import log_error


class PacketHub:
    def __init__(self):
        self.subs = []                            # [(번호 집합 또는 None, 함수, 이름)]
        self.wanted = set()                       # 등록된 번호 전부 (빨리 거르기용)
        self.all_ops = False                      # 모든 번호를 원하는 구독이 있는지
        self.status = "게임에서 정보가 오기를 기다리는 중"
        self.error = ""
        self.last = 0                             # 마지막으로 게임 패킷을 푼 시각
        self.first = 0                            # 읽기 시작한 뒤 처음 푼 시각
        self.started = False
        self.off = set()                          # 꺼 둔 기능 이름
        self.cap = None                           # 지금 읽는 중인 캡처
        self.gen = 0                              # 껐다 켤 때마다 +1 (늦게 끝난 옛 시작을 버림)
        self.lock = threading.Lock()

    def subscribe(self, ops, fn, name=""):
        with self.lock:
            self.subs.append((set(ops) if ops is not None else None, fn, name or getattr(fn, "__name__", "?")))
            active = self._recalc()
        if active:
            self.start()

    def _recalc(self):
        """켜진 기능이 원하는 번호만 다시 모음 → 켜진 기능이 있는지"""
        act = [ops for ops, _, name in self.subs if name not in self.off]
        self.all_ops = any(ops is None for ops in act)
        self.wanted = set().union(*(ops for ops in act if ops is not None))
        return bool(act)

    def set_on(self, name, on):
        with self.lock:
            (self.off.discard if on else self.off.add)(name)
            active = self._recalc()
        if active:
            self.start()
        else:
            self.stop()

    def link(self):
        """화면 위 점: ok = 게임 패킷이 오는 중, wait = 안 옴 (게임 꺼짐 등), error = 읽기 실패"""
        if self.error:
            return {"state": "error", "text": self.error}
        if time.time() - self.last < 60:
            return {"state": "ok", "text": "게임에서 읽는 중"}
        return {"state": "wait", "text": self.status if not self.last else "게임에서 정보가 안 와요 (게임이 꺼졌거나 끊김)"}

    def dispatch(self, op, body):
        """번호 하나를 등록한 기능들에 넘김 (녹화 재생 시험에도 씀)"""
        if not self.all_ops and op not in self.wanted:
            return
        for ops, fn, name in self.subs:
            if name not in self.off and (ops is None or op in ops):
                try:
                    fn(op, body)
                except Exception:
                    log_error(f"packet_hub {name} {op:#06x}")

    def start(self):
        with self.lock:
            if self.started:
                return
            self.started = True
            self.gen += 1
            gen = self.gen
            self.error, self.status = "", "게임에서 정보가 오기를 기다리는 중"
        threading.Thread(target=self._start, args=(gen,), daemon=True, name="packet_hub").start()

    def stop(self):
        """패킷 읽기를 완전히 멈춤 (기능을 전부 껐을 때)"""
        with self.lock:
            if not self.started:
                return
            self.started = False
            self.gen += 1
            cap, self.cap = self.cap, None
            self.last = self.first = 0
            self.error, self.status = "", "꺼짐"
        if cap:
            cap.halt()

    def _start(self, gen):
        try:
            import cp_watch as cw
            from game_capture import GameCapture
            from scapy.sendrecv import AsyncSniffer
        except Exception:
            log_error("packet_hub import")
            self.error = "게임을 읽을 준비를 못 했어요. Npcap이 설치돼 있는지 봐 주세요."
            return
        hub = self

        class Cap(GameCapture):
            def __init__(self):
                self.streams = {}
                self.stopped = False
                self.sniffers = []

            def _run(self, nm):
                """GameCapture._run 과 같은데 중간에 멈출 수 있음 (필터가 안 먹는 장치는 필터 없이 한 번 더)"""
                for kw in ({"filter": "tcp"}, {}):
                    if self.stopped:
                        return
                    s = AsyncSniffer()
                    self.sniffers.append(s)
                    try:
                        s._run(iface=nm, prn=self.on_packet, store=False,
                               started_callback=lambda s=s: s.stop_cb() if self.stopped else None, **kw)
                        return
                    except Exception:
                        if self.stopped:
                            return
                        log_error(f"sniff {nm}")

            def halt(self):
                self.stopped = self.got_packet = True          # got_packet = 90초 진단(watchdog)도 안 하게
                for s in list(self.sniffers):
                    try:
                        if s.running:
                            s.stop_cb()
                    except Exception:
                        log_error("packet_hub.halt")

            def on_frame(self, pkt, depth=0):
                if self.stopped:
                    return
                _, n = cw.read_varint(pkt)
                if len(pkt) <= n + 2:
                    return
                extra = 1 if 240 <= pkt[n] < 255 else 0
                lo, hi = pkt[n + extra], pkt[n + extra + 1]
                if lo == 255 and hi == 255 and depth < 3:      # 묶음 압축(LZ4) → 풀어서 하나씩
                    off = n + extra + 2
                    try:
                        restored = cw.lz4_block_decompress(pkt[off + 4:], int.from_bytes(pkt[off:off + 4], "little"))
                    except Exception:
                        return
                    for inner in cw.split_frames(restored):
                        self.on_frame(inner, depth + 1)
                    return
                op = lo | (hi << 8)
                hub.last = time.time()
                hub.first = hub.first or hub.last
                if hub.all_ops or op in hub.wanted:
                    hub.dispatch(op, bytes(pkt[n + extra + 2:]))

        try:
            with self.lock:
                if gen != self.gen:               # 준비하는 사이에 껐음
                    return
                cap = self.cap = Cap()
            names = cap.start_sniffing()
            if gen != self.gen:
                return
            self.status = "게임 접속 기다리는 중"
            if not names:
                self.error = "인터넷 연결을 못 찾았어요. Npcap이 설치돼 있는지 봐 주세요."
        except Exception:
            log_error("packet_hub.start_sniffing")
            self.error = "게임을 읽지 못했어요. 데바가이드를 관리자 권한으로 켰는지, Npcap이 설치돼 있는지 봐 주세요."


_HUB = PacketHub()


def hub():
    return _HUB

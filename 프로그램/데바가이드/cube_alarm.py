"""데바가이드 — 히든큐브 소리 감지.
PC 스피커로 나가는 게임 소리만 듣고(루프백 녹음), 히든큐브 소리 패턴이 나오면 상태를 바꿈.
게임 파일·패킷·입력은 건드리지 않음. 감지 방식은 바탕화면\\cube_alarm\\cube_alarm.py 와 같음 (2026-12-09 옮김)."""
import json
import queue
import threading
import time
import wave
from pathlib import Path

import numpy as np

# 감지할 소리 종류: (이름, 녹음 파일, 기준 파일)
SOUNDS = [("히든큐브", "cube_near.wav", "cube_templates.npz"),
          ("대형 히든큐브", "cube_big_near.wav", "cube_big_templates.npz")]
BIG = "대형 히든큐브"
# 12-21 게임에서 일반 큐브 소리가 바뀜 (2.5초마다 반복). 옛 소리도 같이 둠. 기준 = 다른 게임 소리 139개와 0.57 이하로 다른 조각 8개만 고름.
# 녹음에서 자동으로 만들지 않게 wav 이름은 비움 (조용한 조각이 섞이면 아무 소리에나 울림)
NEW = "히든큐브 새 소리"
SOUNDS.append((NEW, "", "cube_new_templates.npz"))
LABEL = {NEW: "히든큐브"}                 # 화면에 보일 이름
SR, NFFT, HOP = 48000, 2048, 960          # 20ms 단위
THR_MIN, THR_MAX = 0.80, 0.98             # 0.80 아래는 오탐이 많아서 막음


def mel_fb(n=48, fmin=300, fmax=12000):
    m = lambda f: 2595 * np.log10(1 + f / 700); im = lambda v: 700 * (10 ** (v / 2595) - 1)
    pts = im(np.linspace(m(fmin), m(fmax), n + 2)); bins = np.floor((NFFT + 1) * pts / SR).astype(int)
    fb = np.zeros((n, NFFT // 2 + 1))
    for i in range(n):
        a, b, c = bins[i], bins[i + 1], bins[i + 2]
        for k in range(a, b): fb[i, k] = (k - a) / max(b - a, 1)
        for k in range(b, c): fb[i, k] = (c - k) / max(c - b, 1)
    return fb


FB = mel_fb(); WIN = np.hanning(NFFT)


def logmel(x):
    n = 1 + (len(x) - NFFT) // HOP
    if n <= 0: return np.zeros((FB.shape[0], 0))
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    S = np.abs(np.fft.rfft(x[idx] * WIN, axis=1)) ** 2
    return np.log10(FB @ S.T + 1e-12)


def load_wav(path):
    w = wave.open(str(path)); ch = w.getnchannels()
    return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, ch).astype(float).mean(1) / 32768


def prep(T):
    t = T - T.mean(); return t / (np.linalg.norm(t) + 1e-9)


def ncc_all(T, X):
    t = prep(T); b, w = T.shape; out = []
    for i in range(X.shape[1] - w + 1):
        p = X[:, i:i + w]; p = p - p.mean(); out.append(float((t * p).sum() / (np.linalg.norm(p) + 1e-9)))
    return np.array(out)


def build_templates(near_path, far_path=None, length=0.4, step=0.2):
    """큐브 소리 한 바퀴(반복 주기) 전체를 0.2초 간격으로 잘라 여러 개의 기준 소리를 만듦.
    → 소리 주기 중 어느 순간에 들어가도 바로 알아챔.
    먼 곳 녹음이 있으면, 먼 곳에서도 비슷하게 들리는 조각은 기준을 자동으로 높임."""
    M = logmel(load_wav(near_path)); fps = SR / HOP; L = int(length * fps)
    flux = np.maximum(np.diff(M, axis=1), 0).sum(0); e = flux - flux.mean()
    ac = np.correlate(e, e, "full")[len(e) - 1:]
    lo, hi = int(2 * fps), min(int(12 * fps), len(ac) - 1)
    per = int(np.argmax(ac[lo:hi]) + lo)
    c0 = int(np.argmax(flux[: max(per, 1)]))
    if c0 + per + L >= M.shape[1]: c0 = 0
    starts = [c0 + o for o in range(0, per, int(step * fps)) if c0 + o + L <= M.shape[1]]
    keep = []
    for st in starts:
        sc = ncc_all(M[:, st:st + L], M); sc[max(0, st - 10):st + 10] = -1
        if sc.max() >= 0.85: keep.append(st)
    if len(keep) >= max(3, len(starts) // 3): starts = keep
    Ts = np.stack([M[:, st:st + L] for st in starts])
    extra = np.zeros(len(Ts))
    if far_path and Path(far_path).exists():
        Mf = logmel(load_wav(far_path))
        extra = np.array([ncc_all(T, Mf).max() + 0.08 for T in Ts])
    return Ts, extra, per / fps


def band_db(x):
    """1.5~9kHz 대역 음량(dB). 큐브 바로 옆 녹음의 이 값이 거리 0 기준."""
    n = 2400; vals = []
    for i in range(0, len(x) - n, n):
        F = np.fft.rfft(x[i:i + n] * np.hanning(n)); fr = np.fft.rfftfreq(n, 1 / SR)
        vals.append(10 * np.log10((np.abs(F[(fr > 1500) & (fr < 9000)]) ** 2).sum() + 1e-12))
    return float(np.median(vals)) if vals else None


class Listener(threading.Thread):
    """스피커로 나가는 소리를 0.05초씩 받아 큐에 넣음"""
    def __init__(self, q):
        super().__init__(daemon=True); self.q = q; self.running = True

    def run(self):
        import ctypes
        com = False
        try:
            import soundcard as sc               # 처음 import 할 때만 COM 을 준비함 (그보다 먼저 준비하면 오류로 봄)
            com = ctypes.windll.ole32.CoInitializeEx(None, 0) >= 0      # 스레드마다 필요 — 없으면 껐다 켤 때 0x800401f0 오류 (12-20)
            while self.running:                  # 기본 스피커가 바뀌거나(헤드셋 꽂기 등) 장치가 끊기면 새 기본 스피커로 다시 엶 (12-20)
                try:
                    spk = sc.default_speaker()
                    mic = sc.get_microphone(id=str(spk.id), include_loopback=True)
                    self.q.put(("info", (spk.name, spk.channels)))
                    with mic.recorder(samplerate=SR, channels=2) as r:
                        n = 0
                        while self.running:
                            self.q.put(("audio", r.record(numframes=2400).astype(np.float32)))
                            n += 1
                            if n % 40 == 0 and sc.default_speaker().id != spk.id:      # 2초마다 확인
                                break
                except Exception as e:
                    self.q.put(("error", f"스피커 소리를 못 들어요. 3초마다 다시 시도해요 ({e})"))
                    for _ in range(30):
                        if self.running: time.sleep(0.1)
        except Exception as e:
            self.q.put(("error", f"소리 캡처 실패: {e}"))
        finally:
            if com:
                import gc
                spk = mic = r = None                                 # 장치를 먼저 놓고 COM 정리
                gc.collect()
                ctypes.windll.ole32.CoUninitialize()


class CubeDetector:
    """감지 엔진. cfg(dict)의 threshold·beep·log_on 을 읽음. on_overlay(state, pan, dist) 로 게임 위 아이콘을 바꿈.
    data_dirs: 기준 파일(npz)·녹음(wav)을 찾을 폴더들 (앞쪽 우선, 새로 만든 기준은 첫 폴더에 저장)."""

    def __init__(self, data_dirs, log_dir, cfg, on_overlay=None):
        self.dirs = [Path(d) for d in data_dirs]
        self.logdir = Path(log_dir)
        self.cfg = cfg
        self.on_overlay = on_overlay or (lambda *a: None)
        self.lock = threading.Lock()
        self.st = dict(status="준비 중…", level="idle", peak=0.0, who="", pan=0.0, pan_text="", dist="",
                       dist_db=None, info="", device="", channels=2, error="", msg="", can_rebuild=False)
        self.sounds = []
        self.load_all()
        self.buf = np.zeros(0, np.float32); self.frames = np.zeros((FB.shape[0], 0))
        self.score_hist = []; self.last_hit = 0; self.alerting = False; self.who = None
        self.ring = np.zeros((0, 2), np.float32); self.pan = 0.0; self.pan_e = [1e-12, 1e-12]; self.lvl_e = 0.0
        self.log_state = "idle"; self.last_clip = 0; self.last_log = 0
        self.q = queue.Queue(); self.lis = None; self.running = False

    # --- 설정 값 ---
    def thr(self):
        return min(THR_MAX, max(THR_MIN, float(self.cfg.get("threshold", 0.85))))

    def set(self, **kw):
        with self.lock:
            self.st.update(kw)

    def snapshot(self):
        with self.lock:
            return dict(self.st)

    # --- 기준 소리 ---
    def find(self, name):
        for d in self.dirs:
            if (d / name).exists(): return d / name
        return None

    def load_all(self, rebuild=False):
        sounds, info, ref_db = [], [], {}
        far = self.find("cube_far.wav"); out = self.dirs[0]
        for name, wav, npz in SOUNDS:
            wp, zp = self.find(wav) if wav else None, self.find(npz)
            if (rebuild or not zp) and wp:
                T, extra, period = build_templates(wp, far); db = band_db(load_wav(wp))
                zp = out / npz
                np.savez(zp, T=T, extra=extra, period=period, ref_db=np.nan if db is None else db)
            elif zp:
                z = np.load(zp); T, extra = z["T"], z["extra"]
                db = float(z["ref_db"]) if "ref_db" in z.files else (band_db(load_wav(wp)) if wp else None)
                if db is not None and np.isnan(db): db = None
            else:
                continue
            t = T - T.mean(axis=(1, 2), keepdims=True)
            tn = t / (np.linalg.norm(t.reshape(len(t), -1), axis=1)[:, None, None] + 1e-9)
            sounds.append([name, tn, extra, T.shape[2]])
            ref_db[name] = db
            info.append(f"{name} {len(T)}조각")
        self.sounds, self.ref_db = sounds, ref_db
        self.W = max(s[3] for s in sounds) if sounds else 20
        self.set(info=" · ".join(info), can_rebuild=any(w and self.find(w) for _, w, _ in SOUNDS))
        if not sounds:
            self.set(status="기준 소리 없음", error="데이터\\데바가이드 에 cube_templates.npz 가 없어요.")

    def rebuild(self):
        try:
            self.load_all(rebuild=True)
            self.set(msg=f"기준 소리를 다시 만들었어요. {self.st['info']}")
        except Exception as e:
            self.set(msg=f"기준 다시 만들기 실패: {e}")

    # --- 실행 ---
    def start(self):
        if not self.sounds or self.running: return
        self.running = True
        self.gen = getattr(self, "gen", 0) + 1     # 껐다 바로 켜도 옛 감시 스레드는 스스로 끝남
        self.q = queue.Queue()
        self.lis = Listener(self.q); self.lis.start()
        threading.Thread(target=self.loop, args=(self.gen, self.q), daemon=True).start()
        self.set(status="감시 중", level="idle", error="")

    def stop(self, off=False):
        self.running = False
        if self.lis: self.lis.running = False
        if off:                                    # 사용자가 끔 (화면 버튼)
            self.alerting = False
            self.set(status="꺼짐", level="off", peak=0.0, pan_text="", dist="", dist_db=None)

    def loop(self, gen=0, q=None):
        q = q or self.q
        while self.running and getattr(self, "gen", 0) == gen:
            try:
                kind, v = q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if kind == "audio": self.feed_stereo(v)
                elif kind == "info": self.set(device=str(v[0]), channels=int(v[1]), error="")
                elif kind == "error": self.set(status="오류", level="error", error=v)
            except Exception as e:
                self.set(error=f"분석 오류: {e}")

    # --- 좌우 방향·거리 ---
    def feed_stereo(self, d):
        self.ring = np.concatenate([self.ring, d])[-SR * 20:]          # 최근 20초 소리 보관 (스테레오)
        F = np.fft.rfft(d * np.hanning(len(d))[:, None], axis=0)
        fr = np.fft.rfftfreq(len(d), 1 / SR); band = (fr > 1500) & (fr < 9000)
        eL = float((np.abs(F[band, 0]) ** 2).sum()); eR = float((np.abs(F[band, 1]) ** 2).sum())
        a = 0.15                                                       # 약 0.3초 평균
        self.pan_e = [(1 - a) * self.pan_e[0] + a * eL, (1 - a) * self.pan_e[1] + a * eR]
        self.pan = 10 * np.log10((self.pan_e[1] + 1e-12) / (self.pan_e[0] + 1e-12))   # +면 오른쪽
        m = d.mean(axis=1); Fm = np.fft.rfft(m * np.hanning(len(m)))   # 거리용: 약 1초 평균 대역 음량
        e = float((np.abs(Fm[band]) ** 2).sum())
        self.lvl_e = 0.93 * self.lvl_e + 0.07 * e if self.lvl_e else e
        self.feed(d.mean(axis=1))

    def dist(self):
        """큐브 바로 옆 녹음 대비 음량 차이 → 대략적인 거리 단계"""
        ref = self.ref_db.get(self.who)
        if ref is None or not self.lvl_e: return None, ""
        dd = 10 * np.log10(self.lvl_e + 1e-12) - ref
        if dd >= -3: lab = "바로 근처"
        elif dd >= -8: lab = "가까움"
        elif dd >= -14: lab = "조금 멂"
        else: lab = "멂"
        return float(dd), lab

    def pan_text(self):
        p = self.pan
        if abs(p) < 1.5: return "정면 또는 뒤"
        return f"{'오른쪽' if p > 0 else '왼쪽'} {'많이' if abs(p) >= 4 else '조금'}"

    # --- 패턴 비교 ---
    def feed(self, x):
        self.buf = np.concatenate([self.buf, x])
        n = 1 + (len(self.buf) - NFFT) // HOP
        if n > 0:
            M = logmel(self.buf[:NFFT + HOP * (n - 1)])
            self.buf = self.buf[HOP * n:]
            self.frames = np.concatenate([self.frames, M], axis=1)[:, -(self.W + 60):]
        if self.frames.shape[1] < self.W: return
        n = self.frames.shape[1]
        thr = self.thr(); best, who = -1.0, None; per_sound = {}
        for name, tn, extra, W in self.sounds:
            P = np.stack([self.frames[:, i:i + W] for i in range(max(0, n - W - 4), n - W + 1)])
            P = P - P.mean(axis=(1, 2), keepdims=True)
            P = P / (np.linalg.norm(P.reshape(len(P), -1), axis=1)[:, None, None] + 1e-9)
            sc = np.einsum("kbw,pbw->kp", tn, P).max(axis=1)        # 조각별 최고 유사도
            adj = sc - (np.maximum(thr, extra) - thr)                # 조각별 기준을 맞춘 점수
            b = float(adj.max())
            per_sound[name] = (round(b, 3), int(np.argmax(adj)))
            if b > best: best, who = b, name
        level = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)
        self.score_hist = (self.score_hist + [(best, who)])[-40:]      # 최근 2초
        peak, top = max(self.score_hist, key=lambda t: t[0])
        if peak >= thr - 0.08 or not self.alerting: self.who = top      # 울린 뒤 소리가 잠깐 빌 때 이름(대형·일반)이 안 바뀌게
        now = time.time()
        self.log_tick(now, best, who, per_sound, level, peak)
        if peak >= thr:
            if not self.alerting:
                self.alerting = True; self.alert_start()
            self.last_hit = now
        elif self.alerting and now - self.last_hit > (7 if self.who == BIG else 3):      # 대형은 10초마다 약 5초 조용해서 옆에 있어도 깜빡였음 (12-21)
            self.alerting = False
        self.update_state(peak, thr)

    def update_state(self, peak, thr):
        near = peak >= thr - 0.08
        active = self.alerting or near
        dd, lab = self.dist() if active else (None, "")
        big = self.who == BIG
        if self.alerting:
            level, status, ov = ("alert_big" if big else "alert"), f"{LABEL.get(self.who, self.who)} 근처!", ("alert_big" if big else "alert")
        elif near:
            level, status, ov = "near", "가까워지는 중…", "near"
        else:
            level, status, ov = "idle", "감시 중", "idle"
        if not self.running:                       # 막 끈 뒤에 남은 소리 조각이 '꺼짐'을 덮어쓰지 않게
            return
        self.set(status=status, level=level, peak=round(float(peak), 3), who=LABEL.get(self.who, self.who) or "",
                 pan=round(float(self.pan), 1) if active else 0.0, pan_text=self.pan_text() if active else "",
                 dist=lab, dist_db=None if dd is None else round(dd))
        self.on_overlay(ov, self.pan if active else 0.0, lab)

    def alert_start(self):
        if self.cfg.get("beep"):
            try:
                import winsound
                threading.Thread(target=lambda: [winsound.Beep(1800, 180) for _ in range(3)], daemon=True).start()
            except Exception:
                pass

    # --- 로그 ---
    def log_tick(self, now, best, who, per_sound, level, peak):
        thr = self.thr(); full = self.cfg.get("log_on", True)      # full = 분석용 점수·소리까지. 화면 '기록'에 쓰는 바뀐 순간은 늘 적음
        state = "alert" if self.alerting else ("near" if peak >= thr - 0.08 else "idle")
        if state != self.log_state:                       # 상태가 바뀌면 기록 + 6초 뒤 소리 저장
            self.write_log({"event": "state", "from": self.log_state, "to": state, "who": LABEL.get(self.who, self.who)})
            if full and state in ("near", "alert") and now - self.last_clip > 20:
                self.last_clip = now
                threading.Timer(6, lambda st=state: self.save_clip(st)).start()
            self.log_state = state
        if full and best >= thr - 0.15 and now - self.last_log >= 0.25:
            self.last_log = now
            self.write_log({"best": round(best, 3), "who": who, "level_db": round(float(level), 1),
                            "sounds": per_sound, "thr": thr})

    def write_log(self, d):
        try:
            self.logdir.mkdir(parents=True, exist_ok=True)
            d = {"time": time.strftime("%Y-%m-%d %H:%M:%S") + f".{int(time.time() * 10) % 10}", **d}
            with (self.logdir / f"cube_log_{time.strftime('%Y%m%d')}.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def save_clip(self, tag="manual"):
        try:
            self.logdir.mkdir(parents=True, exist_ok=True)
            fn = self.logdir / f"clip_{time.strftime('%Y%m%d_%H%M%S')}_{tag}.wav"
            pcm = (np.clip(self.ring, -1, 1) * 32767).astype("<i2")
            with wave.open(str(fn), "wb") as w:
                w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
            self.write_log({"event": "clip", "file": fn.name, "tag": tag})
            if tag == "manual": self.set(msg=f"저장됨: {fn.name}")
        except Exception as e:
            self.set(msg=f"저장 실패: {e}")

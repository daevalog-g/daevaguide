"""캐릭터 세팅: 게임 패킷을 직접 읽어서 (읽기만, 게임에 입력 없음) 접속한 캐릭터의 스킬 레벨·특화·스티그마를 저장.
- 0x3633 접속: 캐릭터 이름 / 0x5100 접속: 배운 스킬 전부 + 레벨 / 0x3900 접속: 액티브·스티그마의 켠 특화 (5칸 다 켜짐 = 스티그마)
- 접속 패킷은 0x3633 보다 먼저 올 때도 있어서 잠깐 모아 뒀다가 이름이 오면 붙임
"""
import json
import re
import threading
import time
from collections import Counter

import pet_parse
import paths
from paths import load_json, log_error, save_json

DIR = paths.DATA / "데바가이드" / "characters"
NEAR = 5                      # 0x3633 과 이 초 안이면 같은 접속 (녹화: 0x5100·0x3900 이 0x3633 보다 2ms 먼저 옴)
PEND = 30                     # 0x3633 전에 모아 둔 접속 패킷을 붙이는 시간 (0x5611·0xE28C·0x5672 는 6초 먼저 옴, 12-18 녹화)
LOGIN_OPS = (0x3633, 0x5100, 0x3900, 0x5611, 0xE28C, 0x5672, 0x5679)
# 게임 중 바꿈 (12-19): 0x561B 아이템 갱신 = 낀 아이템 기록 1개 ([uid 7][00][u32 종류][u32 개수][u32 0][0b][u8 칸]…, 0x5611 과 같은 모양;
# 스킬 상태 바뀜 (12-20): 0x3813 [01][u32 스킬][u32 스킬][합계][기본][데바니온][0][추가1][추가2]… = 레벨, 0x380F [01][u32 특화까지 붙은 코드][합계]… = 켜진 특화
#   → 0x3801 [0×3][u32 코드] = 내가 쓴 스킬 (나만 옴) 에도 같은 코드가 있어서, 한 번 쓰면 확실히 맞춰짐
SKILL_OPS = (0x3813, 0x380F, 0x3801)
LIVE_OPS = (0x561B, 0x5676) + SKILL_OPS
# 내 전체 스탯 0x3649 [u16 0][varint 개수]{[u16 번호][i32 값]} = 이름(0x3633) 0.2초쯤 뒤, 바뀐 스탯 0x364A [u16 내 번호][varint 개수]{같음}.
#   내 번호 = 0x3633 맨 앞 varint (12-20 녹화 12,642번 같음, 다른 67번은 전부 다음 캐릭터 이름이 오기 전 것 → 버림) [확인]
STAT_OPS = (0x3649, 0x364A)
PET_OPS = (0x9000, 0x9018, 0xE290)                # 펫 이해도 (pet_parse.py): 접속 때 전체(이름 바로 앞) · 분석 결과 · 프리셋 바꿈
PET_FILE = paths.DATA / "데바가이드" / "pets.json"
# 전투력 0x3656 [i64] (12-25: 데바니온 안내를 꺼도 읽히게 여기서도 받음). 접속 때 순서 = 전투력(계산 중 값) → 0xE28C → 전투력 두 번 → 이름(0x3633)
#   (12-15~12-18 녹화 9번 모두 같음, 처음 값은 0xE28C 보다 0.1~0.5초 먼저) → 이름이 오기 전 것은 새 캐릭터 것, 0xE28C 바로 앞 값은 버림
CP_OP = 0x3656
CP_WAIT = 2                   # 전투력이 이만큼 조용한 뒤에 저장 (그 안에 0xE28C 가 오면 다음 캐릭터 것이라 버림)
CP_FILE = paths.DATA / "데바가이드" / "cp.json"
HC_FILE = paths.DATA / "데바가이드" / "hit_crit.json"


def hit_crit(s):
    """
    합계 = 스탯창 명중 + PVE 명중 + 막기 관통 / 스탯창 치명타 + 전방(또는 후방) 치명타"""
    g = lambda k: s.get(k, 0)
    return {"hit": int((g(318) + g(104)) * (1 + (g(5) + g(8)) / 1000)), "pve": g(110), "pen": g(256),
            "crit": int(g(128) * (1 + (g(5) + g(14)) / 1000)), "front": g(591), "back": g(100),
            "hard": g(443)}
_LIVE_REC = re.compile(rb"(?s)(?=(.{7})\x00.{4}\x01\x00\x00\x00\x00\x00\x00\x00([\x0b\x0e])(.))")
SLOTS = {1: "무기", 2: "가더", 3: "투구", 4: "견갑", 5: "흉갑", 6: "각반", 7: "장갑", 8: "장화", 19: "망토",
         10: "목걸이", 11: "귀걸이1", 12: "귀걸이2", 13: "반지1", 14: "반지2", 15: "팔찌1", 16: "팔찌2",
         18: "브로치1", 20: "브로치2", 25: "인장1", 26: "인장2", 9: "펜던트", 22: "아뮬렛", 17: "허리띠",
         23: "룬1", 24: "룬2"}


def _name_end(b, i):
    """아이템 기록의 각인 이름이 끝나는 자리. 이름 길이 앞에 1바이트가 더 있을 때가 있음 (그걸 길이로 읽으면 이름 글자를 강화로 잘못 읽음: 반지 +148, 12-25)"""
    for j in (i, i + 1):
        n = b[j] if j < len(b) else 0
        if n and not any(b[j + 1 + n:j + 9 + n]):
            try:
                if bytes(b[j + 1:j + 1 + n]).decode("utf-8").isprintable():
                    return j + 1 + n
            except UnicodeDecodeError:
                pass
    return i + 2 if b[i] else i + 1                # 이름 없음


def spec_of(code):
    """8자리 스킬 코드 → 켠 특화 번호 (끝 0 앞 세 자리, 0 은 빈칸). 끝자리가 0 이 아니면 모르는 코드"""
    if code % 10:
        return None
    return sorted({int(d) for d in str(code // 10 % 1000) if d != "0"})


def guess_class(ids):
    c = Counter(i[:2] for i in ids if "11" <= i[:2] <= "19")
    return c.most_common(1)[0][0] if c else None


def load(name, strict=False):
    """기록이 없으면 None. strict = 읽고 고쳐서 다시 저장하는 곳: 파일이 있는데 못 읽으면 오류를 냄 (빈 기록으로 덮어쓰지 않게)"""
    try:
        d = load_json(DIR / f"{name}.json")
    except OSError:
        log_error("char_watch.load")
        if strict:
            raise
        return None
    try:
        return d and _tidy(d)
    except Exception:
        log_error("char_watch.tidy")
        return d


def _tidy(d):
    """예전에 저장된 기록 손보기: 엉뚱한 날개 번호(12-20 전 읽기 오류)는 '안 읽음'으로, 그때 몰랐던 옵션 번호(#243)는 지금 아는 이름으로"""
    w = d.get("wing")
    if w and w.get("id") and not 30_000_000 <= w["id"] < 31_000_000:
        d["wing"] = None
    import soul_parse as SP
    st = SP.names()[0]
    for o in [o for a in d.get("arcana_opt") or [] if a for o in a["opts"]] + \
             [o for g in (d.get("gear") or {}).values() for o in g.get("soul") or []]:
        nm = st.get(o["n"][1:]) if o["n"].startswith("#") else None
        if nm:
            o["n"], o["v"] = nm[0], f"{float(o['v']) / nm[1]:g}"
        elif o["n"] == "전투 행동력 자연 회복":       # 12-20 잠깐 쓴 틀린 이름
            o["n"] = "행동력 자연 회복"
        else:
            o["n"] = SP.SHORT.get(o["n"], o["n"])         # 예전 긴 이름으로 저장된 것
    return d


def save(name, d):
    DIR.mkdir(parents=True, exist_ok=True)
    save_json(DIR / f"{name}.json", d, indent=1)


def list_chars():
    out = []
    for f in sorted(DIR.glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({"name": d["name"], "cls": d.get("cls"), "ts": d.get("ts", ""), "src": d.get("src", "")})
        except Exception:
            pass
    out.sort(key=lambda r: r["ts"], reverse=True)
    return out


def skills_from_codes(codes):
    """{8자리 코드: 레벨} → 레벨 {4자리: 레벨}, 특화 {4자리: [번호]}"""
    lv, spec = {}, {}
    for code, v in codes.items():
        code = int(code)
        if not 10_000_000 <= code < 100_000_000:     # 4900202 같은 7자리 = 모르는 코드
            continue
        sid = str(code // 10000)
        lv[sid] = max(lv.get(sid, 0), int(v))
        sp = spec_of(code)
        if sp:
            spec[sid] = sp
    return lv, spec




class CharWatch:
    def __init__(self, on_change=None):
        self.on_change = on_change or (lambda name: None)
        self.cur, self.cur_ts = None, 0
        self.codes = {}                           # 스킬 → 마지막에 본 코드·레벨 (같은 건 건너뜀)
        self.loading = 0                          # 접속 패킷(0xE28C)이 온 시각: 이름이 올 때까지 스킬 상태는 새 캐릭터 것일 수 있어 안 적음
        self.stats, self.ent = {}, None           # 지금 캐릭터 스탯, 내 번호
        self.on_pet = lambda: None                # 펫 이해도가 바뀌면 화면에 바로 알림 (daevaguide.py)
        self.pet_last = None                      # 방금 분석한 것 {"seq", "names", "race", "no", "ch": 바뀐 줄, "t"}
        self.pets = None                          # {이름: {"ts", "act", "r": parse_all 결과}} (pets.json)
        self.hc = None                            # {이름: 명중·치명타} (hit_crit.json)
        self._hc_timer = None
        self.cps = None                           # {이름: {"cp", "ts"}} (cp.json)
        self._cp_new, self._cp_timer = None, None # 저장을 기다리는 (이름, 전투력)
        self.pending = []                         # [(시각, 종류, 내용)] 이름 오기 전 접속 패킷
        self._status = ""                         # 비어 있으면 패킷 허브 상태를 보여 줌
        self._error = ""
        self.lock = threading.Lock()

    @property
    def status(self):
        import packet_hub
        return self._status or packet_hub.hub().status

    @status.setter
    def status(self, v):
        self._status = v

    @property
    def error(self):
        import packet_hub
        return self._error or packet_hub.hub().error

    # ---------- 패킷 (받기·압축 풀기는 packet_hub, 여기는 접속 패킷 6개만 구독) ----------
    def start(self):
        threading.Thread(target=self._start, daemon=True, name="char_watch").start()

    def _start(self):
        try:
            import cp_watch as cw
            import packet_hub
        except Exception:
            log_error("char_watch import")
            self._error = "게임을 읽을 준비를 못 했어요. Npcap이 설치돼 있는지 봐 주세요."
            return
        packet_hub.hub().subscribe(LOGIN_OPS + LIVE_OPS + STAT_OPS + PET_OPS + (CP_OP,), lambda op, body: self.on_op(op, body, cw), "char_watch")

    def reset(self):
        """기능을 끔 → 접속 캐릭터를 잊음 (끈 사이 캐릭터가 바뀌면 다른 캐릭터에 저장될 수 있어서)"""
        with self.lock:
            self.cur, self.cur_ts, self.pending = None, 0, []
            self.codes, self.loading = {}, 0
            self.stats, self.ent = {}, None
            self._cp_new = None
        self._status = ""

    # ---------- 펫 이해도 ----------
    def pet_all(self):
        with self.lock:
            if self.pets is None:
                try:
                    self.pets = load_json(PET_FILE, {})
                except OSError:                    # 못 읽음 → None 그대로 (다음에 다시 읽음, 그동안 저장 안 함)
                    log_error("char_watch.pet_load")
                    return {}
            return self.pets

    def _pet_save(self, name, r=None, act=None):
        """이해도는 계정 공용 → 지금까지 같은 값이던 캐릭터(= 같은 계정)도 같이 바꿈. act(쓰는 프리셋)는 이 캐릭터만"""
        pets = self.pet_all()
        with self.lock:
            if self.pets is None:                  # 저장된 것을 못 읽었음 → 덮어쓰지 않음
                return
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            old = (pets.get(name) or {}).get("r")
            if r is None:
                r = old
            if not r:
                return
            same = [n for n, p in pets.items() if old and p.get("r") == old and any(x["p"] for x in old.values())] if r != old else []
            for n in {name, *same}:
                pets[n] = {**(pets.get(n) or {}), "r": r, "ts": now}
            if act:
                pets[name]["act"] = act
            d = json.loads(json.dumps(pets))
        try:
            save_json(PET_FILE, d)
        except Exception:
            log_error("char_watch.pet_save")
        self.on_pet()

    def _pet_live(self, op, body):
        if op == 0xE290:
            if len(body) >= 4 and body[2] == 6 and 1 <= body[3] <= 10:
                self._pet_save(self.cur, act=body[3])
            return
        one = pet_parse.parse_one(body)
        if not one:
            try:
                f = PET_FILE.with_name("pet_unknown.jsonl")
                if not f.exists() or f.stat().st_size < 200_000:
                    with open(f, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "op": hex(op), "hex": body.hex()}) + "\n")
            except Exception:
                log_error("char_watch.pet_unknown")
            return
        old = (self.pet_all().get(self.cur) or {}).get("r")
        if one and old:                            # 접속 때 전체를 읽은 뒤에만 (한 프리셋만 있으면 나머지가 빈 것처럼 보임)
            race, no, sl = one
            r = json.loads(json.dumps(old))
            was = r.setdefault(race, {"lv": 0, "p": {}})["p"].get(no) or []
            now = was + [[0, 0, 0] for _ in range(max(9, max(sl) + 1) - len(was))]
            ch = [i for i, x in sl.items() if i >= len(was) or x != was[i]]
            for i, x in sl.items():                # 잠근 줄은 안 오니 다시 뽑은 줄만 바꿈
                now[i] = x
            r[race]["p"][no] = now
            names = [n for n, p in self.pet_all().items() if p.get("r") == old]
            self.pet_last = {"seq": (self.pet_last or {}).get("seq", 0) + 1, "names": names, "race": race, "no": no,
                             "ch": ch, "t": time.time()}
            self._pet_save(self.cur, r)

    # ---------- 명중·치명타 ----------
    def hc_all(self):
        with self.lock:
            if self.hc is None:
                try:
                    self.hc = load_json(HC_FILE, {})
                except OSError:
                    log_error("char_watch.hc_load")
                    return {}
            return self.hc

    def _stat(self, op, body, cw):
        hc = self.hc_all()
        n, k = cw.read_varint(body, 2)
        p, got = 2 + k, {}
        for _ in range(n or 0):
            if p + 6 > len(body):
                break
            got[int.from_bytes(body[p:p + 2], "little")] = int.from_bytes(body[p + 2:p + 6], "little", signed=True)
            p += 6
        with self.lock:
            if not self.cur:
                return
            if op == 0x3649:
                if len(got) <= 20:
                    return
                self.stats = got
            elif not self.stats or cw.read_varint(body, 0)[0] != self.ent:
                return
            else:
                self.stats.update(got)
            new = hit_crit(self.stats)
            old = hc.get(self.cur) or {}
            if self.hc is None or all(old.get(a) == b for a, b in new.items()):
                return
            hc[self.cur] = {**new, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
            if self._hc_timer:                     # 전투 중엔 버프로 자주 바뀜 → 5초에 한 번만 파일로
                return
            self._hc_timer = threading.Timer(5, self._hc_save)
            self._hc_timer.daemon = True
            self._hc_timer.start()

    def _hc_save(self):
        with self.lock:
            self._hc_timer = None
            d = {k: dict(v) for k, v in (self.hc or {}).items()}
        try:
            save_json(HC_FILE, d, indent=1)
        except Exception:
            log_error("char_watch.hc_save")

    # ---------- 전투력 ----------
    def cp_all(self):
        with self.lock:
            if self.cps is None:
                try:
                    self.cps = load_json(CP_FILE, {})
                except OSError:
                    log_error("char_watch.cp_load")
                    return {}
            return self.cps

    def _cp(self, body, now):
        cp = int.from_bytes(body[:8], "little", signed=True) if len(body) >= 8 else 0
        if not 0 < cp < 100_000_000:
            return
        with self.lock:
            if now - self.loading < PEND:          # 접속 중 → 이름이 오면 붙임
                self.pending = [p for p in self.pending if p[1] != "cp"] + [(now, "cp", cp)]
            elif self.cur:
                self._cp_wait(self.cur, cp)

    def _cp_wait(self, name, cp):                  # lock 안에서 부름
        self._cp_new = (name, cp)
        if self._cp_timer:
            self._cp_timer.cancel()
        self._cp_timer = threading.Timer(CP_WAIT, self._cp_save)
        self._cp_timer.daemon = True
        self._cp_timer.start()

    def _cp_save(self):
        cps = self.cp_all()
        with self.lock:
            new, self._cp_new = self._cp_new, None
            if not new or self.cps is None:        # 버려진 값, 또는 저장된 것을 못 읽음 → 덮어쓰지 않음
                return
            cps[new[0]] = {"cp": new[1], "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
            d = {k: dict(v) for k, v in cps.items()}
        try:
            save_json(CP_FILE, d, indent=1)
        except Exception:
            log_error("char_watch.cp_save")

    def on_op(self, op, body, cw):
        now = time.time()
        if op == CP_OP:
            self._cp(body, now)
            return
        if op in STAT_OPS:
            self._stat(op, body, cw)
            return
        if op in PET_OPS and op != 0x9000:
            if self.cur:
                self._pet_live(op, bytes(body))
            return
        if op == 0xE28C:
            with self.lock:
                self.loading, self._cp_new = now, None        # 바로 앞에 온 전투력은 다음 캐릭터 것 → 버림
        if op in LIVE_OPS:
            if self.cur and not (op in SKILL_OPS and now - self.loading < PEND):
                try:
                    self._live(op, bytes(body))
                except Exception:
                    log_error("char_watch.live")
            return
        if op == 0x3633:
            name = self._name(body, cw)
            if not name:
                return
            with self.lock:
                if name != self.cur:
                    self.stats = {}
                self.ent = cw.read_varint(body, 0)[0]
                self.cur, self.cur_ts = name, now
                self.codes, self.loading = {}, 0
                pend = [(k, v) for t, k, v in self.pending if now - t < PEND]
                self.pending = []
                for k, v in pend:
                    if k == "cp":
                        self._cp_wait(name, v)
            self.status = f"{name} 접속 확인"
            eq = {k: v for k, v in pend if k in ("inv", "equip", "wings")}
            for k, v in pend:
                if k == "pet":
                    self._pet_save(name, *v)
                if k in ("skills", "specs", "titles"):
                    self._apply(name, k, v)
            if eq.get("equip") or eq.get("wings"):
                self._apply(name, "login_equip", (eq.get("equip"), eq.get("inv"), eq.get("wings")))
            return
        if op == 0x5100:
            kind, val = "skills", self._skills(body)
        elif op == 0x3900:
            kind, val = "specs", self._specs(body)
        elif op == 0x5611:
            kind, val = "inv", body                 # 장착 목록(0xE28C)과 맞춰서 읽음
        elif op == 0xE28C:
            kind, val = "equip", self._equip(body)
        elif op == 0x9000:
            r = pet_parse.parse_all(bytes(body))
            kind, val = "pet", r and (r, body[-1] if 1 <= body[-1] <= 10 else None)
        elif op == 0x5679:
            kind, val = "titles", self._titles(body, cw)
        else:
            kind, val = "wings", self._wings(body)
        if not val:
            return
        with self.lock:
            name = self.cur if self.cur and now - self.cur_ts < NEAR and kind in ("skills", "specs") else None
            if not name:
                if kind == "inv":                  # 아이템 기록(0x5611)은 여러 개로 나뉘어 올 수 있음 → 이어 붙임 (12-19: 성배가 빠져 보이던 문제)
                    old = [p[2] for p in self.pending if now - p[0] < PEND and p[1] == "inv"]
                    val = (old[-1] if old else b"") + bytes(val)
                self.pending = [p for p in self.pending if now - p[0] < PEND and p[1] != kind] + [(now, kind, val)]
        if name:
            self._apply(name, kind, val)

    @staticmethod
    def _name(body, cw):
        """0x3633 앞부분: [캐릭터 번호 varint][5바이트][이름 길이 varint][이름 UTF-8]"""
        _, k = cw.read_varint(body, 0)
        p = k + 5
        ln, k = cw.read_varint(body, p)
        p += k
        if ln and 0 < ln <= 72:
            try:
                return body[p:p + ln].decode("utf-8")
            except UnicodeDecodeError:
                return None
        return None

    @staticmethod
    def _skills(body):
        """0x5100: 스킬 하나 12바이트 [u32 코드][u8 합계][u8 기본][u8 데바니온][u8 0][u8 추가1][u8 추가2][u8 0][u8 ?]"""
        out, i = {}, 0
        while i <= len(body) - 12:
            sid = int.from_bytes(body[i:i + 4], "little")
            tot, base, dv, z, e, f = body[i + 4:i + 10]
            if 1_000_000 <= sid < 100_000_000 and z == 0 and tot and tot == base + dv + e + f:
                out[sid] = tot
                i += 12
            else:
                i += 1
        return out if len(out) >= 5 else None

    @staticmethod
    def _specs(body):
        """0x3900: [u8 개수]{[u32 스킬][u8 칸 수]{[u8 칸][u32 특화 코드|0]}} → {4자리: (켠 칸 번호들, 스티그마인지)}"""
        if not body:
            return None
        n, p, out = body[0], 1, {}
        for _ in range(n):
            if p + 5 > len(body):
                return None
            sid = int.from_bytes(body[p:p + 4], "little")
            cnt = body[p + 4]
            p += 5
            on = []
            for _ in range(cnt):
                if p + 5 > len(body):
                    return None
                code = int.from_bytes(body[p + 1:p + 5], "little")
                p += 5
                if code:                          # 칸 = 고른 순서, 켠 특화 번호는 코드 끝 0 앞 자리 (12090040 → 4)
                    on.append(code // 10 % 10)
            if not 1_000_000 <= sid < 100_000_000:
                return None
            out[str(sid // 10000)] = (sorted(on), len(on) == 5)
        return out or None

    @staticmethod
    def _equip(body):
        """0xE28C 접속 = 장착 프리셋. 장비 → 아르카나(칸 41~50) 차례로 [01][프리셋 개수]{[u8 프리셋 번호][n]{[uid 7][00][u8 칸]}}.
        뒤쪽 날개 프리셋 = 05 {[u8 1~5][u32 날개]} (첫 프리셋만 씀)"""
        groups, p = [], 0
        for _ in range(2):
            if p + 2 > len(body) or body[p] != 1 or not 1 <= body[p + 1] <= 10:
                break
            cnt, p, sets = body[p + 1], p + 2, []
            for _ in range(cnt):
                if p + 2 > len(body):
                    return None
                n = body[p + 1]
                p += 2
                if p + 9 * n > len(body):
                    return None
                one = {}
                for _ in range(n):
                    one[body[p + 8]] = bytes(body[p:p + 7])
                    p += 9
                sets.append(one)
            groups.append(sets)
        if not groups or not any(groups[0]):
            return None
        wing = next((w for m in re.finditer(rb"(?=\x05\x01(.{4})\x02.{4}\x03.{4}\x04.{4}\x05.{4})", bytes(body), re.S)
                     if 30_000_000 <= (w := int.from_bytes(m.group(1), "little")) < 31_000_000), None)
        return {"sets": groups, "slots": {k: v for g in groups for k, v in g[0].items()}, "wing": wing}

    @staticmethod
    def _titles(body, cw):
        """
        장착 3개 = 13010021·13010025·13049945 스샷 순서와 일치) [확인]"""
        n, k = cw.read_varint(body, 0)
        end = k + 4 * n
        if not 0 < n < 5000 or end > len(body):
            return None
        owned = [int.from_bytes(body[k + 4 * i:k + 4 * i + 4], "little") for i in range(n)]
        eq = []
        if end < len(body):
            m = body[end]
            eq = [int.from_bytes(body[end + 2 + 5 * j:end + 6 + 5 * j], "little") for j in range(m) if end + 6 + 5 * j <= len(body)]
        return {"owned": owned, "eq": eq}

    @staticmethod
    def _wings(body):
        """0x5672 접속 = 가진 날개 [u8 개수]{[u32 날개][u8 강화]} (12-18 스샷 10개·단계 일치)"""
        if not body or len(body) < 1 + 5 * body[0]:
            return None
        return {int.from_bytes(body[1 + 5 * i:5 + 5 * i], "little"): body[5 + 5 * i] for i in range(body[0])}

    @staticmethod
    def _worn_slots(equip, inv):
        """프리셋이 여럿이면 가방 기록(0x5611)에 '끼고 있음'(0b 칸)으로 적힌 것과 가장 많이 같은 프리셋 = 지금 낀 것"""
        worn = {m.group(1): m.group(3)[0] for m in _LIVE_REC.finditer(bytes(inv)) if m.group(2) == b"\x0b"}
        out = {}
        for sets in equip["sets"]:
            out.update(max(sets, key=lambda s: sum(worn.get(u) == k for k, u in s.items())))
        return out

    @staticmethod
    def _items(inv, slots):
        """0x5611 에서 장착 아이템 기록: [uid 7][00][u32 종류][u32 개수][u32 0][0b][u8 칸][00 00 00][있을 때만 1바이트 더][u8 이름 길이][이름]
        → 0 을 8~9바이트 지난 자리 = 강화+돌파 합계 (무기 +20 ◆4 = 24, 아르카나 +5 = 5)"""
        out = {}
        for slot, uid in slots.items():
            i = inv.find(uid)
            if i < 0 or i + 60 > len(inv):
                continue
            tpl = int.from_bytes(inv[i + 8:i + 12], "little")
            q = _name_end(inv, i + 25)
            v = next((inv[k] for k in (q + 8, q + 9) if k < len(inv) and inv[k]), 0)
            out[str(slot)] = {"tpl": tpl, "v": v}
        return out

    def _live_skill(self, name, op, body):
        """게임 중 특화·스킬 레벨이 바뀌면 그 스킬만 고침"""
        at = 3 if op == 0x3801 else 1
        if len(body) < (7 if op == 0x3801 else 11):
            return
        code = int.from_bytes(body[at:at + 4], "little")
        sid = str(code // 10000)
        lv = None
        if op == 0x3813:
            tot, parts = body[9], body[10:15]
            if code % 10000 or not tot or tot != sum(parts):
                return
            lv = tot
        elif op == 0x380F:
            lv = body[5]
        key = (sid, op == 0x3813)
        if self.codes.get(key) == (code, lv or self.codes.get(key, (0, 0))[1]):
            return
        self.codes[key] = (code, lv or 0)
        d = load(name)
        if not d:
            return
        hit = False
        if lv and sid in d.get("levels", {}) and d["levels"][sid] != lv:
            d["levels"][sid] = lv
            hit = True
        on = spec_of(code) if op != 0x3813 else None
        old = (d.get("spec") or {}).get(sid)
        if on is not None and old is not None and sid not in (d.get("stigma") or []) and on != sorted(old):
            # 세 번째 특화 칸은 20레벨부터 → 그 아래면 골라 둔 특화(접속 0x3900)가 코드에 다 안 나옴: 고른 것 안에 있으면 그대로 둠
            if not (set(on) < set(old) and d.get("levels", {}).get(sid, 0) < 20):
                d["spec"][sid] = on
                hit = True
        if hit:
            d["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
            save(name, d)
            self.status = f"{name} 스킬 바뀜 반영"
            self.on_change(name)

    def _live(self, op, body):
        """게임 중 장비·아르카나·날개를 바꾸면 그 칸만 고침 (다시 접속 안 해도 세팅 화면·위젯에 바로 반영)"""
        name = self.cur
        if op in SKILL_OPS:
            self._live_skill(name, op, body)
            return
        d = load(name)
        if not d:
            return
        hit = False
        if op == 0x5676 and len(body) >= 4:
            wid = int.from_bytes(body[:4], "little")
            if not 30_000_000 <= wid < 31_000_000:
                return
            lv = (d.get("wings_lv") or {}).get(str(wid))
            if d.get("wing") is None and lv is None:
                return                             # 가진 날개 목록을 아직 못 읽음 → +0 으로 잘못 보이지 않게 그대로 (다음 접속 때 채워짐)
            if (d.get("wing") or {}).get("id") != wid:
                d["wing"] = {**(d.get("wing") or {}), "id": wid, "lv": lv}
                hit = True
        elif op == 0x561B:
            import soul_parse as SP
            uids = d.setdefault("uids", {})
            for m in _LIVE_REC.finditer(body):
                uid, flag, slot, i = m.group(1), m.group(2)[0], m.group(3)[0], m.start()
                if flag == 0x0e:                   # 뺌: 내가 끼고 있던 아이템이면 그 칸을 비움
                    s0 = next((int(k) for k, v in uids.items() if v == uid.hex()), None)
                    if s0 is None:
                        continue
                    uids.pop(str(s0))
                    if 41 <= s0 <= 50:
                        for key in ("arcana", "arcana_opt"):
                            if d.get(key) and len(d[key]) > s0 - 41:
                                d[key][s0 - 41] = None
                    elif s0 in SLOTS and d.get("gear"):
                        d["gear"].pop(SLOTS[s0], None)
                    hit = True
                    continue
                uids[str(slot)] = uid.hex()
                if 41 <= slot <= 50:
                    k = slot - 41
                    arc = (d.get("arcana") or [None] * 10)[:10] + [None] * max(0, 10 - len(d.get("arcana") or []))
                    ao = (d.get("arcana_opt") or [None] * 10)[:10] + [None] * max(0, 10 - len(d.get("arcana_opt") or []))
                    it = self._items(body, {slot: uid}).get(str(slot))
                    arc[k] = it["v"] if it else arc[k]
                    ao[k] = SP.arcana_lines(body, i) or ao[k]
                    d["arcana"], d["arcana_opt"] = arc, ao
                    hit = True
                elif slot in SLOTS and d.get("gear") is not None:
                    it = self._items(body, {slot: uid}).get(str(slot))
                    if not it:
                        continue
                    recs = {r["uid"]: r for r in SP.parse_item_records(body) if r.get("uid")}
                    r = recs.get(int.from_bytes(uid + b"\x00", "little"))
                    if r:
                        it["soul"] = SP.soul_lines(r)
                    d["gear"][SLOTS[slot]] = it
                    hit = True
        if hit:
            d["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
            save(name, d)
            self.status = f"{name} 장비 바뀜 반영"
            self.on_change(name)

    def _apply_equip(self, d, equip, inv, wings):
        if equip and inv:
            equip = {**equip, "slots": self._worn_slots(equip, inv)}
            items = self._items(inv, equip["slots"])
            d["gear"] = {SLOTS[int(s)]: r for s, r in items.items() if int(s) in SLOTS}
            d["arcana"] = [items.get(str(s), {}).get("v") for s in range(41, 51)]
            d["uids"] = {str(s): u.hex() for s, u in equip["slots"].items()}   # 게임 중 뺄 때(0x561B 0e) 어느 칸인지 찾기용
            try:                                   # 아르카나 옵션 (주 스탯 + 옵션 4줄)
                import soul_parse as SP
                ao = []
                for s in range(41, 51):
                    uid = equip["slots"].get(s)
                    i = bytes(inv).find(uid) if uid else -1
                    ao.append(SP.arcana_lines(bytes(inv), i) if i >= 0 else None)
                d["arcana_opt"] = ao
            except Exception:
                log_error("char_watch.arcana")
            try:                                   # 영혼 조율 줄 (장착 아이템만, 칸 이름으로)
                import soul_parse as SP
                recs = {r["uid"]: r for r in SP.parse_item_records(bytes(inv)) if r.get("uid")}
                for slot, uid in equip["slots"].items():
                    r = recs.get(int.from_bytes(uid + b"\x00", "little"))
                    if r and slot in SLOTS and SLOTS[slot] in d["gear"]:
                        d["gear"][SLOTS[slot]]["soul"] = SP.soul_lines(r)
            except Exception:
                log_error("char_watch.soul")
        if wings is not None:
            wid = (equip or {}).get("wing") or (d.get("wing") or {}).get("id")
            d["wings_lv"] = {str(k): v for k, v in wings.items()}     # 게임 중 날개 바꿈(0x5676) 때 강화 찾기용
            d["wing"] = {"id": wid, "lv": wings.get(wid) if wid else None, "owned": len(wings),
                         "best": max(wings.values()) if wings else 0}

    def _apply(self, name, kind, val, extra=None):
        try:
            d = load(name, strict=True) or {"name": name, "levels": {}, "spec": {}, "stigma": None}
        except OSError:                            # 저장된 기록을 못 읽음 → 이번 것은 버리고 기록을 지킴 (다음 접속 때 채워짐)
            return
        if kind == "login_equip":
            self._apply_equip(d, *val)
        elif kind == "titles":
            d["titles"] = val
        elif kind == "skills":
            lv, spec = skills_from_codes(val)
            d["levels"] = lv
            d["spec"] = {**{k: v for k, v in d.get("spec", {}).items() if k in lv}, **spec}
            d["cls"] = guess_class(lv)
        else:
            stig = []
            for sid, (on, is_stig) in val.items():
                if is_stig:
                    stig.append(sid)
                else:
                    d.setdefault("spec", {})[sid] = on
            d["stigma"] = sorted(stig)
            d["cls"] = d.get("cls") or guess_class(val)
        d["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
        d["src"] = "패킷"
        save(name, d)
        self.status = f"{name} 세팅 읽음"
        self.on_change(name)

"""세팅 공유 홈페이지와 주고받기.
- 올리기: 내 캐릭터 세팅 + 고른 이름(캐릭터 이름 / 랜덤 / 닉네임). 랜덤·닉네임이면 캐릭터 이름은 보내지 않음. 서버 이름·아이템 번호는 늘 안 보냄
- 비밀 열쇠(share_key.json): 처음 올릴 때 만들어 이 PC 에만 둠. 내가 올린 세팅을 고치고 지울 때 씀 → 화면·공유 코드에 안 나옴
- 가져오기: 코드로 받아서 share.py 로 한 번 더 검사
- 홈페이지 "데바가이드로 가져오기" 버튼: 이 PC 안(127.0.0.1)에서만 듣고, 우리 홈페이지가 보낸 코드만 받음. 저장은 화면에서 물어본 뒤에"""
import hashlib
import hmac
import json
import random
import re
import secrets
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import paths
import share
from paths import load_json, log_error, save_json

try:                                               # 설치판에만 있음
    from dg_ext import extra_headers
except ImportError:
    extra_headers = None

SITE = "https://daevaguide.pages.dev"               # 홈페이지 주소. 비어 있으면 공유 버튼·코드 칸이 안 보임
PORT = 47822                                       # 홈페이지 app.js 의 APP 과 같아야 함
KEY_FILE = paths.DATA / "데바가이드" / "share_key.json"
NAME_FILE = paths.DATA / "데바가이드" / "share_names.json"      # {캐릭터: {kind, name}} 마지막으로 공유한 이름 (이 PC 에만)
CODE = re.compile(r"[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}")
RACES = {"2": "지성", "3": "야성", "4": "자연", "5": "변형", "6": "특수"}
GEAR = ["무기", "가더", "투구", "견갑", "흉갑", "각반", "장갑", "장화", "망토", "목걸이", "귀걸이1", "귀걸이2", "반지1", "반지2", "팔찌1", "팔찌2",
        "브로치1", "브로치2", "인장1", "인장2", "아뮬렛", "허리띠", "펜던트"]
WORDS = ["용감한", "느긋한", "새벽", "조용한", "푸른", "졸린", "씩씩한", "날쌘", "포근한", "수줍은", "반짝이는", "든든한", "엉뚱한", "느린", "배고픈", "신나는"]
_lock = threading.Lock()


class SiteError(Exception):
    """화면에 그대로 보여 줄 글"""
    status, date = 0, None                         # 서버가 거절했을 때: 번호와 서버 시각


def random_name(cls):
    return f"{random.choice(WORDS)} {cls} {random.randrange(10000):04d}"


def code_of(text):
    """붙여넣은 글(코드나 홈페이지 주소) → 코드"""
    t = re.sub(r"\s", "", str(text or "")).upper()
    m = CODE.search(t)
    if m:
        return m[0]
    m = re.fullmatch(r"([2-9A-HJ-NP-Z]{4})([2-9A-HJ-NP-Z]{4})", t)
    return f"{m[1]}-{m[2]}" if m else None


def _key(make=False):
    with _lock:
        try:
            k = load_json(KEY_FILE, {}).get("key")
        except OSError:                            # 못 읽음 → 새로 만들면 예전 글을 못 고치게 되니 멈춤
            raise SiteError("공유 열쇠 파일을 읽지 못했어요. 잠시 뒤에 다시 해 주세요") from None
        if not k and make:
            k = secrets.token_hex(32)
            save_json(KEY_FILE, {"설명": "홈페이지에 올린 내 세팅을 고치고 지우는 비밀 열쇠예요. 남에게 주지 마세요.", "key": k})
        return k



def _call(path, body=None, key=None, site=None, head=None):
    if not SITE:
        raise SiteError("홈페이지가 아직 준비 중이에요")
    h = {"User-Agent": "daevaguide", "Accept": "application/json"}
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    if data is not None:
        h["Content-Type"] = "application/json"
    if head:                                       # 붙일 것을 직접 만든 경우 (한국어 인증)
        h.update(head(data))
    elif key:
        h["X-Key"] = key
        if data and extra_headers:
            h.update(extra_headers(key, data))
    try:
        with urllib.request.urlopen(urllib.request.Request((site or SITE) + path, data, h), timeout=12) as r:
            return json.loads(r.read(share.MAX_SIZE))
    except urllib.error.HTTPError as e:
        try:
            msg = str(json.loads(e.read(5000))["error"])[:120]
        except Exception:
            msg = "홈페이지에 잠시 문제가 생겼어요"
        err = SiteError(msg)
        err.status, err.date = e.code, e.headers.get("Date")
        raise err from None
    except (OSError, ValueError):
        raise SiteError("홈페이지에 연결하지 못했어요. 인터넷을 확인해 주세요") from None


GRADE = {"2": "영웅", "3": "유일", "4": "전승"}      # 장비 번호 다섯째 자리 = 등급 (setting.js tplGrade 와 같음). 홈페이지가 합계를 강화 + 돌파로 나눠 보여 줌


def make_body(d, cls, base, sets, names, pet=None, hit=0, crit=0, hard=0):
    """캐릭터 기록 → 홈페이지에 보일 것 + 가져가서 비교할 기준(std)"""
    std = share.from_char(d, cls, base, sets, names)
    c = std["classes"][cls]
    worn = set(d.get("stigma") or [])
    lvs = d.get("arcana") or []                    # 강화 단계는 arcana_opt 와 같은 차례
    gear = d.get("gear") or {}
    out = {
        "hit": int(hit or 0), "crit": int(crit or 0), "hard": max(0, int(hard or 0)),
        "skills": sorted(({"n": s["name"], "k": s["kind"], "lv": s["lv"], "sp": s["spec"] if s["kind"] == "액티브" else []}
                          for s in c["skills"] if s["lv"] and s["id"] not in worn and s["kind"] in ("액티브", "패시브")), key=lambda s: -s["lv"]),
        "stigma": [{"n": g["opts"][0]["name"], "lv": g["opts"][0]["lv"]} for g in c["stigma"]],
        "arcana": [{"p": a["part"], "s": a.get("set") or (sets or {}).get(a["part"]) or "", "e": e if 0 <= (e := (lvs[i] if i < len(lvs) else 0) or 0) <= 20 else None,   # 잘못 읽은 강화 단계(12-29 등불 32)면 빼고 올림
                    "o": [{"n": share._opt(o["n"]), "lv": o.get("lv") or 0} for o in a["opts"]]} for i, a in enumerate(d.get("arcana_opt") or []) if a],
        "gear": [{"p": p, "g": GRADE.get(str(gear[p].get("tpl") or "")[4:5], ""), "e": e if 0 <= (e := gear[p].get("v") or 0) <= 40 else None, "o": [share._opt(x["n"]) for x in gear[p].get("soul") or []],
                  "x": next((i for i, x in enumerate(gear[p].get("soul") or []) if x.get("x")), None)} for p in GEAR if gear.get(p)],
        "pet": None, "std": std}
    nos = sorted({int(n) for r in (pet or {}).get("r", {}).values() for n in r["p"]}) if pet else []
    if nos:
        act = pet.get("act")
        out["pet"] = {"act": act if act in nos else nos[0], "p": [{"no": n, "r": [
            {"k": k, "l": [{"n": s["n"], "v": s["v"], "g": s["g"]} for s in (pet["r"].get(r) or {"p": {}})["p"].get(str(n)) or []]} for r, k in RACES.items()]} for n in nos]}
    return out


def upload(char, cls, name, kind, cp, body):
    key = _key(make=True)
    ref = hmac.new(key.encode(), char.encode(), hashlib.sha256).hexdigest()[:32]      # 같은 캐릭터를 다시 올리면 고쳐짐 (홈페이지는 이름을 알 수 없음)
    r = _call("/api/share", {"cls": cls, "name": name, "kind": kind, "cp": int(cp or 0), "ref": ref, "body": body}, key)
    try:                                           # 다시 공유할 때 같은 이름이 골라져 있게 (추천받던 이름이 바뀌지 않게, 12-25)
        save_json(NAME_FILE, {**load_json(NAME_FILE, {}), char: {"kind": kind, "name": name}})
    except Exception:
        log_error("web_share.name")
    return r


def last_name(char):
    try:
        x = load_json(NAME_FILE, {}).get(char)
        return {"kind": x["kind"], "name": str(x["name"])[:20]} if x and x.get("kind") in ("char", "random", "nick") else None
    except Exception:
        log_error("web_share.name")
        return None


def mine():
    key = _key()
    return _call("/api/mykey", key=key)["list"] if key else []


def remove(code):
    return _call("/api/delkey", {"code": code}, _key())


def fetch(text):
    code = code_of(text)
    if not code:
        raise SiteError("코드를 다시 확인해 주세요 (예: K7M2-9QXD)")
    return code, _call(f"/api/s/{code}")


# ---------- 홈페이지 버튼 받기 ----------
def listen(on_code):
    """이 PC 안에서만. 우리 홈페이지(Origin)가 보낸 코드 모양만 받아 on_code 로 넘김"""
    if not SITE:
        return None

    class H(BaseHTTPRequestHandler):
        timeout = 5

        def _end(self, st):
            self.send_response(st)
            if self.headers.get("Origin") == SITE:
                for k, v in (("Access-Control-Allow-Origin", SITE), ("Access-Control-Allow-Headers", "content-type"), ("Access-Control-Allow-Methods", "POST"),
                             ("Access-Control-Allow-Private-Network", "true"), ("Vary", "Origin")):
                    self.send_header(k, v)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _ok(self):
            return self.path == "/import" and self.headers.get("Origin") == SITE and self.headers.get("Host") == f"127.0.0.1:{PORT}"

        def do_OPTIONS(self):
            self._end(204 if self._ok() else 403)

        def do_POST(self):
            code = None
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if self._ok() and 0 < n < 200:
                    code = str(json.loads(self.rfile.read(n)).get("code"))
            except (ValueError, AttributeError, OSError):
                pass
            good = bool(code and CODE.fullmatch(code))
            self._end(200 if good else 403)
            if good:
                on_code(code)

        def log_message(self, *a):
            pass

    try:
        s = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        log_error("web_share.listen")
        return None
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True, name="web_share").start()
    return s


def forward(code):
    """이미 켜진 데바가이드에 코드를 넘김 (daevaguide: 주소로 두 번째로 켜졌을 때)"""
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/import", json.dumps({"code": code}).encode(),
                                                      {"Origin": SITE, "Content-Type": "application/json"}), timeout=3).close()
    except (OSError, ValueError):
        log_error("web_share.forward")

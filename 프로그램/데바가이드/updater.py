"""자동 업데이트 — 깃허브 Releases 의 최신 버전을 확인하고, 사용자가 누르면 설치파일을 받아 설치한 뒤 다시 켬.
- 누르기 전에는 아무것도 받지 않음. 인터넷이 안 되면 조용히 넘어감.
- 받은 파일은 크기와 sha256 이 깃허브에 적힌 값과 같을 때만 실행함.
- 설정·기록은 exe 옆 폴더라 업데이트해도 그대로 남음."""
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from paths import DATA, FROZEN, log_error

VERSION = "1.0.6"                     # 배포할 때마다 올림 (화면 위 표시·설치파일 이름에도 씀)
REPO = "daevalog-g/daevaguide"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"
DL = f"https://github.com/{REPO}/releases/download/"     # 설치파일은 이 주소에서만 받음
UA = {"User-Agent": "DAEVA-GUIDE"}

# state: "" / downloading / ready / installing / error
UP = {"latest": "", "url": "", "dl": "", "size": 0, "sha256": "", "state": "", "pct": 0, "file": "", "err": "", "notes": []}

# 업데이트하고 처음 켜질 때 한 번 보여 줄 "바뀐 것" (인터넷 없이도 보이게 프로그램 안에 둠). 화면에서 달라지는 것만 쉬운 말로
CHANGES = {
    "1.0.6": [
        "딜미터기 탭을 추가했습니다. 보스전에서 게임 위 창에 파티원 딜 순위가 나오고, 다음 보스전까지 결과가 남습니다",
        "딜미터기 이름 옆에 전투력이 보이도록 추가했습니다",
        "딜미터기에서 사람을 누르면 스킬마다 딜·쓴 횟수·치명타·강타와 버프 유지 시간을 볼 수 있습니다",
        "직업마다 중요한 효과를 얼마나 잘 유지했는지, 세게 치는 방법과 흔한 실수를 보여 줍니다",
        "허수아비를 치면 1분 동안 딜을 재고 기록으로 남깁니다. 혼자 하는 악몽도 셉니다",
        "비탄의 설원 2넴은 페이즈마다 따로 셉니다",
        "딜 막대와 숫자가 움직이는 효과를 추가했습니다. 끌 수 있습니다",
        "보스전이 끝나면 순위 아래에 내 치명타·강타·위치를 한 줄로 보여 주도록 추가했습니다",
        "명,치,강 탭과 창은 딜미터기 안으로 합쳤습니다. 예전 명,치,강 기록도 딜미터기 기록에서 볼 수 있습니다",
        "딜미터기 기록을 캐릭터마다 300판까지 남기고, 한 판씩 또는 캐릭터 전부 지울 수 있게 추가했습니다",
        "게임 위 창의 크기·배경 투명도 조절, 잠금(클릭이 게임으로 지나감), 숨기기 단축키(Ctrl+Alt+H)를 추가했습니다 (딜미터기 탭의 창 설정)",
        "한국어 인증 탭을 추가했습니다. 문제를 풀면 파티원 화면에 인증 표시가 나오고, 인증된 파티원을 신고할 수 있습니다",
        "방장툴의 질문 복사(한국어 소통 확인)는 한국어 인증으로 바꾸면서 뺐습니다",
        "방장툴 게임 위 창의 내 기믹 자리는 직접 복사한 배정이나 직접 고른 자리만 보이도록 변경했습니다",
        "준비 중인 보스 탭은 처음에 숨기도록 변경했습니다 (옵션에서 다시 켤 수 있습니다)",
        "업데이트 내역 창은 확인을 누르기 전까지 다음에 켤 때 다시 나오도록 변경했습니다",
        "세팅 화면에 내 강타 %를 추가했습니다",
        "무스펠의 성배 쉬움의 이름이 안 나오던 문제를 수정했습니다",
        "게임 통신 읽기가 가끔 조용히 꺼지던 문제를 수정했습니다",
        "일부 캐릭터에서 홈페이지 공유가 '나올 수 없는 숫자'로 막히던 문제를 수정했습니다",
        "업데이트 내역 창의 '업데이트' 버튼이 눌리지 않던 문제를 수정했습니다",
    ],
    "1.0.5": [
        "공유한 세팅이 홈페이지에서 치명타 옆에 강타도 보이도록 추가했습니다",
        "세팅을 홈페이지에 공유하려면 1.0.5 이상이 필요하도록 변경했습니다",
    ],
    "1.0.4": [
        "세팅을 홈페이지(daevaguide.pages.dev)에 공유하는 기능을 추가했습니다 (세팅 탭 '홈페이지에 공유')",
        "홈페이지의 '데바가이드로 가져오기'나 코드로 다른 사람의 세팅을 받아 비교하는 기능을 추가했습니다",
        "공유할 때 이름을 고를 수 있게 추가했고, 다음 공유 때 전에 쓴 이름을 기억하게 변경했습니다",
        "공유한 세팅이 홈페이지에서 강화와 돌파를 나눠 보이도록 변경했습니다",
        "데바니온 탭을 꺼 둬도 세팅 화면에 전투력이 보이도록 변경했습니다",
        "장비 강화 숫자가 가끔 이상하게(반지 +148 등) 나오던 문제를 수정했습니다",
        "같은 세팅끼리 비교해도 100%가 나오지 않던 문제를 수정했습니다",
        "유일 펜던트 +16 이상이 돌파로 잘못 나오던 문제를 수정했습니다",
        "영혼 결속 옵션이 추천 줄·게임 위 창에서도 맨 뒤에 보이도록 변경했습니다",
        "업데이트 후 처음 켜면 업데이트 내역을 보여 주는 기능을 추가했습니다",
    ],
}


def notes_of(body):
    """깃허브 릴리스 글 → 화면용 줄 목록 (꾸밈 글자 빼고, 너무 길면 자름)"""
    out = []
    for ln in str(body or "").replace("\r", "").split("\n"):
        ln = re.sub(r"\*\*|__|`|^#+\s*", "", ln.strip())
        ln = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", ln)          # [글](주소) → 글
        if ln:
            out.append(ln[:200])
        if len(out) >= 30:
            break
    return out
_lock = threading.Lock()


def ver_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))[:3]
    return tuple(int(n) for n in nums) + (0,) * (3 - len(nums)) if nums else None


def _newer(v):
    """v 가 지금 버전보다 높으면 '1.2.3' 모양, 아니면 ''"""
    new, cur = ver_tuple(v), ver_tuple(VERSION)
    return ".".join(map(str, new)) if new and new > cur else ""


def _set_latest(ver, url="", dl="", size=0, sha256="", notes=None):
    with _lock:
        if UP["latest"] != ver:                     # 번호가 바뀌면 받던 것·받은 것은 처음부터
            UP.update(state="", pct=0, file="", err="")
        UP.update(latest=ver, url=url, dl=dl, size=int(size or 0), sha256=sha256, notes=list(notes or []))


def pick(info):
    """깃허브 답 → (버전, 페이지, 설치파일 주소, 크기, sha256). 새 버전이 아니면 버전 = ''"""
    ver = "" if info.get("draft") or info.get("prerelease") else _newer(info.get("tag_name"))
    if not ver:
        return "", "", "", 0, ""
    url = str(info.get("html_url") or "")
    if not url.startswith(f"https://github.com/{REPO}/"):
        url = PAGE
    for a in info.get("assets") or []:
        u, dg = str(a.get("browser_download_url") or ""), str(a.get("digest") or "")
        if str(a.get("name") or "").lower().endswith(".exe") and u.startswith(DL) and dg.startswith("sha256:"):
            return ver, url, u, a.get("size") or 0, dg[7:].lower()
    return ver, url, "", 0, ""                      # 설치파일이 없으면 버튼은 다운로드 페이지를 엶


def check():
    try:
        req = urllib.request.Request(API, headers={**UA, "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            info = json.loads(r.read(500_000).decode("utf-8", "replace"))
        v = pick(info)
        _set_latest(*v, notes=notes_of(info.get("body")) if v[0] else [])
    except Exception:
        pass


def watch():
    """켜고 조금 뒤 한 번, 그 뒤로 6시간마다 확인"""
    def run():
        time.sleep(8)
        while True:
            if UP["state"] not in ("downloading", "ready", "installing"):
                check()
            time.sleep(6 * 3600)
    threading.Thread(target=run, daemon=True, name="updater").start()


def view():
    """화면에 보여 줄 것"""
    return {"version": VERSION, "latest": UP["latest"], "state": UP["state"], "pct": UP["pct"],
            "err": UP["err"], "auto": can_install(), "notes": UP["notes"]}


def can_install():
    return bool(FROZEN and UP["latest"] and UP["dl"])   # 소스로 켠 경우에는 다운로드 페이지만 엶


def _open(src):
    if not src.startswith(DL):
        raise ValueError("bad installer url")
    return urllib.request.urlopen(urllib.request.Request(src, headers=UA), timeout=30)


def _download(ver, src, size, sha):
    folder = Path(tempfile.gettempdir()) / "daevaguide_update"
    out = folder / f"DAEVA-GUIDE-Setup-{ver}.exe"
    part = out.with_suffix(".part")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("DAEVA-GUIDE-Setup-*"):       # 예전에 받다 만 것·옛 버전 정리
            try:
                old.unlink()
            except OSError:
                pass
        h, got = hashlib.sha256(), 0
        with _open(src) as resp, open(part, "wb") as f:
            while chunk := resp.read(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if size:
                    UP["pct"] = min(99, got * 100 // size)
        if got != size or h.hexdigest() != sha:
            raise ValueError(f"받은 파일이 올바르지 않음 ({got}/{size})")
        part.replace(out)
        UP.update(state="ready", pct=100, file=str(out), err="")
        return True
    except Exception:
        log_error("updater.download")
        try:
            part.unlink()
        except OSError:
            pass
        UP.update(state="error", pct=0, file="", err="업데이트를 받지 못했어요")
        return False


def start(quit_app):
    """업데이트 버튼: 받기 → 설치 → 다시 켜기. quit_app = 설정을 저장하고 프로그램을 끄는 함수"""
    with _lock:
        if not can_install():
            os.startfile(UP["url"] or PAGE)
            return
        if UP["state"] in ("downloading", "ready", "installing"):
            return
        UP.update(state="downloading", pct=0, err="")
        args = UP["latest"], UP["dl"], UP["size"], UP["sha256"]

    def run():
        if _download(*args) and _install():
            time.sleep(1)                           # 화면이 "설치 중"을 보여 줄 시간
            quit_app()
    threading.Thread(target=run, daemon=True, name="updater_get").start()


def _install():
    """이 프로그램이 완전히 꺼지기를 기다렸다가 설치파일을 조용히 실행하는 작은 PowerShell 을 띄움.
    설치파일은 /UPDATE 가 붙으면 설치 뒤 프로그램을 다시 켬 (installer.iss)."""
    f = UP["file"]
    pids = ",".join(str(p) for p in {os.getpid(), os.getppid()} if p > 4)   # exe 는 껍데기(부모)도 같이 끝나야 파일이 풀림
    q = f.replace("'", "''")
    script = (f"Wait-Process -Id {pids} -Timeout 60 -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 800; "
              f"Start-Process -FilePath '{q}' -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/UPDATE'")
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    # exe 가 물려준 설정을 지워야 새로 켜진 프로그램이 옛 임시 폴더를 찾지 않음
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_PYI_", "_MEIPASS"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
                         creationflags=0x08000000 | 0x00000200, close_fds=True, env=env)   # 창 없음 · 따로 돌기
    except Exception:
        log_error("updater.install")
        UP.update(state="error", err="설치를 시작하지 못했어요")
        return False
    UP["state"] = "installing"
    return True

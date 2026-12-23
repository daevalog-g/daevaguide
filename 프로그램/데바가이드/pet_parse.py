"""펫 이해도 읽기 (2026-12-20, 녹화 9캐릭터로 확인).
0x9000 = 접속 때 펫 전체. 뒤쪽: [05]{[종족][종족][레벨 u32][경험치로 보이는 u64][프리셋 수]{[프리셋][칸 수]{[칸][등급][스탯 u16][수치 u32][u32 0]}}}
0x9018 = 분석 결과 한 프리셋: [u16 0][종족][프리셋][칸 수]{같은 칸} (잠근 줄은 안 옴)
0xE290 [u16 0][06][프리셋] = 프리셋 바꿈. 묶음 사이에 표시 바이트(0x80 이상)가 하나씩 끼기도 함."""
RACES = {2: "지성", 3: "야성", 4: "자연", 5: "변형", 6: "특수"}

# 이해도에 붙는 옵션 (녹화 9캐릭터에서 나온 것 + 고르기 목록에 더한 옵션 이름) → 기준 고르기 목록
OPTS = (19, 31, 33, 38, 41, 44, 50, 52, 56, 57, 69, 70, 98, 99, 100, 101, 104, 110, 128, 133, 193, 199, 255, 284, 379, 380, 393, 394,
        395, 396, 397, 398, 400, 401, 402, 403, 404, 405, 406, 408, 410, 412, 413, 414, 418, 420, 422, 424, 442, 443, 444, 445, 587, 588,
        591, 592, 28, 32, 520, 521, 609)      # 609 = 전·후방 피해 증폭 (12-23 업데이트로 589 전방·102 후방이 합쳐짐)


def view(d, st):
    """화면용: {race: {"lv", "p": {프리셋: [{g, n, v}]}}}. st = soul_parse.names()[0]"""
    def one(g, sid, val):
        nm, div = st.get(str(sid), (f"#{sid}", 1))
        return {"g": g, "n": nm.rstrip("%") if g else "", "v": f"{val / div:g}" + ("%" if nm.endswith("%") else "") if g else ""}
    return {r: {"lv": x["lv"], "p": {n: [one(*s) for s in sl] for n, sl in x["p"].items()}} for r, x in d.items()}


def opt_names(st):
    return sorted({st[str(i)][0].rstrip("%") for i in OPTS if str(i) in st})


class _Rd:
    def __init__(self, b, q):
        self.b, self.q = b, q

    def head(self, want, size):
        """묶음 시작: 첫 바이트가 want 여야 함 (표시 바이트 하나는 건너뜀)"""
        b = self.b
        if self.q < len(b) and b[self.q] != want and b[self.q] >= 0x80:
            self.q += 1
        if self.q + size > len(b) or b[self.q] != want:
            raise ValueError("모양 다름")
        p = self.q
        self.q += size
        return b[p:p + size]


def _slots(rd, n):
    out = []
    for k in range(n):
        s = rd.head(k, 12)
        g, st, v = s[1], int.from_bytes(s[2:4], "little"), int.from_bytes(s[4:8], "little")
        if g > 6 or st > 2000 or v > 100000 or any(s[8:]):
            raise ValueError("칸 모양 다름")
        out.append([g, st, v])
    return out


def parse_all(b):
    """0x9000 → {종족 번호: {"lv", "p": {프리셋: [[등급, 스탯, 수치]…]}}} (빈 프리셋은 뺌), 아니면 None"""
    q = b.find(b"\x02\x02")
    while q >= 0:
        try:
            rd, out = _Rd(b, q), {}
            for r in RACES:
                h = rd.head(r, 15)
                if h[1] != r or h[4] or h[5] or h[14] > 10:
                    raise ValueError("종족 머리 다름")
                ps = {}
                for _ in range(h[14]):
                    if rd.q < len(b) and b[rd.q] >= 0x80:
                        rd.q += 1
                    no = b[rd.q]
                    if not 1 <= no <= 10:
                        raise ValueError("프리셋 번호 다름")
                    n = rd.head(no, 2)[1]
                    sl = _slots(rd, n) if n <= 12 else None
                    if sl is None:
                        raise ValueError("칸 수 다름")
                    if any(x[0] for x in sl):
                        ps[str(no)] = sl
                out[str(r)] = {"lv": h[2], "p": ps}
            return out
        except (ValueError, IndexError):
            q = b.find(b"\x02\x02", q + 1)
    return None


def parse_one(b):
    """0x9018 → (종족, 프리셋, {칸: [등급, 스탯, 수치]}) 또는 None.
    잠근 줄은 빼고 다시 뽑은 줄만 옴 (12-21 실제 녹화: 3·6·9번 잠금 → 칸 0·1·3·4·6·7 만).
    표시 바이트는 첫 칸 뒤와 그 뒤 4칸마다 하나 (칸마다 2비트: 10 또는 11, 남은 칸이 적으면 0x80 보다 작음)"""
    if len(b) < 17 or b[2] not in RACES or not 1 <= b[3] <= 10 or not 1 <= b[4] <= 12:
        return None
    q, out, prev = 5, {}, -1
    for k in range(b[4]):
        if k % 4 == 1:
            q += 1
        s = b[q:q + 12]
        if len(s) < 12 or not prev < s[0] < 12 or s[1] > 6 or any(s[8:]):
            return None
        st, v = int.from_bytes(s[2:4], "little"), int.from_bytes(s[4:8], "little")
        if st > 2000 or v > 100000:
            return None
        prev, out[s[0]] = s[0], [s[1], st, v]
        q += 12
    if b[4] % 4 == 1:
        q += 1
    return (str(b[2]), str(b[3]), out) if q < len(b) and b[q] == b[2] else None      # 바로 뒤 = [종족][레벨]

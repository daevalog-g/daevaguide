"""직접 피해 패킷(0x3804)·체력(0x8D00) 읽기. 읽기만 함."""


def rv(b, i):
    """가변 길이 숫자 → (값, 다음 위치)"""
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return v, i


def parse_3804(b):
    i = 0
    tgt, i = rv(b, i)
    flag = b[i]                          # 0x20 = 다단 히트 목록 있음 (0x36). 0x16·0x06 등은 목록 칸 자체가 없음
    if flag == 0x00 and b[i + 1] == 0x01:
        # [00 01] = 피해가 아닌 값 (보스 체력이 안 줄어듦) → 피해 0
        att, _ = rv(b, i + 2)
        return tgt, att, 0, 0, 0, False, False, False
    i += 2
    att, i = rv(b, i)
    skill = int.from_bytes(b[i:i + 4], "little"); i += 4
    a = int.from_bytes(b[i:i + 2], "little"); i += 2
    try:
        if flag & 0x02:                  # 0x02 있음 = [u16 상태][u8 후방] 칸 있음
            fl = int.from_bytes(b[i:i + 2], "little"); i += 2
            back = bool(b[i] & 1)
            i += 1
        else:                            # 0x14·0x34·0x04 = 그 3바이트가 없음 (12-15 마도성 혹한의 바람 등, 옛날엔 잘못 읽어 피해 1·20)
            fl, back = 0, None           # None = 강타·후방 모름 (비율 계산에서 뺌)
        i += 4 + 4
        _, i = rv(b, i)
        dmg, i = rv(b, i)
    except IndexError:                   # 24바이트짜리 자기 자신 대상(회복 등) = 피해 칸 없음 → 피해 0
        return tgt, att, skill, 0, 0, False, False, False
    extra = 0
    if flag & 0x20 and i < len(b):
        n = b[i]
        i += 1
        if 0 < n <= 10:
            try:
                for _ in range(n):
                    v, i = rv(b, i)
                    extra += v
            except IndexError:               # 다단 히트 목록이 잘려서 옴 → 읽은 데까지만
                pass
    return tgt, att, skill, dmg, extra, bool(a >> 8 & 1), (None if back is None else bool(fl >> 3 & 1)), back


def parse_hp(b):
    """0x8D00 → (개체, 현재 체력) 또는 None"""
    ent, j = rv(b, 0)
    if b[j:j + 3] != b"\x02\x01\x00" or len(b) < j + 7:
        return None
    return ent, int.from_bytes(b[j + 3:j + 7], "little")


# ---- 파티원 딜 (dps_meter.py) ----
JOBS = {1: "검성", 2: "수호성", 3: "궁성", 4: "살성", 5: "정령성", 6: "마도성", 7: "치유성", 8: "호법성", 11: "권성"}
OWN_KEY = bytes.fromhex("a086010000000000")      # 0x3641 안에서 주인 값 바로 앞에 오는 칸


def parse_3805(b):
    """지속 피해 → (대상, 공격자, 스킬, 피해). 끝 4바이트 = 스킬, 바로 앞 = 피해 (가운데 칸 길이가 바뀌어서 뒤에서부터 읽음)"""
    tgt, i = rv(b, 0)
    flag = b[i]
    att, i = rv(b, i + 1)
    i += 5
    j = len(b) - 5
    if not flag & 0x02 or j < i:         # 0x02 없음 = 피해 없는 틱
        return tgt, att, 0, 0
    while j - 1 >= i and b[j - 1] >= 0x80:
        j -= 1
    return tgt, att, int.from_bytes(b[-4:], "little"), rv(b, j)[0]


def parse_player(b):
    """0x3645 주변 캐릭터 → (번호, 이름, 직업, 이름 뒤 부분) 또는 None"""
    aid, i = rv(b, 0)
    for j in range(i, min(len(b) - 2, i + 12)):
        e = j + 1 + b[j]
        if 2 <= b[j] <= 36 and e <= len(b):
            try:
                s = b[j + 1:e].decode("utf-8")
            except UnicodeDecodeError:
                continue
            if s.isprintable() and not s.isspace():
                job = int.from_bytes(b[e:e + 4], "little") if e + 4 <= len(b) else 0
                return aid, s, JOBS.get((job - 1) // 4, "") if 0 < job <= 60 else "", bytes(b[e:e + 200])
    return None


def parse_summon(b):
    """0x3641 → (주인 번호, 주인 값). 없는 칸은 None. 정령 = 주인 번호, 장판류 = 주인마다 다른 값(주인의 0x3645 이름 뒤에도 있음)"""
    ent, _ = rv(b, 0)
    own = val = None
    k = b.find(b"\xff" * 8)
    if 0 < k and k + 16 < len(b):
        try:
            own = rv(b, k + 16)[0]
        except IndexError:
            own = None
        if own == ent:
            own = None
    q = b.find(OWN_KEY)
    if q > 0 and q + 12 <= len(b):
        v = int.from_bytes(b[q + 8:q + 12], "little")
        val = v if v > 10000 else None
    return own, val

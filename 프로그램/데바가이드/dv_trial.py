"""

기준 배치에서 일반 칸 1~3개를 빼고 같은 수를 다른 일반 칸에 찍는 후보만 냄.
스킬 레벨·특수 칸은 건드리지 않음. 게임에 입력을 보내지 않음.
"""
from collections import Counter

from dv_core import _connected_without

MAX_K = 3      # 한 번에 바꾸는 칸 수
KEEP = 40      # 보드·칸 수마다 남기는 빼기/찍기 묶음


def _common(data, n):
    return data.nodes[n]["g"] == "Common" and data.nodes[n]["k"] == "Stat"


def _connected(data, selected, root):
    seen, stack = {root}, [root]
    while stack:
        for v in data.adj[stack.pop()]:
            if v in selected and v not in seen:
                seen.add(v)
                stack.append(v)
    return len(seen) == len(selected)


def _chains(data, val, sel, root, removing):
    """{칸 수: [(가치 합, 칸 묶음)]} — removing: 끊기지 않게 뺄 수 있는 묶음(싼 것부터), 아니면 이어서 찍을 묶음(비싼 것부터)."""
    out, level = {}, {frozenset()}
    for k in range(1, MAX_K + 1):
        nxt = set()
        for group in level:
            cur = sel - group if removing else sel | group
            if removing:
                cands = [n for n in cur if n != root and _common(data, n) and _connected_without(data, cur, n, root)]
            else:
                cands = {v for u in cur for v in data.adj[u] if v not in sel and v not in group and _common(data, v)}
            nxt.update(group | {n} for n in cands)
        best = sorted(((sum(val[n] for n in g), tuple(sorted(g))) for g in nxt), reverse=not removing)[:KEEP]
        out[k] = best
        level = {frozenset(g) for _, g in best}
    return out


def signature(data, remove, add):
    """같은 스탯끼리의 맞바꿈은 한 번만 시험 (어느 칸이든 전투력 변화가 같음)."""
    def stats(nodes):
        return Counter(f"{data.nodes[n]['n']}{sorted(data.nodes[n]['f'].values())}" for n in nodes)
    r, a = stats(remove), stats(add)     # 양쪽에 같이 있는 스탯은 지우고 순수한 맞바꿈만 비교
    return f"{sorted((r - a).items())}>{sorted((a - r).items())}"


def next_candidate(data, weights, class_id, base, budgets, tried):
    """예상 이득이 가장 큰, 아직 안 해 본 맞바꿈. 없으면 None."""
    val = {n: weights.node_value(data.nodes[n]) for n in data.nodes}
    best = None
    for pool, boards in data.pools(class_id).items():
        rem, add = {k: [] for k in range(1, MAX_K + 1)}, {k: [] for k in range(1, MAX_K + 1)}
        sels = {}
        for b in boards:
            root = data.start[b]
            sels[b] = {n for n in base if n in data.nodes and data.nodes[n]["b"] == b} | {root}
            for k, v in _chains(data, val, sels[b], root, True).items():
                rem[k] += v
            for k, v in _chains(data, val, sels[b], root, False).items():
                add[k] += v
        spent = sum(data.nodes[n]["cost"] for s in sels.values() for n in s)
        free = max(0, int(budgets.get(pool, 0) or 0) - spent)
        for ka in range(1, MAX_K + 1):
            kr = max(0, ka - free)     # 남는 포인트가 있으면 덜 빼도 됨
            removals = rem[kr] if kr else [(0.0, ())]
            for av, a in sorted(add[ka], reverse=True)[:KEEP]:
                for rv, r in sorted(removals)[:KEEP]:
                    gain = av - rv
                    if gain <= 0.5 or (best and (gain, -len(a)) <= (best["gain"], -len(best["add"]))):
                        continue
                    sig = signature(data, r, a)
                    if sig in tried or set(a) & set(r):
                        continue
                    ok = True
                    for b in {data.nodes[n]["b"] for n in a + r}:
                        s = (sels[b] - set(r)) | {n for n in a if data.nodes[n]["b"] == b}
                        ok = ok and _connected(data, s, data.start[b])
                    if ok:
                        best = {"gain": gain, "add": list(a), "remove": list(r), "sig": sig}
    return best

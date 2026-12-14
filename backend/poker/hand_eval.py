"""役判定（手札3枚 + ボード最大5枚から最強の5枚を選ぶ）。純粋関数のみ。"""
from itertools import combinations
from typing import List, Tuple

_RANK_MAP = {**{str(n): n for n in range(2, 11)}, "J": 11, "Q": 12, "K": 13, "A": 14}

def _vals(cards):  # 降順
    return sorted((_RANK_MAP[c["rank"]] for c in cards), reverse=True)

def _is_straight(vals_sorted_desc: List[int]) -> Tuple[bool, int]:
    v = sorted(set(vals_sorted_desc))
    if len(v) != 5: return (False, 0)
    if v == [2,3,4,5,14]: return (True, 5)
    return (v[-1] - v[0] == 4, v[-1])

def rank_5(cards5):
    vals_desc = _vals(cards5)
    is_flush = len({c["suit"] for c in cards5}) == 1
    is_st, top = _is_straight(vals_desc)
    cnt = {}
    for v in vals_desc: cnt[v] = cnt.get(v,0)+1
    groups = sorted(((n,v) for v,n in cnt.items()), reverse=True)  # (枚数, ランク)
    kinds = [g[0] for g in groups]; ranks = [g[1] for g in groups]
    if is_st and is_flush: return (8,[top])
    if kinds[0]==4: return (7,[ranks[0], max(v for v in vals_desc if v!=ranks[0])])
    if kinds[0]==3 and kinds[1]==2: return (6,[ranks[0],ranks[1]])
    if is_flush: return (5, vals_desc)
    if is_st: return (4,[top])
    if kinds[0]==3:
        kick=[v for v in vals_desc if v!=ranks[0]]; return (3,[ranks[0]]+kick)
    if kinds[0]==2 and kinds[1]==2:
        hi,lo=sorted([ranks[0],ranks[1]], reverse=True)
        kick=max(v for v in vals_desc if v!=hi and v!=lo); return (2,[hi,lo,kick])
    if kinds[0]==2:
        pair=ranks[0]; kick=[v for v in vals_desc if v!=pair][:3]; return (1,[pair]+kick)
    return (0, vals_desc)

def best5_from_8(hole: List[dict], board: List[dict]):
    all_cards = list(hole) + list(board)
    best=None; best_comb=None
    for comb in combinations(all_cards,5):
        rk=rank_5(comb)
        if best is None or rk>best: best=rk; best_comb=comb
    return best, best_comb

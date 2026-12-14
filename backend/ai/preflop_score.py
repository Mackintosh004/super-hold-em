# ai/preflop_score.py
# 3枚ハンドのスターティング強さ（raw）を算出。
# ・pattern: "s"(3同スート) / "ss"(2同スート) / "o"(レインボー) / "trips"(3枚同ランク)
# ・ssは同スート側ハイカードが高いほど加点（線形スケール）
# ・ポケットは "s" にならない（仕様通り）
from typing import Dict, List, Tuple, Optional, TypedDict

Card = Dict[str, str]  # {"rank":"A","suit":"♠"}

_RANK = {"A":14,"K":13,"Q":12,"J":11,"T":10,"9":9,"8":8,"7":7,"6":6,"5":5,"4":4,"3":3,"2":2}

class ScoreResult(TypedDict, total=False):
    score: float                  # 0..100（raw。相対化は事前計算側で行う）
    pattern: str                  # "s" | "ss" | "o" | "trips"
    suited_pair_high: str         # ssのときのみ
    suited_scale: float           # s/ssの倍率（デバッグ用）
    delta_breakdown: Dict[str, float]

def _key_2(a: Card, b: Card) -> str:
    r1, r2 = a["rank"], b["rank"]
    if r1 == r2:
        return r1 + r2  # "AA"
    sfx = "s" if a["suit"] == b["suit"] else "o"
    if _RANK[r1] < _RANK[r2]:
        r1, r2 = r2, r1
    return r1 + r2 + sfx

def _w2_lookup(a: Card, b: Card, W2: Dict[str, int]) -> int:
    return int(W2.get(_key_2(a, b), 50))  # 未定義は中立50

def _to_vals(rs: List[str]) -> List[int]:
    return [_RANK[x] for x in rs]

def _any2_equal(xs: List[str]) -> bool: return len(set(xs)) <= 2
def _any3_equal(xs: List[str]) -> bool: return len(set(xs)) == 1
def _span(vals: List[int]) -> int: return max(vals) - min(vals)

def _min_gap_among_pairs(vals: List[int]) -> int:
    vals = sorted(vals, reverse=True)
    gaps = [abs(vals[i]-vals[j]) for i in range(3) for j in range(i+1,3)]
    g = min(gaps)
    return g if g <= 2 else 3

def _has_top_end_potential(vals: List[int]) -> bool:
    s = set(vals)
    return (14 in s and 13 in s) or (14 in s and 12 in s) or (13 in s and 12 in s)

def _is_wheel_trash(vals: List[int]) -> bool:
    return (14 in vals) and (min(vals) <= 4) and (_span(vals) > 5)

def _is_low_rainbow_breaking_chain(vals: List[int], suits: List[str]) -> bool:
    return (max(vals) <= 10) and (len(set(suits)) == 3) and (_span(vals) >= 5)

def detect_suit_pattern(cards: List[Card]) -> Tuple[str, Optional[str], Optional[int]]:
    """3枚のスート分布を分類。トリップスは特別に 'trips' を返す。"""
    ranks = [c["rank"] for c in cards]
    if len(set(ranks)) == 1:
        return "trips", None, None  # AAA/KKK…はモノスート不可なので専用扱い
    suits = [c["suit"] for c in cards]
    uniq = list(set(suits))
    if len(uniq) == 1:
        return "s", None, None
    from collections import Counter
    cnt = Counter(suits)
    if 2 in cnt.values():
        pair_suit = next(s for s,v in cnt.items() if v == 2)
        pair_cards = [c for c in cards if c["suit"] == pair_suit]
        high = max(pair_cards, key=lambda x: _RANK[x["rank"]])
        return "ss", high["rank"], _RANK[high["rank"]]
    return "o", None, None

def start_strength_3(h1: Card, h2: Card, c: Card, W2: Dict[str, int], Adjust: Dict) -> ScoreResult:
    """
    rawスコア（0..100範囲にクリップ）を返す。相対化は事前計算で行う。
    Adjust 例:
    {
      "weights": {
        "pair":12, "trips":38,                  # ★ tripsは高評価に（例: +38）
        "suited2":6, "suited3":12,
        "conn_gap0":8, "conn_gap1":5, "conn_gap2":2, "triple_span_le4":4,
        "high_top_end":3, "wheel_trash":-3, "low_rainbow":-2
      },
      "attenuation": {
        "non_nut_flush_draw":0.6,
        "ss_scale_base":0.6, "ss_scale_slope":0.8,  # ss: 低→軽く / 高→強く
        "s_scale_bonus":0.10                        # s: 上位ランクほど微ボーナス
      }
    }
    """
    w = Adjust["weights"]; att = Adjust["attenuation"]
    cards = [h1, h2, c]
    ranks = [x["rank"] for x in cards]
    vals  = _to_vals(ranks)
    suits = [x["suit"] for x in cards]
    delta: Dict[str, float] = {}

    # ベース（ベスト2枚）
    base = max(_w2_lookup(h1,h2,W2), _w2_lookup(h1,c,W2), _w2_lookup(h2,c,W2))
    score = float(base)

    # 役寄与：トリップス > ペア
    if _any3_equal(ranks):
        score += w["trips"]; delta["trips"] = w["trips"]
    elif _any2_equal(ranks):
        score += w["pair"];  delta["pair"]  = w["pair"]

    # スートパターン（s/ss/o/trips）
    pattern, ss_high_str, ss_high_val = detect_suit_pattern(cards)
    suited_scale = 1.0

    if pattern == "s":
        top = max(vals)
        s_bonus = float(att.get("s_scale_bonus", 0.10)) * (top - 2) / 12.0
        add = w["suited3"] * (1.0 + s_bonus)     # ← w_suited3 を上げるのも有効
        score += add; delta["suited3"] = round(add,3); suited_scale = 1.0 + s_bonus

    elif pattern == "ss":
        base_k  = float(att.get("ss_scale_base", 0.6))
        slope   = float(att.get("ss_scale_slope", 0.8))
        norm    = (ss_high_val - 2) / 12.0 if ss_high_val else 0.0
        suited_scale = base_k + slope * norm      # ← ここが倍率。例: 0.5 + 0.5*norm に
        add = w["suited2"] * suited_scale
        score += add; delta["suited2_scaled"] = round(add,3)

    # pattern=="o" と "trips" はここでは加点なし（tripsは上で既に加点済み）

    # フラドロのナッツ性（s/ssでA同スートが無い場合は減衰）
    if pattern in ("s","ss"):
        same_suit = suits[0] if pattern=="s" else (lambda ss=suits: (lambda from_col:
            next(s for s,v in from_col(ss).items() if v==2)))(lambda xs: __import__('collections').Counter(xs))
        has_ace_nut = any(c["rank"]=="A" and c["suit"]==(same_suit if isinstance(same_suit,str) else same_suit) for c in cards)
        if not has_ace_nut:
            score = base + (score - base) * float(att.get("non_nut_flush_draw", 0.6))
            delta["attenuate_non_nut_flush"] = round(score - base, 3)

    # コネクティビティ
    g = _min_gap_among_pairs(vals)
    if g == 0: score += w["conn_gap0"]; delta["conn_gap0"] = w["conn_gap0"]
    elif g == 1: score += w["conn_gap1"]; delta["conn_gap1"] = w["conn_gap1"]
    elif g == 2: score += w["conn_gap2"]; delta["conn_gap2"] = w["conn_gap2"]
    if _span(vals) <= 4:
        score += w["triple_span_le4"]; delta["triple_span_le4"] = w["triple_span_le4"]

    # 上端寄与
    if _has_top_end_potential(vals):
        score += w["high_top_end"]; delta["high_top_end"] = w["high_top_end"]

    # 軽いペナルティ
    if _is_wheel_trash(vals):
        score += w["wheel_trash"]; delta["wheel_trash"] = w["wheel_trash"]
    if _is_low_rainbow_breaking_chain(vals, suits):
        score += w["low_rainbow"]; delta["low_rainbow"] = w["low_rainbow"]

    score = max(0.0, min(100.0, score))
    out: ScoreResult = {"score": score, "pattern": pattern, "delta_breakdown": delta}
    if pattern == "ss":
        out["suited_pair_high"] = ss_high_str or ""
        out["suited_scale"] = suited_scale
    if pattern == "s":
        out["suited_scale"] = suited_scale
    return out

"""AI の行動方針（プリフロップのスコア判定、ポストフロップの特徴量と UCB 選択）。"""
import json
import math
import os
import random

from ..headsup.engine import apply_action
from .strength import score_to_tier

SCORE_PATH = "./policy_scores.json"
ALPHA = 0.2
C = 0.8  # UCBの探索係数

_policy = {"Q": {}, "N_key": {}, "N_key_action": {}}

def decide_preflop_from_score(full: dict, seat: str, S: float) -> dict:
    opp = "hero" if seat == "villain" else "villain"
    bb  = full["params"]["blinds"]["bb"]
    my_stack = full["players"][seat]["stack"]; opp_stack = full["players"][opp]["stack"]
    eff_bb = max(0.0, min(my_stack, opp_stack)/max(1,bb))
    tier = score_to_tier(S)
    my_bet = full["table"]["bets"].get(seat,0); opp_bet = full["table"]["bets"].get(opp,0)
    facing_raise = (opp_bet > my_bet)

    if eff_bb <= 2.0:
        if facing_raise: return {"type": "allin"} if S >= 25 else {"type":"fold"}
        return {"type":"allin"}

    if not facing_raise:
        if eff_bb < 8:
            if S >= 75: return {"type":"allin"}
            if S >= 60: return {"type":"allin"}
            if S >= 45: return {"type":"open","open_size_bb":2.0}
            return {"type":"fold"}
        if eff_bb < 20:
            if tier in ("premium","strong","playable","spec"):
                return {"type":"open","open_size_bb":2.0}
            return {"type":"fold"}
        if tier in ("premium","strong","playable","spec"):
            return {"type":"open","open_size_bb":2.0}
        return {"type":"fold"}
    else:
        if eff_bb < 8:
            if tier in ("premium","strong","playable"): return {"type":"allin"}
            return {"type":"fold"}
        if eff_bb < 20:
            if tier == "premium": return {"type":"raise"}
            if tier in ("strong","playable"): return {"type":"call"}
            return {"type":"fold"}
        if tier == "premium": return {"type":"raise"}
        if tier in ("strong","playable","spec"): return {"type":"call"}
        return {"type":"fold"}

def apply_preflop_action(full: dict, seat: str, act: dict):
    opp = "hero" if seat == "villain" else "villain"
    bb  = full["params"]["blinds"]["bb"]
    bets = full["table"]["bets"]

    # open/raise =「ターゲット総額」を計算して apply_action に渡す
    if act["type"] == "open":
        target_abs = max(bets[seat], int(round(float(act.get("open_size_bb",2.0))*bb)))
        apply_action(full, seat, "raise", target_abs)
        return
    if act["type"] == "raise":
        need = max(0, bets[opp]-bets[seat])
        target_abs = max(bets[opp]+bb, bets[seat]+need)  # 最小に矯正
        apply_action(full, seat, "raise", target_abs)
        return
    if act["type"] == "call":
        apply_action(full, seat, "call"); return
    if act["type"] == "allin":
        target_abs = bets[seat] + full["players"][seat]["stack"]
        apply_action(full, seat, "raise", target_abs); return
    if act["type"] == "fold":
        apply_action(full, seat, "fold"); return

def round_to(x, step): 
    return round(x / step) * step

def hand_board_tags(hero_hand, board):
    # 役・ドローの最小限タグ化（ダミー/拡張可）
    tags = []
    # 例: フラッシュドロー/NFD判定
    suits = [c['suit'] for c in hero_hand + board]
    from collections import Counter
    suit_count = Counter(suits)
    max_suit = max(suit_count.values()) if suits else 0
    if len(board) >= 3:
        if max_suit == 4: tags.append("fd")
        if max_suit >= 5: tags.append("nfd")  # 簡易、厳密は手札絡み確認

    # 例: OESD/GS簡易（ランクを012...変換して連結）
    # 省略: 実装はあなたの rank->index テーブルに合わせて
    # tags += ["oesd"] or ["gs"] など

    # 例: ボードテクスチャ
    if len(board) >= 3:
        board_suits = [c['suit'] for c in board]
        bsc = Counter(board_suits)
        if max(bsc.values()) == 3: tags.append("monotone")
        elif max(bsc.values()) == 2: tags.append("two_tone")
        else: tags.append("rainbow")
    return list(sorted(set(tags)))

def build_features(full, seat="villain"):
    opp = "hero" if seat == "villain" else "villain"
    bb = full["params"]["blinds"]["bb"]
    bets = full["table"]["bets"]
    my_bet, opp_bet = bets[seat], bets[opp]
    to_call = max(0, opp_bet - my_bet)
    pot = full["table"]["pot"]
    eff_stack = min(full["players"][seat]["stack"]+my_bet,
                    full["players"][opp]["stack"]+opp_bet)
    spr = eff_stack / max(pot + to_call, 1e-9)
    tags = hand_board_tags(full["players"][seat]["hand"], full["table"]["board"])

    # サイジング候補（総額ABS）
    allowed_fracs = [0.33, 0.5, 0.75, 1.0, 1.5]
    stack_cap = full["players"][seat]["stack"] + my_bet
    min_total_abs = bb if opp_bet == 0 else to_call + bb
    pot_based = [int(round(min(pot*f + opp_bet, stack_cap))) for f in allowed_fracs]
    candidates_abs = sorted(set([min_total_abs] + pot_based + [stack_cap]))

    feats = {
        "street": full["stage"],
        "to_call": to_call,
        "pot": pot,
        "spr": round_to(spr, 0.1),
        "pot_odds": round_to(to_call / max(pot+to_call, 1e-9), 0.01),
        "eff_stack_bb": round_to(eff_stack / bb, 0.5),
        "hand_tags": tags,
        "history_summary": full.get("history_summary", {}),
        "range_advantage": full.get("range_advantage", "neutral"),
        "candidates_abs": candidates_abs
    }
    return feats

def _load_scores():
    global _policy
    if os.path.exists(SCORE_PATH):
        with open(SCORE_PATH, "r", encoding="utf-8") as f:
            _policy = json.load(f)

def _save_scores():
    with open(SCORE_PATH, "w", encoding="utf-8") as f:
        json.dump(_policy, f, ensure_ascii=False)

def _key_from_feats(feats):
    def bin_of(x, step): return round(x/step)*step
    return (
        feats["street"],
        bin_of(feats["spr"], 0.2),
        bin_of(feats["pot_odds"], 0.05),
        feats.get("range_advantage","neutral"),
        # タグは縮約（上位3個だけ、辞書順）
        tuple(sorted(feats.get("hand_tags", []))[:3]),
    )

def select_action_ucb(feats, labels, Q=None, N_action=None, total_plays=1, C=1.4142):
    """
    Q: dict[action] -> 平均報酬
    N_action: dict[action] -> 試行回数
    """
    if Q is None: Q={}
    if N_action is None: N_action={}
    Nk = max(1, int(total_plays))
    best_a = None
    best_ucb = -float("inf")
    for a in labels:
        q = Q.get(a, 0.0)
        n = int(N_action.get(a, 0))
        if n <= 0:
            ucb = float("inf")
        else:
            bonus_term = math.log(Nk) / n
            bonus = math.sqrt(bonus_term) if bonus_term > 0 else 0.0
            ucb = q + C * bonus
        if (ucb > best_ucb) or (ucb == best_ucb and random.random() < 0.5):
            best_ucb = ucb
            best_a = a
    return best_a, _key_from_feats(feats)

def update_scores(key, chosen_action, reward_bb):
    Qa = _policy["Q"][key][chosen_action]
    Qa = (1-ALPHA)*Qa + ALPHA*reward_bb
    _policy["Q"][key][chosen_action] = Qa
    _policy["N_key"][key] = _policy["N_key"].get(key, 0) + 1
    _policy["N_key_action"][key+"|"+chosen_action] = _policy["N_key_action"].get(key+"|"+chosen_action, 0) + 1

# 起動時にロード
_load_scores()

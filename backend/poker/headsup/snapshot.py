"""ヘッズアップのクライアント向けスナップショット生成。"""
from ..cards import Seat
from .engine import any_allin, compute_action_options, other

def snapshot_for(full: dict, seat_ref, player_name: str) -> dict:
    """
    Heads-up用スナップショット。UIが見るべき一次情報は streetState / players。
    後方互換のため viewer-relative な heroHand / villainHand も併せて返す。
    """
    params = full.get('params', {})
    mode = params.get('mode')
    seat: Seat = seat_ref if isinstance(seat_ref, str) else 'hero'
    opp: Seat = 'villain' if seat == 'hero' else 'hero'

    show_villain = (
        full.get('stage') == 'showdown'
        or bool((full.get('table') or {}).get('pending_settle'))
    )
    pos_map = _hu_positions(full)

    # ---- 卓メタ（唯一の真実）----
    street_state = {
        "stage": full.get("stage"),
        "handCount": int(params.get("handCount", 1)),
        "blinds": params.get("blinds", {}),           # {"sb":..., "bb":...}
        "dealer": pos_map["dealer"],                  # 'hero'|'villain'
        "sb": pos_map["sb"],
        "bb": pos_map["bb"],
        "firstToAct": full["table"].get("turn"),
        "potTotal": int(full["table"].get("pot", 0)),
        "boardCount": len(full["table"].get("board") or []),
        "isAllinRunout": bool(full["table"].get("is_allin_runout", False)),
        "optionHolder": full["table"].get("option"),
        "anyAllin": any_allin(full),
        "bothAllin": (full["players"]["hero"]["stack"] == 0 and full["players"]["villain"]["stack"] == 0),
        "settlementCommitted": bool(full["table"].get("settlement_committed", False)),
    }

    # ---- プレイヤー行（表示・操作はここだけ見ればよい）----
    def _row(s_id: Seat):
        p = full["players"][s_id]
        legal = compute_action_options(full, s_id)

        if params.get("mode") == "ai":
            display_name = "You" if s_id == seat else (p.get("name") or "AI")
        else:
            # PvP：サーバで持っている実名を優先
            display_name = p.get("name") or s_id
        return {
            "seat": s_id,
            "name": display_name,
            "stack": int(p["stack"]),
            "bet": int(full["table"]["bets"][s_id]),
            "committed": int(full["table"].get("committed", 0)),  # HUでは卓で集計しているが整合のため返す
            "position": "SB/BTN" if s_id == pos_map["dealer"] else "BB",
            "isDealer": (s_id == pos_map["dealer"]),
            "isSB": (s_id == pos_map["sb"]),
            "isBB": (s_id == pos_map["bb"]),
            "turn": bool(legal["turn"]),
            "isAllin": (p["stack"] == 0),
            "legal": {
                "toCall": legal["toCall"],
                "canCheck": legal["canCheck"],
                "canCall": legal["canCall"],
                "canFold": legal["canFold"],
                "minRaiseAbs": legal["minRaiseAbs"],
                "maxRaiseAbs": legal["maxRaiseAbs"],
                "canAllin": legal["canAllin"],
                "optionHolder": (street_state["optionHolder"] == s_id),
            },
            # 自分 or ショーダウン時のみ手札公開（以外は None）
            "hand": (full["players"][s_id]["hand"] if (s_id == seat or show_villain) else None),
            "lastAction": full["table"].get("last_action") if (full["table"].get("last_action") or {}).get("by") == s_id else None,
        }

    players_rows = [_row("hero"), _row("villain")]

    # ---- 最終スナップショット（重複を撤去）----
    snap = {
        "schemaVersion": 2,                     # UI側の分岐用
        "mode": mode or "heads-up",
        "gameId": params.get("gameId"),
        "serverSeq": int(params.get("_seq", 0)),
        "player": {"id": f"{seat}_1", "name": player_name, "seat": seat},
        "board": full["table"]["board"],        # 盤面はそのまま
        "winners": full["table"].get("winners"),
        "handScores": full["table"].get("handScores"),
        "lastAction": full["table"].get("last_action"),

        # 正とする新フィールド
        "streetState": street_state,
        "players": players_rows,
        "gameOver": full["table"].get("game_over"),
    }

    if "game_over" in full.get("table", {}):
        snap["gameOver"] = dict(full["table"]["game_over"])

    # ▼ 後方互換フィールド（viewer-relative）
    #   - heroHand: 常にこのクライアントの手札
    #   - villainHand: ショーダウン時のみ相手の手札（それ以外は空配列）
    me_seat = seat
    opp_seat = opp
    my_public = list(full["players"][me_seat]["hand"] or [])
    opp_public = list(full["players"][opp_seat]["hand"] or []) if show_villain else []
    snap["heroHand"] = my_public
    snap["villainHand"] = opp_public

    # serverWinner は利便性で残す（winners から導出できるが O(1)参照用）
    wins = snap.get('winners') or []
    if wins:
        top = max(wins, key=lambda w: w.get('amount', 0))
        snap['serverWinner'] = top.get('seat') if sum(w.get('amount', 0) for w in wins) > 0 else None
    else:
        snap['serverWinner'] = None

    return snap


def _hu_positions(full: dict) -> dict:
    dealer = full["params"]["dealer"]
    sb = dealer
    bb = other(dealer)
    st = full.get("stage")
    first = dealer if st == "preflop" else other(dealer)
    return {"dealer": dealer, "sb": sb, "bb": bb, "firstToAct": first}

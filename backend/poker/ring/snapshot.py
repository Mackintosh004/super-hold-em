"""リングのクライアント向けスナップショット生成。"""
from .engine import RING_DEFAULT_SEATS, RING_STAGE_WAITING, ring_next_seat, ring_recalc_pot

# --- 6-maxのプリフロップ役割を割り当て（参加人数に合わせて短縮） ---
_POS_6MAX = ["UTG", "HJ", "CO"]  # BTN/SB/BB を除く 6-max の残り3つ
def _ring_pos_map_for_hand(full: dict) -> dict[int, str]:
    """参加中（stack>0かつ empty/busted でない）座席に対して、プリフロップの
       役割名を割り当てる: BTN, SB, BB, (UTG, HJ, CO まで)"""
    params = full["params"]; table = full["table"]
    seatsN = params.get("seats", 6)
    dealer = params.get("dealer")                 # index
    sb_seat = table.get("sb_seat")                # index
    bb_seat = table.get("bb_seat")                # index

    # 並び: BTN(=dealer) → SB → BB → 以降左回り（BBの左=UTG, 次=HJ, 次=CO）
    order: list[int] = []
    if dealer is None: return {}
    order.append(dealer)
    if sb_seat is not None: order.append(sb_seat)
    if bb_seat is not None: order.append(bb_seat)

    def _next(i): return (i + 1) % seatsN
    cur = bb_seat if bb_seat is not None else dealer
    visited = set(order)
    for _ in range(seatsN):
        cur = _next(cur)
        if cur in visited: break
        visited.add(cur)
        order.append(cur)

    # 役名割り当て
    # 0: BTN, 1: SB, 2: BB, 3~: UTG, HJ, CO の順で必要数だけ
    pos_names = ["BTN", "SB", "BB"] + _POS_6MAX
    mp: dict[int, str] = {}
    for idx, seat in enumerate(order):
        if idx >= len(pos_names): break
        mp[seat] = pos_names[idx]
    return mp

def _ring_first_to_act(full: dict) -> int | None:
    """streetごとの firstToAct（プリフロップはBBの左、ポストはBTNの左）"""
    params = full["params"]; table = full["table"]
    stage = full.get("stage")
    seats = params.get("seats", 6)
    if seats < 2: return None
    dealer = params.get("dealer")
    if dealer is None: return None

    def _next(i): return (i + 1) % seats
    if stage == "preflop":
        bb = table.get("bb_seat")
        return _next(bb) if bb is not None else _next(dealer)
    # postflop: BTNの左から
    return _next(dealer)

def ring_guard_before_snapshot(full: dict) -> None:
    table = full.setdefault("table", {})
    params = full.setdefault("params", {})
    seats = params.get("seats", RING_DEFAULT_SEATS)
    table.setdefault("board", [])
    table.setdefault("bets", {i: 0 for i in range(seats)})
    table.setdefault("pot", 0)
    table.setdefault("action_queue", [])
    table.setdefault("side_pots", [])
    table.setdefault("winners", None)
    full.setdefault("stage", RING_STAGE_WAITING)
    ring_recalc_pot(full)


def ring_snapshot_for(full: dict, seat_ref: int | None, player_name: str) -> dict:
    params = full["params"]; table = full["table"]
    seat_idx = int(seat_ref) if isinstance(seat_ref, int) else None

    # ★ 追加: プリフロップのポジション名割当て & firstToAct
    pos_map = _ring_pos_map_for_hand(full)           # { seatIndex: 'BTN'|'SB'|'BB'|'UTG'|'HJ'|'CO' }
    fta = _ring_first_to_act(full)                   # int | None

    seat_data = []
    ready = sorted(list(full.get("ready_next", set())))
    for player in full["players"]:
        s = player["seat"]
        data = {
            "seat": s,
            "name": player.get("name") or f"Seat {s + 1}",
            "stack": player.get("stack", 0),
            "bet": table["bets"].get(s, 0),
            "committed": player.get("committed", 0),
            "status": player.get("status", 'empty'),
            "isDealer": s == params.get("dealer"),
            "isSB": s == table.get("sb_seat"),
            "isBB": s == table.get("bb_seat"),
            # ★ 追加: プリフロップ役割名
            "pos": pos_map.get(s),  # 例: 'BTN','SB','BB','UTG','HJ','CO' のいずれか/None
            "ready": s in ready,
            "lastAction": player.get("last_action"),
        }
        # 手牌公開条件
        if s == seat_idx or full.get("stage") == 'showdown':
            data["hand"] = player.get("hand", [])
        else:
            data["hand"] = None
        seat_data.append(data)

    snapshot = {
        "mode": "ring",
        "gameId": params.get("gameId"),
        "roomCode": params.get("roomCode"),
        "bigBlind": params.get("bigBlind"),
        "blindUpEveryHands": params.get("blindUpEveryHands"),
        "handCount": params.get("handCount"),
        "stage": full.get("stage"),
        "board": table.get("board", []),
        "pot": table.get("pot", 0),
        "turnSeat": table.get("turn"),
        "player": {"id": f"ring_{seat_idx}" if seat_idx is not None else None, "name": player_name, "seat": seat_idx},
        "seats": seat_data,
        "ready": ready,
        "sidePots": table.get("side_pots", []),
        "winners": table.get("winners"),
        "lastAction": table.get("last_action"),
        "bets": table.get("bets"),
        "serverSeq": int(params.get("_seq", 0)),

        # ★ 追加: テーブル単位の役割座席（street依存 firstToAct を含む）
        "positions": {
            "dealer": params.get("dealer"),
            "sb": table.get("sb_seat"),
            "bb": table.get("bb_seat"),
            "firstToAct": fta,
        },
    }

    dealer = params.get("dealer")
    sb = table.get("sb_seat")
    bb = table.get("bb_seat")

    # firstToAct は指定通り返す
    if params.get("seats", 6) == 2:
        first_to_act = sb  # HU は pre/post ともに 1（=sb）で返す指定
    else:
        if full.get("stage") == "preflop":
            first_to_act = ring_next_seat(full, bb, include_allin=False)
        else:
            first_to_act = ring_next_seat(full, dealer, include_allin=False)

    snapshot["positions"] = {
        "dealer": dealer,
        "sb": sb,
        "bb": bb,
        "firstToAct": first_to_act,
    }

    return snapshot

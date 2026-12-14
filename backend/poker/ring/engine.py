"""リング（最大6人）のゲーム進行ロジック。"""
import random
import time

from ..cards import create_deck, deal, maybe_blind_up
from ..hand_eval import best5_from_8
from ..state import GAMES, ROOM_CODES, new_session

RING_STAGE_WAITING = 'waiting'
RING_DEFAULT_SEATS = 6
RING_STREETS = ('preflop', 'flop', 'turn', 'river')


def _ring_generate_code(length: int = 6) -> str:
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    while True:
        code = ''.join(random.choice(alphabet) for _ in range(length))
        if code not in ROOM_CODES:
            return code


def _ring_new_player(seat: int) -> dict:
    return {
        "seat": seat,
        "name": None,
        "stack": 0,
        "bet": 0,
        "committed": 0,
        "hand": [],
        "status": "empty",
        "sessionId": None,
        "last_action": None,
    }


def create_ring_room(player_name: str, *, initial_stack: int = 3000, big_blind: int = 100,
                     blind_up_every: int = 10, cards_per_player: int = 3,
                     seats: int = RING_DEFAULT_SEATS) -> tuple[str, dict]:
    room_code = _ring_generate_code()
    game_id = f"rg_{int(time.time()*1000)}"
    players = [_ring_new_player(i) for i in range(seats)]
    full = {
        "params": {
            "mode": "ring",
            "gameId": game_id,
            "roomCode": room_code,
            "bigBlind": big_blind,
            "blindUpEveryHands": blind_up_every,
            "handCount": 0,
            "cardsPerPlayer": cards_per_player,
            "blinds": {"sb": max(1, big_blind // 2), "bb": big_blind},
            "seats": seats,
            "initialStack": initial_stack,
            "dealer": None,
            "_seq": 0,
        },
        "players": players,
        "deck": [],
        "table": {
            "board": [],
            "pot": 0,
            "bets": {i: 0 for i in range(seats)},
            "turn": None,
            "last_action": None,
            "action_queue": [],
            "sb_seat": None,
            "bb_seat": None,
            "side_pots": [],
            "winners": None,
        },
        "stage": RING_STAGE_WAITING,
        "ready_next": set(),
    }
    host_player = players[0]
    host_player.update({
        "name": player_name,
        "stack": initial_stack,
        "status": "joined",
    })
    host_session = new_session(game_id, 0, player_name)
    host_player["sessionId"] = host_session["id"]
    host_player["last_action"] = None

    GAMES[game_id] = full
    ROOM_CODES[room_code] = game_id
    return room_code, host_session


def ring_join_room(room_code: str, player_name: str) -> dict:
    game_id = ROOM_CODES.get(room_code)
    if not game_id:
        raise ValueError("room not found")
    full = GAMES.get(game_id)
    if not full:
        raise ValueError("room expired")
    initial_stack = int(full["params"].get("initialStack", 3000))
    for player in full["players"]:
        if player.get("sessionId") is None:
            seat = player["seat"]
            player.update({
                "name": player_name,
                "stack": initial_stack,
                "bet": 0,
                "committed": 0,
                "hand": [],
                "status": "joined",
                "last_action": None,
            })
            session = new_session(game_id, seat, player_name)
            player["sessionId"] = session["id"]
            _ring_try_start(full)
            return session
    raise ValueError("room is full")


def _ring_joined_seats(full: dict) -> list[int]:
    return [p["seat"] for p in full["players"] if p.get("sessionId")]


def _ring_alive_seats(full: dict) -> list[int]:
    return [p["seat"] for p in full["players"] if p.get("status") in ("active", "allin")]


def ring_next_seat(full: dict, seat: int | None, *, include_allin: bool = False) -> int | None:
    seats = full["params"].get("seats", RING_DEFAULT_SEATS)
    if seat is None:
        seat = -1
    for _ in range(seats):
        seat = (seat + 1) % seats
        player = full["players"][seat]
        status = player.get("status")
        if player.get("sessionId") is None:
            continue
        if status in ("empty", "busted"):
            continue
        if status == "folded":
            continue
        if status == "allin" and not include_allin:
            continue
        return seat
    return None


def _ring_next_seat_with_stack(full: dict, seat: int | None) -> int | None:
    seats = full["params"].get("seats", RING_DEFAULT_SEATS)
    if seat is None:
        seat = -1
    for _ in range(seats):
        seat = (seat + 1) % seats
        player = full["players"][seat]
        if player.get("sessionId") and player.get("stack", 0) > 0 and player.get("status") not in ("empty", "busted"):
            return seat
    return None


def _ring_set_action_queue(full: dict, start_seat: int | None) -> None:
    table = full["table"]
    queue: list[int] = []
    if start_seat is not None:
        seats = full["params"].get("seats", RING_DEFAULT_SEATS)
        current = start_seat
        visited = set()
        for _ in range(seats):
            if current in visited:
                break
            visited.add(current)
            player = full["players"][current]
            if player.get("status") == "active" and player.get("stack", 0) > 0:
                queue.append(current)
            current = ring_next_seat(full, current, include_allin=False)
            if current is None:
                break
    table["action_queue"] = queue
    table["turn"] = queue[0] if queue else None


def ring_recalc_pot(full: dict) -> int:
    table = full["table"]
    total = 0
    for player in full["players"]:
        seat = player["seat"]
        total += player.get("committed", 0) + table["bets"].get(seat, 0)
    table["pot"] = total
    return total


def _ring_clear_bets(full: dict) -> None:
    table = full["table"]
    for player in full["players"]:
        seat = player["seat"]
        player["bet"] = 0
        player["committed"] = 0
        table["bets"][seat] = 0
    table["pot"] = 0


def _ring_try_start(full: dict) -> None:
    if full.get("stage") != RING_STAGE_WAITING:
        return
    seats_needed = full["params"].get("seats", RING_DEFAULT_SEATS)
    joined = [p for p in full["players"] if p.get("status") == "joined" and p.get("stack", 0) > 0]
    if len(joined) < seats_needed:
        return
    _ring_start_new_hand(full)


def _ring_start_new_hand(full: dict) -> None:
    params = full["params"]
    seats = params.get("seats", RING_DEFAULT_SEATS)
    deck = create_deck()
    full["deck"] = deck
    params["handCount"] = params.get("handCount", 0) + 1
    maybe_blind_up(params)
    ready_set = full.get("ready_next")
    if isinstance(ready_set, set):
        ready_set.clear()

    table = full["table"]
    table.update({
        "board": [],
        "pot": 0,
        "bets": {i: 0 for i in range(seats)},
        "turn": None,
        "last_action": None,
        "action_queue": [],
        "sb_seat": None,
        "bb_seat": None,
        "side_pots": [],
        "winners": None,
    })

    active = []
    for player in full["players"]:
        if player.get("sessionId") is None:
            player.update({"status": "empty", "stack": 0, "hand": []})
            continue
        if player.get("stack", 0) <= 0:
            player.update({"status": "busted", "hand": [], "bet": 0, "committed": 0})
            continue
        player.update({
            "status": "active",
            "bet": 0,
            "committed": 0,
            "hand": deal(deck, params.get("cardsPerPlayer", 3)),
            "last_action": None,
        })
        active.append(player["seat"])

    if len(active) < 2:
        full["stage"] = "finished"
        return

    dealer = params.get("dealer")
    if dealer is None or dealer not in active:
        dealer = random.choice(active)
    else:
        next_dealer = _ring_next_seat_with_stack(full, dealer)
        dealer = next_dealer if next_dealer is not None else dealer
    params["dealer"] = dealer

    _ring_post_blinds(full)
    full["stage"] = "preflop"
    start = ring_next_seat(full, full["table"].get("bb_seat"), include_allin=False)
    _ring_set_action_queue(full, start)
    ring_recalc_pot(full)
    _ring_auto_runout_if_allin(full)


def _ring_post_blinds(full: dict) -> None:
    params = full["params"]
    table = full["table"]
    sb_amt = params["blinds"]["sb"]
    bb_amt = params["blinds"]["bb"]
    dealer = params.get("dealer")
    sb_seat = _ring_next_seat_with_stack(full, dealer)
    bb_seat = _ring_next_seat_with_stack(full, sb_seat)
    table["sb_seat"] = sb_seat
    table["bb_seat"] = bb_seat

    # ★ ここが HU 特例：生存者が2人だけなら Dealer=SB に合わせる
    alive = _ring_alive_seats(full)
    if len(alive) == 2 and sb_seat is not None:
        params["dealer"] = sb_seat

    for seat, amt in ((sb_seat, sb_amt), (bb_seat, bb_amt)):
        if seat is None:
            continue
        player = full["players"][seat]
        pay = min(amt, player.get("stack", 0))
        player["stack"] -= pay
        table["bets"][seat] += pay
        player["bet"] = table["bets"][seat]
        if player["stack"] == 0:
            player["status"] = 'allin'
        player["last_action"] = {"type": "blind", "amount": pay}
    ring_recalc_pot(full)


def _ring_to_call(full: dict, seat: int) -> int:
    table = full["table"]
    active_bets = [table["bets"].get(p["seat"], 0)
                   for p in full["players"]
                   if p.get("status") not in ("folded", "empty", "busted") and p.get("sessionId")]
    max_bet = max(active_bets) if active_bets else 0
    return max(0, max_bet - table["bets"].get(seat, 0))


def _ring_update_last_action(full: dict, typ: str, seat: int | None, amount: int | None = None) -> None:
    full["table"]["last_action"] = {
        "type": typ,
        "by": seat,
        "street": full.get("stage"),
        "amount": amount,
        "ts": time.time(),
    }


def _ring_finish_if_single(full: dict, reason: str) -> bool:
    alive = _ring_alive_seats(full)
    if len(alive) == 1:
        winner_seat = alive[0]
        pot = ring_recalc_pot(full)
        winner = full["players"][winner_seat]
        winner["stack"] += pot
        _ring_clear_bets(full)
        full["stage"] = "showdown"
        full["table"].update({
            "winners": [{"seat": winner_seat, "amount": pot, "reason": reason}],
            "action_queue": [],
            "turn": None,
        })
        return True
    return False


def _ring_rebuild_queue_after_raise(full: dict, raiser_seat: int) -> None:
    next_seat = ring_next_seat(full, raiser_seat, include_allin=False)
    queue: list[int] = []
    if next_seat is not None:
        start = next_seat
        seats = full["params"].get("seats", RING_DEFAULT_SEATS)
        for _ in range(seats):
            player = full["players"][next_seat]
            if player.get("status") == "active" and player.get("stack", 0) > 0:
                queue.append(next_seat)
            next_seat = ring_next_seat(full, next_seat, include_allin=False)
            if next_seat is None or next_seat == raiser_seat or next_seat == start:
                if next_seat == raiser_seat:
                    break
                if next_seat is None:
                    break
                if next_seat == start:
                    break
    full["table"]["action_queue"] = queue
    full["table"]["turn"] = queue[0] if queue else None


def _ring_finish_betting_round(full: dict) -> None:
    table = full["table"]
    params = full["params"]
    seats = params.get("seats", RING_DEFAULT_SEATS)
    for seat in range(seats):
        bet = table["bets"].get(seat, 0)
        if bet:
            player = full["players"][seat]
            player["committed"] = player.get("committed", 0) + bet
            player["bet"] = 0
            table["bets"][seat] = 0
    table["action_queue"] = []
    table["turn"] = None

    stage = full.get("stage")
    if stage == 'preflop':
        table["board"] = table["board"] + deal(full["deck"], 3)
        full["stage"] = 'flop'
        start = ring_next_seat(full, params.get("dealer"), include_allin=False)
    elif stage == 'flop':
        table["board"].extend(deal(full["deck"], 1))
        full["stage"] = 'turn'
        start = ring_next_seat(full, params.get("dealer"), include_allin=False)
    elif stage == 'turn':
        table["board"].extend(deal(full["deck"], 1))
        full["stage"] = 'river'
        start = ring_next_seat(full, params.get("dealer"), include_allin=False)
    else:
        _ring_do_showdown(full, reason='showdown')
        return

    _ring_set_action_queue(full, start)
    ring_recalc_pot(full)
    _ring_auto_runout_if_allin(full)


def ring_apply_action(full: dict, seat: int, typ: str, amount: int | None = None) -> tuple[bool, str | None]:
    if full.get("stage") not in RING_STREETS:
        return False, "hand is not active"
    table = full["table"]
    queue = table.get("action_queue") or []
    if not queue or queue[0] != seat:
        return False, "not your turn"
    player = full["players"][seat]
    status = player.get("status")
    if status not in ("active", "allin"):
        return False, "player not active"

    if typ == 'fold':
        player["status"] = 'folded'
        player["last_action"] = {"type": "fold"}
        queue.pop(0)
        table["action_queue"] = queue
        table["turn"] = queue[0] if queue else None
        _ring_update_last_action(full, 'fold', seat)
        if _ring_finish_if_single(full, 'fold'):
            return True, None
        if not queue:
            _ring_finish_betting_round(full)
        return True, None

    to_call = _ring_to_call(full, seat)
    if typ == 'check':
        if to_call > 0:
            return False, "cannot check"
        player["last_action"] = {"type": "check"}
        queue.pop(0)
        table["turn"] = queue[0] if queue else None
        _ring_update_last_action(full, 'check', seat)
        if not queue:
            _ring_finish_betting_round(full)
        return True, None

    if typ in ('call', 'allin'):
        pay = to_call
        available = player.get("stack", 0)
        need = min(pay, available)
        player["stack"] -= need
        table["bets"][seat] += need
        player["bet"] = table["bets"][seat]
        if player["stack"] == 0:
            player["status"] = 'allin'
        player["last_action"] = {"type": "call", "amount": need}
        queue.pop(0)
        table["action_queue"] = queue
        table["turn"] = queue[0] if queue else None
        _ring_update_last_action(full, 'call', seat, need)
        ring_recalc_pot(full)
        if _ring_finish_if_single(full, 'fold'):
            return True, None
        if not queue:
            _ring_finish_betting_round(full)
        else:
            _ring_auto_runout_if_allin(full)
        return True, None

    if typ == 'raise':
        if amount is None:
            return False, "invalid amount"
        params = full["params"]
        current_bet = table["bets"].get(seat, 0)
        target_total = int(amount)
        if target_total <= current_bet:
            target_total = current_bet + int(amount)
        to_call_now = _ring_to_call(full, seat)
        min_total = current_bet + to_call_now + params.get("blinds", {}).get("bb", 0)
        if to_call_now == 0:
            min_total = max(min_total, params.get("blinds", {}).get("bb", 0))
        if target_total < min_total:
            target_total = min_total
        delta = target_total - current_bet
        if delta <= 0:
            return False, "raise must increase"
        available = player.get("stack", 0)
        commit = min(delta, available)
        if commit <= 0:
            return False, "insufficient stack"
        player["stack"] -= commit
        table["bets"][seat] = current_bet + commit
        player["bet"] = table["bets"][seat]
        if player["stack"] == 0:
            player["status"] = 'allin'
        player["last_action"] = {"type": "raise", "amount": table["bets"][seat]}
        queue.pop(0)
        _ring_rebuild_queue_after_raise(full, seat)
        _ring_update_last_action(full, 'raise', seat, table["bets"][seat])
        ring_recalc_pot(full)
        _ring_auto_runout_if_allin(full)
        return True, None

    return False, "unknown action"


def _ring_auto_runout_if_allin(full: dict) -> None:
    while full.get("stage") in RING_STREETS:
        alive = _ring_alive_seats(full)
        if not alive:
            return
        if any(full["players"][seat].get("status") == 'active' and full["players"][seat].get("stack", 0) > 0 for seat in alive):
            return
        if full.get("stage") == 'river':
            _ring_finish_betting_round(full)
            return
        _ring_finish_betting_round(full)
        if full.get("stage") == 'showdown':
            return


def _ring_compute_side_pots(full: dict, contributions: dict[int, int]) -> tuple[list[dict], list[dict]]:
    remaining = contributions.copy()
    pots: list[dict] = []
    winnings: dict[int, int] = {}
    players = full["players"]
    board = full["table"].get("board", [])

    while True:
        seats_with = [seat for seat, amt in remaining.items() if amt > 0]
        if not seats_with:
            break
        min_amt = min(remaining[seat] for seat in seats_with)
        pot_value = 0
        eligible: list[int] = []
        for seat in seats_with:
            pot_value += min_amt
            remaining[seat] -= min_amt
            player = players[seat]
            if player.get("status") in ("active", "allin") and player.get("hand"):
                eligible.append(seat)
        if pot_value <= 0 or not eligible:
            continue
        best_score = None
        winners: list[int] = []
        scores: dict[int, tuple] = {}
        for seat in eligible:
            player = players[seat]
            score, _ = best5_from_8(player.get("hand", []), board)
            scores[seat] = score
            if best_score is None or score > best_score:
                best_score = score
                winners = [seat]
            elif score == best_score:
                winners.append(seat)
        share = pot_value // len(winners)
        remainder = pot_value - share * len(winners)
        pots.append({"amount": pot_value, "eligible": eligible, "winners": winners})
        for idx, seat in enumerate(winners):
            gain = share + (1 if idx < remainder else 0)
            players[seat]["stack"] += gain
            winnings[seat] = winnings.get(seat, 0) + gain
    winners_list = [{"seat": seat, "amount": amt, "reason": 'showdown'} for seat, amt in winnings.items()]
    return pots, winners_list


def _ring_do_showdown(full: dict, reason: str = 'showdown') -> None:
    params = full["params"]
    seats = params.get("seats", RING_DEFAULT_SEATS)
    table = full["table"]
    for seat in range(seats):
        bet = table["bets"].get(seat, 0)
        if bet:
            player = full["players"][seat]
            player["committed"] = player.get("committed", 0) + bet
            player["bet"] = 0
            table["bets"][seat] = 0
    contributions = {player["seat"]: player.get("committed", 0) for player in full["players"]}
    pots, winners = _ring_compute_side_pots(full, contributions)
    table["side_pots"] = pots
    table["winners"] = winners
    table["action_queue"] = []
    table["turn"] = None
    _ring_clear_bets(full)
    for player in full["players"]:
        if player.get("status") in ("folded", "active", "allin"):
            player["status"] = "joined" if player.get("stack", 0) > 0 else "busted"
        player["last_action"] = None
    full["stage"] = 'showdown'


def ring_ready_next(full: dict, seat: int) -> tuple[bool, str | None]:
    if full.get("stage") not in ('showdown', 'finished'):
        return False, "cannot ready_next before showdown"
    ready_set = full.setdefault("ready_next", set())
    ready_set.add(seat)
    active = [p["seat"] for p in full["players"] if p.get("sessionId") and p.get("stack", 0) > 0]
    if full.get("stage") == 'finished':
        return True, None
    if active and all(s in ready_set for s in active) and len(active) >= 2:
        _ring_start_new_hand(full)
        return True, None
    return True, None

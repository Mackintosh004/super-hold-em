import pytest

from conftest import cards
from poker.ring import engine as ring
from poker.state import GAMES


def start_ring(seats=3, stack=1000):
    code, host = ring.create_ring_room("P0", initial_stack=stack, big_blind=100, seats=seats)
    for i in range(1, seats):
        ring.ring_join_room(code, f"P{i}")
    return code, GAMES[host["gameId"]]


def total_chips(full):
    return sum(p["stack"] for p in full["players"]) + full["table"]["pot"]


def test_hand_starts_when_table_is_full():
    code, host = ring.create_ring_room("P0", seats=3)
    full = GAMES[host["gameId"]]
    ring.ring_join_room(code, "P1")
    assert full["stage"] == "waiting"
    ring.ring_join_room(code, "P2")
    assert full["stage"] == "preflop"
    assert full["table"]["pot"] == 150


def test_join_errors():
    with pytest.raises(ValueError, match="room not found"):
        ring.ring_join_room("NOPE00", "x")
    code, _ = start_ring(seats=2)
    with pytest.raises(ValueError, match="room is full"):
        ring.ring_join_room(code, "late")


def test_everyone_folds_to_last_player():
    _, full = start_ring(seats=3)
    before = total_chips(full)
    while full["stage"] == "preflop" and len(full["table"]["action_queue"]) > 0:
        seat = full["table"]["action_queue"][0]
        ok, err = ring.ring_apply_action(full, seat, "fold")
        assert ok, err
    assert full["stage"] == "showdown"
    assert len(full["table"]["winners"]) == 1
    assert total_chips(full) == before


def test_side_pots_split_by_contribution():
    """ショートスタックの勝者はメインポットのみ受け取り、サイドポットは残りで争う。"""
    full = {
        "players": [
            {"seat": 0, "status": "allin", "stack": 0, "hand": cards("A♠ A♥ A♦")},   # 最強だが 100 しか出していない
            {"seat": 1, "status": "active", "stack": 0, "hand": cards("K♠ Q♥ 3♦")},  # キングのワンペア
            {"seat": 2, "status": "active", "stack": 0, "hand": cards("Q♠ 3♥ 4♦")},
        ],
        "table": {"board": cards("K♦ 9♣ 7♠ 5♥ 2♣")},
    }
    pots, winners = ring._ring_compute_side_pots(full, {0: 100, 1: 300, 2: 300})

    assert [p["amount"] for p in pots] == [300, 400]
    assert pots[0]["winners"] == [0]
    assert pots[1]["winners"] == [1]
    assert {w["seat"]: w["amount"] for w in winners} == {0: 300, 1: 400}


def test_ready_next_starts_new_hand_when_all_ready():
    _, full = start_ring(seats=2)
    seat = full["table"]["action_queue"][0]
    ring.ring_apply_action(full, seat, "fold")
    assert full["stage"] == "showdown"

    ring.ring_ready_next(full, 0)
    assert full["stage"] == "showdown"
    ring.ring_ready_next(full, 1)
    assert full["stage"] == "preflop"
    assert full["params"]["handCount"] == 2

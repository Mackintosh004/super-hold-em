import pytest

from conftest import cards
from poker.hand_eval import best5_from_8, rank_5

STRAIGHT_FLUSH, QUADS, FULL_HOUSE, FLUSH, STRAIGHT, TRIPS, TWO_PAIR, PAIR, HIGH = 8, 7, 6, 5, 4, 3, 2, 1, 0


@pytest.mark.parametrize("hand, category", [
    ("9♠ 10♠ J♠ Q♠ K♠", STRAIGHT_FLUSH),
    ("7♠ 7♥ 7♦ 7♣ 2♠", QUADS),
    ("7♠ 7♥ 7♦ 2♣ 2♠", FULL_HOUSE),
    ("2♠ 9♠ J♠ 4♠ K♠", FLUSH),
    ("5♠ 6♥ 7♦ 8♣ 9♠", STRAIGHT),
    ("Q♠ Q♥ Q♦ 2♣ 9♠", TRIPS),
    ("Q♠ Q♥ 9♦ 9♣ 2♠", TWO_PAIR),
    ("Q♠ Q♥ 9♦ 4♣ 2♠", PAIR),
    ("A♠ Q♥ 9♦ 4♣ 2♠", HIGH),
])
def test_rank_5_categories(hand, category):
    assert rank_5(cards(hand))[0] == category


def test_wheel_is_five_high_straight():
    # A-2-3-4-5 は 5 ハイのストレートで、6 ハイのストレートに負ける
    wheel = rank_5(cards("A♠ 2♥ 3♦ 4♣ 5♠"))
    six_high = rank_5(cards("2♥ 3♦ 4♣ 5♠ 6♠"))
    assert wheel == (STRAIGHT, [5])
    assert six_high > wheel


def test_kicker_breaks_tie():
    assert rank_5(cards("Q♠ Q♥ A♦ 4♣ 2♠")) > rank_5(cards("Q♦ Q♣ K♦ 4♥ 2♥"))


def test_best5_from_8_picks_strongest_combination():
    hole = cards("A♠ K♠ 2♥")
    board = cards("Q♠ J♠ 10♠ 2♦ 2♣")
    score, best = best5_from_8(hole, board)
    assert score == (STRAIGHT_FLUSH, [14])
    assert sorted(c["rank"] for c in best) == sorted(["A", "K", "Q", "J", "10"])

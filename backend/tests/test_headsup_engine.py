from conftest import cards
from poker.headsup import engine
from poker.state import GAMES


def new_game(stack=2000, bb=100):
    game_id, _, _ = engine.create_game("hero", "villain", initial_stack=stack, big_blind=bb)
    return GAMES[game_id]


def chips_total(full):
    return (full["players"]["hero"]["stack"] + full["players"]["villain"]["stack"]
            + full["table"]["pot"])


def test_create_game_posts_blinds_and_deals():
    full = new_game()
    dealer = full["params"]["dealer"]
    bb_seat = engine.other(dealer)
    assert full["table"]["bets"] == {dealer: 50, bb_seat: 100}
    assert full["table"]["pot"] == 150
    assert full["table"]["turn"] == dealer  # HU プリフロップは SB(=ディーラー) から
    assert len(full["players"]["hero"]["hand"]) == 3
    assert len(full["deck"]) == 52 - 6


def test_fold_awards_pot_after_settlement():
    full = new_game()
    sb = full["params"]["dealer"]
    bb = engine.other(sb)

    ok, err = engine.apply_action(full, sb, "fold")
    assert ok, err
    assert full["stage"] == "showdown"
    assert full["table"]["winners"] == [{"seat": bb, "amount": 150, "reason": "fold"}]
    # 演出が終わるまでスタックは確定しない
    assert full["players"][bb]["stack"] == 1900

    assert engine.commit_pending_settle(full)
    assert full["players"][bb]["stack"] == 2050
    assert full["players"][sb]["stack"] == 1950


def test_cannot_act_out_of_turn():
    full = new_game()
    bb = engine.other(full["params"]["dealer"])
    assert engine.apply_action(full, bb, "check") == (False, "not your turn")


def test_cannot_check_facing_bet():
    full = new_game()
    sb = full["params"]["dealer"]
    assert engine.apply_action(full, sb, "check") == (False, "cannot check when facing a bet")


def test_limp_and_check_moves_to_flop():
    full = new_game()
    sb = full["params"]["dealer"]
    bb = engine.other(sb)

    assert engine.apply_action(full, sb, "call")[0]
    assert full["table"]["option"] == bb  # BB にオプションが付く
    assert engine.apply_action(full, bb, "check")[0]

    assert full["stage"] == "flop"
    assert len(full["table"]["board"]) == 3
    assert full["table"]["pot"] == 200
    assert full["table"]["turn"] == bb  # ポストフロップは BB から


def test_raise_below_minimum_is_raised_to_minimum():
    full = new_game()
    sb = full["params"]["dealer"]
    assert engine.apply_action(full, sb, "raise", 120)[0]
    # 最小レイズ = 自分のベット50 + コール額50 + BB100 = 200
    assert full["table"]["bets"][sb] == 200


def test_allin_and_call_runs_out_board_to_showdown():
    full = new_game()
    sb = full["params"]["dealer"]
    bb = engine.other(sb)
    before = chips_total(full)

    assert engine.apply_action(full, sb, "raise", 2000)[0]
    assert full["players"][sb]["stack"] == 0
    assert engine.apply_action(full, bb, "call")[0]

    assert full["stage"] == "showdown"
    assert len(full["table"]["board"]) == 5
    engine.commit_pending_settle(full)
    assert chips_total(full) == before  # チップが増減しない
    assert full["table"]["game_over"]["reason"] in ("bankrupt", "showdown")


def test_split_pot_on_identical_hands():
    full = new_game()
    full["table"]["board"] = cards("A♠ K♠ Q♠ J♠ 10♠")  # ボードがロイヤルなので必ず引き分け
    full["players"]["hero"]["hand"] = cards("2♥ 3♥ 4♦")
    full["players"]["villain"]["hand"] = cards("2♦ 3♦ 4♥")

    engine.do_showdown(full)
    amounts = sorted(w["amount"] for w in full["table"]["winners"])
    assert amounts == [75, 75]
    assert full["table"]["pending_settle"]["serverWinner"] is None


def test_start_next_hand_rotates_dealer_and_raises_blinds():
    game_id, _, _ = engine.create_game("hero", "villain", big_blind=100, blind_up_every=1)
    full = GAMES[game_id]
    first_dealer = full["params"]["dealer"]
    engine.apply_action(full, first_dealer, "fold")

    engine.start_next_hand(full)
    assert full["params"]["dealer"] == engine.other(first_dealer)
    assert full["params"]["handCount"] == 2
    assert full["params"]["blinds"] == {"sb": 100, "bb": 200}
    assert full["stage"] == "preflop"

"""ヘッズアップ（1対1）のゲーム進行ロジック。"""
import random
import time
from typing import Optional, Tuple

from ..cards import Seat, create_deck, deal, maybe_blind_up
from ..hand_eval import best5_from_8
from ..state import GAMES, new_session

def _mark_allin_and_notify(full: dict, seat: Seat):
    # last_action を "allin" で明示
    full["table"]["last_action"] = {
        "type": "allin",
        "by": seat,
        "street": full.get("stage"),
        "amount": full["table"]["bets"][seat],
        "ts": time.time(),
    }
    from ..broadcast import broadcast_event, bump_snapshot_seq, send_snapshot_all  # 循環import回避

    gid = full["params"]["gameId"]
    bump_snapshot_seq(full)

    # 1) 専用の軽量イベント（UI が即トリガできる）
    broadcast_event(gid, "ALLIN", {
        "gameId": gid,
        "seat": seat,
        "stage": full.get("stage"),
        "betTotal": full["table"]["bets"][seat],
        "serverSeq": int(full["params"].get("_seq", 0)),
    })

    # 2) 念のため snapshot も即時再送（UI が lastAction を参照する場合用）
    send_snapshot_all(gid)

# ====== 合法アクション算出（HU）======
def compute_action_options(full: dict, seat: Seat) -> dict:
    """座席 seat に対する現在の合法アクション候補とサイジング域を返す。
    UI はこの値だけを信じてボタンを出せば良い。
    """
    table = full["table"]; params = full["params"]; players = full["players"]
    stage = full.get("stage")
    bb = params["blinds"]["bb"]
    my = players[seat]
    my_bet = table["bets"][seat]; opp_bet = table["bets"][other(seat)]
    to_call_amt = max(0, opp_bet - my_bet)
    my_stack = my["stack"]

    # ターンでない/ショーダウンは何もできない
    if stage == "showdown" or table.get("turn") != seat:
        return {
            "turn": False, "toCall": to_call_amt, "canCheck": False, "canCall": False, "canFold": False,
            "minRaiseAbs": None, "maxRaiseAbs": None, "canAllin": False,
            "reasons": ["not-your-turn-or-showdown"]
        }

    # check / call / fold 可否
    can_check = (to_call_amt == 0)
    can_call  = (to_call_amt > 0 and my_stack > 0)
    can_fold  = True  # 常に許す（UIで非推奨でも可）

    # レイズ下限（総額=absolute）
    # 「未ベットからのオープン」or「コールがある局面での最小レイズ」を bb 基準で矯正
    if opp_bet == 0:
        min_total_abs = max(bb, my_bet + bb)
    else:
        min_total_abs = my_bet + to_call_amt + bb

    # レイズ上限（総額）はオールイン総額
    max_total_abs = my_bet + my_stack
    can_raise = (max_total_abs > my_bet) and (max_total_abs >= min_total_abs)
    can_allin_anytime = (my_stack > 0)

    # HU プリフロップの「BBオプション（=checkでフロップ）」の可視化（任意）
    option_holder = table.get("option")

    return {
        "turn": True,
        "toCall": to_call_amt,
        "canCheck": can_check,
        "canCall": can_call,
        "canFold": can_fold,
        "minRaiseAbs": int(min_total_abs) if can_raise else None,
        "maxRaiseAbs": int(max_total_abs),   # ← 上限は常に提示（UIがAll-inで使う）
        "canAllin": can_allin_anytime,       # ← いつでもTrue（手番中・スタック>0）
        "optionHolder": option_holder,
    }

def create_game(player_hero_name: str, player_villain_name: str, *, mode: str = "pvp",
                initial_stack: int = 2000, big_blind: int = 100,
                blind_up_every: int = 4, cards_per_player: int = 3) -> Tuple[str, dict, dict]:
    game_id = f"g_{int(time.time()*1000)}"
    deck = create_deck()
    hero = {"stack": initial_stack, "bet": 0, "hand": deal(deck, cards_per_player), "name": player_hero_name}
    villain = {"stack": initial_stack, "bet": 0, "hand": deal(deck, cards_per_player), "name": player_villain_name}
    dealer: Seat = random.choice(["hero", "villain"])

    full = {
        "params": {
            "gameId": game_id, "bigBlind": big_blind, "blindUpEveryHands": blind_up_every,
            "handCount": 1, "dealer": dealer, "cardsPerPlayer": cards_per_player,
            "blinds": {"sb": big_blind // 2, "bb": big_blind}, "_seq": 0,
            "mode": mode,
        },
        "table": {
            "board": [], "pot": 0, "committed": 0, "turn": dealer,
            "bets": {"hero": 0, "villain": 0}, "last_action": None,
            # ★ 追加: ストリート内の行動フラグとオプション保持者
            "acted": {"hero": False, "villain": False},
            "option": None,
        },
        "players": {"hero": hero, "villain": villain},
        "deck": deck, "stage": "preflop",
    }
    post_blinds(full)
    ensure_preflop_bootstrap(full)
    GAMES[game_id] = full

    sess_hero = new_session(game_id, "hero", player_hero_name)
    sess_vil  = new_session(game_id, "villain", player_villain_name)
    return game_id, sess_hero, sess_vil

def other(seat: Seat) -> Seat:
    return "villain" if seat == "hero" else "hero"

def to_call(full: dict, seat: Seat) -> int:
    b = full["table"]["bets"]; return max(0, b[other(seat)] - b[seat])

def recalc_pot(full: dict) -> int:
    b = full["table"]["bets"]; c = full["table"].get("committed", 0)
    full["table"]["pot"] = c + b["hero"] + b["villain"]
    return full["table"]["pot"]

def post_blinds(full: dict):
    sb = full["params"]["blinds"]["sb"]; bb = full["params"]["blinds"]["bb"]
    sb_seat: Seat = full["params"]["dealer"]; bb_seat: Seat = other(sb_seat)
    for seat, amt in ((sb_seat, sb), (bb_seat, bb)):
        p = full["players"][seat]
        pay = min(amt, p["stack"])
        p["stack"] -= pay
        full["table"]["bets"][seat] += pay
    recalc_pot(full)

def street_first_to_act(full: dict) -> Seat:
    d = full["params"]["dealer"]
    return d if full.get("stage") == "preflop" else other(d)

def start_new_street(full: dict, stage: str):
    b = full["table"]["bets"]
    full["table"]["committed"] += b["hero"] + b["villain"]
    full["table"]["bets"] = {"hero": 0, "villain": 0}
    full["stage"] = stage
    full["table"]["turn"] = street_first_to_act(full)
    full["table"]["last_action"] = None
    # ★ 追加: 新しいストリート開始時にリセット
    full["table"]["acted"] = {"hero": False, "villain": False}
    full["table"]["option"] = None
    full["table"]["last_raise_size"] = full["params"]["blinds"]["bb"]
    recalc_pot(full)

def move_to_flop(full: dict):
    full["table"]["board"].extend(deal(full["deck"], 3))
    start_new_street(full, "flop")

def move_to_turn(full: dict):
    full["table"]["board"].extend(deal(full["deck"], 1))
    start_new_street(full, "turn")

def move_to_river(full: dict):
    full["table"]["board"].extend(deal(full["deck"], 1))
    start_new_street(full, "river")

def do_showdown(full: dict):
    pot = recalc_pot(full)
    hero = full["players"]["hero"]; villain = full["players"]["villain"]
    board = full["table"]["board"]

    # 役評価（既存ロジック）
    h_best, h_comb = best5_from_8(hero["hand"], board)
    v_best, v_comb = best5_from_8(villain["hand"], board)

    # 勝者と配当だけ決める（スタック/ポットはこの時点で触らない）
    if h_best > v_best:
        winners = [{"seat": "hero", "amount": pot, "reason": "showdown"}]
        new_stacks = {"hero": hero["stack"] + pot, "villain": villain["stack"]}
        server_winner = "hero"
    elif v_best > h_best:
        winners = [{"seat": "villain", "amount": pot, "reason": "showdown"}]
        new_stacks = {"hero": hero["stack"], "villain": villain["stack"] + pot}
        server_winner = "villain"
    else:
        hshare = pot // 2
        vshare = pot - hshare
        winners = [
            {"seat": "hero", "amount": hshare, "reason": "showdown"},
            {"seat": "villain", "amount": vshare, "reason": "showdown"},
        ]
        new_stacks = {"hero": hero["stack"] + hshare, "villain": villain["stack"] + vshare}
        server_winner = None  # split

    # UI 参照用の評価詳細と winners を公開
    full["table"]["handScores"] = {
        "hero": {"rank": h_best[0], "kickers": h_best[1], "best5": list(h_comb) if h_comb else None},
        "villain": {"rank": v_best[0], "kickers": v_best[1], "best5": list(v_comb) if v_comb else None},
    }
    full["table"]["winners"] = winners
    full["table"]["last_action"] = {"type": "showdown", "by": None, "street": "river", "ts": time.time()}
    full["stage"] = "showdown"

    # ★ここが新規：最終反映は保留にしておく（pot も保持）
    full["table"]["pending_settle"] = {
        "new_stacks": new_stacks,
        "winners": winners,
        "serverWinner": server_winner,
        "pot": pot,            # ← ポットのプレビュー値
        "ts": time.time(),
    }

def commit_pending_settle(full: dict) -> bool:
    ps = (full.get("table") or {}).get("pending_settle")
    if not ps:
        return False

    # スタック更新（既存）
    ns = ps.get("new_stacks") or {}
    if "hero" in ns: full["players"]["hero"]["stack"] = int(ns["hero"])
    if "villain" in ns: full["players"]["villain"]["stack"] = int(ns["villain"])

    # pot/bets を 0（既存）
    full["table"]["bets"] = {"hero": 0, "villain": 0}
    full["table"]["committed"] = 0
    full["table"]["pot"] = 0

    # ★ 追加: 決済コミットの合図
    full["table"]["settlement_committed"] = True

    # ★ 追加: 終局（破産含む）をサーバ側で確定
    h = full["players"]["hero"]["stack"]
    v = full["players"]["villain"]["stack"]
    winners = ps.get("winners") or []
    server_winner = ps.get("serverWinner")
    if h <= 0 or v <= 0:
        winner = "villain" if h <= 0 else "hero"
        loser  = "hero"    if h <= 0 else "villain"
        full["table"]["game_over"] = {
            "winner": winner,
            "loser": loser,
            "reason": "bankrupt",  # fold/showdown は do_showdown/fold分岐で winners に入ってる
            "at": int(time.time() * 1000),
        }
    elif winners:
        # 破産でなくてもショーダウンやフォールドでハンド終了なら game_over を出しておく（任意）
        full["table"]["game_over"] = {
            "winner": server_winner,           # split のときは None
            "loser": None,
            "reason": winners[0].get("reason","showdown"),
            "at": int(time.time() * 1000),
        }
    else:
        full["table"].pop("game_over", None)

    full["table"]["pending_settle"] = None
    return True

# ====== ストリート終了判定 ======
def maybe_end_street_after_action(full: dict, actor: Seat, action_type: str, prev_last_action: Optional[dict]=None):
    # ★ ランナウト中は他経路からのストリート進行/ショーダウンを禁止
    if full["table"].get("in_allin_runout"):
        return
    st = full["stage"]
    prev = prev_last_action if prev_last_action is not None else full["table"].get("last_action")

    # ---- HU: プリフロップは専用ロジック ----
    if st == "preflop":
        dealer = full["params"]["dealer"]
        bb = other(dealer)
        acted = full["table"].get("acted", {"hero": False, "villain": False})
        opt = full["table"].get("option")

        # フォールドは即終了（既存）
        if action_type == "fold":
            do_showdown(full)
            return

        # 1) オプション保持者のチェックで即フロップへ
        if action_type == "check" and opt == actor:
            full["table"]["option"] = None
            move_to_flop(full)
            return

        # 2) レイズが発生した後、額が揃って最後に未行動側がコールしたらフロップへ
        #    （＝直前にレイズした側は acted=True、今コールした側は acted=True、bets は一致）
        if action_type in ("call", "check"):
            if _bets_equal(full) and acted.get(other(actor), False):
                move_to_flop(full)
                return

        # 3) BB のチェック（＝オプション相当）でもフロップへ
        if action_type in ("call", "check") and actor == bb and _bets_equal(full):
            move_to_flop(full)
            return

        # それ以外は続行
        return

    # ---- Postflop: 従来どおり ----
    end_now = False
    if action_type == "call":
        end_now = True
    elif action_type == "check":
        if prev and prev.get("type") == "check" and prev.get("by") != actor:
            end_now = True

    if not end_now:
        return

    if st == "flop":
        move_to_turn(full)
    elif st == "turn":
        move_to_river(full)
    elif st == "river":
        do_showdown(full)

# ====== オールイン自動ランナウト ======
def _bets_equal(full: dict) -> bool:
    b=full["table"]["bets"]; return b["hero"]==b["villain"]

def any_allin(full: dict) -> bool:
    return full["players"]["hero"]["stack"]==0 or full["players"]["villain"]["stack"]==0

def runout_to_showdown_if_allin(full: dict, game_id: Optional[str]=None, per_step_delay: float=0.45):
    # すでに決着なら何もしない
    if full.get("stage") == "showdown":
        return

    # 再入ガード：ランナウト中なら何もしない
    if full["table"].get("in_allin_runout"):
        return

    # オールインが発生していなければ何もしない
    if not any_allin(full):
        return

    # 等額化（両者オールインで不一致なら超過分返金）
    b = full["table"]["bets"]
    hero_allin = full["players"]["hero"]["stack"] == 0
    vil_allin  = full["players"]["villain"]["stack"] == 0
    both_allin = hero_allin and vil_allin
    if both_allin and b["hero"] != b["villain"]:
        over = "hero" if b["hero"] > b["villain"] else "villain"
        under = "villain" if over == "hero" else "hero"
        diff = b[over] - b[under]
        full["players"][over]["stack"] += diff
        b[over] -= diff
        recalc_pot(full)

    # ランナウト開始条件：HUでは「誰かがALL-IN かつ ベット等額」
    if not (any_allin(full) and _bets_equal(full)):
        return

    # ここから原子的に処理（再入ガードと手番凍結）
    full["table"]["in_allin_runout"] = True
    saved_turn = full["table"].get("turn")
    full["table"]["turn"] = None
    try:
        # 未コミットを畳む（1回だけ）
        add = b["hero"] + b["villain"]
        if add > 0:
            full["table"]["committed"] += add
            full["table"]["bets"] = {"hero": 0, "villain": 0}
            recalc_pot(full)

        # 残りのコミュニティカードを一気に確定（途中スナップショットは送らない）
        board = full["table"]["board"]
        need = 5 - len(board)
        if need > 0:
            board.extend(deal(full["deck"], need))
        # ストリート遷移は挟まず、そのまま役計算へ

        # 役判定→winners/pending_settle 設定と stage='showdown'
        do_showdown(full)

        # 最後に1回だけ配信（UIはショーダウン検知でゲートを開き、5枚を順に捲る）
        if game_id:
            from ..broadcast import send_snapshot_all  # 循環import回避
            send_snapshot_all(game_id)

        # マーカー
        full["table"]["is_allin_runout"] = True
    finally:
        # ランナウト終了
        full["table"]["in_allin_runout"] = False
        # 例外等でショーダウンに至っていなければ手番復元
        if full.get("stage") != "showdown":
            full["table"]["turn"] = saved_turn

def ensure_preflop_bootstrap(full: dict):
    try:
        if full.get("stage")!="preflop": return
        bets=full["table"]["bets"]
        if (full["table"]["pot"]==0) and (bets["hero"]==0) and (bets["villain"]==0):
            post_blinds(full)
            full["table"]["turn"]=full["params"]["dealer"]
            recalc_pot(full)
    except Exception: pass

def start_next_hand(full: dict):
    commit_pending_settle(full)
    p=full["params"]; p["handCount"]+=1; p["dealer"]=other(p["dealer"]); maybe_blind_up(p)
    full["deck"]=create_deck(); cpp=p.get("cardsPerPlayer",3)
    full["players"]["hero"]["bet"]=0; full["players"]["villain"]["bet"]=0
    full["players"]["hero"]["hand"]=deal(full["deck"],cpp)
    full["players"]["villain"]["hand"]=deal(full["deck"],cpp)
    full["table"]={
        "board":[], "pot":0, "committed":0, "turn":p["dealer"],
        "bets":{"hero":0,"villain":0}, "last_action":None,
        "acted":{"hero":False,"villain":False},
        "option":None,
        "winners": None,
        "handScores": None,
        "pending_settle": None, 
        "settlement_committed": False,
    }
    full["stage"]="preflop"
    post_blinds(full)
    ensure_preflop_bootstrap(full)

# ====== アクション一元処理 ======
def _set_last_action(full: dict, typ: str, by: Seat, amount: Optional[int]=None):
    full["table"]["last_action"] = {
        "type": typ, "by": by, "street": full["stage"], "amount": amount, "ts": time.time()
    }

def apply_action(full: dict, seat: Seat, typ: str, amount: Optional[int]=None) -> Tuple[bool, Optional[str]]:
    # ランナウト中は操作不可
    if full["table"].get("in_allin_runout"):
        return False, "all-in runout in progress"
    opp: Seat = other(seat)
    bets = full["table"]["bets"]
    stacks = full["players"]
    bb = full["params"]["blinds"]["bb"]
    acted = full["table"].setdefault("acted", {"hero": False, "villain": False})

    # 妥当性チェック（foldは常に可）
    if typ != "fold" and full["table"]["turn"] != seat:
        return False, "not your turn"

    if typ == "fold":
        recalc_pot(full)
        pot_amt = full["table"]["pot"]
        winner = opp

        # 勝者情報だけ公開（UIはこれで飛翔を開始）
        full["table"]["winners"] = [{"seat": winner, "amount": pot_amt, "reason": "fold"}]
        full["table"].pop("handScores", None)
        _set_last_action(full, "fold", seat)

        full["table"]["pending_settle"] = {
            "new_stacks": {
                "hero": full["players"]["hero"]["stack"] + (pot_amt if winner == "hero" else 0),
                "villain": full["players"]["villain"]["stack"] + (pot_amt if winner == "villain" else 0),
            },
            "winners": full["table"]["winners"],
            "serverWinner": winner,
            "pot": pot_amt,
            "ts": time.time(),
        }

        full["stage"] = "showdown"
        full["table"]["turn"] = None
        return True, None

    if typ == "check":
        need = to_call(full, seat)
        if need>0: return False, "cannot check when facing a bet"
        prev = full["table"].get("last_action")
        full["table"]["turn"]=opp
        acted[seat] = True
        recalc_pot(full)
        _set_last_action(full, "check", seat)
        maybe_end_street_after_action(full, seat, "check", prev_last_action=prev)
        runout_to_showdown_if_allin(full, full["params"]["gameId"])
        return True, None

    if typ == "call":
        need = to_call(full, seat)
        pay = min(need, stacks[seat]["stack"])
        stacks[seat]["stack"] -= pay
        bets[seat] += pay
        if stacks[seat]["stack"] == 0:
            _mark_allin_and_notify(full, seat)
        recalc_pot(full)
        full["table"]["turn"]=opp
        acted[seat] = True
        _set_last_action(full, "call", seat)

        # ★ プリフロップ: SBがコールして額が揃い、BBが未行動なら「オプション」をBBに付与
        if full["stage"] == "preflop":
            dealer = full["params"]["dealer"]; bb_seat = other(dealer)
            if seat == dealer and _bets_equal(full) and not acted.get(bb_seat, False):
                full["table"]["option"] = bb_seat

        maybe_end_street_after_action(full, seat, "call")
        runout_to_showdown_if_allin(full, full["params"]["gameId"])
        return True, None

    if typ == "raise":
        if amount is None: return False, "invalid raise amount"
        my_bet = bets[seat]; opp_bet = bets[opp]
        need = max(0, opp_bet - my_bet)
        bb = full["params"]["blinds"]["bb"]
        last_size = int(full["table"].get("last_raise_size", bb))

        # UIから来る amount は「総額ABS」を想定。もし相対が来ても保険で矯正
        target_total = int(amount)
        if target_total <= my_bet:
            target_total = my_bet + int(amount)

        # ★ NLHE の最小レイズ
        if opp_bet == 0:
            # オープン：少なくともBB（総額）
            min_total_abs = max(my_bet + bb, bb)
        else:
            # 対ベット：to_call + max(last_raise_size, BB)
            min_total_abs = my_bet + need + max(last_size, bb)

        if target_total < min_total_abs:
            target_total = min_total_abs

        delta = target_total - my_bet
        if delta <= 0: return False, "raise must increase your total bet"

        pay = min(delta, stacks[seat]["stack"])
        stacks[seat]["stack"] -= pay
        if stacks[seat]["stack"] == 0:
            _mark_allin_and_notify(full, seat)
        bets[seat] += pay
        recalc_pot(full)
        full["table"]["turn"] = opp
        _set_last_action(full, "raise", seat, target_total)

        # ★ 直前レイズ幅 = (今回の総額) - (相手の現在総額)
        new_raise_size = max(target_total - opp_bet, bb)
        full["table"]["last_raise_size"] = int(new_raise_size)

        acted[seat] = True
        acted[opp] = False
        full["table"]["option"] = None

        maybe_end_street_after_action(full, seat, "raise")
        runout_to_showdown_if_allin(full, full["params"]["gameId"])
        return True, None

    return False, "unknown action"

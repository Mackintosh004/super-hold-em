"""REST API（ゲーム開始・クイックマッチ・リングのルーム操作）。"""
import uuid

from flask import Blueprint, jsonify, request

from ..headsup.engine import create_game
from ..ring.engine import RING_DEFAULT_SEATS, create_ring_room, ring_join_room
from ..state import MATCH_QUEUE, MATCH_TICKETS, clean_match_queue, now_ts
from .validation import BadRequest, game_settings, int_param, player_name as parse_name

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.errorhandler(BadRequest)
def bad_request(e: BadRequest):
    return jsonify({"ok": False, "error": str(e)}), 400


@bp.post("/game/start")
def start_game():
    body = request.get_json(silent=True) or {}
    player_name = parse_name(body, "hero")
    players = int_param(body, "players", 2, 2, 6)
    if players != 2: return jsonify({"error": "Only heads-up is supported"}), 400
    settings = game_settings(body)

    # 対AIゲームとして作成（villain名は AI 表示）
    _, sess_hero, _ = create_game(
        player_hero_name=player_name, player_villain_name="AI", mode="ai", **settings
    )
    return jsonify({"sessionId": sess_hero["id"]})

# ====== REST: クイックマッチ（PvP）======
@bp.post("/match/quick")
def match_quick():
    """
    Body: { "playerName": "xxx",
            "initialStack"?: 3000, "bigBlind"?:100, "blindUpEveryHands"?:10, "cardsPerPlayer"?:3 }
    Return:
     - すぐに相手が見つかった場合: {"status":"paired","sessionId":"..."}
     - キューに入った場合: {"status":"queued","ticket":"..."}
    """
    body = request.get_json(silent=True) or {}
    player_name = parse_name(body, "player")
    settings = game_settings(body)

    clean_match_queue()

    # 既に誰か待っていれば即ペアリング
    if MATCH_QUEUE:
        waiting = MATCH_QUEUE.pop(0)
        other_name = waiting["playerName"]
        # ゲーム作成 & セッション払い出し
        _, s1, s2 = create_game(
            player_hero_name=other_name, player_villain_name=player_name,  # 座席はランダムDealerで自動に見えるが、セッション座席は固定
            mode="pvp", **settings
        )
        # 待機側へ結果格納
        MATCH_TICKETS[waiting["ticket"]] = {"status": "paired", "sessionId": s1["id"]}  # 待機者のsessionId（自席）
        return jsonify({"status": "paired", "sessionId": s2["id"]})

    # 誰もいない -> 待機に入れる
    ticket = uuid.uuid4().hex
    MATCH_QUEUE.append({"ticket": ticket, "playerName": player_name, "expiresAt": now_ts() + 120})
    MATCH_TICKETS[ticket] = {"status": "waiting"}
    return jsonify({"status": "queued", "ticket": ticket})


@bp.get("/match/poll")
def match_poll():
    """
    Query: ?ticket=...
    Return:
      {"status":"waiting"} or {"status":"paired","sessionId":"..."} or {"status":"expired"}
    """
    ticket = request.args.get("ticket", "")
    if not ticket or ticket not in MATCH_TICKETS:
        return jsonify({"status": "expired"})
    info = MATCH_TICKETS[ticket]
    if info["status"] == "paired":
        # 取り出し後は片付け（任意）
        return jsonify({"status":"paired","sessionId": info["sessionId"]})
    # チケットの期限切れ判定
    clean_match_queue()
    still_waiting = any(e["ticket"] == ticket for e in MATCH_QUEUE)
    return jsonify({"status": "waiting" if still_waiting else "expired"})


@bp.post("/match/cancel")
def match_cancel():
    body = request.get_json(silent=True) or {}
    ticket = body.get("ticket")
    if not isinstance(ticket, str):
        ticket = ""
    if not ticket: return jsonify({"ok": True})
    # キューから削除
    MATCH_QUEUE[:] = [e for e in MATCH_QUEUE if e["ticket"] != ticket]
    MATCH_TICKETS.pop(ticket, None)
    return jsonify({"ok": True})

# ====== Ring: ルーム操作 ======
@bp.post("/room/create")
def room_create():
    body = request.get_json(silent=True) or {}
    player_name = parse_name(body, "host")
    settings = game_settings(body)
    seats = int_param(body, "seats", RING_DEFAULT_SEATS, 1, 100)
    if seats < 2:
        seats = 2
    seats = min(seats, RING_DEFAULT_SEATS)
    room_code, host_session = create_ring_room(player_name, seats=seats, **settings)
    return jsonify({
        'roomCode': room_code,
        'sessionId': host_session['id'],
    })


@bp.post("/room/join")
def room_join():
    body = request.get_json(silent=True) or {}
    room_code = str(body.get('roomCode') or body.get('code') or '').upper()
    player_name = parse_name(body, "guest")
    if not room_code:
        return jsonify({'ok': False, 'error': 'missing roomCode'}), 400
    try:
        session = ring_join_room(room_code, player_name)
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    return jsonify({'ok': True, 'roomCode': room_code, 'sessionId': session['id']})

# ★ 追加: リングを即時開始する簡易エンドポイント（部屋コードも返却）
@bp.post("/ring/start")
def ring_start():
    body = request.get_json(silent=True) or {}
    player_name = parse_name(body, "You")
    settings = game_settings(body)
    seats = int_param(body, "seats", RING_DEFAULT_SEATS, 1, 100)
    seats = max(2, min(RING_DEFAULT_SEATS, seats))
    room_code, host_session = create_ring_room(player_name, seats=seats, **settings)
    game_id = host_session["gameId"]
    return jsonify({
        "sessionId": host_session["id"],
        "gameId": game_id,
        "room": room_code
    })

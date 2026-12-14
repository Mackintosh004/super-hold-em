"""Socket.IO のイベントハンドラ。"""
import logging

from flask import request
from flask_socketio import emit

from ..bot.runner import auto_act_if_needed, schedule_ai
from ..broadcast import bump_snapshot_seq, guard_before_snapshot, send_snapshot_all
from ..cards import Seat
from ..extensions import socketio
from ..headsup.engine import apply_action, commit_pending_settle, start_next_hand
from ..headsup.snapshot import snapshot_for
from ..ring.engine import ring_apply_action, ring_ready_next, ring_recalc_pot
from ..ring.snapshot import ring_snapshot_for
from ..state import GAMES, WS_BY_SESSION, WS_TO_SESSION, get_session

logger = logging.getLogger(__name__)

ALLOWED_ACTIONS = {"fold", "check", "call", "raise", "allin", "ready_next"}


def validate_action_payload(payload) -> str | None:
    """action イベントの形式を検証し、問題があればエラー文言を返す。"""
    if not isinstance(payload, dict):
        return "invalid payload"
    if payload.get("type") not in ALLOWED_ACTIONS:
        return "unknown action"
    amount = payload.get("amount")
    if amount is not None and (isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 0):
        return "invalid amount"
    return None


@socketio.on("payout_done")
def on_payout_done(payload=None):
    # payload には {}（空dict）などが入ってくる可能性あり
    sess_id = WS_TO_SESSION.get(request.sid)
    if not sess_id:
        return {"ok": False, "error": "unauthorized"}
    sess = get_session(sess_id)
    game_id = sess["gameId"]
    full = GAMES.get(game_id)
    if not full:
        return {"ok": False, "error": "game not found"}

    changed = commit_pending_settle(full)

    # ★ 任意: 自動遷移フラグ
    auto = bool(full.get("params", {}).get("autoAdvanceOnPayout"))
    if changed and auto:
        # 両者スタックが残っているなら自動で次ハンド
        if full["players"]["hero"]["stack"] > 0 and full["players"]["villain"]["stack"] > 0:
            start_next_hand(full)

    if changed or auto:
        guard_before_snapshot(full); bump_snapshot_seq(full)
        send_snapshot_all(game_id)
    return {"ok": True}

@socketio.on("connect")
def on_connect(auth):
    try:
        session_id=(auth or {}).get("token"); sess=get_session(session_id)
    except Exception:
        return False
    WS_BY_SESSION[session_id]=request.sid
    WS_TO_SESSION[request.sid]=session_id

    game=GAMES.get(sess["gameId"])
    if game:
        guard_before_snapshot(game); bump_snapshot_seq(game)
        is_ring = game.get("params", {}).get("mode") == "ring"
        if is_ring:
            snap = ring_snapshot_for(game, sess["seat"], sess["playerName"])
            emit("ring/snapshot", snap)
        else:
            snap = snapshot_for(game, sess["seat"], sess["playerName"])
            emit("snapshot", snap)
        # ★ PvP ではAIを動かさない
        if game["table"].get("turn")=="villain" and game["stage"]!="showdown" and game["params"].get("mode")=="ai":
            def do_ai(game_id=sess["gameId"]):
                socketio.sleep(0.01)
                full = GAMES.get(game_id)
                if full is None:  # 待機中にゲームが破棄された
                    return
                auto_act_if_needed(full)
                guard_before_snapshot(full); bump_snapshot_seq(full)
                send_snapshot_all(game_id)
            socketio.start_background_task(do_ai)

@socketio.on("disconnect")
def on_disconnect():
    wsid=request.sid
    sess_id=WS_TO_SESSION.pop(wsid, None)
    if sess_id: WS_BY_SESSION.pop(sess_id, None)

@socketio.on("action")
def on_action(payload):
    try:
        sess_id = WS_TO_SESSION.get(request.sid)
        if not sess_id:
            return {"ok": False, "error": "unauthorized"}
        try:
            sess = get_session(sess_id)
        except ValueError as e:
            return {"ok": False, "error": str(e)}  # invalid / expired session
        invalid = validate_action_payload(payload)
        if invalid:
            return {"ok": False, "error": invalid}
        game_id = sess["gameId"]
        full = GAMES.get(game_id)
        if not full:
            return {"ok": False, "error": "game not found"}

        params = full.get('params', {})
        mode = params.get('mode')
        typ = (payload or {}).get('type')

        if mode == 'ring':
            seat_ref = sess.get('seat')
            try:
                seat_idx = int(seat_ref)
            except (TypeError, ValueError):
                return {"ok": False, "error": "invalid seat"}

            if typ == 'ready_next':
                ok, err = ring_ready_next(full, seat_idx)
                if not ok:
                    return {"ok": False, "error": err or 'ready_next failed'}
                send_snapshot_all(game_id)
                return {"ok": True}

            if full.get('stage') in ('showdown', 'finished'):
                return {"ok": False, "error": "hand is over; send ready_next"}

            amount = (payload or {}).get('amount')
            ok, err = ring_apply_action(full, seat_idx, typ, amount)
            if not ok:
                return {"ok": False, "error": err}
            ring_recalc_pot(full)
            send_snapshot_all(game_id)
            return {"ok": True}

        seat: Seat = sess.get('seat') if isinstance(sess.get('seat'), str) else 'hero'

        if typ == 'ready_next':
            if full["stage"] != "showdown":
                return {"ok": False, "error": "cannot ready_next before showdown"}

            commit_pending_settle(full)

            # 破産終了でなければ次ハンドへ
            if full["players"]["hero"]["stack"] == 0 or full["players"]["villain"]["stack"] == 0:
                send_snapshot_all(game_id)
                return {"ok": True}

            start_next_hand(full)
            send_snapshot_all(game_id)
            if full["table"]["turn"] == "villain" and full["stage"] != "showdown" and full["params"].get("mode") == "ai":
                schedule_ai(game_id, delay_s=0.3)
            return {"ok": True}

        if full["stage"] == "showdown":
            return {"ok": False, "error": "hand is over; send ready_next"}

        amount = (payload or {}).get('amount')
        ok, err = apply_action(full, seat, typ, amount)
        if not ok:
            return {"ok": False, "error": err}

        send_snapshot_all(game_id)

        if full["table"]["turn"] == "villain" and full["stage"] != "showdown" and full["params"].get("mode") == "ai":
            schedule_ai(game_id, delay_s=0.3)

        return {"ok": True}

    except Exception:
        # 内部情報（例外メッセージやスタックトレース）はクライアントに返さず、サーバーログにのみ残す
        logger.exception("unhandled error in action handler")
        return {"ok": False, "error": "internal error"}

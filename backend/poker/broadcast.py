"""Socket.IO でのスナップショット配信。"""
from .extensions import socketio
from .headsup.engine import ensure_preflop_bootstrap, recalc_pot
from .headsup.snapshot import snapshot_for
from .ring.snapshot import ring_guard_before_snapshot, ring_snapshot_for
from .state import GAMES, SESSIONS, WS_BY_SESSION

def broadcast_event(game_id: str, event: str, payload: dict):
    for sid, sess in SESSIONS.items():
        if sess["gameId"] == game_id:
            wsid = WS_BY_SESSION.get(sid)
            if wsid:
                socketio.emit(event, payload, to=wsid)

def guard_before_snapshot(full: dict):
    try:
        mode = full.get("params", {}).get("mode")
        if mode == "ring":
            ring_guard_before_snapshot(full)
            return
        ensure_preflop_bootstrap(full)
        if not full["table"].get("turn"):
            bets = full["table"].get("bets", {"hero":0,"villain":0})
            blinds_posted = (bets["hero"] + bets["villain"]) > 0
            if full.get("stage")=="preflop" and blinds_posted and full["table"].get("_turn_bootstrap_done") is not True:
                full["table"]["turn"] = full["params"]["dealer"]
                full["table"]["_turn_bootstrap_done"] = True
        for s in ("hero","villain"):
            if full["players"][s]["stack"] < 0:
                full["players"][s]["stack"] = 0
        recalc_pot(full)

        # ★ 追加: 非ショーダウン時はフラグ消す
        if full.get("stage") != "showdown":
            full["table"]["is_allin_runout"] = False
    except Exception:
        pass

def bump_snapshot_seq(full: dict) -> int:
    seq=int(full["params"].get("_seq",0))+1
    full["params"]["_seq"]=seq; return seq

def send_snapshot_all(game_id: str):
    game=GAMES.get(game_id)
    if not game: return
    guard_before_snapshot(game); bump_snapshot_seq(game)
    is_ring = game.get("params", {}).get("mode") == "ring"
    for sid, sess in SESSIONS.items():
        if sess["gameId"]!=game_id: continue
        wsid = WS_BY_SESSION.get(sid)
        if not wsid: continue
        if is_ring:
            snap = ring_snapshot_for(game, sess["seat"], sess["playerName"])
            socketio.emit("ring/snapshot", snap, to=wsid)
        else:
            snap = snapshot_for(game, sess["seat"], sess["playerName"])
            socketio.emit("snapshot", snap, to=wsid)

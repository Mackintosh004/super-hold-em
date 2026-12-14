"""REST API と Socket.IO を通した結合テスト。"""
import pytest

from app import app
from poker.extensions import socketio
from poker.state import GAMES, SESSIONS


@pytest.fixture
def client():
    return app.test_client()


def connect(session_id):
    return socketio.test_client(app, auth={"token": session_id})


def last_event(sock, name):
    events = [e for e in sock.get_received() if e["name"] == name]
    assert events, f"{name} was not received"
    return events[-1]["args"][0]


def test_start_ai_game_returns_session(client):
    res = client.post("/api/game/start", json={"playerName": "tester"})
    assert res.status_code == 200
    session_id = res.get_json()["sessionId"]
    assert SESSIONS[session_id]["seat"] == "hero"


def test_only_heads_up_is_supported(client):
    res = client.post("/api/game/start", json={"players": 3})
    assert res.status_code == 400


def test_quick_match_pairs_two_players(client):
    first = client.post("/api/match/quick", json={"playerName": "a"}).get_json()
    assert first["status"] == "queued"
    assert client.get(f"/api/match/poll?ticket={first['ticket']}").get_json() == {"status": "waiting"}

    second = client.post("/api/match/quick", json={"playerName": "b"}).get_json()
    assert second["status"] == "paired"

    polled = client.get(f"/api/match/poll?ticket={first['ticket']}").get_json()
    assert polled["status"] == "paired"
    assert SESSIONS[polled["sessionId"]]["gameId"] == SESSIONS[second["sessionId"]]["gameId"]


def test_room_join_with_unknown_code_is_rejected(client):
    res = client.post("/api/room/join", json={"roomCode": "zzzzzz", "playerName": "x"})
    assert res.status_code == 400
    assert res.get_json()["error"] == "room not found"


def test_unknown_api_path_returns_json_404(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404
    assert res.get_json() == {"error": "not found"}


def test_socket_rejects_invalid_token():
    sock = connect("invalid")
    assert not sock.is_connected()


def test_socket_snapshot_hides_opponent_hand_and_accepts_action(client):
    first = client.post("/api/match/quick", json={"playerName": "a"}).get_json()
    second = client.post("/api/match/quick", json={"playerName": "b"}).get_json()
    hero_sid = client.get(f"/api/match/poll?ticket={first['ticket']}").get_json()["sessionId"]
    villain_sid = second["sessionId"]

    hero = connect(hero_sid)
    villain = connect(villain_sid)
    snap = last_event(hero, "snapshot")
    assert snap["heroHand"] and len(snap["heroHand"]) == 3
    assert snap["villainHand"] == []  # ショーダウン前は相手の手札を送らない

    full = GAMES[SESSIONS[hero_sid]["gameId"]]
    to_act = hero if full["table"]["turn"] == "hero" else villain
    ack = to_act.emit("action", {"type": "fold"}, callback=True)
    assert ack == {"ok": True}
    assert full["stage"] == "showdown"

    after = last_event(hero, "snapshot")
    assert after["streetState"]["stage"] == "showdown"
    assert len(after["villainHand"]) == 3  # ショーダウン後は公開


# ---- 入力検証・エラー処理 ----

@pytest.mark.parametrize("body, message", [
    ({"initialStack": "abc"}, "initialStack must be an integer"),
    ({"initialStack": -1}, "initialStack must be between"),
    ({"bigBlind": 10**9}, "bigBlind must be between"),
    ({"initialStack": 500, "bigBlind": 1000}, "bigBlind must not exceed initialStack"),
    ({"cardsPerPlayer": 20}, "cardsPerPlayer must be between"),
    ({"playerName": {"x": 1}}, "playerName must be a string"),
])
def test_invalid_settings_are_rejected_with_400(client, body, message):
    res = client.post("/api/game/start", json=body)
    assert res.status_code == 400
    assert message in res.get_json()["error"]


def test_player_name_is_sanitized(client):
    res = client.post("/api/game/start", json={"playerName": "  bob\u0000\u001b[31m" + "x" * 50})
    session = SESSIONS[res.get_json()["sessionId"]]
    assert session["playerName"].startswith("bob[31m")
    assert len(session["playerName"]) == 20
    assert "\u0000" not in session["playerName"]


@pytest.mark.parametrize("payload, error", [
    ("fold", "invalid payload"),
    ({"type": "drop_table"}, "unknown action"),
    ({"type": "raise", "amount": "1e9"}, "invalid amount"),
    ({"type": "raise", "amount": -5}, "invalid amount"),
])
def test_socket_rejects_malformed_actions(client, payload, error):
    sid = client.post("/api/game/start", json={}).get_json()["sessionId"]
    sock = connect(sid)
    assert sock.emit("action", payload, callback=True) == {"ok": False, "error": error}


def test_socket_hides_internal_exception_details(client, monkeypatch):
    from poker.routes import sockets

    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(sockets, "apply_action", boom)
    sid = client.post("/api/game/start", json={}).get_json()["sessionId"]
    full = GAMES[SESSIONS[sid]["gameId"]]
    full["table"]["turn"] = "hero"
    sock = connect(sid)
    assert sock.emit("action", {"type": "fold"}, callback=True) == {"ok": False, "error": "internal error"}

"""インメモリのゲーム状態・セッション・マッチングキュー。"""
import time
import uuid
from typing import Dict, List, Optional, Union

from .cards import Seat

GAMES: Dict[str, dict] = {}
SESSIONS: Dict[str, dict] = {}         # sessionId -> {id, gameId, seat, playerName, expiresAt}
WS_BY_SESSION: Dict[str, str] = {}     # sessionId -> request.sid
WS_TO_SESSION: Dict[str, str] = {}     # request.sid -> sessionId
MATCH_QUEUE: List[dict] = []  # [{"ticket","playerName","expiresAt"}]
MATCH_TICKETS: Dict[str, dict] = {}  # ticket -> {"status": "waiting"|"paired", "sessionId"?: str}

ROOM_CODES: Dict[str, str] = {}          # roomCode -> gameId

def now_ts(): return time.time()

def clean_match_queue():
    now = now_ts()
    # 2分で期限切れ
    MATCH_QUEUE[:] = [e for e in MATCH_QUEUE if e["expiresAt"] > now]

def new_session(game_id: str, seat: Union[Seat, int], player_name: str, ttl: int = 60*60*12) -> dict:
    sid = uuid.uuid4().hex
    s = {"id": sid, "gameId": game_id, "seat": seat, "playerName": player_name, "expiresAt": time.time() + ttl}
    SESSIONS[sid] = s
    return s

def get_session(session_id: Optional[str]) -> dict:
    if not session_id or session_id not in SESSIONS: raise ValueError("invalid session")
    s=SESSIONS[session_id]
    if s["expiresAt"]<time.time(): raise ValueError("expired session")
    return s

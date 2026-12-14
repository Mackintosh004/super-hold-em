import os
import sys

import pytest

# テストでは gevent を使わず、外部APIにも接続しない
os.environ["SOCKETIO_ASYNC_MODE"] = "threading"
os.environ["AZURE_OPENAI_API_KEY"] = ""

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from poker import state  # noqa: E402


def card(text: str) -> dict:
    """'A♠' / '10♥' 形式の文字列からカード dict を作る。"""
    return {"rank": text[:-1], "suit": text[-1]}


def cards(text: str) -> list:
    return [card(t) for t in text.split()]


@pytest.fixture(autouse=True)
def clean_state():
    """テストごとにインメモリ状態を空にする。"""
    for store in (state.GAMES, state.SESSIONS, state.WS_BY_SESSION, state.WS_TO_SESSION,
                  state.MATCH_TICKETS, state.ROOM_CODES):
        store.clear()
    state.MATCH_QUEUE.clear()
    yield

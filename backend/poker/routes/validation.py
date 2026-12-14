"""リクエスト値の検証。不正な入力は 400 で返し、範囲外の値でゲームを作らせない。"""
import unicodedata


class BadRequest(ValueError):
    """クライアントの入力が不正（HTTP 400 で返す）。"""


MAX_NAME_LENGTH = 20


def int_param(body: dict, key: str, default: int, lo: int, hi: int) -> int:
    raw = body.get(key)
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise BadRequest(f"{key} must be an integer")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"{key} must be an integer") from None
    if not lo <= value <= hi:
        raise BadRequest(f"{key} must be between {lo} and {hi}")
    return value


def player_name(body: dict, default: str) -> str:
    """表示名を正規化する（制御文字を除去し、長さを制限）。"""
    raw = body.get("playerName")
    if raw is None:
        return default
    if not isinstance(raw, str):
        raise BadRequest("playerName must be a string")
    name = "".join(ch for ch in raw if unicodedata.category(ch)[0] != "C").strip()
    return name[:MAX_NAME_LENGTH] or default


def game_settings(body: dict) -> dict:
    """ゲーム作成時の共通設定。既定値は従来どおり。"""
    initial_stack = int_param(body, "initialStack", 3000, 100, 1_000_000)
    big_blind = int_param(body, "bigBlind", 100, 2, 100_000)
    if big_blind > initial_stack:
        raise BadRequest("bigBlind must not exceed initialStack")
    return {
        "initial_stack": initial_stack,
        "big_blind": big_blind,
        "blind_up_every": int_param(body, "blindUpEveryHands", 10, 1, 1000),
        "cards_per_player": int_param(body, "cardsPerPlayer", 3, 2, 4),
    }

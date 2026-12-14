"""AI の手番を自動で進める。"""
import random
import time

from ..broadcast import send_snapshot_all
from ..extensions import socketio
from ..headsup.engine import apply_action, runout_to_showdown_if_allin, to_call
from ..state import GAMES
from .llm import llm_decide_villain_action
from .policy import apply_preflop_action, decide_preflop_from_score
from .strength import lookup_strength_3

def auto_act_if_needed(full: dict):
    if full["table"].get("in_allin_runout"):
        return
    if full["stage"]=="showdown": return
    if full["table"]["turn"]!="villain": return
    # プリフロップはスコアベース
    if full["stage"] in ("preflop","deal"):
        try:
            h1,h2,c = full["players"]["villain"]["hand"]
            S = lookup_strength_3(h1,h2,c)
            act = decide_preflop_from_score(full, "villain", S)
            apply_preflop_action(full, "villain", act)
            return
        except Exception:
            pass

    # ポストフロップ（LLM or フォールバック）
    act = llm_decide_villain_action(full)
    if act is None:
        if to_call(full,"villain")>0: act={"type": random.choice(["call","fold"])}
        else: act={"type": random.choice(["check","raise"]), "amount": None}
    apply_action(full, "villain", act.get("type"), act.get("amount"))

# ==== AI を少し遅らせて実行 ====
def schedule_ai(game_id: str, delay_s: float = 0.5):
    def _run(gid=game_id):
        try:
            socketio.sleep(delay_s)
        except Exception:
            time.sleep(delay_s)
        full = GAMES.get(gid)
        if full is None:  # 待機中にゲームが破棄された
            return
        auto_act_if_needed(full)
        runout_to_showdown_if_allin(full, gid)
        send_snapshot_all(gid)
    socketio.start_background_task(_run)

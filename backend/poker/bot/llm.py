"""Azure OpenAI を使ったポストフロップの意思決定。キーは環境変数からのみ読む。"""
from typing import Optional

from ..config import (
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_API_VERSION,
    AZURE_OPENAI_ENDPOINT,
)
from .policy import build_features, select_action_ucb

client = None
if AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY and AZURE_OPENAI_API_VERSION:
    try:
        from openai import AzureOpenAI
        client = AzureOpenAI(
            api_version=AZURE_OPENAI_API_VERSION,
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
        )
    except Exception as e:
        # 起動は通す（ログだけ）
        print("Skip AzureOpenAI init:", repr(e))
        client = None

def llm_decide_villain_action(full: dict) -> Optional[dict]:
    if client is None: return None
    seat="villain"; opp="hero"
    feats = build_features(full, seat)
    # 例: ラベルと具体額の対応
    label_to_abs = {}  # {"raise@0.5P": 240, ...}
    labels = ["check","call","fold"]
    for a in feats["candidates_abs"]:
        pot = feats["pot"]; opp_bet = full["table"]["bets"][opp]
        frac = (a - opp_bet) / max(pot,1e-9)
        label = "raise@allin" if a == (full["players"][seat]["stack"]+full["table"]["bets"][seat]) \
                else "raise@{:.2f}P".format(min(max(frac,0.0),2.0))
        label_to_abs[label] = a
        labels.append(label)

    chosen_label, key = select_action_ucb(feats, labels)

    # … ここで LLM 呼び出し（省略） …
    final_action = {"type":"call"}  # フォールバック例
    return final_action

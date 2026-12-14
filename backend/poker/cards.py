"""カード・デッキ・ブラインドの共通処理。"""
import random
from typing import List, Literal

Seat = Literal["hero", "villain"]
Suit = Literal["♠", "♥", "♦", "♣"]

def create_deck() -> List[dict]:
    ranks = [str(n) for n in range(2, 11)] + ["J", "Q", "K", "A"]
    suits: List[Suit] = ["♠", "♥", "♦", "♣"]
    deck = [{"rank": r, "suit": s} for s in suits for r in ranks]
    random.shuffle(deck)
    return deck

def deal(deck: List[dict], n: int) -> List[dict]:
    out = deck[:n]; del deck[:n]; return out

def maybe_blind_up(params: dict):
    hands=params["handCount"]; step=params["blindUpEveryHands"]; base=params["bigBlind"]
    if hands>1 and (hands-1)%step==0:
        new_bb = params["blinds"]["bb"] + base
        params["blinds"]["bb"]=new_bb; params["blinds"]["sb"]=new_bb//2

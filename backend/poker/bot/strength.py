"""プリフロップのハンド強度テーブル（data/strength_cache.json）の読み込みと参照。"""
import json
import os
import subprocess

from ..config import BASE_DIR
from ..extensions import socketio

_DATA_DIR = os.path.join(BASE_DIR, "data")
_CACHE_PATH = os.path.join(_DATA_DIR, "strength_cache.json")

def _load_json_file(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

# 起動時は「あるなら読む」。無ければビルドしない（＝起動優先）
_STRENGTH_MAP = {}
_LO = 0.0
_HI = 100.0
try:
    if os.path.exists(_CACHE_PATH):
        _CACHE_OBJ = _load_json_file(_CACHE_PATH)
        _STRENGTH_MAP = _CACHE_OBJ.get("map", {})
        _META = _CACHE_OBJ.get("meta", {})
        _LO = float(_META.get("lo", 0.0))
        _HI = float(_META.get("hi", 100.0))
    else:
        print("strength_cache.json not found. Startup will skip build.")
except Exception as _e:
    print("Failed to load strength_cache. Fallback to runtime calc:", _e)
    _STRENGTH_MAP = {}
    _LO = 0.0
    _HI = 100.0

# もし本当にビルドしたい時は、明示トリガでバックグラウンド実行にしてください（例）
def build_strength_cache_async():
    def _run():
        try:
            os.makedirs(_DATA_DIR, exist_ok=True)
            script = os.path.join(BASE_DIR, "scripts", "build_strength_cache.py")
            subprocess.run(["python", script], check=True)
            # できたら再ロード
            obj = _load_json_file(_CACHE_PATH)
            globals()["_STRENGTH_MAP"] = obj.get("map", {})
            meta = obj.get("meta", {})
            globals()["_LO"] = float(meta.get("lo", 0.0))
            globals()["_HI"] = float(meta.get("hi", 100.0))
            print("strength_cache built and loaded.")
        except Exception as e:
            print("build_strength_cache_async failed:", e)
    socketio.start_background_task(_run)
def _ensure_strength_cache():
    if os.path.exists(_CACHE_PATH): return
    os.makedirs(_DATA_DIR, exist_ok=True)
    print("⚠️ strength_cache.json が見つかりません。生成します...")
    subprocess.run(["python", os.path.join(BASE_DIR, "scripts", "build_strength_cache.py")], check=True)
try:
    _ensure_strength_cache()
    _CACHE_OBJ=_load_json_file(_CACHE_PATH)
    _STRENGTH_MAP=_CACHE_OBJ.get("map",{}); _META=_CACHE_OBJ.get("meta",{})
    _LO=float(_META.get("lo",0.0)); _HI=float(_META.get("hi",100.0))
except Exception as _e:
    print("⚠️ strength_cache のロードに失敗。ランタイム計算へ:", _e)
    _STRENGTH_MAP={}; _LO=0.0; _HI=100.0
_RVAL={"A":14,"K":13,"Q":12,"J":11,"10":10,"9":9,"8":8,"7":7,"6":6,"5":5,"4":4,"3":3,"2":2}
def _canonical_key_3(cards):
    cs=sorted(cards, key=lambda c: (_RVAL[c["rank"]], c["suit"]), reverse=True)
    remap={}; nxt="a"; out=[]
    for c in cs:
        s=c["suit"]
        if s not in remap: remap[s]=nxt; nxt=chr(ord(nxt)+1)
        out.append(f'{c["rank"]}_{remap[s]}')
    return "|".join(out)
def lookup_strength_3(h1: dict, h2: dict, c: dict) -> float:
    key=_canonical_key_3([h1,h2,c]); val=_STRENGTH_MAP.get(key)
    if isinstance(val,dict) and "score" in val: return float(val["score"])
    if isinstance(val,(int,float)):
        s=100.0*(float(val)-_LO)/(_HI-_LO) if (_HI-_LO)>1e-6 else float(val)
        return max(0.0, min(100.0, s))
    return 0.0
def score_to_tier(S: float) -> str:
    if S>=90: return "premium"
    if S>=75: return "strong"
    if S>=60: return "playable"
    if S>=45: return "spec"
    return "trash"

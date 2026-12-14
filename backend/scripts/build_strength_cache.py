# scripts/build_strength_cache.py
# 52C3=22,100通りの raw を計算 → AAA/AKQs を最強アンカーに相対化 → JSON保存
import json, itertools, time
from typing import Dict, List
from collections import Counter
# --- add project root to sys.path ---
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
W2_PATH = os.path.join(DATA_DIR, "W2.json")
ADJ_PATH = os.path.join(DATA_DIR, "adjust.json")
OUT_PATH = os.path.join(DATA_DIR, "strength_cache.json")

# ---- 依存（スコア関数 & 相対スケーリング） ----
from ai.preflop_score import start_strength_3

RANKS = ["A","K","Q","J","T","9","8","7","6","5","4","3","2"]
SUITS = ["♠","♥","♦","♣"]

def _sha1_of(obj) -> str:
    import hashlib
    s = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha1(s).hexdigest()

def version_token(W2: Dict[str,int], Adjust: Dict) -> str:
    return _sha1_of(W2) + ":" + _sha1_of(Adjust)

def canonical_key_3(cards: List[Dict[str,str]]) -> str:
    # 相対スートキー "A_a|K_b|Q_a"
    RV = {"A":14,"K":13,"Q":12,"J":11,"T":10,"9":9,"8":8,"7":7,"6":6,"5":5,"4":4,"3":3,"2":2}
    cs = sorted(cards, key=lambda c: (RV[c["rank"]], c["suit"]), reverse=True)
    remap = {}
    nxt = "a"; out=[]
    for c in cs:
        s = c["suit"]
        if s not in remap:
            remap[s]=nxt; nxt=chr(ord(nxt)+1)
        out.append(f'{c["rank"]}_{remap[s]}')
    return "|".join(out)

def is_AAA(cards: List[Dict[str,str]]) -> bool:
    rs = {c["rank"] for c in cards}
    return len(rs)==1 and "A" in rs

def is_AKQs(cards: List[Dict[str,str]]) -> bool:
    rs = {c["rank"] for c in cards}
    if rs != {"A","K","Q"}: return False
    ss = {c["suit"] for c in cards}
    return len(ss)==1  # 同一スート

def deck_52():
    return [{"rank": r, "suit": s} for r in RANKS for s in SUITS]

def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def fallback_W2():
    # 簡易W2（最低限動かすためのざっくり生成）：ペア高評価、スーテッド微加点
    W2={}
    RV={"A":14,"K":13,"Q":12,"J":11,"T":10,"9":9,"8":8,"7":7,"6":6,"5":5,"4":4,"3":3,"2":2}
    ranks=list(RV.keys())[::-1]  # "2".. "A" ではなく A,K,... にしたいなら調整
    for i,a in enumerate(RANKS):
        for j,b in enumerate(RANKS):
            if _:=None:
                pass
        for b in RANKS:
            if a==b:
                W2[a+b]=80 + (RV[a]-10)*2  # AA≈100, KK≈96 …
            else:
                hi=max(a,b,key=lambda x:RV[x]); lo=min(a,b,key=lambda x:RV[x])
                base=40 + int( (RV[hi]-8)*3/2 )
                W2[hi+lo+"o"]=base
                W2[hi+lo+"s"]=base+4
    W2["AA"]=100
    return W2

def fallback_Adjust():
    return {
      "weights": {
        "pair":12, "trips":38,
        "suited2":6, "suited3":12,
        "conn_gap0":8, "conn_gap1":5, "conn_gap2":2, "triple_span_le4":4,
        "high_top_end":3, "wheel_trash":-3, "low_rainbow":-2
      },
      "attenuation": {
        "non_nut_flush_draw":0.6,
        "ss_scale_base":0.6, "ss_scale_slope":0.8,
        "s_scale_bonus":0.10
      }
    }

def percentile(sorted_vals, p):
    if not sorted_vals: return 0.0
    if p<=0: return sorted_vals[0]
    if p>=100: return sorted_vals[-1]
    k = int(round((p/100.0)*(len(sorted_vals)-1)))
    return sorted_vals[k]

def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        W2 = load_json(W2_PATH)
    except Exception:
        print("⚠️ W2.json が見つからないため簡易W2で代用します")
        W2 = fallback_W2()
    try:
        Adjust = load_json(ADJ_PATH)
    except Exception:
        print("⚠️ adjust.json が見つからないためデフォルト重みで代用します")
        Adjust = fallback_Adjust()

    cards = deck_52()
    triples = []
    raws = []
    anchor_raws = []

    t0=time.time()
    for idx,(a,b,c) in enumerate(itertools.combinations(cards,3), start=1):
        res = start_strength_3(a,b,c,W2,Adjust)  # raw
        raw = float(res["score"])
        triples.append( (canonical_key_3([a,b,c]), [a,b,c], raw, res) )
        raws.append(raw)
        if is_AAA([a,b,c]) or is_AKQs([a,b,c]):
            anchor_raws.append(raw)
        if idx%3000==0:
            print(f"[{idx:5d}/22100] elapsed {time.time()-t0:.1f}s")

    # 相対スケール（AAA/AKQsを最強）
    xs=sorted(raws)
    lo = percentile(xs, 1.0)
    hi = max(percentile(xs, 99.0), max(anchor_raws) if anchor_raws else 100.0)
    if hi - lo < 1e-6:
        hi = lo + 1.0

    out_map={}
    for key, cards3, raw, meta in triples:
        rel = 100.0 if (is_AAA(cards3) or is_AKQs(cards3)) else max(0.0, min(100.0, 100.0*(raw-lo)/(hi-lo)))
        out_map[key] = {
            "raw": round(raw,3),
            "score": round(rel,3),
            "pattern": meta.get("pattern",""),
            "delta": meta.get("delta_breakdown",{})
        }

    out = {
        "version": version_token(W2,Adjust),
        "meta": {"lo": lo, "hi": hi, "anchors": ["AAA","AKQs"], "count": len(out_map)},
        "map": out_map
    }

    tmp=OUT_PATH+".tmp"
    with open(tmp,"w",encoding="utf-8") as f:
        json.dump(out,f,ensure_ascii=False,separators=(",",":"))
    os.replace(tmp, OUT_PATH)
    print(f"✅ wrote {OUT_PATH}  (entries={len(out_map)})  lo={lo:.2f} hi={hi:.2f}")

if __name__ == "__main__":
    main()

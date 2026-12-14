# -*- coding: utf-8 -*-
import os, json, math
import numpy as np
import matplotlib
# ★ デスクトップ環境でインタラクティブ回転したい場合は 'TkAgg' や 'Qt5Agg' に変更
# matplotlib.use("TkAgg")  # ← 有効化すると plt.show() でドラッグ回転が可能
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.cm import ScalarMappable, get_cmap

# ========= パス =========
_BASE_DIR   = os.path.dirname(os.path.abspath(__file__))      # .../backend/ai
_PARENT_DIR = os.path.dirname(_BASE_DIR)                      # .../backend
_DATA_DIR   = os.path.join(_PARENT_DIR, "data")
_CACHE_PATH = os.path.join(_DATA_DIR, "strength_cache.json")

# ========= 設定 =========
RANKS = ['2','3','4','5','6','7','8','9','T','J','Q','K','A']
RANK_INDEX = {r:i for i,r in enumerate(RANKS)}  # 2→0 ... A→12（原点=2,2,2）

OUTPUT_DIR = os.path.join(_DATA_DIR, "plots_absolute")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 保存だけでなく、ウィンドウで「ぐるぐる回して」見たい場合 True に
SHOW_INTERACTIVE = False   # ← True にして 'TkAgg' 等のバックエンドを使えば回転可能

# ========= 入力 =========
with open(_CACHE_PATH, "r", encoding="utf-8") as f:
    data = json.load(f)

hands = data["map"]
meta  = data.get("meta", {})
lo = meta.get("lo", None)
hi = meta.get("hi", None)

# ========= ユーティリティ =========
def parse_key(key: str):
    """ 'A_a|K_b|Q_c' → 3ランクの index。順列重複を吸収するために強い順でソート """
    parts = key.split("|")
    ranks = []
    for p in parts:
        r = p.split("_")[0]
        if r == "10":
            r = "T"
        ranks.append(RANK_INDEX[r])
    # 強い順（A高=12）で並べ直して1点に正規化（原点は 2,2,2→(0,0,0)）
    ranks.sort(reverse=True)
    return ranks  # [x,y,z]

def absolute_norm_params(scores_all: np.ndarray):
    """絶対評価に使う vmin/vmax（meta.lo/hi があれば固定、なければ全体min/max）"""
    if isinstance(lo, (int,float)) and isinstance(hi, (int,float)) and float(hi) > float(lo):
        return float(lo), float(hi)
    return float(np.nanmin(scores_all)), float(np.nanmax(scores_all))

def rgba_from_score(score: float, vmin: float, vmax: float, cmap_name: str = "Reds"):
    norm = Normalize(vmin=vmin, vmax=vmax, clip=True)
    cmap = get_cmap(cmap_name)
    rgba = list(cmap(norm(score)))
    # 低スコアほど透明（0.05〜0.95）
    alpha = 0.05 + 0.90 * norm(score)
    rgba[-1] = float(alpha)
    return tuple(rgba), norm, cmap

def plot_pattern(hands, pattern: str, file_stem: str, views):
    """pattern（s/ss/o）ごとに複数視点で保存。SHOW_INTERACTIVE=Trueなら最後に表示。"""
    xs, ys, zs, scores = [], [], [], []
    for key, val in hands.items():
        if val.get("pattern") != pattern:
            continue
        x, y, z = parse_key(key)
        xs.append(x); ys.append(y); zs.append(z)
        scores.append(val.get("score", np.nan))

    xs = np.array(xs); ys = np.array(ys); zs = np.array(zs); scores = np.array(scores, dtype=float)

    # データが無ければ空図でも凡例だけは出す
    if scores.size == 0:
        scores = np.array([0.0])

    vmin, vmax = absolute_norm_params(scores)
    # カラーバー用に共通の norm/cmap を用意
    _c, norm, cmap = rgba_from_score(scores[0], vmin, vmax)  # norm/cmap だけ使う

    for name, (elev, azim) in views.items():
        fig = plt.figure(figsize=(9.6, 8.4))
        ax = fig.add_subplot(111, projection='3d')

        if xs.size > 0:
            colors = [rgba_from_score(s, vmin, vmax)[0] for s in scores]
            ax.scatter(xs, ys, zs, c=colors, s=18, depthshade=False)  # 点（×ではない）

        # 原点 (0,0,0) = 2,2,2 を点で表示（薄グレー）
        ax.scatter([0], [0], [0], s=24, c=[(0.4,0.4,0.4,0.85)])

        # 軸（Low→High = 2→A）
        ax.set_xticks(range(len(RANKS))); ax.set_xticklabels(RANKS)
        ax.set_yticks(range(len(RANKS))); ax.set_yticklabels(RANKS)
        ax.set_zticks(range(len(RANKS))); ax.set_zticklabels(RANKS)
        ax.set_xlabel("Rank 1 (Low → High)")
        ax.set_ylabel("Rank 2 (Low → High)")
        ax.set_zlabel("Rank 3 (Low → High)")

        ax.view_init(elev=elev, azim=azim)
        ax.set_title(f"Hand Range ({pattern}) — absolute score color\nview: elev={elev}, azim={azim}")
        ax.set_box_aspect((1,1,1))

        # スコアの判例（カラーバー = 絶対評価）
        sm = ScalarMappable(norm=norm, cmap=cmap); sm.set_array([])
        cbar = plt.colorbar(sm, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label(f"Score (absolute) [{vmin:.1f} .. {vmax:.1f}]")

        out_path = os.path.join(OUTPUT_DIR, f"{file_stem}_{name}.png")
        plt.tight_layout()
        plt.savefig(out_path, dpi=180, bbox_inches="tight")

        if SHOW_INTERACTIVE:
            # ウィンドウを開いてマウスドラッグで回転・ズーム可能（対応バックエンド必須）
            plt.show()
        else:
            plt.close(fig)

# ========= 実行（s / ss / o、それぞれ 3視点） =========
VIEWS = {
    "iso":   (25, 35),   # 等角
    "top":   (90, 0),    # 真上
    "sideY": (0, 90),    # Y軸側から
}
plot_pattern(hands, "s",  "handrange_abs_s",  VIEWS)
plot_pattern(hands, "ss", "handrange_abs_ss", VIEWS)
plot_pattern(hands, "o",  "handrange_abs_o",  VIEWS)

print("Saved to:", OUTPUT_DIR)

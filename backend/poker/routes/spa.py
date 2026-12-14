"""ビルド済みフロントエンド（SPA）の配信。"""
import os

from flask import Blueprint, current_app, jsonify, request, send_from_directory

from ..config import DIST_DIR

bp = Blueprint("spa", __name__)

@bp.route("/")
def index():
    return current_app.send_static_file("index.html")

@bp.app_errorhandler(404)
def spa_fallback(e):
    # /api/ で 404 はそのまま返す（API の 404）
    if request.path.startswith("/api"):
        return jsonify({"error": "not found"}), 404
    # それ以外はフロントの SPA へフォールバック
    return current_app.send_static_file("index.html")

@bp.route("/<path:path>", methods=["GET"])
def spa(path: str):
    fullpath=os.path.join(DIST_DIR, path)
    if path and os.path.exists(fullpath):
        return send_from_directory(DIST_DIR, path)
    return send_from_directory(DIST_DIR, "index.html")

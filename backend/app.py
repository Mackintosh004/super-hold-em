# ==============================================
# Super Hold'em サーバ（Flask + Flask-SocketIO）のエントリポイント
#   本番: gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 app:app
#   ローカル: python app.py
# ゲームロジックは poker/ パッケージに役割ごとに分けている（README 参照）。
# ==============================================
import importlib

from flask import Flask
from flask_cors import CORS

from poker.config import FRONT_ORIGINS, SOCKETIO_ASYNC_MODE
from poker.extensions import socketio


def create_app() -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/")
    CORS(app, resources={r"/api/*": {"origins": FRONT_ORIGINS}})

    from poker.routes import api, spa

    # Socket.IO のハンドラはモジュール読み込み時にデコレータで登録される
    importlib.import_module("poker.routes.sockets")

    app.register_blueprint(api.bp)
    app.register_blueprint(spa.bp)

    # REST と WebSocket で同じ許可オリジンを使う（FRONT_ORIGINS 未設定時のみ全許可）
    ws_origins = "*" if FRONT_ORIGINS == ["*"] else FRONT_ORIGINS
    socketio.init_app(app, cors_allowed_origins=ws_origins, async_mode=SOCKETIO_ASYNC_MODE)
    return app


app = create_app()

if __name__ == "__main__":
    socketio.run(app, port=8000, host="0.0.0.0")

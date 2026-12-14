"""設定値。秘密情報はすべて環境変数から読み、コードには一切書かない。

ローカルでは backend/.env（Git 管理外）から、Azure App Service ではアプリ設定から読み込む。
"""
import os

from dotenv import find_dotenv, load_dotenv

load_dotenv(dotenv_path=find_dotenv(filename=".env", raise_error_if_not_found=False))

# backend/ ディレクトリ
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_dist_env = os.getenv("DIST_DIR") or "static"
DIST_DIR = _dist_env if os.path.isabs(_dist_env) else os.path.join(BASE_DIR, _dist_env)

_front = os.getenv("FRONT_ORIGINS") or ""
FRONT_ORIGINS = [o.strip() for o in _front.split(",") if o.strip()] or ["*"]

# Socket.IO の非同期モード（本番は gevent。テストでは threading を使う）
SOCKETIO_ASYNC_MODE = os.getenv("SOCKETIO_ASYNC_MODE") or "gevent"

# Azure OpenAI（未設定ならAIはフォールバックの行動選択で動く）
AZURE_OPENAI_ENDPOINT = (os.getenv("AZURE_OPENAI_ENDPOINT") or "").strip()
AZURE_OPENAI_DEPLOYMENT = (os.getenv("AZURE_OPENAI_DEPLOYMENT") or "").strip()
AZURE_OPENAI_API_VERSION = (os.getenv("AZURE_OPENAI_API_VERSION") or "").strip()
AZURE_OPENAI_API_KEY = (os.getenv("AZURE_OPENAI_API_KEY") or "").strip()

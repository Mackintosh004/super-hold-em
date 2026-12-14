"""アプリ全体で共有する拡張機能のインスタンス（init_app は app.py の create_app で行う）。"""
from flask_socketio import SocketIO

socketio = SocketIO()

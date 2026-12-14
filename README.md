# Super Hold'em

手札3枚で遊ぶホールデム系ポーカーのオンライン対戦アプリです。設計から Azure への公開まで、個人で開発しました。

- **対AI**：プリフロップは、事前に計算したハンド強度テーブルとスタック量に応じて判断します。ポストフロップは簡易ロジックです（特徴量の抽出、UCB、Azure OpenAI との連携は実装途中）。
- **対人（1対1）**：クイックマッチで自動マッチング
- **リング（最大6人）**：ルームコードで参加。サイドポットにも対応

<!--
スクリーンショット（docs/images/ に保存後、コメントを外してください）
| ロビー | 対戦画面 | ショーダウン |
|---|---|---|
| ![lobby](docs/images/lobby.png) | ![table](docs/images/table.png) | ![showdown](docs/images/showdown.png) |
-->

## 技術構成

| 層 | 技術 |
|---|---|
| フロントエンド | React 19 / TypeScript / Vite、Capacitor（Android） |
| バックエンド | Python / Flask / Flask-SocketIO（gevent） |
| 通信 | REST（ゲーム作成・マッチング）と WebSocket（対戦中の状態同期） |
| インフラ | Azure App Service（Azure OpenAI は連携準備中） |
| テスト・CI | pytest（役判定・ゲーム進行・入力検証・API/WebSocket の結合テスト）、GitHub Actions |

```mermaid
flowchart LR
  subgraph Client[ブラウザ / Android]
    UI[React UI]
  end
  subgraph Server[Azure App Service]
    API[REST API<br/>routes/api.py]
    WS[Socket.IO<br/>routes/sockets.py]
    ENG[ゲームエンジン<br/>headsup / ring]
    BOT[AI<br/>bot/]
  end
  AOAI[(Azure OpenAI)]
  UI -- ゲーム作成・マッチング --> API
  UI <-- action / snapshot --> WS
  API --> ENG
  WS --> ENG
  ENG --> BOT
  BOT -. 任意 .-> AOAI
```

## 設計で工夫した点

- **サーバー側を唯一の正とする状態管理**
  合法手（最小レイズ額、チェック可否など）はサーバーが計算します。クライアントは受け取った値だけでボタンを出すので、不正な操作はサーバー側で弾けます。
- **相手の手札をクライアントに送らない**
  スナップショットはプレイヤーごとに生成し、ショーダウンまでは相手の手札を含めません。ブラウザの開発者ツールで覗かれても見えません。
- **連番付きスナップショット**
  配信のたびに `serverSeq` を増やします。再接続や遅延で古い状態が届いても、クライアントが判別できます。
- **精算の二段階化**
  勝敗はすぐ決めますが、チップ移動の確定（`commit_pending_settle`）はクライアントの演出が終わってから行います。こうして表示と状態のずれを防いでいます。
- **オールイン時の自動ランナウトと再入ガード**
  ランナウト中は他の経路から状態を進められないようにして、二重進行を防いでいます。

## ディレクトリ構成

```
backend/
├─ app.py                 # エントリポイント（create_app）
├─ poker/
│  ├─ config.py           # 環境変数の読み込み（秘密情報はここ経由のみ）
│  ├─ extensions.py       # Socket.IO インスタンス
│  ├─ state.py            # インメモリのゲーム・セッション・マッチングキュー
│  ├─ cards.py            # デッキ・配札・ブラインド
│  ├─ hand_eval.py        # 役判定（純粋関数）
│  ├─ broadcast.py        # スナップショット配信
│  ├─ headsup/            # 1対1のゲーム進行とスナップショット
│  ├─ ring/               # 最大6人のゲーム進行（サイドポット含む）とスナップショット
│  ├─ bot/                # AI（強度テーブル・行動方針・LLM・自動手番）
│  └─ routes/             # REST / Socket.IO / SPA 配信
├─ tests/                 # pytest
├─ data/                  # プリフロップ強度テーブル
└─ scripts/               # 強度テーブル生成スクリプト
frontend/src/
├─ api/                   # Socket.IO 接続・再接続
├─ hooks/                 # スナップショットから画面用の値を導出、演出の状態機械
├─ components/            # テーブル・座席・アクションバーなど
├─ animations/            # カード配布などの演出
└─ types/                 # サーバーと共有する型
scripts/deploy.ps1        # ビルドと Azure へのデプロイ
```

## ローカルでの起動

```powershell
# 初回のみ：秘密情報のコミットを防ぐ pre-commit フックを有効化
git config core.hooksPath .githooks

# バックエンド
cd backend
python -m venv ..\.venv; ..\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env        # 必要に応じて値を設定（Azure OpenAI は未設定でも動きます）
python app.py                 # http://127.0.0.1:8000

# フロントエンド（別ターミナル）
cd frontend
npm install
copy .env.example .env.local  # VITE_API_BASE=http://127.0.0.1:8000
npm run dev
```

## テスト

```powershell
cd backend
python -m pytest
```

push のたびに GitHub Actions で、秘密情報のスキャン（gitleaks、全履歴）、静的チェック、テスト、フロントエンドのビルドが走ります。

テストでは、役判定（ホイールやキッカー比較）、ブラインド・フォールド精算・最小レイズ・オールイン時のランナウトを確認します。ほかに、サイドポットの分配、REST API と WebSocket を通した対戦の流れ（相手の手札が送られないことを含む）を確認しています。あわせて、不正な入力を 400 で拒否すること、内部エラーの詳細をクライアントに返さないことも確認しています。

## デプロイ（Azure App Service）

秘密情報はリポジトリにもデプロイ用の zip にも含めません。App Service のアプリ設定（環境変数）に登録します。

```powershell
# 初回のみ：API キー等をアプリ設定に登録
az webapp config appsettings set -g rg-superholdem-prod-jpw -n app-superholdem-prod-jpw-01 --settings `
  AZURE_OPENAI_ENDPOINT=... AZURE_OPENAI_DEPLOYMENT=... AZURE_OPENAI_API_VERSION=... AZURE_OPENAI_API_KEY=...

# ビルドしてデプロイ（.env を zip に含めないことをスクリプト内で検査）
.\scripts\deploy.ps1
```

## セキュリティ方針

- API キーなどの秘密情報は、環境変数（ローカルは Git 管理外の `.env`、本番はアプリ設定）からのみ読み込みます。
- `.gitignore` で `.env`・ビルド成果物・デプロイ用 zip を管理対象外にしています。ひな形として `.env.example` を置いています。
- デプロイスクリプトは、zip に `.env` が含まれていたら中止します。
- 二重のチェックで秘密情報の混入を防ぎます。
  - コミット時：pre-commit フック（`.githooks/pre-commit`）が `.env` ファイルとキーらしき文字列を検出します。
  - push 時：CI の gitleaks が全履歴を検査します。
- API の入力値は型と範囲を検証し、不正な値は 400 で返します（`poker/routes/validation.py`）。
- 想定外の例外はサーバーログにのみ記録します。クライアントには `internal error` だけを返し、内部の情報を出しません。
- REST と WebSocket の接続元を、同じ許可リスト（`FRONT_ORIGINS`）で制限できます。

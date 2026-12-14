/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** バックエンドの URL（例: http://127.0.0.1:8000）。未設定なら本番 */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

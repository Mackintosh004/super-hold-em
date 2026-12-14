// src/config.ts
// API / Socket.IO の接続先。REST と WebSocket で必ず同じ値を使う。
// Vite はビルド時に `import.meta.env.VITE_*` という“そのままの形”だけを置換するため、
// `(import.meta as any)?.env?.…` のような書き方をすると .env の値が反映されない点に注意。
export const API_BASE: string =
  import.meta.env.VITE_API_BASE ??
  'https://app-superholdem-prod-jpw-01-cefqcmebcfdmc5dh.japanwest-01.azurewebsites.net';

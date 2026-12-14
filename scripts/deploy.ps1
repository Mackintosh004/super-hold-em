# フロントエンドをビルドし、バックエンドと一緒に Azure App Service へ zip デプロイする。
# 秘密情報（.env）やテスト・キャッシュは zip に含めない。
# API キーなどは事前に App Service のアプリ設定へ登録しておくこと（README 参照）。
param(
    [string]$ResourceGroup = "rg-superholdem-prod-jpw",
    [string]$AppName = "app-superholdem-prod-jpw-01"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

# 1) フロントエンドをビルドして backend/static に出力
Push-Location "$root/frontend"
npm run build -- --outDir ../backend/static --emptyOutDir
Pop-Location

# 2) デプロイ対象だけを一時フォルダへコピー
$stage = Join-Path ([System.IO.Path]::GetTempPath()) "superholdem-deploy"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory $stage | Out-Null
$exclude = @(".env", ".env.*", "__pycache__", "tests", ".pytest_cache", "pytest.ini", "policy_scores.json")
Get-ChildItem "$root/backend" -Force | Where-Object { $exclude -notcontains $_.Name -and $_.Name -notlike ".env*" } |
    ForEach-Object { Copy-Item $_.FullName -Destination $stage -Recurse -Force }
Get-ChildItem $stage -Recurse -Force -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

if (Get-ChildItem $stage -Recurse -Force -Filter ".env*" | Where-Object { $_.Name -ne ".env.example" }) {
    throw ".env がデプロイ対象に含まれています。中止します。"
}

# 3) zip にして配置
$zip = Join-Path $root "package.zip"
Compress-Archive -Path "$stage/*" -DestinationPath $zip -Force

az webapp config set -g $ResourceGroup -n $AppName --startup-file "gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 -b 0.0.0.0:8000 app:app"
az webapp deploy -g $ResourceGroup -n $AppName --src-path $zip --type zip

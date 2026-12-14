@echo off
rem Start backend / frontend / tests in separate windows, then open the browser.
rem Usage: double-click this file, or run scripts\dev.cmd
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8

start "1 Backend (Flask :8000)" /d "%CD%\backend" cmd /k "..\.venv\Scripts\python.exe app.py"
start "2 Frontend (Vite :5173)" /d "%CD%\frontend" cmd /k "npm run dev"
start "3 Tests (pyflakes + pytest)" /d "%CD%\backend" cmd /k "echo === pyflakes === && ..\.venv\Scripts\python.exe -m pyflakes app.py poker tests && echo OK: no issues && echo. && echo === pytest === && ..\.venv\Scripts\python.exe -m pytest -v --color=yes"

rem wait for the dev servers, then open the app in two tabs (player 1 / player 2)
timeout /t 8 /nobreak >nul
start "" http://localhost:5173
timeout /t 1 /nobreak >nul
start "" http://localhost:5173

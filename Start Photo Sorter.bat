@echo off
rem Double-click to open the photo sorter at http://127.0.0.1:8765
rem Safe to run again: if it's already running it just opens the page.
rem   "Start Photo Sorter.bat" --demo   shows a fake camera roll
title Photo sorter
cd /d "%~dp0"
if not defined PORT set "PORT=8765"
set "URL=http://127.0.0.1:%PORT%/"
if "%~1"=="--demo" set "URL=%URL%?demo"
curl -s -o nul "http://127.0.0.1:%PORT%/api/state" >nul 2>nul && (
  echo Photo sorter is already running.
  start "" "%URL%"
  exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
  call setup.bat || (pause & exit /b 1)
)
if "%~1"=="--demo" if not exist "dashboard\demo\mini\0.jpg" ".venv\Scripts\python.exe" scripts\demo.py
where claude >nul 2>nul || echo Note: the "claude" command was not found, so "Start sorting" can't label photos. Install Claude Code first.
start "" /b powershell -NoProfile -Command "Start-Sleep 2; Start-Process '%URL%'"
echo Keep this window open while you use the photo sorter. Close it to stop.
".venv\Scripts\python.exe" scripts\server.py
pause

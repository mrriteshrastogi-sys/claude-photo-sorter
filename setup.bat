@echo off
rem One-time setup on Windows: checks Python and ffmpeg, installs the Python packages into .venv\
cd /d "%~dp0"
set "PY="
where python >nul 2>nul && python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "PY=python"
if not defined PY where py >nul 2>nul && py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul && set "PY=py -3"
if not defined PY (
  echo Python 3.9 or newer is missing.
  echo Install it with:  winget install Python.Python.3.12
  echo or from python.org ^(tick "Add python.exe to PATH"^), then run this again.
  exit /b 1
)
where ffmpeg >nul 2>nul || (
  echo Note: ffmpeg is not installed, so videos get grey previews.
  echo       To fix:  winget install ffmpeg
)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || exit /b 1
".venv\Scripts\python.exe" -m pip install -q --upgrade pip || exit /b 1
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || exit /b 1
echo Setup done. Next: double-click "Start Photo Sorter.bat"

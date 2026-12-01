@echo off
REM Cricket Sphere - Windows one-click run
REM Double-click this file. It uses "python" (not "python3") on Windows.
cd /d "%~dp0"
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
if not exist .env (
  echo Creating .env from .env.example — edit SECRET_KEY inside it for local use.
  copy .env.example .env >nul
)
echo Installing libraries...
pip install -r requirements.txt
echo Seeding demo data...
python -m backend.seed
echo Starting server at http://127.0.0.1:8000
echo Press Ctrl+C to stop.
uvicorn backend.main:app --reload --port 8000
pause

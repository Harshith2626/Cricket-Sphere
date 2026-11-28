@echo off
REM Windows 32-bit Python fix: greenlet (a SQLAlchemy dependency) has no
REM prebuilt wheel for 32-bit Python 3.12, so a normal pip install tries to
REM compile it and asks for Microsoft Visual C++ Build Tools.
REM This app only uses sync SQLAlchemy, so greenlet is not needed at runtime.
REM Install everything else normally, then SQLAlchemy with --no-deps.
REM If you have 64-bit Python, you can just use pip install -r requirements.txt instead.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
pip install fastapi==0.115.6 uvicorn==0.34.0 pydantic==2.10.4 python-multipart==0.0.20 PyJWT==2.10.1 python-dotenv==1.0.1 httpx==0.28.1 pytest==8.3.4 fpdf2==2.8.3 typing-extensions
pip install SQLAlchemy==2.0.36 --no-deps
echo.
echo Install done. Now run:
echo   python -m backend.seed
echo   python -m uvicorn backend.main:app --reload --port 8000
pause

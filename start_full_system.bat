@echo off
REM ============================================
REM STR Investment Analysis System - Full Start
REM Version: 3.1.0
REM Starts both Flask Dashboard and FastAPI server
REM Last Updated: 2026-01-12
REM ============================================

echo.
echo ============================================
echo   STR Investment Analysis System v3.1
echo          FULL SYSTEM STARTUP
echo ============================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH
    pause
    exit /b 1
)

REM Activate virtual environment
if exist ".venv\Scripts\activate.bat" (
    echo [INFO] Using .venv...
    call .venv\Scripts\activate.bat
) else if exist "venv\Scripts\activate.bat" (
    echo [INFO] Using venv...
    call venv\Scripts\activate.bat
) else (
    echo [INFO] Creating .venv...
    python -m venv .venv
    call .venv\Scripts\activate.bat
)

REM Check if dependencies are installed
python -c "import fastapi; import flask_sqlalchemy" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing dependencies...
    pip install -r requirements.txt --quiet
)

REM Create directories
if not exist "data" mkdir data
if not exist "logs" mkdir logs
if not exist "exports" mkdir exports

REM Initialize database if needed
echo [INFO] Checking database...
python -c "from src.infrastructure.database.connection import get_db; db = get_db(); db.create_tables()" 2>nul
if errorlevel 1 (
    echo [INFO] Initializing database...
    python run.py --init-db
)

REM Check .env
if not exist ".env" (
    copy .env.example .env >nul
    echo [WARNING] Created .env from template. Please configure API keys!
)

echo.
echo [INFO] Starting STR Investment Analysis System (Full Mode)...
echo.
echo   Services:
echo   -----------------------------------------
echo   Flask Dashboard:  http://localhost:5000
echo   FastAPI Server:   http://localhost:8500
echo   API Documentation: http://localhost:8500/api/docs
echo   -----------------------------------------
echo.
echo   Press Ctrl+C to stop all services
echo.

python run.py --mode both --flask-port 5000 --port 8500

pause

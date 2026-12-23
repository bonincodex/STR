@echo off
REM ============================================
REM STR Investment Analysis System - Quick Start
REM Version: 3.1.0
REM Last Updated: 2026-01-12
REM ============================================

echo.
echo ============================================
echo   STR Investment Analysis System v3.1
echo   Export Features: PDF, CSV, Excel
echo ============================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH
    echo Please install Python 3.10+ from https://python.org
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

REM Create necessary directories
if not exist "data" mkdir data
if not exist "logs" mkdir logs
if not exist "exports" mkdir exports

REM Check for .env file
if not exist ".env" (
    echo [WARNING] .env file not found. Creating from template...
    copy .env.example .env >nul
    echo [INFO] Please configure your API keys in .env file
)

REM Start the system
echo.
echo [INFO] Starting STR Investment Analysis System...
echo.
echo   API Server: http://localhost:8500
echo   API Docs:   http://localhost:8500/api/docs
echo.
echo   Press Ctrl+C to stop the server
echo.

python run.py --mode api --port 8500

pause
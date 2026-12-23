@echo off
REM ============================================
REM STR Investment Analysis System - Full Start
REM Version: 3.1.0
REM Last Updated: 2026-01-12
REM ============================================

echo.
echo ============================================
echo   STR Investment Analysis System v3.1
echo ============================================
echo.

REM Activate virtual environment
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

echo [INFO] Creating necessary directories...
if not exist "data" mkdir data
if not exist "logs" mkdir logs
if not exist "exports" mkdir exports

echo [INFO] Starting Flask Dashboard...
start "STR Dashboard" python str_dashboard.py

echo [INFO] Waiting for dashboard to start...
timeout /t 5 /nobreak > nul

echo.
echo ============================================
echo   System started successfully!
echo ============================================
echo.
echo   Dashboard: http://localhost:5000
echo   Features:
echo     - Property Analysis
echo     - Portfolio Tracking
echo     - Export Reports (PDF, CSV, Excel)
echo     - Detailed Reports Modal
echo.
echo   Run 'stop_services.bat' to stop all services
echo.
pause

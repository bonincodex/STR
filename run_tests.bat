@echo off
REM ============================================
REM STR Investment Analysis System - Run Tests
REM Version: 3.1.0
REM ============================================

echo.
echo ============================================
echo   STR Investment Analysis System v3.1
echo            TEST RUNNER
echo ============================================
echo.

REM Activate virtual environment
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

echo [INFO] Running unit tests...
echo.

python -m pytest tests/ -v --tb=short

echo.
echo [INFO] Tests completed.
echo.

pause

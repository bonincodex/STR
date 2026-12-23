@echo off
REM ============================================
REM STR Investment Analysis System - Stop All
REM Version: 3.1.0
REM Last Updated: 2026-01-12
REM ============================================

echo.
echo [INFO] Stopping STR Investment Analysis System...
echo.

REM Kill Python processes related to STR
taskkill /f /im python.exe /fi "WINDOWTITLE eq STR*" 2>nul

REM Kill uvicorn process
taskkill /f /im uvicorn.exe 2>nul

REM Kill by port
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000') do taskkill /f /pid %%a 2>nul
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5000') do taskkill /f /pid %%a 2>nul

echo [INFO] All STR services stopped.
echo.

pause

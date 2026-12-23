#!/bin/bash
# ============================================
# STR Investment Analysis System - Full Start
# Version: 3.1.0
# Description: Starts both Flask Dashboard and FastAPI server
# Last Updated: 2026-01-12
# ============================================

echo ""
echo "============================================"
echo "  STR Investment Analysis System v3.1"
echo "         FULL SYSTEM STARTUP"
echo "============================================"
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python3 is not installed"
    exit 1
fi

# Activate virtual environment
if [ -d ".venv" ]; then
    echo "[INFO] Using .venv..."
    source .venv/bin/activate
elif [ -d "venv" ]; then
    echo "[INFO] Using venv..."
    source venv/bin/activate
else
    echo "[INFO] Creating .venv..."
    python3 -m venv .venv
    source .venv/bin/activate
fi

# Install dependencies if needed
if ! python -c "import fastapi; import flask_sqlalchemy" 2>/dev/null; then
    echo "[INFO] Installing dependencies..."
    pip install -r requirements.txt --quiet
fi

# Create directories
mkdir -p data logs exports

# Check .env
if [ ! -f ".env" ]; then
    echo "[WARNING] Creating .env from template..."
    cp .env.example .env
    echo "[INFO] Please configure API keys in .env"
fi

# Start system
echo ""
echo "[INFO] Starting STR Investment Analysis System (Full Mode)..."
echo ""
echo "  Services:"
echo "  -----------------------------------------"
echo "  Flask Dashboard:  http://localhost:5000"
echo "  FastAPI Server:   http://localhost:8500"
echo "  API Documentation: http://localhost:8500/api/docs"
echo "  -----------------------------------------"
echo ""
echo "  Press Ctrl+C to stop all services"
echo ""

python run.py --mode both --flask-port 5000 --port 8500

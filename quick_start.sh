#!/bin/bash
# ============================================
# STR Investment Analysis System - Quick Start
# Version: 3.1.0
# ============================================

echo ""
echo "============================================"
echo "  STR Investment Analysis System v3.1"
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
echo "[INFO] Starting STR Investment Analysis System..."
echo ""
echo "  API Server: http://localhost:8500"
echo "  API Docs:   http://localhost:8500/api/docs"
echo ""
echo "  Press Ctrl+C to stop"
echo ""

python run.py --mode api --port 8500

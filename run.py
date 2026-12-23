#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
STR Investment Analysis System - Application Entry Point

Unified launcher for the STR Investment Analysis System v3.1
Supports both development and production modes.
"""

import os
import sys
import argparse
import logging
from datetime import datetime
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


def setup_logging(level: str = 'INFO', log_file: str = None):
    """Configure logging"""
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    handlers = [logging.StreamHandler()]
    
    if log_file:
        log_dir = Path(log_file).parent
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file))
    
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format=log_format,
        handlers=handlers
    )
    
    return logging.getLogger(__name__)


def check_dependencies():
    """Check if required dependencies are installed"""
    missing = []
    
    required = [
        'flask', 'fastapi', 'uvicorn', 'sqlalchemy',
        'pandas', 'numpy', 'requests'
    ]
    
    for pkg in required:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)
    
    if missing:
        print(f"Missing dependencies: {', '.join(missing)}")
        print("Run: pip install -r requirements.txt")
        return False
    
    return True


def run_flask_dashboard(host: str, port: int, debug: bool):
    """Run Flask dashboard (legacy mode)"""
    from str_dashboard import app
    
    print(f"\n{'='*60}")
    print("STR Investment Dashboard (Flask)")
    print(f"{'='*60}")
    print(f"Server: http://{host}:{port}")
    print(f"Mode: {'Development' if debug else 'Production'}")
    print(f"{'='*60}\n")
    
    app.run(host=host, port=port, debug=debug)


def run_fastapi_server(host: str, port: int, reload: bool):
    """Run FastAPI server (v3.0 API)"""
    import uvicorn
    
    print(f"\n{'='*60}")
    print("STR Investment Analysis API v3.1 (FastAPI)")
    print(f"{'='*60}")
    print(f"Server: http://{host}:{port}")
    print(f"API Docs: http://{host}:{port}/api/docs")
    print(f"Mode: {'Development' if reload else 'Production'}")
    print(f"{'='*60}\n")
    
    uvicorn.run(
        "src.api.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )


def run_both_servers(flask_port: int, api_port: int, debug: bool):
    """Run both Flask and FastAPI servers"""
    import threading
    import time
    
    print(f"\n{'='*60}")
    print("STR Investment Analysis System v3.1")
    print(f"{'='*60}")
    print(f"Flask Dashboard: http://localhost:{flask_port}")
    print(f"FastAPI Server: http://localhost:{api_port}")
    print(f"API Docs: http://localhost:{api_port}/api/docs")
    print(f"{'='*60}\n")
    
    # Start Flask in background thread
    def run_flask():
        from str_dashboard import app
        app.run(host='0.0.0.0', port=flask_port, debug=False, use_reloader=False)
    
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    # Give Flask time to start
    time.sleep(2)
    
    # Run FastAPI in main thread
    import uvicorn
    uvicorn.run(
        "src.api.main:app",
        host="0.0.0.0",
        port=api_port,
        reload=debug,
        log_level="info"
    )


def initialize_database():
    """Initialize database tables"""
    from src.infrastructure.database.connection import get_db
    
    print("Initializing database...")
    db = get_db()
    db.create_tables()
    print("Database initialized successfully")


def run_tests():
    """Run test suite"""
    import pytest
    
    print("Running tests...")
    result = pytest.main([
        'tests/',
        '-v',
        '--tb=short'
    ])
    
    return result


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='STR Investment Analysis System v3.1',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  python run.py                     # Start with default settings
  python run.py --mode api          # Start FastAPI only
  python run.py --mode dashboard    # Start Flask dashboard only
  python run.py --mode both         # Start both servers
  python run.py --init-db           # Initialize database
  python run.py --test              # Run test suite
        '''
    )
    
    parser.add_argument(
        '--mode', 
        choices=['api', 'dashboard', 'both'],
        default='api',
        help='Server mode (default: api)'
    )
    
    parser.add_argument(
        '--host',
        default='0.0.0.0',
        help='Host to bind to (default: 0.0.0.0)'
    )
    
    parser.add_argument(
        '--port',
        type=int,
        default=8500,
        help='Port for primary server (default: 8500)'
    )
    
    parser.add_argument(
        '--flask-port',
        type=int,
        default=5000,
        help='Port for Flask dashboard (default: 5000)'
    )
    
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug mode'
    )
    
    parser.add_argument(
        '--init-db',
        action='store_true',
        help='Initialize database and exit'
    )
    
    parser.add_argument(
        '--test',
        action='store_true',
        help='Run tests and exit'
    )
    
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Log level (default: INFO)'
    )
    
    args = parser.parse_args()
    
    # Setup logging
    logger = setup_logging(
        level=args.log_level,
        log_file='logs/str_system.log'
    )
    
    logger.info(f"STR Investment Analysis System v3.1 starting...")
    logger.info(f"Mode: {args.mode}")
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Handle special commands
    if args.init_db:
        initialize_database()
        return
    
    if args.test:
        result = run_tests()
        sys.exit(result)
    
    # Run servers
    try:
        if args.mode == 'api':
            run_fastapi_server(args.host, args.port, args.debug)
        elif args.mode == 'dashboard':
            run_flask_dashboard(args.host, args.flask_port, args.debug)
        elif args.mode == 'both':
            run_both_servers(args.flask_port, args.port, args.debug)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()

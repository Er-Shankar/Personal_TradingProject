#!/usr/bin/env python3
"""Entry point: python run_web.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.web import create_app

app = create_app()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--no-debug", action="store_true")
    args = parser.parse_args()
    app.run(debug=not args.no_debug, port=args.port, host="0.0.0.0")

"""Flask Trading Research Terminal — app factory."""

import sys
from pathlib import Path

# Ensure project root is on sys.path so src.* imports work
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from flask import Flask


def create_app() -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="templates")
    import os
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "trading-terminal-dev-only")

    from .routes import overview, stocks, screener, strategy_lab, misc, api, htmx, recommendations, decision

    app.register_blueprint(overview.bp)
    app.register_blueprint(stocks.bp)
    app.register_blueprint(screener.bp)
    app.register_blueprint(strategy_lab.bp)
    app.register_blueprint(recommendations.bp)
    app.register_blueprint(decision.bp)
    app.register_blueprint(misc.bp)
    app.register_blueprint(api.bp)
    app.register_blueprint(htmx.bp)

    from .db import init_db
    with app.app_context():
        init_db(app)

    return app

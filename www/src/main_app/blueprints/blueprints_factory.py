"""Blueprint registration (single place — 08-proposed-flask-architecture §8.1)."""

from __future__ import annotations

from flask import Flask


def register_blueprints(app: Flask) -> None:
    from main_app.blueprints.api.routes import bp as api_bp
    from main_app.blueprints.auth.routes import bp as auth_bp
    from main_app.blueprints.main.routes import bp as main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)

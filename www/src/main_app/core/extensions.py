"""Flask extension singletons (phase 2, per 08-proposed-flask-architecture §8.2).

Only CSRFProtect is used from Flask-WTF (fixes audit finding S2).  Logging is
configured on ``app.logger`` (stdlib logging; Toolforge captures stderr).
"""

from __future__ import annotations

import logging
import sys

from flask import Flask
from flask_wtf import CSRFProtect

csrf = CSRFProtect()


def init_extensions(app: Flask) -> None:
    """Bind extension singletons to the application."""
    csrf.init_app(app)
    _configure_logging(app)


def _configure_logging(app: Flask) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [%(name)s] %(message)s"
        )
    )
    app.logger.handlers = [handler]
    app.logger.setLevel(logging.DEBUG if app.debug else logging.INFO)

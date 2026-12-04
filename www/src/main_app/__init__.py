"""NCC2Commons Flask application factory.

Replaces the per-script PHP bootstrap (``auth/load.php`` + ``config.php``
includes).  Responsibilities: config loading (INI via ``INIFILE`` env),
extension init (CSRF), blueprint registration, ProxyFix (Toolforge TLS
termination), session-cookie hardening, central error handlers (JSON for
``/api/*`` + the legacy ``apis/*.php`` proxies, HTML pages otherwise —
fixes S12/S15) and security headers (phase 9).
"""

from __future__ import annotations

import logging
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_wtf.csrf import CSRFError

from main_app.blueprints.blueprints_factory import register_blueprints
from main_app.config.settings import (
    Config,
    ConfigError,
    DevConfig,
    ProdConfig,
    TestConfig,
    get_config_class,
)
from main_app.core.extensions import init_extensions

log = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent

# Content-Security-Policy (report-only first — phase 9 risk mitigation;
# enforced after the phase-11 observation window).  Allows: the CDNs used by
# the templates, nccommons.org (JSONP autocomplete + AJAX), inline
# scripts/styles (the ported UI chrome relies on them).
_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://tools-static.wmflabs.org "
    "https://cdnjs.cloudflare.com https://nccommons.org; "
    "style-src 'self' 'unsafe-inline' https://tools-static.wmflabs.org "
    "https://cdnjs.cloudflare.com; "
    "img-src * data:; "
    "font-src 'self' data: https://tools-static.wmflabs.org "
    "https://cdnjs.cloudflare.com; "
    "connect-src 'self' https://nccommons.org; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'"
)


def _json_paths(path: str) -> bool:
    return path.startswith("/api/") or "/apis/" in path


def create_app(config: type[Config] | None = None, **overrides) -> Flask:
    """Build the application.

    ``config`` defaults to the class selected by ``NCC_ENV``
    (development/test/production).  Production/development load the OAuth
    INI (``INIFILE`` env) at startup and fail fast when mandatory keys are
    missing (parity with config.php's 500, but once — not per request).
    """
    config_cls = config or get_config_class()

    if config_cls is TestConfig:
        pass  # in-memory defaults; no INI, no network
    elif config_cls is DevConfig:
        try:
            Config.from_ini()
        except ConfigError as exc:
            log.warning("dev config: INI not loaded (%s) — using dev defaults", exc)
    else:
        Config.from_ini()  # hard failure by design (ProdConfig)

    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )

    # Flask settings from the config class (uppercase attributes).
    for key in dir(config_cls):
        if key.isupper():
            app.config[key] = getattr(config_cls, key)
    app.config["NCC_CONFIG"] = config_cls
    app.config.setdefault("WTF_CSRF_ENABLED", True)
    app.config.setdefault("WTF_CSRF_TIME_LIMIT", None)  # session-length tokens
    app.config.update(overrides)
    if not app.config.get("SECRET_KEY"):
        raise ConfigError("SECRET_KEY is empty — refusing to start")

    # Toolforge terminates HTTPS at the proxy (11-toolforge-deployment.md).
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)  # type: ignore[assignment]

    init_extensions(app)
    register_blueprints(app)
    _register_error_handlers(app)
    _register_security_headers(app)

    if config_cls.JOBS_DIR:
        Path(config_cls.JOBS_DIR).mkdir(parents=True, exist_ok=True)

    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(CSRFError)
    def _csrf_error(exc: CSRFError):
        if _json_paths(request.path):
            return jsonify({"error": {"code": "csrf-error", "info": "CSRF validation failed."}}), 400
        return render_template("error.html", message="Form validation failed. Please go back and retry."), 400

    @app.errorhandler(HTTPException)
    def _http_error(exc: HTTPException):
        if _json_paths(request.path):
            return jsonify({"error": {"code": exc.name.lower().replace(" ", "-"), "info": exc.description}}), exc.code
        return render_template("error.html", message=exc.description or exc.name), exc.code or 500

    @app.errorhandler(Exception)
    def _unhandled(exc: Exception):
        # S15/S12 fix: internals go to the log only; clients get a stable,
        # generic body (JSON on API paths).
        log.exception("unhandled error on %s %s", request.method, request.path)
        if _json_paths(request.path):
            return jsonify({"error": {"code": "internal-error", "info": "Internal server error."}}), 500
        return render_template("error.html", message="Internal server error."), 500


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def _headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy-Report-Only", _CSP)
        return response

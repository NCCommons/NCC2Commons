"""OAuth login / callback / logout routes (phase 3).

Replaces ``auth/login.php``, ``auth/callback.php``, ``auth/logout.php`` and
the ``auth/load.php`` ``?a=`` dispatcher.  Tokens and the verified username
live in the Flask server-side session (fixes S4/S9/S10); the callback
performs a ``state`` check (new — anti login-CSRF); logout redirects to a
fixed internal route (fixes S8).

Transition aliases (kept until phase 11): ``/ncc_to_c/auth.php?a=…`` —
including the exact URL registered as the OAuth consumer callback
(``…/ncc_to_c/auth.php?a=callback``, Open Questions Q3/Q10).
"""

from __future__ import annotations

import logging
import secrets

from flask import (
    Blueprint,
    current_app,
    redirect,
    request,
    session,
    url_for,
)

from main_app.services import auth as auth_seam
from main_app.services.oauth_service import OAuthError, build_oauth_service

log = logging.getLogger(__name__)

bp = Blueprint("auth", __name__)

# Parity message from callback.php:9-16 (no verifier present).
_NO_VERIFIER_HTML = (
    "This page should only be access after redirection back from the wiki."
    'Go to this URL to authorize this tool:<br /><a href="{login}">Login</a><br />'
)


def _login_alias_url() -> str:
    return url_for("auth.login_alias")


def _callback_url() -> str:
    """The callback URL sent at initiate time.

    Uses the **legacy registered URL** ``<main_site>/ncc_to_c/auth.php?a=callback``
    so the existing consumer registration keeps working (Q3/Q10), with the
    ``test`` param passthrough behavior of ``login.php:make_callback_url()``
    (harmless UI flag only — no display_errors anymore, S12).
    """
    config = current_app.config["NCC_CONFIG"]
    base = f"{config.MAIN_SITE.rstrip('/')}/{config.TOOL_FOLDER}/auth.php?a=callback"
    test = request.args.get("test", "")
    return f"{base}&test={test}" if test else base


def _do_login():
    config = current_app.config["NCC_CONFIG"]
    service = build_oauth_service(config)
    try:
        auth_url, request_token = service.initiate(_callback_url())
    except OAuthError as exc:
        log.error("OAuth initiate failed: %s", exc)
        return _error_page("Login could not be started. Please try again later."), 502
    session["oauth_request_token"] = request_token
    session["oauth_state"] = secrets.token_urlsafe(24)
    # The authorize URL already embeds oauth_token; state rides along so the
    # callback can verify the round-trip (new — anti login-CSRF).
    sep = "&" if "?" in auth_url else "?"
    return redirect(f"{auth_url}{sep}state={session['oauth_state']}")


def _do_callback():
    verifier = request.args.get("oauth_verifier")
    if not verifier:
        # Parity with callback.php:9-16.
        return _NO_VERIFIER_HTML.format(login=_login_alias_url()), 200

    state = request.args.get("state", "")
    expected = session.pop("oauth_state", None)
    request_token = session.pop("oauth_request_token", None)
    if not expected or state != expected:
        log.warning("OAuth callback state mismatch")
        return _error_page("Invalid login state. Please log in again."), 400
    if not request_token:
        return _error_page("No pending login. Please log in again."), 400

    config = current_app.config["NCC_CONFIG"]
    service = build_oauth_service(config)
    try:
        access_token = service.complete(request_token, verifier)
        ident = service.identify(access_token)
    except OAuthError as exc:
        log.error("OAuth callback failed: %s", exc)
        return _error_page("Login failed. Please try again."), 502

    auth_seam.store_credentials(
        access_token["oauth_token"],
        access_token["oauth_token_secret"],
        ident["username"],
    )
    log.info("user logged in: %s", ident["username"])
    # Parity: redirect to "/$tool_folder/index.php" (callback.php:66-74).
    test = request.args.get("test", "")
    target = f"/{config.TOOL_FOLDER}/"
    return redirect(f"{target}?test={test}" if test else target)


def _do_logout():
    username = auth_seam.get_username()
    auth_seam.drop_credentials()
    log.info("user logged out: %s", username or "<anonymous>")
    config = current_app.config["NCC_CONFIG"]
    # Fixed internal redirect (fixes S8 open redirect via HTTP_REFERER).
    return redirect(f"/{config.TOOL_FOLDER}/")


def _error_page(message: str):
    from flask import render_template

    return render_template("error.html", message=message)


# --- canonical routes ---------------------------------------------------------

@bp.get("/auth/login")
def login():
    return _do_login()


@bp.get("/auth/callback")
def callback():
    return _do_callback()


@bp.route("/auth/logout", methods=["GET", "POST"])
def logout():
    return _do_logout()


# --- transition aliases (removed in phase 11) ----------------------------------

@bp.get("/ncc_to_c/auth.php")
def login_alias():
    """``auth.php?a=…`` dispatcher replacement (S19: unknown actions 404).

    ``a=upload`` is intentionally NOT served over GET anymore — the upload
    endpoint is POST + CSRF only (S2 fix; the GET transition alias was
    dropped in phase 9 per the roadmap).
    """
    action = request.args.get("a", "index")
    if action == "login":
        return _do_login()
    if action == "callback":
        return _do_callback()
    if action == "logout":
        return _do_logout()
    if action == "upload":
        return (
            {
                "error": {
                    "code": "method-not-allowed",
                    "info": "Uploads must use POST /api/upload with a CSRF token.",
                }
            },
            405,
        )
    return _error_page("Not found."), 404

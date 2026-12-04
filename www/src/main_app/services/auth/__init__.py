"""Auth-domain service seam (session/token access layer).

Session-backed in migration phases 1-11 (tokens live in the signed Flask
session — fixes audit findings S4/S9).  The NEXT PLAN swaps this module's
implementation to the reserved ``main_app/database/`` package (DB-backed
``UserRecord``/``UserTokenRecord``) without touching routes or decorators —
see docs/php-to-flask-migration/15-next-plan-database-token-storage.md §15.4.
"""

from __future__ import annotations

from flask import session


def store_credentials(access_key: str, access_secret: str, username: str) -> None:
    """Persist verified identity + OAuth access token in the session."""
    session["access_key"] = access_key
    session["access_secret"] = access_secret
    session["username"] = username


def get_current_credentials() -> tuple[str, str, str] | None:
    """Return ``(access_key, access_secret, username)`` or ``None``.

    All three must be present — mirrors the consistency check in
    ``auth/user_infos.php:20-24`` (username is cleared when tokens are
    missing), but here a missing/invalid session simply means "anonymous"
    (no plaintext fallback — fixes S4).
    """
    key = session.get("access_key", "")
    secret = session.get("access_secret", "")
    username = session.get("username", "")
    if key and secret and username:
        return key, secret, username
    return None


def get_username() -> str:
    """Verified username ('' when anonymous)."""
    creds = get_current_credentials()
    return creds[2] if creds else ""


def drop_credentials() -> None:
    """Logout: clear everything (server-side; fixes S8 open-redirect too —
    the redirect target is decided by the route, not the referer)."""
    session.clear()

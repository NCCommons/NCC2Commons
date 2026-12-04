"""Validation helpers and current-user access.

Fixes audit findings S1 (URL allowlist), S13 (explicit validation instead of
``FILTER_SANITIZE_STRING``) and S10 (identity comes from the verified session,
never from client-writable cookies — S4).
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from flask import session

from main_app.config.settings import Config

# MediaWiki title rules: forbid the reserved characters, control chars and
# leading/trailing dots & whitespace (S13 fix — explicit allowlist instead of
# PHP's deprecated FILTER_SANITIZE_STRING).
_INVALID_TITLE_CHARS = re.compile(r'[\x00-\x1f\x7f\\/:*?"<>|#\[\]{}]')

# Image extensions offered by the client-side extraction regex
# (js/ncc.js: ``File:(.*)\.(jpg|png|gif|jpeg)``).
ALLOWED_IMAGE_EXTENSIONS = ("jpg", "jpeg", "png", "gif")


class ValidationError(ValueError):
    """Input rejected by an explicit validation rule."""


def normalize_filename(filename: str) -> str:
    """Parity with ``text.php`` normalization: trim, spaces→``_``, strip
    ``File:`` (PHP ``str_replace`` is global — kept 1:1)."""
    filename = (filename or "").strip()
    filename = filename.replace(" ", "_")
    filename = filename.replace("File:", "")
    return filename


def validate_filename(filename: str) -> str:
    """Validate and normalize a Commons filename (without ``File:`` prefix).

    Returns the normalized name; raises :class:`ValidationError` otherwise.
    """
    name = normalize_filename(filename)
    if not name:
        raise ValidationError("empty filename")
    if len(name) > Config.FILENAME_MAX_LENGTH:
        raise ValidationError("filename too long")
    if _INVALID_TITLE_CHARS.search(name):
        raise ValidationError("filename contains invalid characters")
    if name.startswith(".") or name.endswith("."):
        raise ValidationError("filename may not start or end with a dot")
    return name


def validate_image_extension(filename: str) -> None:
    """Reject names outside the extension set the UI offers (jpg/png/gif/jpeg)."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(f"unsupported file extension: {ext or '<none>'}")


def validate_download_url(url: str) -> str:
    """Allowlist check for outbound downloads (fixes S1 — SSRF).

    Only ``https`` URLs whose host is in
    :attr:`Config.ALLOWED_DOWNLOAD_HOSTS` are accepted.
    """
    if not url:
        raise ValidationError("empty url")
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise ValidationError(f"scheme not allowed: {parsed.scheme or '<none>'}")
    host = (parsed.hostname or "").lower()
    if host not in {h.lower() for h in Config.ALLOWED_DOWNLOAD_HOSTS}:
        raise ValidationError(f"host not allowed: {host or '<none>'}")
    return url


def validate_comment(comment: str) -> str:
    comment = (comment or "").strip()
    if len(comment) > Config.UPLOAD_COMMENT_MAX_LENGTH:
        comment = comment[: Config.UPLOAD_COMMENT_MAX_LENGTH]
    return comment


def current_user() -> str:
    """Verified username from the server-side session ('' when anonymous).

    Replaces ``auth/user_infos.php`` (which read a forgeable encrypted
    cookie — S4/S6/S10).  The value stored here comes from the OAuth
    ``identify`` JWT verified at callback time.
    """
    return session.get("username", "")


def current_credentials() -> tuple[str, str] | None:
    """``(access_key, access_secret)`` from the session, or ``None``."""
    key = session.get("access_key", "")
    secret = session.get("access_secret", "")
    if key and secret:
        return key, secret
    return None

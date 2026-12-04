"""Crypto helpers.

Replaces ``generate-key.php`` (Defuse key generation).  The Flask app stores
tokens in the signed server-side session (audit fixes S4/S9), so no cookie
encryption is performed here.  Fernet field-encryption helpers belong to the
NEXT PLAN (database-backed token storage,
``docs/php-to-flask-migration/15-next-plan-database-token-storage.md``).
"""

from __future__ import annotations

import secrets


def generate_secret(nbytes: int = 64) -> str:
    """Return a URL-safe random secret suitable for Flask ``SECRET_KEY``."""
    return secrets.token_urlsafe(nbytes)

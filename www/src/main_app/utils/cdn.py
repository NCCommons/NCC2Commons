"""CDN base-URL selection — port of ``ncc_to_c/header.php::get_host()``.

Behavior parity: HEAD-check ``https://tools-static.wmflabs.org`` (2 s connect
/ 3 s total, TLS verified as in the PHP original); fall back to
``https://cdnjs.cloudflare.com`` on any failure or non-2xx/3xx status.

Improvement (phase 7 task 4): the result is cached **per process with a TTL**
(30 min) instead of once per PHP request — the health check no longer runs on
every page render.
"""

from __future__ import annotations

import logging
import time

import requests

log = logging.getLogger(__name__)

WMF_CDN = "https://tools-static.wmflabs.org/cdnjs"
CDNJS = "https://cdnjs.cloudflare.com"
_CHECK_URL = "https://tools-static.wmflabs.org"
_CHECK_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CDN-Checker)"}

_cache: dict[str, float | str] = {"host": CDNJS, "checked_at": 0.0}


def cdn_base(force_recheck: bool = False, session: requests.Session | None = None) -> str:
    """Return the CDN base URL, health-checking at most once per TTL."""
    from main_app.config.settings import Config

    ttl = Config.CDN_CACHE_TTL_SECONDS
    now = time.monotonic()
    if (
        not force_recheck
        and ttl
        and now - float(_cache["checked_at"]) < ttl
    ):
        return str(_cache["host"])

    host = WMF_CDN
    http = session or requests
    try:
        resp = http.head(
            _CHECK_URL,
            timeout=Config.CDN_CHECK_TIMEOUT,
            headers=_CHECK_HEADERS,
            allow_redirects=False,
        )
        if not (200 <= resp.status_code < 400):
            host = CDNJS
    except requests.RequestException as exc:  # network failure → fallback
        log.warning("CDN health check failed (%s); using cdnjs", exc)
        host = CDNJS

    _cache["host"] = host
    _cache["checked_at"] = now
    return host


def reset_cache() -> None:
    """Test helper — drop the cached decision."""
    _cache.update(host=CDNJS, checked_at=0.0)

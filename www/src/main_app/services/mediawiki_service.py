"""Centralized MediaWiki/NC Commons HTTP layer (phase 4).

Every outbound wiki interaction of the PHP app (inventory A1-A9 in
docs/php-to-flask-migration/04-mediawiki-api-integration.md) lives here;
no other module may call the wikis directly.

* Signed calls (Commons, OAuth 1.0a) go through ``requests_oauthlib``.
* Public proxies (nccommons.org) use a plain ``requests.Session``.
* All calls carry ``Config.USER_AGENT`` and explicit timeouts
  (5 s proxies / 30 s API / 120 s upload — parity with apis/*.php).
* Bounded retry: 3 attempts with backoff on network errors/5xx for
  idempotent GET/POST query calls; **no** retry on 4xx and none for
  ``action=upload`` (non-idempotent).
"""

from __future__ import annotations

import logging
import time
from typing import IO, Any
from urllib.parse import quote

import requests
from requests_oauthlib import OAuth1Session

log = logging.getLogger(__name__)


class MediaWikiError(RuntimeError):
    """Base domain error for wiki interactions."""


class CSRFTokenError(MediaWikiError):
    """``meta=tokens`` answer lacked ``query.tokens.csrftoken``.

    Explicit failure replaces upload.php:28-31 where the value silently
    became ``null`` and surfaced later as an opaque ``badtoken`` error.
    """


class FetchError(MediaWikiError):
    """A public proxy fetch failed after retries."""


class MediaWikiService:
    """Signed (Commons) + public (nccommons) API client."""

    RETRY_ATTEMPTS = 3
    RETRY_BACKOFF_SECONDS = 0.5

    def __init__(
        self,
        config,
        access_token: tuple[str, str] | None = None,
        http: requests.Session | None = None,
    ) -> None:
        self.config = config
        self.user_agent = config.USER_AGENT
        if access_token is not None:
            key, secret = access_token
            self.http: requests.Session = OAuth1Session(
                client_key=config.CONSUMER_KEY,
                client_secret=config.CONSUMER_SECRET,
                resource_owner_key=key,
                resource_owner_secret=secret,
                signature_type="auth_header",
            )
        else:
            self.http = http or requests.Session()
        self.http.headers["User-Agent"] = self.user_agent

    # -- retry helper ---------------------------------------------------------

    def _request_with_retry(
        self, method: str, url: str, *, retry: bool = True, **kwargs: Any
    ) -> requests.Response:
        kwargs.setdefault("timeout", self.config.PROXY_TIMEOUT)
        attempts = self.RETRY_ATTEMPTS if retry else 1
        last_exc: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                resp = self.http.request(method, url, **kwargs)
            except requests.RequestException as exc:
                last_exc = exc
                log.warning("wiki call %s %s failed (attempt %d): %s", method, url, attempt, exc)
            else:
                if resp.status_code < 500 or attempt == attempts:
                    return resp
                last_exc = MediaWikiError(f"HTTP {resp.status_code} from {url}")
                log.warning("wiki call %s %s returned %d (attempt %d)", method, url, resp.status_code, attempt)
            if attempt < attempts:
                time.sleep(self.RETRY_BACKOFF_SECONDS * attempt)
        raise FetchError(f"{method} {url} failed: {last_exc}")

    # -- signed Commons calls --------------------------------------------------

    def csrf_token(self) -> str:
        """``action=query&meta=tokens`` → csrftoken (A4)."""
        resp = self._request_with_retry(
            "GET",
            self.config.api_url(),
            params={"action": "query", "meta": "tokens", "format": "json"},
            timeout=self.config.API_TIMEOUT,
        )
        try:
            data = resp.json()
        except ValueError:
            raise CSRFTokenError(f"non-JSON token response (HTTP {resp.status_code})")
        token = (data.get("query", {}).get("tokens", {}) or {}).get("csrftoken")
        if not token or token == "+\\":
            raise CSRFTokenError(f"csrftoken missing from response: {data.get('error', data)}")
        return token

    def upload(
        self,
        filename: str,
        text: str,
        comment: str,
        token: str,
        fileobj: IO[bytes] | None = None,
        file_url: str | None = None,
    ) -> dict[str, Any]:
        """``action=upload`` (A5) — multipart when a file object is given,
        otherwise a URL upload.  Returns the Commons JSON **unchanged**
        (passthrough parity for up2.js).

        OAuth note: only the form fields are signed (``files=`` bodies are
        not), matching PHP's ``sign_request('POST', $apiUrl, $post + …)``.
        No retry — uploads are not idempotent.
        """
        data = {
            "action": "upload",
            "format": "json",
            "filename": filename,
            "comment": comment,
            "text": text,
            "token": token,
        }
        files = None
        if fileobj is not None:
            files = {"file": (filename, fileobj, "application/octet-stream")}
        elif file_url:
            data["url"] = file_url
        else:
            raise MediaWikiError("upload requires either fileobj or file_url")
        resp = self._request_with_retry(
            "POST",
            self.config.api_url(),
            data=data,
            files=files,
            retry=False,
            timeout=self.config.UPLOAD_TIMEOUT,
        )
        try:
            return resp.json()
        except ValueError:
            # Parity with upload.php: falsy/unparsable result.
            return {"error": "Failed to upload the file"}

    # -- public nccommons proxies --------------------------------------------

    def imageinfo(self, title: str) -> dict[str, Any]:
        """A6 — exact param parity with ``apis/get_img_info.php:47-53``
        (incl. the ``File:`` auto-prefix and ``formatversion=2``)."""
        if not title.startswith("File:"):
            title = "File:" + title
        params = {
            "action": "query",
            "format": "json",
            "prop": "imageinfo",
            "iiprop": "url",
            "formatversion": "2",
            "titles": title,
        }
        resp = self._request_with_retry(
            "POST", self.config.source_api_url(), data=params
        )
        try:
            return resp.json()
        except ValueError:
            raise FetchError("imageinfo returned non-JSON body")

    def raw_text(self, title: str) -> str:
        """A7/A8 — raw wikitext of a page on the source wiki.

        Fixes S16: the title is URL-encoded (PHP interpolated it raw, so
        ``#``/``?`` truncated or redirected the fetch).  Raises
        :class:`FetchError` on HTTP errors instead of returning ``'{}'`` —
        the route layer maps failures to the legacy error body when parity
        demands it.
        """
        url = f"https://{self.config.SOURCE_SITE}/wiki/{quote(title, safe='')}"
        resp = self._request_with_retry("GET", url, params={"action": "raw"})
        if resp.status_code != 200:
            raise FetchError(f"raw fetch of {title!r} returned HTTP {resp.status_code}")
        return resp.text

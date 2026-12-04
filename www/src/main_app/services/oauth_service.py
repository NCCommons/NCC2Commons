"""MediaWiki OAuth 1.0a service (port of login.php / callback.php client use).

Implements the three-legged flow against ``Special:OAuth`` with
``requests-oauthlib`` and verifies the ``identify`` JWT with PyJWT
(HS256, aud/iss/exp — mirrors ``mediawiki/oauthclient::identify()``;
rejects ``alg=none`` and unsigned tokens by construction).

MediaWiki quirks handled here (see
docs/php-to-flask-migration/03-authentication-oauth.md §3.4):

* ``format=json`` must be part of the **signed** params of
  ``initiate``/``token`` calls.
* Token endpoints answer with JSON ``{"key": …, "secret": …}`` **or**
  form-encoded bodies depending on the MediaWiki version — both are parsed.
* ``Special:OAuth/identify`` returns a bare JWT that this library decodes and
  validates; ``requests-oauthlib`` does not do that.
"""

from __future__ import annotations

import json
import logging
from urllib.parse import parse_qsl, urlencode

import jwt
import requests
from requests_oauthlib import OAuth1Session

log = logging.getLogger(__name__)


class OAuthError(RuntimeError):
    """Any failure in the OAuth 1.0a flow (network, protocol, JWT)."""


def _parse_token_response(resp: requests.Response) -> dict[str, str]:
    """Parse a MediaWiki token endpoint response (JSON or form-encoded)."""
    body = (resp.text or "").strip()
    token: dict[str, str] = {}
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type or body.startswith("{"):
        try:
            data = json.loads(body)
        except ValueError:
            data = {}
        if isinstance(data, dict):
            if data.get("error"):
                err = data["error"]
                info = err.get("info", err) if isinstance(err, dict) else err
                raise OAuthError(f"token endpoint error: {info}")
            if data.get("key") and data.get("secret"):
                token = {"oauth_token": data["key"], "oauth_token_secret": data["secret"]}
    if not token:
        token = dict(parse_qsl(body))
    if not token.get("oauth_token") or not token.get("oauth_token_secret"):
        raise OAuthError(f"unparsable token response: {body[:200]!r}")
    return token


class OAuthService:
    """OAuth 1.0a lifecycle against the target wiki (Commons)."""

    def __init__(
        self,
        consumer_key: str,
        consumer_secret: str,
        oauth_url: str,
        user_agent: str,
        timeout: tuple[int, int] = (10, 30),
        issuer: str = "https://meta.wikimedia.org",
    ) -> None:
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.oauth_url = oauth_url.rstrip("/")
        self.user_agent = user_agent
        self.timeout = timeout
        self.issuer = issuer

    # -- plumbing -----------------------------------------------------------

    def _session(
        self,
        resource_owner_key: str | None = None,
        resource_owner_secret: str | None = None,
        callback_uri: str | None = None,
    ) -> OAuth1Session:
        s = OAuth1Session(
            client_key=self.consumer_key,
            client_secret=self.consumer_secret,
            resource_owner_key=resource_owner_key,
            resource_owner_secret=resource_owner_secret,
            callback_uri=callback_uri,
            signature_type="auth_header",
        )
        s.headers["User-Agent"] = self.user_agent
        return s

    # -- leg 1: initiate ------------------------------------------------------

    def initiate(self, callback_url: str) -> tuple[str, dict[str, str]]:
        """Signed ``Special:OAuth/initiate`` call.

        Returns ``(authorize_url, request_token)`` where ``request_token`` is
        ``{"oauth_token": …, "oauth_token_secret": …}``.
        """
        s = self._session(callback_uri=callback_url)
        url = f"{self.oauth_url}/initiate"
        try:
            resp = s.get(url, params={"format": "json"}, timeout=self.timeout)
        except requests.RequestException as exc:
            raise OAuthError(f"initiate request failed: {exc}") from exc
        if resp.status_code != 200:
            raise OAuthError(f"initiate HTTP {resp.status_code}")
        token = _parse_token_response(resp)
        auth_url = f"{self.oauth_url}/authorize?" + urlencode(
            {
                "oauth_token": token["oauth_token"],
                "oauth_consumer_key": self.consumer_key,
            }
        )
        return auth_url, token

    # -- leg 2: token exchange -------------------------------------------------

    def complete(
        self, request_token: dict[str, str], verifier: str
    ) -> dict[str, str]:
        """Exchange request token + verifier for an access token."""
        s = self._session(
            resource_owner_key=request_token["oauth_token"],
            resource_owner_secret=request_token["oauth_token_secret"],
        )
        url = f"{self.oauth_url}/token"
        try:
            resp = s.get(
                url,
                params={"format": "json", "oauth_verifier": verifier},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise OAuthError(f"token exchange failed: {exc}") from exc
        if resp.status_code != 200:
            raise OAuthError(f"token exchange HTTP {resp.status_code}")
        return _parse_token_response(resp)

    # -- leg 3: identify (JWT) ----------------------------------------------------

    def identify(self, access_token: dict[str, str]) -> dict:
        """GET ``Special:OAuth/identify`` and verify the HS256 JWT.

        Validates signature (consumer secret), ``aud`` (consumer key),
        ``iss`` and ``exp``; rejects ``alg=none`` (PyJWT only accepts the
        explicitly listed algorithms).  Returns the identity payload with a
        normalized ``username`` key.
        """
        s = self._session(
            resource_owner_key=access_token["oauth_token"],
            resource_owner_secret=access_token["oauth_token_secret"],
        )
        url = f"{self.oauth_url}/identify"
        try:
            resp = s.get(url, timeout=self.timeout)
        except requests.RequestException as exc:
            raise OAuthError(f"identify request failed: {exc}") from exc
        if resp.status_code != 200:
            raise OAuthError(f"identify HTTP {resp.status_code}")
        try:
            payload = jwt.decode(
                resp.text.strip(),
                self.consumer_secret,
                algorithms=["HS256"],
                audience=self.consumer_key,
                issuer=self.issuer,
                options={"require": ["exp", "aud", "iss"]},
            )
        except jwt.PyJWTError as exc:
            raise OAuthError(f"identify JWT verification failed: {exc}") from exc
        if not payload.get("username"):
            payload["username"] = payload.get("sub", "")
        if not payload.get("username"):
            raise OAuthError("identify JWT carries no username/sub")
        return payload


def build_oauth_service(config) -> OAuthService:
    """Factory from a Config class (de-duplicates the 4× client
    construction the PHP app had — mapping doc §9.2)."""
    return OAuthService(
        consumer_key=config.CONSUMER_KEY,
        consumer_secret=config.CONSUMER_SECRET,
        oauth_url=config.oauth_url(),
        user_agent=config.USER_AGENT,
        timeout=config.API_TIMEOUT,
    )

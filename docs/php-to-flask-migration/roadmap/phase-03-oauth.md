# Phase 3 — Wikimedia OAuth Implementation

**Complexity:** High — **Depends on:** Phase 2

## Objectives
Reproduce the full OAuth 1.0a login (F8/F9/F10/F11) with `requests-oauthlib` + PyJWT, storing
tokens in the Flask server-side session instead of encrypted cookies.

## Scope / tasks
1. `services/oauth_service.py`:
   - `initiate(callback_url)` → signed call to
     `https://<target>/w/index.php?title=Special:OAuth/initiate` (`format=json` inside signed
     params), returns `(auth_url, request_token)`; request token + generated `state` → session.
   - `complete(request_token, verifier)` → access token via `Special:OAuth/token`.
   - `identify(access_token)` → GET `Special:OAuth/identify`, PyJWT HS256 decode with
     `aud=consumer_key`, issuer/expiry validation → `Ident(username, …)`.
   - Handle both JSON and form-encoded token responses (MediaWiki version drift).
2. `blueprints/auth/routes.py`:
   - `GET /auth/login` (+ transition alias `/ncc_to_c/auth.php?a=login`, incl. `test` param
     passthrough behavior) → 302 to authorize URL.
   - `GET /auth/callback` (alias `?a=callback`): verifier presence check (parity with
     callback.php:9-16), **state check (new, anti login-CSRF)**, token exchange, identify,
     session population, redirect to `/ncc_to_c/` (parity: `/$tool_folder/index.php`).
   - `GET|POST /auth/logout` (alias `?a=logout`): `session.clear()`, fixed redirect (fixes S8).
3. `utils/security.py`: `current_user()` / `login_required` reading session
   (replaces `user_infos.php` cookie logic; fixes S4/S10 identity source).
4. Template context processor exposing `username` (autoescaped) for the navbar.

## Verification highlights (do NOT assume library compatibility blindly)
- `requests-oauthlib`'s `fetch_request_token` must send `oauth_callback`; MediaWiki requires it to
  match the registered consumer callback **prefix** — keep the registered URL working via aliases
  (Q3/Q10).
- Signature base string must include query params (oauthlib does this; add a test against a known
  MediaWiki vector if obtainable, else mock + live check in phase 10).
- JWT: reject `alg=none`, wrong aud, expired.

## Deliverables
- Working login round-trip against **mocked** wiki in tests; manual live round-trip deferred to
  phase 10 but attempted early on a dev consumer registration if available.

## Testing requirements (see [12 §12.3 #3](../12-testing-strategy.md))
- Unit: initiate/complete/identify incl. negatives (bad verifier, bad JWT sig/aud/exp, error JSON
  from initiate).
- Integration: full client flow with `responses`; session contains tokens after callback; logout
  clears; callback without verifier → parity message/redirect.

## Risks
- **R:** oauthlib strictness (timestamp/nonce) or callback-prefix mismatch → login fails only
  against real Commons. *Mitigation:* early manual test with a scratch OAuth consumer registration
  on a test wiki (Q9) before phase 10.
- **R:** identify response format differences (JWT vs JSON error). *Mitigation:* handle
  `mwoauthdatastore-access-token-not-found` explicitly (oauth.php:465-470 shows the shape).

## Completion criteria
- [ ] Mocked flow green; [ ] live login tested at least once with a real consumer;
- [ ] tokens never appear in client-side storage or response bodies (S9 regression test).

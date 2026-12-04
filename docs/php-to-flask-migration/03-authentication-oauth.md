# 3. Authentication & OAuth Analysis

## 3.1 The active implementation (mediawiki/oauthclient, OAuth 1.0a)

The tool authenticates users against **Wikimedia Commons** (`target_domain` from the INI) using
MediaWiki's OAuth 1.0a extension via the official PHP client
[`mediawiki/oauthclient` 1.2.0](../../public_html/composer.lock). Flow, verified end-to-end:

### Step 1 — Initiation ([`auth/login.php`](../../public_html/auth/login.php))

```
GET ncc_to_c/auth.php?a=login            (or &test=1)
```

1. Builds `ClientConfig($oauthUrl)` where
   `$oauthUrl = 'https://<target_domain>/w/index.php?title=Special:OAuth'` (`config.php:31`) and
   `$apiUrl = 'https://<target_domain>/w/api.php'` (derived by regex, `config.php:33`).
2. `make_callback_url()` (login.php:16-25) builds the callback as
   `"$main_site/$tool_folder/auth.php?a=callback"` (+ `&test=…` when testing) — i.e.
   `https://ncc2commons.toolforge.org/ncc_to_c/auth.php?a=callback`. **[V]**
3. `$client->initiate()` performs the signed `Special:OAuth/initiate` call and returns
   `[authUrl, requestToken]`.
4. Request token is stored **server-side**: `$_SESSION['request_key'/'request_secret']`
   (login.php:36-38). Session cookie = PHP default (name `PHPSESSID`, no explicit
   secure/httponly/samesite hardening **[V]**).
5. `header("Location: $authUrl")` → user lands on Commons' authorize page. (An HTML link is also
   echoed before the redirect — harmless but it means output precedes headers relying on buffering.)

### Step 2 — Callback ([`auth/callback.php`](../../public_html/auth/callback.php))

```
GET ncc_to_c/auth.php?a=callback&oauth_verifier=…
```

1. Guards: without `oauth_verifier`, prints a "login" hint and `exit(1)` (callback.php:9-16).
2. Reconstructs the request token from the session and calls
   `$client->complete($requestToken, $_GET['oauth_verifier'])` → **access token** (line 33).
3. Stores the access token **in encrypted cookies, not the session** (lines 39-42):
   `add_to_cookie('access_key', …)`, `add_to_cookie('access_secret', …)`; the session-based
   storage is present but **commented out** (lines 38, 40).
4. `unset($_SESSION['request_key'], $_SESSION['request_secret'])` (line 45).
5. `$client->identify($accessToken)` (line 55) — JWT-based identity check — then
   `add_to_cookie('username', $ident->username)` (line 63). Note `$twoYears` computed at line 61 is
   unused here (the expiry lives inside `add_to_cookie`).
6. Redirects to `"/$tool_folder/index.php"` (+ `?test=…`). `$_GET['return_to']` is read (line 66)
   but **never used** — dead parameter. **[V]**

**Consequence [V]:** `auth/api.php` (which reads `$_SESSION['access_key']`) can never work in the
active flow — proof that api.php is legacy (see [§2 inventory F17](02-functional-inventory.md)).

### Step 3 — Token storage: Defuse-encrypted cookies

[`auth/helps.php`](../../public_html/auth/helps.php):

- `add_to_cookie($key,$value)`: `Crypto::encrypt($value, $cookie_key)` (Defuse
  `defuse/php-encryption` v2.4.0 — authenticated AES-256-CTR + HMAC-SHA256, a sound library),
  `setcookie($key, $value, now+2years, "/", $tool_domain, $secure, $secure)` where `$secure` is
  true except on localhost (helps.php:10, 24-25). **Secure and HttpOnly flags are both set in
  production.** No `SameSite` attribute is set (PHP ≥7.3 would be required; Toolforge manifest says
  php7.4 — possible but absent). **[V]**
- `get_from_cookie($key)`: `Crypto::decrypt(...)`, but on **any decryption exception it returns the
  raw cookie value** (helps.php:33-37). This fallback defeats the encryption: an attacker (or the
  user) can simply set a plaintext cookie and it will be accepted as the token/username. See
  [Security Audit F4](07-security-audit.md). **[V]**
- **Debug leak:** `echo "add_to_cookie: value: $value<br>";` (helps.php:17) prints the ciphertext
  into the callback response body. **[V]**
- The cookie encryption key comes from INI `cookie_key` via
  `Key::loadFromAsciiSafeString()` (`config.php:42-43`); [`generate-key.php`](../../generate-key.php)
  creates such a key into `secret-key.txt` (0600).

Cookies issued: `access_key`, `access_secret`, `username` — domain `$tool_domain`
(`*.toolforge.org`-scoped per INI), path `/`, 2-year lifetime.

### Step 4 — Per-request auth state ([`auth/user_infos.php`](../../public_html/auth/user_infos.php))

Included by `ncc_to_c/header.php` on **every UI page**:

- Production: session named `ncc2commonstoolforgeoauth` with hardened cookie params
  (`user_infos.php:7-10`) — but `session_start()` is only called on the **localhost** branch
  (line 17), so in production the session code is inert and **all state is cookie-borne**. **[V]**
- `$username = get_from_cookie('username')` with `+` → space fix (line 13-14) — the username was
  URL-encoded when stored.
- If `access_key`/`access_secret` cookies are missing/empty, the `username` cookie is expired and
  `$username` forced to `''` (lines 20-24) — a consistency check, not a cryptographic one.
- Defines `global_username` and `echo_login()` (unused by the active UI; header.php implements its
  own navbar logic). **[V]**

### Step 5 — Auth checks before API operations

**There is no server-side authorization gate on `a=upload`.** `auth/upload.php` decrypts the token
cookies and calls `$client->identify($accessToken)` (line 26) but **ignores the result** — it never
checks who the user is or whether identify succeeded; the effective check is that Commons rejects
the OAuth signature if the token is invalid. The UI-level "gate" is cosmetic: the submit button is
`disabled` when `$username == ''` (`index.php:28-29`) and the auto-start script is only emitted for
non-empty username (`up2.php:109`). Any client can still call `auth.php?a=upload` directly. **[V]**

### Step 6 — Logout ([`auth/logout.php`](../../public_html/auth/logout.php))

Destroys the (unused) session, expires the three cookies with `setcookie(..., time()-3600, "/",
$tool_domain, true, true)`, then redirects to `HTTP_REFERER` (fallback `/index.php`) — an
**open-redirect** pattern (audit F8). Cookies are only expired; tokens remain valid on the wiki
until revoked via `Special:OAuthManageMyGrants`. **[V]**

## 3.2 The legacy implementation (`public_html/oauth.php` — deleted in commit `3d2fffb`)

A near-verbatim copy of Wikimedia's "OAuth Hello World" example: hand-rolled `sign_request()`
(HMAC-SHA1, oauth.php:104-152), `initiate`/`token` exchange, `doApiQuery()`, `doEdit()` (posts to
the user's talk page), `doIdentify()` with **manual JWT HS256 verification** (lines 447-497),
`doTestSpecial()`. It selects INI file and wiki domain by `SERVER_NAME`
(mdwiki / ncc2commons / nccroptool, lines 9-20) and stores tokens in `$_SESSION` under session name
`OAuthHelloWorld`. Nonces are `md5(microtime().mt_rand())` (weak but acceptable-ish; not
cryptographically random). `display_errors` is **always on** (lines 2-4).

It shares **no code** with the active flow and is a strong candidate for retirement, but it is
reachable in production at `/oauth.php` — the `action=edit` path would post to the talk page of
whoever authorized through it. **[V]** Recommendation: do not migrate; delete after confirmation
([Open Question Q2](14-recommendations-and-open-questions.md)).

## 3.3 Security concerns in the current auth design (summary — details in [07](07-security-audit.md))

| Issue                                                                               | Where               | Severity |
| ----------------------------------------------------------------------------------- | ------------------- | -------- |
| Decryption fallback returns raw cookie (token/username forgery surface)             | helps.php:36        | High     |
| No CSRF protection on `a=upload` (GET, cookie-auth)                                 | upload.php / up2.js | High     |
| Ciphertext echoed into callback response                                            | helps.php:17        | Medium   |
| `$username` echoed unescaped into navbar (combined with fallback → stored self-XSS) | header.php:17       | Medium   |
| Open redirect via `HTTP_REFERER` on logout                                          | logout.php:12-14    | Medium   |
| No `SameSite` attribute on token cookies                                            | helps.php:18-26     | Medium   |
| Session cookie defaults not hardened for the login-phase session                    | login.php:36        | Low      |
| `identify()` result ignored server-side; UI-only auth gating                        | upload.php:26       | Medium   |
| Debug output enabled by user-controllable `?test`                                   | multiple            | Low      |

## 3.4 Python alternatives — evaluation

### Option A — `requests-oauthlib` (`OAuth1Session`) **[R — recommended]**

- Implements OAuth **1.0a** generically (HMAC-SHA1), which is exactly what MediaWiki's
  `Special:OAuth` (legacy consumer) speaks. The three-legged dance maps cleanly:
    - `fetch_request_token(initiate_url)` → `authorization_url(authorize_url, request_token)` →
      `fetch_access_token(token_url, verifier=…)`.
    - Authenticated API calls: `session.post(api_url, data=params, files=…)` — the same session signs
      both form params and files, matching `makeOAuthCall(..., $post=true, $params)`.
- **Caveats verified against MediaWiki OAuth behavior (must be handled manually):**
    1. MediaWiki's `initiate`/`token` endpoints want `format=json` **inside the signed query** and
       return JSON (`{"key":…,"secret":…}`) or form-encoded depending on version — parse both.
    2. `Special:OAuth/identify` returns a **JWT (HS256)** that must be decoded and its payload checked
       (`aud` == consumer key, `iss`, `exp`). `requests-oauthlib` does **not** do this; use
       `PyJWT` with `algorithms=["HS256"]`, key = consumer secret (mirrors oauth.php:470-478 and
       what oauthclient's `identify()` does).
    3. `oauth_callback` must be passed at `fetch_request_token` time and match the registered
       callback prefix.
    4. RSA consumers (OAuth 1.0a with RSA keys) are **not** supported by `requests-oauthlib`'s
       HMAC path; the tool's INI stores `consumerSecret` ⇒ HMAC-SHA1 consumer ⇒ fine. Confirm the
       registered consumer type ([Open Question Q3](14-recommendations-and-open-questions.md)).
- Note: Wikimedia now also offers **OAuth 2.0** for registered apps. Migrating to OAuth2 would be
  simpler long-term, but it requires a _new_ consumer registration and changes user consent; it is
  therefore out of scope for a behavior-preserving migration — list as a follow-up option. **[R]**

### Option B — `mwclient`

`mwclient.Site('commons.wikimedia.org', tokens={...})` supports OAuth1 (it wraps
`requests-oauthlib` internally) and provides `site.upload(fileobj=…, url=…, text=…, comment=…)`,
`site.get_token('csrf')`, and `site.userinfo`. This would remove most hand-written API code.
Downsides: less control over multipart upload semantics and error-shape parity with the current
JSON passthrough the frontend expects; extra dependency surface. Acceptable alternative; decide in
Phase 4. **[R]**

### Option C — `requests` alone

Manual OAuth1 signature base-string construction (like `oauth.php` does). No benefit; error-prone.
**Rejected.** **[R]**

### Session/token storage in Flask **[R]**

Replace encrypted cookies with **Flask's signed server-side session** or a session backend:

- Preferred: Flask `session` (itsdangerous-signed, HttpOnly, Secure, SameSite=Lax) holding
  `access_key`/`access_secret`/`username`, **if** a 2-year remember-me is not required.
- If the 2-year persistence must be preserved ([Open Question Q5](14-recommendations-and-open-questions.md)):
  Flask-Session with filesystem/redis backend (Toolforge: filesystem under `~/service-logs` or
  tool's data dir; Redis is **not** generally available on Toolforge k8s), or keep a
  Defuse-equivalent encrypted cookie using `cryptography.fernet` (Fernet ≈ Defuse's
  encrypt-then-MAC design) with the key from the same INI/env secret. If the cookie route is
  taken, additionally **bind the token to the client** (store a hash of IP/User-Agent alongside
  and re-check on use) and shorten the lifetime — a 2-year client-held access token widens the
  theft/abuse window considerably compared to server-side sessions.
- CSRF: add a per-session token (Flask-WTF `CSRFProtect`) on the upload endpoint and switch it to
  POST — the one intentional behavior change recommended for security parity
  (see audit F2 mitigation).

### OAuth state/nonce handling

`requests-oauthlib` generates cryptographically strong nonces; add `oauth_verifier` presence check
and (recommended) a `state` parameter echoed through the callback to prevent login-CSRF — the PHP
app has none.

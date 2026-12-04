# 7. Security Audit (existing PHP implementation)

Scope: all files in the repository. No live penetration testing was performed; findings are from
static analysis of the source. No credentials or secret values are reproduced here.

Severity scale: **Critical / High / Medium / Low / Info**. "Mitigation (Flask)" = what the Python
implementation must do — these fixes are requirements for
[roadmap phase 9](roadmap/phase-09-testing-hardening.md).

## 7.1 Findings summary

| ID | Severity | Title | Location |
|----|----------|-------|----------|
| S1 | **High** | SSRF — unvalidated `url` downloaded server-side | `auth/upload.php` `downloadFile()` / line 60 |
| S2 | **High** | CSRF — state-changing upload performed via cookie-authenticated GET, no anti-CSRF token | `auth/load.php`, `auth/upload.php`, `js/up2.js` |
| S3 | **High** | TLS certificate verification disabled on file downloads | `auth/upload.php:47`, `auth/api.php:71` |
| S4 | **High** | Cookie decryption fallback accepts plaintext cookies → username/token spoofing | `auth/helps.php:33-37` (`get_from_cookie`) |
| S5 | Medium | Reflected XSS via unescaped `title` (and `files` in legacy page) | `ncc_to_c/up2.php:80`, `ncc_to_c/up.php:24-26` |
| S6 | Medium | Unescaped cookie-derived `$username` injected into every page | `ncc_to_c/header.php:17` (+ `helps/header_nav.php` username span) |
| S7 | Medium | Temp downloads stored in web-served directory `public_html/files/` | `auth/upload.php:40-42` |
| S8 | Medium | Open redirect on logout via `HTTP_REFERER` | `auth/logout.php:11-14` |
| S9 | Medium | Encrypted cookie ciphertext echoed into HTML responses | `auth/helps.php:17` |
| S10 | Medium | No server-side authorization on upload; `identify()` result ignored; UI-only gating | `auth/upload.php:26`, `index.php:28-29`, `up2.php:109` |
| S11 | Medium | Temp-file cleanup skipped on all error paths → data remnant + disk exhaustion | `auth/upload.php:110-125` |
| S12 | Low | User-triggerable verbose error display (`?test`) — **partially fixed**: `load.php` block commented out in commit `f9e0cfc`; still present in other files | `index.php:5-9`, `up2.php:5-9`, `auth.php:3-7`, ~~`load.php:3-7`~~ |
| S13 | Low | Deprecated `FILTER_SANITIZE_STRING` used as if it were validation | `upload.php:62-63`, `api.php:89-90,133`, `apis/*.php` |
| S14 | Low | Whole-file in-memory download; no size/count/rate limits → DoS via large files or loops | `auth/upload.php:50-53`, `js` loop is client-side only |
| S15 | Low | Exception object serialized to client | `apis/get_img_info.php:70` |
| S16 | Low | Unencoded user input interpolated into outbound URLs (path/query injection on fixed host) | `apis/get_text.php:47`, `text.php:5` |
| S17 | Low | **RESOLVED** — legacy `oauth.php` deleted from the repo (commit `3d2fffb`); ensure it is also removed from the deployed `public_html/` on Toolforge | ~~`public_html/oauth.php:2-4,178`~~ |
| S18 | Low | Login-phase PHP session cookie uses default flags (no Secure/HttpOnly/SameSite set explicitly) | `auth/login.php:36-38` |
| S19 | Info | Dead dispatcher actions cause 500s (`a=edit`, `a=userinfo`) — **partially fixed** in `f9e0cfc` (`edit`/`api` removed from whitelist; `userinfo` still listed but has no file) | `auth/load.php:15` (current) |
| S20 | Info | Positives: action whitelist prevents LFI; Defuse authenticated encryption is sound; prod cookies are Secure+HttpOnly; secrets outside web root & git-ignored; official OAuth client library; UA policy respected | — |

No **Critical** findings: the tool holds no write access beyond what each user individually grants
via OAuth, and no remote-code-execution or SQL-injection surface exists (no DB, no `eval`, no
unserialization of user data).

## 7.2 Detailed findings

### S1 — SSRF via `url` parameter (High)
- **Where:** `auth/upload.php:60` (`$url = $_REQUEST['url']`), consumed by `downloadFile()`
  (lines 34-57) with `CURLOPT_FOLLOWLOCATION` enabled; same pattern in legacy `auth/api.php:63-79`.
- **Explanation:** any unauthenticated client can issue
  `GET /ncc_to_c/auth.php?a=upload&url=<anything>&filename=x` and the Toolforge pod will fetch an
  arbitrary URL (http/https, any host, following redirects) and write the body to
  `public_html/files/`. The subsequent Commons upload fails without a valid token cookie, but the
  **fetch itself already happened**.
- **Impact:** probing of internal services/ports reachable from Toolforge (e.g. tool-internal
  endpoints, `tools-db`, localhost services), exfiltration-by-timing, storage abuse. Toolforge
  network policy limits some targets, but this is still a textbook SSRF.
- **Mitigation (Flask):** allowlist the source — parse the URL and require
  `scheme == "https"` and `host == "nccommons.org"` (or resolve the image URL server-side from
  the file name via the imageinfo API instead of trusting the client at all — **[R preferred]**:
  the client should send only the filename; the server already knows how to resolve it). Disable
  cross-host redirects (`allow_redirects=False` + manual re-validation).

### S2 — CSRF on the upload endpoint (High)
- **Where:** `auth.php?a=upload` is a **GET** authenticated solely by cookies
  (`access_key`/`access_secret`), no CSRF token, no SameSite attribute on the cookies
  (`helps.php:18-26`).
- **Impact:** a malicious page can make a logged-in user's browser issue
  `GET …/auth.php?a=upload&by=file&filename=Evil.jpg&comment=x&url=https://nccommons.org/...`
  (or with S1, any URL) and publish content **to Wikimedia Commons under the victim's account**
  without their knowledge. Reputational and account-level damage (Commons blocks for abuse).
- **Mitigation (Flask):** upload endpoint must be POST + per-session CSRF token
  (Flask-WTF `CSRFProtect`); session cookie `SameSite=Lax`; validate a `state`/origin header.
  Small JS change required (`up2.js:upload_api`).

### S3 — TLS verification disabled (High)
- **Where:** `CURLOPT_SSL_VERIFYPEER, false` in `downloadFile()` (`upload.php:47`, `api.php:71`).
- **Impact:** a network MITM can substitute the downloaded bytes; the altered image is then
  published to Commons under a real user's OAuth identity. (Note: `header.php:get_host()` does
  verify TLS properly — the disable is inconsistent, likely cargo-culted.)
- **Mitigation (Flask):** never disable verification; use `requests` defaults + certifi.

### S4 — Cookie decryption fallback (High)
- **Where:** `auth/helps.php:33-37`:
  ```php
  try { return Crypto::decrypt($_COOKIE[$key], $cookie_key); }
  catch (Exception $e) { return $_COOKIE[$key]; }
  ```
- **Impact:** any client-set plaintext cookie is accepted. `username` can be forged → UI shows
  attacker-chosen name (phishing/social engineering, plus S6 XSS), and the login gate
  (`$username != ''`) is bypassed. Forged `access_key/secret` won't produce valid OAuth
  signatures, so Commons-side actions still require a real token — impact is therefore
  spoofing/gate-bypass rather than account takeover.
- **Mitigation (Flask):** store identity/tokens in the **signed server-side session** (or
  strictly-validated Fernet cookie); on any decryption failure → treat as logged out. Never fall
  back to raw input.

### S5 — Reflected XSS via `title` / `files` (Medium)
- **Where:** `ncc_to_c/up2.php:80` prints `$title` raw into an `<a>` and its `href`;
  `ncc_to_c/up.php:26` prints `$files` raw into a `<textarea>` and `$title` raw.
  (`index.php` is safe: `htmlentities` at line 24.)
- **Impact:** `POST/GET` a crafted title → script execution in the tool's origin, able to read
  pages, replay upload GETs (compounds S2), or deface.
- **Mitigation (Flask):** Jinja2 autoescaping covers this automatically; also validate titles
  server-side against MediaWiki title rules.

### S6 — Unescaped `$username` from cookie (Medium)
- **Where:** `header.php:16-19` `<span id='myusername'>$username</span>` and
  `header.php:117` `<span id="user_name">$username</span>` — value from
  `get_from_cookie('username')`, which thanks to S4 can be attacker-provided plaintext.
  (`user_infos.php:echo_login()` does escape, but the active templates don't use it.)
- **Impact:** self-XSS mostly (attacker sets own cookie), but combinable with CSRF/lure links;
  breaks the trust boundary between cookie data and HTML.
- **Mitigation (Flask):** Jinja2 autoescape + username taken from verified `identify()` payload
  stored in the server-side session, never from a client-writable plaintext fallback.

### S7 — Temp files inside the web root (Medium)
- **Where:** `upload.php:40-42` `tempnam(__DIR__.'/../files', …)` → `public_html/files/`;
  the legacy `by=url` branch even *serves* these files to Commons via
  `$main_site/$tool_folder/files/<name>` (line 95-97).
- **Impact:** downloaded content (potentially sensitive or attacker-chosen via S1) is publicly
  fetchable while present; names come from `tempnam` (unpredictable but not a security boundary);
  combined with S11 files persist indefinitely.
- **Mitigation (Flask):** temp dir outside the served tree (`tempfile` under `$HOME/tmp` or
  Toolforge scratch space), delete in `finally`; drop the self-hosted `by=url` trick.

### S8 — Open redirect on logout (Medium)
- **Where:** `auth/logout.php:11-14` redirects to `$_SERVER['HTTP_REFERER']` if present.
- **Impact:** classic phishing pivot ("logout → arrive at attacker site that looks like the
  login page"). Referer is attacker-influenceable (e.g. via an embedded image link chain).
- **Mitigation (Flask):** redirect only to a fixed internal route (`url_for('main.index')`).

### S9 — Ciphertext echoed into responses (Medium)
- **Where:** `helps.php:17` `echo "add_to_cookie: value: $value<br>";` — executed on every
  `add_to_cookie` call (callback page).
- **Impact:** encrypted token material embedded in HTML (browser history, proxies, logs). Defuse
  ciphertext is not directly usable without the key, so severity is Medium, but it also plainly
  leaks that cookies exist and normalizes debug output in production.
- **Mitigation (Flask):** no token material in responses; log-free cookie handling.

### S10 — No real server-side authorization (Medium)
- **Where:** `upload.php` performs `identify()` (line 26) but never inspects it; nothing checks
  the user is logged in before downloading/attempting upload; UI gating is client-side only.
- **Impact:** the endpoint is usable as an unauthenticated fetcher (S1) and as a CSRF sink (S2);
  with stolen token cookies, a full upload gadget.
- **Mitigation (Flask):** `@login_required`-style decorator; verify session holds tokens; call
  `identify` once at login and store the verified username; reject upload without it.

### S11 — Temp file & job log cleanup (Medium)
- **Where:** `unlink($tmp_file)` only on the success path (`upload.php:125`); every `exit` before
  it (lines 84, 114, 122) leaks the file; `jobs/*.json` (log.php) is never pruned; `api.php:124`
  may `unlink` an undefined variable (PHP notice, file leak in the `by=url` branch).
- **Impact:** disk exhaustion on Toolforge (persistent home has quotas), stale user content.
- **Mitigation (Flask):** `with tempfile.TemporaryDirectory()` per request; a small retention job
  or immediate delete for job logs.

### S12–S18 — Low findings (condensed)
- **S12:** `?test` (any value, user-controlled) flips `display_errors=1` + `E_ALL` in production
  (`index.php:5-9`, `up2.php:5-9`, `auth.php:3-7`, `load.php:3-7`, `apis/*.php`): stack traces and
  paths disclosed on demand. *Fix:* Flask `PROPAGATE_EXCEPTIONS=False`, generic error pages, logs
  server-side only.
- **S13:** `FILTER_SANITIZE_STRING` (deprecated PHP 8.1) gives a false sense of validation;
  filenames are otherwise unchecked (length, control chars, `../` — note `../` in `filename` does
  not reach a local path here, it goes to the Commons API, which rejects bad titles). *Fix:*
  explicit allowlist regex + length cap.
- **S14:** `CURLOPT_RETURNTRANSFER` buffers whole files in memory; no `upload_max_filesize`-style
  guard in code; nothing limits how many files a page can trigger (client-side loop). *Fix:*
  streamed downloads with a byte cap, per-session concurrency/rate limit.
- **S15:** `json_encode(["Exception"=>$e])` in `get_img_info.php:70` — serializes an exception
  object (may include stack/context in some configs). *Fix:* structured error JSON with an id,
  details to logs.
- **S16:** `$title` interpolated into `https://nccommons.org/wiki/$title?action=raw`
  (`get_text.php:47`, `text.php:5`) without `urlencode` — `#`/`?`/path segments alter the fetched
  resource on that fixed host; low impact but breaks correctness and could fetch unintended pages.
  *Fix:* `urllib.parse.quote`.
- **S17:** ~~legacy `oauth.php` is live~~ **RESOLVED**: file deleted (commit `3d2fffb`). Verify the
  deployed copy under `~/www/oauth.php` on Toolforge is removed too — repo deletion does not
  delete server files.
- **S18:** the login-phase session (`session_start()` in `login.php:36`) uses PHP defaults;
  `session.cookie_secure/httponly/samesite` are not configured (the hardened
  `session_set_cookie_params` call exists only in `user_infos.php:7-10`, which in production never
  runs a session at all). The request token stored there is short-lived and single-use, limiting
  impact. *Fix:* Flask session cookie config `SESSION_COOKIE_SECURE/HTTPONLY/SAMESITE`.

### S19/S20 — Informational
- Dispatcher whitelist (`load.php:15`, post-`f9e0cfc`) is good practice and **does** prevent LFI;
  it originally
  referenced removed files (`edit`, `userinfo`) → uncaught fatals (`?a=edit`). Commit `f9e0cfc`
  trimmed the whitelist to `login, logout, callback, index, userinfo, upload, user_infos`
  (`edit`/`api` gone; `userinfo` remains without a backing file).
- Positives worth preserving: secrets live outside the web root
  (`/data/project/ncc2commons/confs/…`) and `confs/*.ini` is git-ignored; `generate-key.php`
  refuses to overwrite and chmods 0600; production cookies are Secure+HttpOnly; the official
  MediaWiki OAuth client and Defuse crypto (both reputable, current versions in `composer.lock`);
  outbound calls carry a policy-compliant User-Agent.

## 7.3 Items explicitly checked — no finding

- **Path traversal:** no user input reaches a local file path (`tempnam` prefix fixed; job file
  names are `uniqid()`); `filename` goes only to the remote API. ✔
- **SQL injection / deserialization:** no database, no `unserialize`, no `eval`. ✔
- **Auth bypass to Commons writes:** impossible without a valid OAuth token; forged cookies fail
  HMAC signing at the API. ✔ (gate-bypass concerns are covered by S4/S10)
- **Composer supply chain:** locked versions `mediawiki/oauthclient 1.2.0`,
  `defuse/php-encryption v2.4.0` — no known-vulnerable pins identified from the lock file alone;
  full audit requires `composer audit` on the server (not run here). ✔/n-a
- **Secrets in repo:** none committed (`.gitignore` covers `*.ini`; example file has empty
  values). ✔

## 7.4 Required security fixes carried into the migration

Mandatory before production cutover (mapping to roadmap phase 9):
S1 (URL allowlist / server-side resolution), S2 (POST + CSRF), S3 (TLS verify on), S4 (no plaintext
fallback), S5/S6 (Jinja2 autoescape + verified username), S7 (temp dir outside web root),
S8 (fixed logout redirect), S9 (no token material in output), S10 (`login_required` on upload),
S11 (deterministic cleanup). The Low items are addressed by standard Flask configuration
(S12, S14, S18) or trivial code hygiene (S13, S15, S16).

# 8. Proposed Flask Architecture

Design goals **[R]**: (1) preserve every active user-facing behavior listed in
[02-functional-inventory.md](02-functional-inventory.md); (2) fix the High/Medium security findings
from [07-security-audit.md](07-security-audit.md); (3) keep the app small — **no database exists, so
no repository layer, ORM, or migrations are introduced** (the structure proposed in the task brief
is deliberately trimmed to avoid overengineering); (4) run natively on Toolforge's Python
webservice.

## 8.1 Project layout

```
ncc2commons/                      # repo root (replaces public_html layout)
├── app/
│   ├── __init__.py               # create_app() application factory
│   ├── config.py                 # Config classes: reads env + INI (confs/OAuthConfig.ini)
│   ├── extensions.py             # session/csrf/logging singletons (CSRFProtect, etc.)
│   ├── blueprints/
│   │   ├── main/                 # pages: /, /ncc_to_c/, /ncc_to_c/up2
│   │   │   ├── routes.py
│   │   │   └── templates/        # index.html, up2.html, _header.html, _navbar.html
│   │   ├── auth/                 # OAuth: /auth/login /auth/callback /auth/logout
│   │   │   └── routes.py
│   │   └── api/                  # JSON: /api/get_text /api/get_img_info /api/upload
│   │       └── routes.py
│   ├── services/
│   │   ├── oauth_service.py      # OAuth1Session lifecycle + identify (JWT)
│   │   ├── mediawiki_service.py  # signed API calls, CSRF token, upload, query proxies
│   │   ├── download_service.py   # validated, streamed remote-file download
│   │   ├── filetext_service.py   # port of ncc_to_c/text.php make_file_text()
│   │   └── joblog_service.py     # port of log.php log_files_to_json()
│   ├── utils/
│   │   ├── security.py           # login_required decorator, title validation, url allowlist
│   │   └── cdn.py                # port of header.php get_host() health check
│   └── static/                   # js/ (ported), css/ (helps/styles.css, color-modes.js)
├── tests/                        # see 12-testing-strategy.md
├── confs/OAuthConfig.ini.example # updated schema (documented)
├── wsgi.py                       # `from app import create_app; application = create_app()`
├── requirements.txt
├── service.manifest              # regenerated for python webservice
└── README.md
```

Deviations from the brief's suggested tree, justified:
- **No `repositories/`** — no persistent data model exists.
- **No separate `upload/` blueprint** — upload is one JSON endpoint; it lives in `api/` with the
  logic in `services/`. Splitting further would fragment a 2,400-line app.
- `download_service.py` and `filetext_service.py` replace the brief's `file_service.py` /
  `upload_service.py` split because that mirrors the actual PHP responsibilities
  (`downloadFile()` vs `make_file_text()` vs the `action=upload` call, which belongs to
  `mediawiki_service`).

## 8.2 Module responsibilities & PHP lineage

| Module | Replaces (PHP) | Responsibilities | Key dependencies |
|---|---|---|---|
| `app/__init__.py` `create_app()` | implicit per-script bootstrap (`load.php`, `config.php` includes) | Factory: load config, init extensions, register blueprints, error handlers, logging, CSP/session cookie policy | Flask |
| `app/config.py` | `auth/config.php` (INI parsing, URL derivation) | `Config.from_ini(path)` — consumer key/secret, source/target domains, main_site, tool paths, cookie/Fernet key, user agent; `DevConfig`/`ProdConfig`/`TestConfig` subclasses; env override via `python-dotenv` locally | configparser, python-dotenv |
| `blueprints/main` | `index.php`, `ncc_to_c/index.php`, `ncc_to_c/up2.php`, `ncc_to_c/header.php`, `helps/header_nav.php`, `helps/darkmode.php` | Render form page & progress table with identical DOM ids; job logging hook; keep legacy alias routes (`/ncc_to_c/index.php`, `/ncc_to_c/up2.php`) during transition | Jinja2 templates, `joblog_service`, `utils/cdn` |
| `blueprints/auth` | `auth/load.php` dispatch for `login/callback/logout`, `auth/login.php`, `auth/callback.php`, `auth/logout.php`, `auth/user_infos.php` | OAuth initiation (with `state`), callback (verifier + state check, `identify()` → verified username into server-side session), logout (fixed redirect, session clear) | `oauth_service` |
| `blueprints/api` | `ncc_to_c/apis/get_text.php`, `ncc_to_c/apis/get_img_info.php`, `auth/upload.php` | `GET /api/get_text`, `GET /api/get_img_info` (public proxies, same JSON/text shapes), `POST /api/upload` (CSRF + login required; orchestrates download → text → upload) | `mediawiki_service`, `download_service`, `filetext_service` |
| `services/oauth_service.py` | oauthclient usage in `login.php/callback.php`, `identify()` calls | `initiate(callback_url) -> (auth_url, request_token)`; `complete(request_token, verifier) -> access_token`; `identify(access_token) -> Ident(username, …)` with PyJWT HS256 verification (aud/iss/exp) | requests-oauthlib, PyJWT |
| `services/mediawiki_service.py` | `Client::makeOAuthCall` wrappers in `upload.php`/`api.php`, proxies in `apis/*.php` | `MediaWikiService(access_token)`: `csrf_token()`, `upload(filename, text, comment, fileobj=None, url=None)`, `imageinfo(title)`, `raw_text(title)`; timeouts, bounded retries, structured errors, JSON passthrough shapes preserved | requests(-oauthlib) |
| `services/download_service.py` | `downloadFile()` in `upload.php`/`api.php` | `download(url) -> temp path`: https + host allowlist (`nccommons.org`), redirect re-validation, streamed to `tempfile` **outside web root**, max-bytes cap, magic-byte/extension check | requests, tempfile |
| `services/filetext_service.py` | `ncc_to_c/text.php` | `make_file_text(filename)`: exact port of the 6 transformations (source-link injection, PD-medical, category strip/append) — frozen by golden tests | `mediawiki_service.raw_text` |
| `services/joblog_service.py` | `ncc_to_c/log.php` | `log_files_to_json(title, files)` → JSON file under a data dir (not web-served), with size cap/retention policy | — |
| `utils/security.py` | scattered ad-hoc checks | `login_required` (session token presence + verified username), `validate_filename()` (MediaWiki title rules), `validate_url()` allowlist | — |
| `utils/cdn.py` | `header.php:get_host()` | Cached CDN base-URL health check (WMF tools-static → cdnjs fallback), cached per-process with TTL instead of per-request static | requests |
| `wsgi.py` | lighttpd+php handler | `application = create_app()` for Toolforge's uwsgi/python webservice | — |
| `static/js/*` | `ncc_to_c/js/*` | `ncc.js`, `info.js`, `auto_comp.js` unchanged (endpoint aliases); `up2.js` modified only for POST+CSRF and dead-code removal | jQuery (CDN) |

## 8.3 Architecture components — adopt / reject

| Component | Decision | Why |
|---|---|---|
| **Application factory** | Adopt | Standard, enables `TestConfig` for pytest; the PHP app re-bootstrapped per include — factory centralizes it |
| **Blueprints (main/auth/api)** | Adopt | Mirrors the existing PHP folder split (`ncc_to_c/`, `auth/`, `apis/`) 1:1, easing the mapping review |
| **Config classes + env** | Adopt | INI file kept as source of truth on Toolforge (`INIFILE` env, same as today) with env-var overrides; `python-dotenv` for local dev |
| **Service layer** | Adopt (thin) | Four genuinely distinct responsibilities already exist in PHP; services make them unit-testable without HTTP |
| **Repository layer / DB** | **Reject** | Nothing persistent beyond append-only job logs; files suffice. Adding SQLAlchemy would be pure overengineering |
| **Flask server-side session** | Adopt | Replaces Defuse cookies; tokens never client-side (fixes S4/S9). Signed cookie session (`SECRET_KEY` from INI/env) is enough — data is tiny (<4 KB). If 2-year remember-me is a hard requirement (Open Question Q5), add Flask-Session with filesystem backend instead |
| **Flask-Login** | **Reject** | Auth state is "does the session hold an access token + verified username" — a 10-line decorator; Flask-Login adds a user-loader abstraction with no user store behind it |
| **Flask-WTF (CSRFProtect only)** | Adopt | Fixes S2. Full WTForms not needed (forms are trivial and JS-driven) |
| **Celery/RQ background queue** | **Reject (for now)** | The current UX is a client-driven sequential loop; parity doesn't need a queue. If server-side batch upload is later desired (the `jobs/` hint), revisit — Toolforge supports `toolforge-jobs` for such workers |
| **HTTP client management** | One shared `requests.Session` per app (plain calls) + per-request `OAuth1Session` (token-bound); explicit timeouts everywhere (5 s proxies / 30-120 s uploads) | PHP created a curl handle per call |
| **Error handling** | Central `@app.errorhandler` for HTTP + domain exceptions; JSON endpoints return stable `{"error": ...}` shapes matching what `up2.js` parses; user-facing pages render a generic error template; details to logs only (fixes S12/S15) | PHP mixed `exit`, echo-JSON and fatals |
| **Logging** | stdlib `logging` via `app.logger`, JSON-ish lines to stderr (Toolforge captures to `~/uwsgi-web.log` / service logs); log per-upload outcome with username+filename (audit trail the PHP app lacks) | |

## 8.4 Route table (target contract)

| Flask route | Method | Auth | Replaces | Response shape (must match JS) |
|---|---|---|---|---|
| `/` | GET | – | `public_html/index.php` | 302 → `/ncc_to_c/` |
| `/ncc_to_c/` (alias `/ncc_to_c/index.php`) | GET | – (gate cosmetic as today) | `ncc_to_c/index.php` | HTML |
| `/ncc_to_c/up2` (alias `up2.php`) | POST | – | `ncc_to_c/up2.php` | HTML table + inline start script when logged in |
| `/api/get_text` (alias `/ncc_to_c/apis/get_text.php`) | GET `title` | – | `apis/get_text.php` | raw wikitext body |
| `/api/get_img_info` (alias `/ncc_to_c/apis/get_img_info.php`) | GET `title` | – | `apis/get_img_info.php` | nccommons API JSON passthrough |
| `/auth/login` (alias `/ncc_to_c/auth.php?a=login`) | GET | – | `auth/login.php` | 302 → Commons authorize |
| `/auth/callback` (alias `?a=callback`) | GET | – | `auth/callback.php` | 302 → `/ncc_to_c/` (session set) |
| `/auth/logout` (alias `?a=logout`) | GET/POST | – | `auth/logout.php` | 302 → `/ncc_to_c/` (fixed) |
| `/api/upload` (**POST only**; transition alias GET `?a=upload`) | POST | **session tokens + CSRF** | `auth/upload.php` | Commons JSON passthrough `{"upload":…}` / `{"error":…}` |
| `/healthz` | GET | – | (new, Toolforge-friendly) | `200 ok` |

Aliases marked *alias* exist so the **current JS works unmodified during transition**; they are
removed in phase 11 once templates ship the new URLs. The `auth.php?a=…` dispatcher is replaced by
real routes (whitelist logic becomes the URL map — S19 disappears).

## 8.5 Request flow in the target design

```mermaid
sequenceDiagram
    participant B as Browser (same JS)
    participant F as Flask (uwsgi on Toolforge)
    participant N as nccommons.org
    participant C as commons.wikimedia.org

    B->>F: GET /auth/login
    F->>C: OAuth1 initiate (signed)
    F->>F: request token + state → session
    F-->>B: 302 authorize URL
    B->>F: GET /auth/callback?oauth_verifier&state
    F->>C: token exchange + identify (JWT verified)
    F->>F: access token + username → server-side session
    F-->>B: 302 /ncc_to_c/
    B->>F: POST /ncc_to_c/up2 (title, files)
    F->>F: joblog_service.log_files_to_json()
    F-->>B: table HTML
    B->>F: GET /api/get_img_info?title=… (loop)
    F->>N: query imageinfo (allowlisted host)
    F-->>B: JSON passthrough
    B->>F: POST /api/upload {filename, comment} + CSRF header (loop)
    F->>F: login_required (session token)
    F->>N: resolve image URL server-side + raw description text
    F->>F: filetext_service.make_file_text()
    F->>N: streamed download → tempdir (TLS verified, size cap)
    F->>C: csrf token, then action=upload multipart (OAuth1-signed)
    F->>F: finally: delete tempdir
    F-->>B: Commons JSON passthrough
```

Note the deliberate improvement: the **client no longer sends `url`** — the server resolves it
from the filename via the same imageinfo call the browser already made (kills S1 while preserving
behavior). If strict wire-parity is demanded in phase 7, accept `url` but validate it against the
allowlist.

## 8.6 Configuration model (`app/config.py`)

```
class Config:                      # values ← INI (INIFILE env) with ENV overrides
    INIFILE            → NCC_INIFILE / INIFILE env
    CONSUMER_KEY       ← ini consumerKey
    CONSUMER_SECRET    ← ini consumerSecret
    SECRET_KEY         ← ini session_key  (NEW; replaces cookie_key role)
    TARGET_DOMAIN      ← ini target_domain      # commons.wikimedia.org
    SOURCE_SITE        ← ini source_site        # nccommons.org
    MAIN_SITE          ← ini main_site
    USER_AGENT         ← ini gUserAgent
    MAX_DOWNLOAD_BYTES (new, default 100MB)
    SESSION_COOKIE_SECURE/HTTPONLY/SAMESITE = True/True/"Lax"
class DevConfig(Config):  localhost relaxations mirroring the PHP localhost branches
class TestConfig(Config): in-memory, no network (responses mocked)
class ProdConfig(Config): Toolforge paths, DEBUG=False
```

The INI stays the secret store on Toolforge (`~/confs/`, outside the served tree — same practice
as today). `cookie_key` (Defuse ASCII key) is **not** reusable as a Flask `SECRET_KEY`; generate a
new secret at migration time (documented in phase 2/10).

# 8. Proposed Flask Architecture

Design goals **[R]**: (1) preserve every active user-facing behavior listed in
[02-functional-inventory.md](02-functional-inventory.md); (2) fix the High/Medium security findings
from [07-security-audit.md](07-security-audit.md); (3) keep the first migration lean — **the
initial phases introduce no ORM/database**; the reserved `database/` package (DB-backed token
storage) is explicitly a **next-plan** item delivered after the PHP retirement
([15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md));
(4) run natively on Toolforge's Python webservice.

## 8.1 Project layout

Adopted layout (maintainer-proposed, 2026-12). `www/` maps to `~/www/python/` on Toolforge.
**The `database/` package is reserved for the NEXT PLAN (DB-backed token storage) and is explicitly
out of scope for migration phases 1-11** — see
[15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md).

```
www/                                   # == ~/www/python on Toolforge
├── src/
│   ├── main_app/
│   │   ├── __init__.py                # create_app() application factory
│   │   ├── blueprints/
│   │   │   ├── __init__.py
│   │   │   ├── blueprints_factory.py  # registers main/auth/api blueprints on the app
│   │   │   ├── main/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── routes.py          # /, /ncc_to_c/, /ncc_to_c/up2 (+ .php aliases)
│   │   │   │   └── templates/
│   │   │   │       ├── index.html
│   │   │   │       ├── up2.html
│   │   │   │       ├── _header.html
│   │   │   │       └── _navbar.html
│   │   │   ├── auth/
│   │   │   │   ├── __init__.py
│   │   │   │   └── routes.py          # /auth/login /auth/callback /auth/logout (+ aliases)
│   │   │   └── api/
│   │   │       ├── __init__.py
│   │   │       └── routes.py          # /api/get_text /api/get_img_info /api/upload /healthz
│   │   ├── database/                  # ── NEXT PLAN (phase 12) — NOT in the first migration ──
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py            # Model base + TimestampMixin
│   │   │   │   └── users.py           # UserRecord / UserTokenRecord (SQLAlchemy 2.0)
│   │   │   ├── services/
│   │   │   │   ├── __init__.py
│   │   │   │   └── crud_service.py    # user/token persistence operations
│   │   │   ├── __init__.py
│   │   │   ├── db_builder.py          # engine/session factory (ToolsDB MariaDB)
│   │   │   └── exceptions.py
│   │   ├── config/
│   │   │   ├── __init__.py
│   │   │   └── settings.py            # Config classes: env + INI (confs/OAuthConfig.ini)
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── extensions.py          # CSRFProtect, logging, session policy singletons
│   │   │   ├── crypto.py              # Fernet helpers (secret generation; DB field encryption in next plan)
│   │   │   └── cookies/
│   │   │       ├── __init__.py
│   │   │       └── signing.py         # signed-cookie helpers (only if Q5 fallback cookie mode is kept)
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── auth/
│   │   │   │   └── __init__.py        # auth-domain service seams (session/token access layer;
│   │   │   │                          #   in phase 1-11 backed by Flask session, in next plan by database/)
│   │   │   ├── oauth_service.py       # OAuth1Session lifecycle + identify (JWT)
│   │   │   ├── mediawiki_service.py   # signed API calls, CSRF token, upload, query proxies
│   │   │   ├── download_service.py    # validated, streamed remote-file download
│   │   │   ├── filetext_service.py    # port of ncc_to_c/text.php make_file_text()
│   │   │   └── joblog_service.py      # port of log.php log_files_to_json()
│   │   ├── decorators/
│   │   │   ├── __init__.py
│   │   │   └── auth_decorators.py     # login_required (reads services/auth seam)
│   │   ├── utils/
│   │   │   ├── __init__.py
│   │   │   ├── security.py            # filename/title validation, URL allowlist
│   │   │   └── cdn.py                 # port of header.php get_host() health check
│   │   ├── static/
│   │   │   ├── css/                   # helps/styles.css
│   │   │   ├── js/                    # ncc.js, info.js, up2.js (POST+CSRF), auto_comp.js, color-modes.js
│   │   │   ├── favicon.ico
│   │   │   └── toolinfo.json          # NOTE: must ALSO be served at site root /toolinfo.json (route or copy)
│   │   └── templates/
│   │       └── index.html             # app-level fallback/root template (blueprint templates take precedence)
│   ├── app.py                         # WSGI entry: `application = create_app()`
│   └── uwsgi.ini                      # local/custom uwsgi runs; on Toolforge the python webservice
│                                      #   supplies its own ini — keep app.py importable as `application`
├── tests/
│   ├── unit/
│   ├── integration/
│   └── conftest.py
├── confs/
│   └── OAuthConfig.ini.example        # real non-secret values; secrets stay server-side only
├── docs/
├── requirements.txt
├── service.manifest                   # regenerated by `webservice … python3.11 start`
└── README.md
```

Layout notes vs. the earlier draft in this document's first revision:
- `app/` → `src/main_app/`; `config.py` → `config/settings.py`; `extensions.py` →
  `core/extensions.py`; `wsgi.py` → `src/app.py` (+ optional `uwsgi.ini`).
- New seams that make the next plan drop-in: `services/auth/` (token access abstraction —
  session-backed now, DB-backed later), `decorators/auth_decorators.py`, `core/crypto.py`,
  `core/cookies/signing.py`, `blueprints/blueprints_factory.py`.
- **`database/` is scaffolding-only in phases 1-11**: the package exists (empty `__init__.py`s at
  most) so the tree is stable, but no SQLAlchemy dependency is installed and no code imports it.
  It becomes active in the next plan
  ([15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md)).
- `static/toolinfo.json`: Toolhub fetches `https://ncc2commons.toolforge.org/toolinfo.json` (site
  root) — add a route or deploy copy; a `/static/`-only location is not sufficient.

## 8.2 Module responsibilities & PHP lineage

| Module | Replaces (PHP) | Responsibilities | Key dependencies |
|---|---|---|---|
| `src/main_app/__init__.py` `create_app()` | implicit per-script bootstrap (`load.php`, `config.php` includes) | Factory: load config, init `core/extensions.py`, register blueprints via `blueprints/blueprints_factory.py`, error handlers, logging, CSP/session cookie policy | Flask |
| `main_app/config/settings.py` | `auth/config.php` (INI parsing, URL derivation) | `Config.from_ini(path)` — consumer key/secret, source/target domains, main_site, tool paths, secret/Fernet key, user agent; `DevConfig`/`ProdConfig`/`TestConfig` subclasses; env override via `python-dotenv` locally | configparser, python-dotenv |
| `blueprints/main` | `index.php`, `ncc_to_c/index.php`, `ncc_to_c/up2.php`, `ncc_to_c/header.php`, `helps/header_nav.php`, `helps/darkmode.php` | Render form page & progress table with identical DOM ids; job logging hook; keep legacy alias routes (`/ncc_to_c/index.php`, `/ncc_to_c/up2.php`) during transition | Jinja2 templates, `joblog_service`, `utils/cdn` |
| `blueprints/auth` | `auth/load.php` dispatch for `login/callback/logout`, `auth/login.php`, `auth/callback.php`, `auth/logout.php`, `auth/user_infos.php` | OAuth initiation (with `state`), callback (verifier + state check, `identify()` → verified username into server-side session), logout (fixed redirect, session clear) | `oauth_service` |
| `blueprints/api` | `ncc_to_c/apis/get_text.php`, `ncc_to_c/apis/get_img_info.php`, `auth/upload.php` | `GET /api/get_text`, `GET /api/get_img_info` (public proxies, same JSON/text shapes), `POST /api/upload` (CSRF + login required; orchestrates download → text → upload) | `mediawiki_service`, `download_service`, `filetext_service` |
| `services/oauth_service.py` | oauthclient usage in `login.php/callback.php`, `identify()` calls | `initiate(callback_url) -> (auth_url, request_token)`; `complete(request_token, verifier) -> access_token`; `identify(access_token) -> Ident(username, …)` with PyJWT HS256 verification (aud/iss/exp) | requests-oauthlib, PyJWT |
| `services/mediawiki_service.py` | `Client::makeOAuthCall` wrappers in `upload.php`/`api.php`, proxies in `apis/*.php` | `MediaWikiService(access_token)`: `csrf_token()`, `upload(filename, text, comment, fileobj=None, url=None)`, `imageinfo(title)`, `raw_text(title)`; timeouts, bounded retries, structured errors, JSON passthrough shapes preserved | requests(-oauthlib) |
| `services/download_service.py` | `downloadFile()` in `upload.php`/`api.php` | `download(url) -> temp path`: https + host allowlist (`nccommons.org`), redirect re-validation, streamed to `tempfile` **outside web root**, max-bytes cap, magic-byte/extension check | requests, tempfile |
| `services/filetext_service.py` | `ncc_to_c/text.php` | `make_file_text(filename)`: exact port of the 6 transformations (source-link injection, PD-medical, category strip/append) — frozen by golden tests | `mediawiki_service.raw_text` |
| `services/joblog_service.py` | `ncc_to_c/log.php` | `log_files_to_json(title, files)` → JSON file under a data dir (not web-served), with size cap/retention policy | — |
| `decorators/auth_decorators.py` + `utils/security.py` | scattered ad-hoc checks | `login_required` (session token presence + verified username; reads the `services/auth` seam so the next plan's DB-backed tokens drop in without touching routes), `validate_filename()` (MediaWiki title rules), `validate_url()` allowlist | — |
| `services/auth/` (seam) | `helps.php` get/add_to_cookie role | Single access layer for "current user's tokens + username": session-backed in phases 1-11; DB-backed (`database/services/crud_service.py`) in the next plan | — |
| `core/crypto.py`, `core/cookies/signing.py` | `defuse/php-encryption` usage | Fernet key handling for `SECRET_KEY`/field encryption; signed-cookie helpers only used if the Q5 fallback cookie mode is kept | cryptography (only if used) |
| `utils/cdn.py` | `header.php:get_host()` | Cached CDN base-URL health check (WMF tools-static → cdnjs fallback), cached per-process with TTL instead of per-request static | requests |
| `src/app.py` (+ optional `uwsgi.ini`) | lighttpd+php handler | `application = create_app()` for Toolforge's uwsgi/python webservice (Toolforge supplies its own uwsgi ini; `app.py` must expose `application`) | — |
| `static/js/*` | `ncc_to_c/js/*` | `ncc.js`, `info.js`, `auto_comp.js` unchanged (endpoint aliases); `up2.js` modified only for POST+CSRF and dead-code removal | jQuery (CDN) |

## 8.3 Architecture components — adopt / reject

| Component | Decision | Why |
|---|---|---|
| **Application factory** | Adopt | Standard, enables `TestConfig` for pytest; the PHP app re-bootstrapped per include — factory centralizes it |
| **Blueprints (main/auth/api)** | Adopt | Mirrors the existing PHP folder split (`ncc_to_c/`, `auth/`, `apis/`) 1:1, easing the mapping review |
| **Config classes + env** | Adopt | INI file kept as source of truth on Toolforge (`INIFILE` env, same as today) with env-var overrides; `python-dotenv` for local dev |
| **Service layer** | Adopt (thin) | Four genuinely distinct responsibilities already exist in PHP; services make them unit-testable without HTTP |
| **Repository layer / DB** | **Defer — NEXT PLAN** | Not needed for behavior parity (phases 1-11 keep tokens in the signed Flask session). The `database/` package is reserved in the tree for DB-backed user/token storage (UserRecord/UserTokenRecord), which permanently replaces the 2-year encrypted-cookie pattern and answers Q5/R2. Design: [15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md) |
| **Flask server-side session** | Adopt (phases 1-11) | Replaces Defuse cookies; tokens never client-side (fixes S4/S9). Signed cookie session (`SECRET_KEY` from INI/env) is enough — data is tiny (<4 KB). **Next plan:** move token persistence into `database/` (see [15](15-next-plan-database-token-storage.md)) so sessions hold only a `user_id` reference |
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

## 8.6 Configuration model (`main_app/config/settings.py`)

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

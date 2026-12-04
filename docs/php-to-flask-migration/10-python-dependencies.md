# 10. Python Dependencies & Technology Choices

Rule applied: **no dependency without a concrete requirement traceable to existing PHP
behavior.** Versions should be pinned in `requirements.txt` at implementation time (latest
stable, Toolforge-python3.11-compatible).

## 10.1 Dependency table

| Package | Essential? | Replaces / supports | Why | Notes & deployment considerations |
|---|---|---|---|---|
| **Flask** | Essential | All PHP request handling + templating | Core framework: routing (replaces `load.php` dispatcher), Jinja2 templates (replaces heredoc HTML with autoescaping → fixes S5/S6), config, sessions | Pure-python + Werkzeug/Jinja2/itsdangerous/click/blinker; installs cleanly in Toolforge tool-venv |
| **requests** | Essential | every cURL call (`upload.php:36-56`, `api.php:65-79`, `apis/*.php`, `header.php:get_host`, `text.php:file_get_contents`) | HTTP client for MediaWiki proxies and downloads; `stream=True` fixes memory buffering (S14); default TLS verification fixes S3 | Ubiquitous; pin major version |
| **requests-oauthlib** | Essential | `mediawiki/oauthclient` (login/callback/identify/makeOAuthCall) | `OAuth1Session` implements OAuth **1.0a HMAC-SHA1** signing for both GET and multipart POST — the exact protocol MediaWiki's legacy OAuth consumer uses (verified compatible approach; see caveats in [03 §3.4](03-authentication-oauth.md)) | Pulls `oauthlib`. Must pass `oauthlib`'s strict nonce/timestamp checks; set a sane `User-Agent`. **Do not** assume 2-legged/RSA support — not needed here |
| **PyJWT** | Essential | oauthclient `identify()` internals / `oauth.php:447-497` manual verify | Decode+verify the `Special:OAuth/identify` HS256 JWT (aud=consumer key, iss, exp) | Tiny; use `algorithms=["HS256"]` explicitly |
| **Flask-WTF** (CSRFProtect only) | Essential | nothing in PHP (gap → audit S2) | Per-session CSRF tokens for `POST /api/upload`; integrates with Flask session | WTForms part unused; acceptable weight. Alternative: hand-rolled `secrets.token_urlsafe` in session + decorator (~20 lines) if minimalism preferred |
| **python-dotenv** | Optional (dev) | local INI bootstrap (`ncc_to_c/auth.php:5-13`) | Load `.env` for local runs; production uses INIFILE env as today | Not needed at runtime on Toolforge |
| **pytest** | Essential (dev) | `ncc_to_c/tests/test_text.php` | Unit/integration test runner | Dev dependency |
| **pytest-cov** | Optional (dev) | — | Coverage gating in CI | Dev dependency |
| **responses** *or* **pytest-httpserver** | Optional (dev) | — | Mock nccommons/Commons HTTP in tests (OAuth flows, upload errors, retries) without hitting production wikis | Dev dependency; pick one |
| **cryptography (Fernet)** | Conditional | `defuse/php-encryption` cookie layer | Only if the 2-year encrypted-cookie persistence must be kept (Open Question Q5). Fernet = AES-128-CBC + HMAC-SHA256, same encrypt-then-MAC family as Defuse. Also used by the NEXT PLAN for DB token encryption at rest (`core/crypto.py`, [15 §15.2](15-next-plan-database-token-storage.md)) | Not needed if tokens live in the server-side Flask session (recommended default) — then skip until the next plan |
| **SQLAlchemy ≥ 2.0 + PyMySQL** | **NEXT PLAN only** | — (no PHP equivalent) | `database/` package: `UserRecord`/`UserTokenRecord` on ToolsDB MariaDB ([15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md)). **Do NOT add in phases 1-11** — the reserved package stays empty | ToolsDB credentials via `mysql-credentials`; `pool_pre_ping`/`pool_recycle` for ToolsDB idle timeouts |
| **Flask-Session** | Conditional | long-lived cookie persistence | Only if server-side sessions with multi-week lifetime are required (filesystem backend under the tool's data dir; **no Redis on Toolforge k8s**) | Adds moving parts; default signed-cookie session is sufficient for tokens of a few hundred bytes |
| **Pillow** | **Rejected** | nothing | No image processing exists anywhere in the PHP app (files are forwarded byte-identical). Magic-byte sniffing is done with a few header bytes, not Pillow | Would violate the no-unneeded-deps rule |
| **mwclient** | **Rejected (alternative)** | oauthclient + API call plumbing | Viable all-in-one (OAuth1 + `site.upload()`), but reduces control over the exact multipart/error-shape parity the frontend expects, and duplicates what `requests-oauthlib` + ~150 lines of service code do transparently | Revisit only if phase 4 shows signing/upload edge cases that mwclient already solves |
| **gunicorn/uWSGI** | Not a pip dep | lighttpd+php-fpm | Toolforge's `webservice python3.11` ships its own uwsgi stack — the app must not bundle a server (see [11](11-toolforge-deployment.md)) | `src/app.py` exposes `application`; the custom `uwsgi.ini` in the tree is for local/manual runs only |

## 10.2 Standard library covers the rest

| PHP facility | Python stdlib replacement |
|---|---|
| `tempnam()` / temp files | `tempfile.TemporaryDirectory` / `NamedTemporaryFile` (auto-cleanup → S11) |
| `parse_ini_file` | `configparser` (INI syntax used is compatible; values are simple scalars) |
| `uniqid()` job files | `uuid.uuid4()` (stronger) |
| `str_replace`/`preg_replace` text transforms | `str.replace` / `re` |
| `htmlspecialchars` | Jinja2 autoescape |
| `json_encode/decode` | `flask.jsonify` / `response.get_json()` |
| `getenv/putenv` | `os.environ` |
| session handling | Flask session (itsdangerous-signed) |

## 10.3 `requirements.txt` sketch (runtime vs dev)

```
# runtime
Flask>=3.0
requests>=2.31
requests-oauthlib>=2.0
PyJWT>=2.8
Flask-WTF>=1.2

# dev (requirements-dev.txt)
pytest
pytest-cov
responses        # or pytest-httpserver
python-dotenv
```

Conditional additions (only per Q5 decision): `cryptography` or `Flask-Session`.

## 10.4 Compatibility notes for Toolforge

- Toolforge `python3.11` webservice runs the tool inside a virtualenv at
  `~/www/python/venv` created from `requirements.txt` at start time — all listed packages are
  pure-Python or manylinux wheels; no system packages required. **[A — verify exact runtime
  versions available with `webservice python3.11 shell` during phase 10]**
- Keep Flask < next-major to avoid surprise breaking changes between deployment restarts; pin
  exact versions (`pip freeze`) once phase 10 passes.
- `requests-oauthlib` 2.x removed py2 shims; `oauthlib` strict mode can reject replayed
  timestamps — ensure NTP-normalized timestamps (Toolforge pods are fine).

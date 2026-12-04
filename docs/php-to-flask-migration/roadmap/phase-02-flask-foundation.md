# Phase 2 — Python Project Foundation & Flask Configuration

**Complexity:** Low — **Depends on:** Phase 1

## Objectives
Stand up the Flask skeleton with configuration, factory, and test harness — no business logic yet.

## Scope / tasks
1. Create the layout from [08-proposed-flask-architecture.md §8.1](../08-proposed-flask-architecture.md)
   (`app/`, `blueprints/{main,auth,api}`, `services/`, `utils/`, `tests/`, `wsgi.py`,
   `requirements.txt`, `requirements-dev.txt`).
2. `app/config.py`: INI loading via `configparser` from `INIFILE` env (parity with
   `auth/config.php`), env overrides, `Dev/Test/Prod` classes, hard failure on missing
   `consumerKey/consumerSecret` (mirrors config.php:16-22 500 behavior, but as a startup error).
3. `create_app()`: blueprint registration, `ProxyFix`, session cookie policy
   (`SECURE/HTTPONLY/SAMESITE=Lax`), `CSRFProtect`, `app.logger` config, generic error handlers
   (JSON for `/api/*`, HTML page otherwise), `/healthz`.
4. Update `confs/OAuthConfig.ini.example` to the full active schema + new `session_key`.
5. `scripts/generate_secret.py` (replaces `generate-key.php`).
6. pytest scaffold: `conftest.py` with `app`/`client` fixtures (TestConfig), `responses` mocking
   helper for wiki hosts; CI workflow (GitHub Actions: lint via ruff, type via mypy optional, pytest).
7. Local dev story: `flask run` with `.env` (`python-dotenv`), DevConfig relaxations mirroring the
   PHP localhost branches.

## Files/modules involved
All new; touches nothing in `public_html/`.

## Deliverables
- Runnable empty app; `pytest` green; CI green; documented dev setup in new `README.md` section.

## Testing requirements
- `test_config.py`: INI parse, missing keys → startup error, env override precedence.
- Smoke: `/healthz` 200; unknown route → 404 handler shape.

## Risks
- ~~INI real schema differs from inference (Q1)~~ **resolved**: the example file now carries the
  real non-secret values (schema confirmed); config loader must still tolerate unknown keys and
  fail fast on missing secrets.

## Completion criteria
- [ ] App boots locally and under `TestConfig`; [ ] CI green; [ ] no TODOs in config layer;
- [ ] example INI matches captured production schema.

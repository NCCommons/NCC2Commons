# Phase 2 — Python Project Foundation & Flask Configuration

**Complexity:** Low — **Depends on:** Phase 1

## Objectives
Stand up the Flask skeleton with configuration, factory, and test harness — no business logic yet.

## Scope / tasks
1. Create the layout from [08-proposed-flask-architecture.md §8.1](../08-proposed-flask-architecture.md)
   (`www/src/main_app/` with `blueprints/{main,auth,api}` + `blueprints_factory.py`,
   `config/settings.py`, `core/{extensions,crypto,cookies/signing}`, `services/` (+ empty
   `services/auth/` seam), `decorators/auth_decorators.py`, `utils/`, `static/`, `tests/`,
   `src/app.py`, `requirements.txt`, `requirements-dev.txt`).
   **Reserve `main_app/database/` as empty placeholder packages only** (`__init__.py`s; no
   SQLAlchemy dependency, no imports) — the DB layer is the NEXT PLAN
   ([15-next-plan-database-token-storage.md](../15-next-plan-database-token-storage.md)), not
   part of phases 1-11.
2. `config/settings.py`: INI loading via `configparser` from `INIFILE` env (parity with
   `auth/config.php`), env overrides, `Dev/Test/Prod` classes, hard failure on missing
   `consumerKey/consumerSecret` (mirrors config.php:16-22 500 behavior, but as a startup error).
   Schema confirmed by the updated `confs/OAuthConfig.ini.example` (Q1 resolved).
3. `create_app()`: blueprint registration, `ProxyFix`, session cookie policy
   (`SECURE/HTTPONLY/SAMESITE=Lax`), `CSRFProtect`, `app.logger` config, generic error handlers
   (JSON for `/api/*`, HTML page otherwise), `/healthz`.
4. ~~Update `confs/OAuthConfig.ini.example`~~ — **done by maintainer** (real non-secret values,
   secrets redacted); only add the new `session_key` placeholder during this phase.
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

# 9. PHP → Python Migration Mapping

Every relevant file in the repository, mapped to its Python/Flask successor. Nothing is omitted;
legacy files are explicitly dispositioned. Complexity: **Low / Medium / High**.

## 9.1 Backend mapping table

| Existing PHP file | Current responsibility | Proposed Python module | Flask blueprint / route | Complexity | Dependencies |
|---|---|---|---|---|---|
| `public_html/index.php` | 302 → `ncc_to_c/index.php` | `blueprints/main/routes.py` | `GET /` → redirect | Low | — |
| `public_html/auth/load.php` | `?a=` action dispatcher + whitelist; includes helps/config | *Dissolved*: URL map + `create_app()` config loading; whitelist behavior becomes 404s | all | Low | — |
| `public_html/auth/config.php` | INI parse, consumer/domain config, `$oauthUrl`/`$apiUrl` derivation, cookie key load | `app/config.py` (`Config.from_ini`) | n/a | Low | configparser, python-dotenv |
| `public_html/auth/helps.php` | Defuse encrypt/decrypt cookie helpers (`add_to_cookie`, `get_from_cookie`) | *Replaced by*: Flask session middleware config in `create_app()` + `extensions.py`; **no cookie-crypto port** (fixes audit S4/S9). If 2-year persistence required → `utils/fernet_cookies.py` (cryptography.Fernet) | n/a | Medium (decision, see Q5) | Flask (itsdangerous), optionally cryptography |
| `public_html/auth/login.php` | OAuth initiate; request token → session; callback URL builder (`main_site/tool_folder/auth.php?a=callback`, `test` passthrough) | `services/oauth_service.py::initiate()` + `blueprints/auth/routes.py::login()` | `GET /auth/login` | High (OAuth correctness) | requests-oauthlib |
| `public_html/auth/callback.php` | Verifier → access token; `identify()`; store tokens+username in encrypted cookies; redirect | `services/oauth_service.py::complete()/identify()` + `blueprints/auth/routes.py::callback()`; tokens+verified username → session | `GET /auth/callback` | High | requests-oauthlib, PyJWT |
| `public_html/auth/logout.php` | Expire cookies, destroy session, redirect to referer | `blueprints/auth/routes.py::logout()` — `session.clear()` + **fixed** redirect (fixes S8) | `GET|POST /auth/logout` | Low | — |
| `public_html/auth/user_infos.php` | Per-page username resolution from cookie; consistency clear; localhost session fallback; `echo_login()` | `utils/security.py::current_user()` reading session; template global `username`; `login_required` decorator | n/a (context processor) | Low | — |
| `public_html/auth/upload.php` | THE upload endpoint: token cookies → OAuth client; CSRF fetch; `make_file_text`; `downloadFile` → `public_html/files`; `action=upload` multipart or by-url; cleanup (success-only) | Split: `blueprints/api/routes.py::upload()` (route+validation+CSRF) → `services/mediawiki_service.py::csrf_token()/upload()`, `services/download_service.py::download()`, `services/filetext_service.py` | `POST /api/upload` | **High** (core behavior + all S1-S3,S7,S11 fixes) | requests-oauthlib, requests |
| `public_html/auth/index.php` | `require load.php` | dropped (routes replace it) | — | Low | — |
| `public_html/auth/api.php` | Legacy JSON API (`do=upload/exists`), session tokens never set (broken), undefined-var `unlink` — **deleted from repo (commit `97ffadc`)** | **Nothing to migrate.** If `do=exists` is ever wanted: `mediawiki_service.page_exists(title)` (10 lines, mirrors the old `find_exists()`) | — | Low | — |
| `public_html/ncc_to_c/index.php` | Main form page (title/files/test params, login gate on submit button, autocomplete init, localhost demo title) | `blueprints/main/routes.py::index()` + `templates/index.html` | `GET /ncc_to_c/` | Low | Jinja2 |
| `public_html/ncc_to_c/up2.php` | Progress table page; `\|`-strip; row rendering w/ ids; job log; conditional auto-start script | `blueprints/main/routes.py::up2()` + `templates/up2.html` (autoescape fixes S5); calls `joblog_service` | `POST /ncc_to_c/up2` | Medium (DOM-contract fidelity) | Jinja2 |
| `public_html/ncc_to_c/up.php` | Legacy predecessor of up2 | **Do not migrate** (confirm Q2) | — | Low | — |
| `public_html/ncc_to_c/auth.php` | Per-folder OAuth entry: INIFILE bootstrap, `require text.php`, delegate to `../auth/load.php` | *Dissolved* into `create_app()` (env/INI) + `blueprints/auth` + `blueprints/api` | transition aliases `GET /ncc_to_c/auth.php?a=…` | Low | — |
| `public_html/ncc_to_c/header.php` | `<head>`, CDN health-check + asset tags, username span, navbar composition, nav-toggle JS, opens `<main>` container | `templates/_base.html` + `utils/cdn.py::cdn_base()` (context processor); username from session (fixes S6) | n/a | Medium (markup parity) | requests |
| `public_html/ncc_to_c/text.php` | `get_from_nc_commons()` + `make_file_text()` wikitext transforms (source link, PD-medical, category strip/append) | `services/filetext_service.py` — **1:1 string-logic port**, golden-tested | n/a | Medium (exactness matters, logic simple) | mediawiki_service |
| `public_html/ncc_to_c/log.php` | `log_files_to_json()` → `jobs/<uniqid>.json` | `services/joblog_service.py` (write under non-served data dir; retention TBD Q4) | n/a | Low | — |
| `public_html/ncc_to_c/apis/get_text.php` | Public proxy: raw wikitext of nccommons title (5 s timeouts, `'{}'` on curl error) | `blueprints/api/routes.py::get_text()` + `mediawiki_service.raw_text()`; keep raw-text body + error shape | `GET /api/get_text` | Low (add URL-encoding fix S16) | requests |
| `public_html/ncc_to_c/apis/get_img_info.php` | Public proxy: nccommons `imageinfo` POST passthrough; `File:` prefixing; exception echo | `blueprints/api/routes.py::get_img_info()` + `mediawiki_service.imageinfo()`; keep `query.pages[0]` JSON shape | `GET /api/get_img_info` | Low | requests |
| `public_html/ncc_to_c/tests/test_text.php` | Browser harness for make_file_text | replaced by `tests/unit/test_filetext_service.py` (pytest) | — | Low | pytest |
| `public_html/oauth.php` | Legacy standalone OAuth Hello-World demo (authorize/edit/identify/testspecial), multi-tool SERVER_NAME config — **deleted from repo (commit `3d2fffb`)** | **Nothing to migrate.** Its manual JWT verify logic served as the reference for `oauth_service.identify()` semantics | — | Low | — |
| `generate-key.php` | Defuse key generator (CLI) | `scripts/generate_secret.py` — emits `secrets.token_urlsafe(64)` for Flask `SECRET_KEY` (or Fernet key) into the INI | n/a (script) | Low | — |
| `public_html/composer.json` / `composer.lock` / `vendor/` | PHP deps (oauthclient, defuse) | `requirements.txt` (see [10](10-python-dependencies.md)) | — | Low | — |
| `service.manifest` | Toolforge php webservice manifest | regenerated by `webservice --backend=kubernetes python3.11 start` (see [11](11-toolforge-deployment.md)) | — | Low | — |
| `.lighttpd.conf` | inactive | dropped; any needed rewrites move to Flask routes/aliases | — | Low | — |
| `public_html/toolinfo.json` | Toolhub metadata | **keep as-is** (maybe update `url`) | — | Low | — |
| `confs/OAuthConfig.ini.example` | stale example (old schema) — **updated by maintainer with real non-secret values (schema confirmed)** | keep in sync with `app/config.py`; secrets stay redacted in git | — | Low | — |

## 9.2 Shared functions → reusable services (de-duplication)

Duplicated PHP logic consolidated in Python:

| Duplication in PHP | Consolidated into |
|---|---|
| OAuth `Client/ClientConfig/Consumer` construction repeated 4× (`login.php:10-13`, `callback.php:18-21`, `upload.php:13-17`, `api.php:13-17`) | single `oauth_service` factory |
| `downloadFile()` implemented twice (`upload.php:34-57`, `api.php:63-79`) with different temp dirs | single `download_service.download()` |
| INIFILE bootstrap duplicated (`ncc_to_c/auth.php:5-13`, `ncc_to_c/header.php:5-13`) | `app/config.py` once |
| test/display-errors toggles duplicated in 6 files | Flask config `DEBUG`/error handlers once |
| Hard-coded user-agent string in 4 files + JS | `Config.USER_AGENT` |
| `idElement_err()` defined identically in `up2.js` and `info.js` | single `static/js/common.js` (optional cleanup) |

## 9.3 Frontend files — preserve / modify

| File | Verdict | Change needed |
|---|---|---|
| `ncc_to_c/js/auto_comp.js` | **Preserve unchanged** | none (calls nccommons directly) |
| `ncc_to_c/js/ncc.js` | **Preserve** | none if `/api/get_text` alias serves raw text at the old path; else update one URL |
| `ncc_to_c/js/info.js` | **Preserve** | none if `get_img_info` alias kept; else update one URL |
| `ncc_to_c/js/up2.js` | **Modify (small)** | `upload_api()`: GET→POST `/api/upload`, add `X-CSRFToken` header, drop `url` param (server resolves) or keep validated; delete dead `save_it()`; fix "New file" link target if desired (currently nccommons, `upload_Success` line ~150) |
| `helps/styles.css`, `helps/color-modes.js` | **Preserve unchanged** → `app/static/` | none |
| `helps/darkmode.php`, `helps/header_nav.php` | Convert to Jinja partials (`_navbar.html`, `_theme.html`) | markup copied verbatim; PHP heredocs → template blocks |
| `ncc_to_c/jsconfig.json` | Preserve (dev convenience) | none |
| Inline scripts (`index.php`, `up2.php`, `header.php`) | Move into templates | verbatim, with `{{ username }}` autoescaped |

## 9.4 Behavior-parity notes (subtle items the mapping must not lose)

1. `up2.php:18` strips `|` from the files list **before** rendering — keep (prevents wikitext
   pipe injection into names).
2. `username` cookie stored URL-encoded (`+`→space fix in `user_infos.php:14`) — irrelevant once
   session-based, but explains existing usernames containing spaces.
3. `get_img_info.php` auto-prefixes `File:` (line 55-57) — keep.
4. `apis/get_text.php` sends header `Content-type: application/json` but body is **wikitext**;
   `ncc.js` reads it with `response.text()` so it works — keep body-as-text (optionally fix the
   header to `text/plain`; JS is unaffected).
5. `text.php` transformations are order-sensitive (PD-medical check before category strip).
6. Upload `comment` is the literal string `'comment'` from `up2.js:80` — keep or improve
   consciously (visible on Commons!).
7. The localhost branches (`$_SESSION['username']`, disabled-gate off, cdnjs-only) map to
   `DevConfig` behavior so local development still works without OAuth.

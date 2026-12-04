# 12. Testing & Quality Assurance Strategy

## 12.1 Principles

1. **Freeze behavior first**: before deleting any PHP, capture golden outputs of the
   behavior-critical pure logic (`text.php`) and the JSON wire shapes consumed by the JS.
2. **Test the Python app against the observable behavior of the PHP app** — same inputs, same
   DOM ids / JSON keys — not against re-imagined requirements.
3. **Never hit production wikis from automated tests**: all MediaWiki/nccommons HTTP is mocked
   (`responses` or `pytest-httpserver`); a small manual live-test checklist runs against real
   Commons only in phase 10/11 with the maintainer's own account.
4. Security fixes from [07-security-audit.md](07-security-audit.md) each get a regression test.

## 12.2 Test architecture

```
tests/
├── unit/
│   ├── test_filetext_service.py     # golden tests for make_file_text (highest value)
│   ├── test_download_service.py     # allowlist, redirects, size cap, streaming, cleanup
│   ├── test_mediawiki_service.py    # param building, CSRF parsing, error passthrough, retries
│   ├── test_oauth_service.py        # initiate/complete/identify incl. JWT verification
│   ├── test_joblog_service.py
│   └── test_config.py               # INI parsing, env overrides, missing-key errors
├── integration/                     # Flask test_client, HTTP mocked at the edge
│   ├── test_auth_flow.py            # login→(mock wiki)→callback→session; logout
│   ├── test_api_proxies.py          # get_text/get_img_info shape parity
│   ├── test_upload_endpoint.py      # full orchestration w/ mocked nccommons+Commons
│   └── test_pages.py                # index/up2 rendering: DOM ids, login gate, escaping
├── security/
│   ├── test_csrf.py                 # upload rejects missing/foreign token, GET disabled
│   ├── test_ssrf.py                 # non-allowlisted URL rejected; redirect re-validation
│   ├── test_xss.py                  # crafted title/username rendered escaped
│   ├── test_session.py              # cookie flags; no plaintext-fallback acceptance
│   └── test_redirects.py            # logout → fixed internal target only
└── parity/
    └── golden/                      # captured PHP outputs (JSON bodies, transformed wikitext)
```

Tooling: `pytest`, `pytest-cov`; `responses` (or `pytest-httpserver` for the OAuth redirect
dance); Flask `app.test_client()` with `TestConfig`.

## 12.3 Behaviors that MUST be covered before PHP retirement

Ranked by migration risk:

| Priority | Behavior | Source of truth | Test type |
|---|---|---|---|
| 1 | `make_file_text()` transformations: source-link insertion after `\|Source =` (offset +10) vs. append when absent; `{{PD-medical}}` → remove `{{CC-BY-NC-SA-3.0}}`, set Permission; strip all `[[Category:…]]`; append import category; filename trim/_/File:-strip | `ncc_to_c/text.php`; capture real description pages via `tests/test_text.php` harness now | Golden unit tests (≥ 8 fixtures: with/without Source, PD-medical, categories incl. edge `[[Category:A|B]]`, unicode names, `#`/space names) |
| 2 | Upload endpoint JSON contract: `{"upload":{"result":"Success"…}}`, `{"error":{code,info}}`, `{"error":"Invalid"…}`, warnings passthrough (`exists`, `was-deleted`) — exactly what `up2.js` parses | `auth/upload.php:106-129` + `up2.js:start_up/upload_Success` | Integration tests with mocked Commons responses; JS-level contract review |
| 3 | OAuth 3-legged flow: request token stored (session), verifier exchange, identify JWT (HS256, aud/iss/exp checks), username extraction, post-login redirect to the page equivalent of `/$tool_folder/index.php` | `login.php`, `callback.php`, oauthclient semantics | Unit (mocked HTTP + locally-minted HS256 JWTs) + integration |
| 4 | `get_img_info` passthrough incl. `File:` auto-prefix and `formatversion=2` `pages[0].missing` semantics | `apis/get_img_info.php` | Integration with mocked nccommons |
| 5 | `get_text` returns **raw wikitext body** (not JSON-wrapped) | `apis/get_text.php` | Integration |
| 6 | up2 page rendering: row ids (`file_i,url_i,name_i,i,error_i,success_i,new_i`), `\|` stripping, empty-line skip, auto-start script only when logged in, toup/url/idt attribute wiring used by `info.js` | `up2.php`, `info.js` | Page tests asserting exact ids/attrs |
| 7 | Temp-file lifecycle: created outside web root, deleted on **every** path (success, API error, network error) | fixes S7/S11 | Unit + integration (filesystem assertions) |
| 8 | CSRF token fetch per upload request and propagation as `token` param | `upload.php:28-31` | Unit |
| 9 | Login gating: anonymous `POST /api/upload` → 401/403 JSON error (improvement over PHP's silent token failure — document as intentional change) | S10 | Security tests |
| 10 | Job logging side effect on up2 submit (shape `{"title":…, "files":[…]}` split on `\r\n`) | `log.php` | Unit |

## 12.4 Test categories → coverage targets

| Category | Target |
|---|---|
| Unit (services/utils/config) | ≥ 90 % lines; `filetext_service` 100 % branch |
| Integration (routes) | every route ≥ 1 happy + ≥ 2 error paths |
| Security regressions | 1 test per audit finding S1-S13 |
| OAuth | mocked end-to-end + JWT negative cases (bad sig, wrong aud, expired) |
| Live/manual (phase 10-11) | checklist: real login on Commons, upload one small freely-licensed test image, verify rendered description matches PHP output byte-for-byte (diff against a PHP-produced upload of the same file), logout clears session, dark mode, autocomplete |

## 12.5 Functional-equivalence acceptance criteria

The Python implementation is *equivalent* when:

1. All golden `make_file_text` fixtures produce **byte-identical** output to the PHP function
   (run PHP fixtures through `php -r` or the existing `tests/test_text.php` once, store outputs).
2. For the same mocked wiki responses, `/api/upload` returns JSON that `up2.js` (unmodified except
   the agreed POST/CSRF change) renders identically (Success row, error row, warnings row).
3. A scripted browser session (manual or Playwright, optional) can: login → fetch file list for a
   known nccommons title → see the same rows → upload a test file → same final DOM states as the
   PHP tool produces today (screenshot/DOM diff during parallel-run window).
4. All security tests pass; no High/Medium audit finding is reproducible against the Flask app.
5. Toolforge smoke checklist (11.4) passes; `toolinfo.json` still served; `/healthz` 200.

## 12.6 Parallel-run validation **[R]**

During phase 11, keep the PHP app's behavior as the reference: run the same input title/file list
through both stacks (PHP still deployed until cutover; Python reachable via SSH port-forward or a
temporary second tool account) and diff: page HTML (modulo escaping improvements), API JSON, and
the final Commons file-description text of a test upload. Any intentional deviation must be listed
in the phase-11 sign-off record.

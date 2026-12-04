# NCC2Commons — PHP → Python/Flask Migration Assessment

> **Status:** Analysis-only deliverable. No application source code was modified.
> **Scope:** Full technical study of the PHP codebase, security audit, proposed Flask architecture,
> migration mapping, Toolforge deployment plan, testing strategy, phased roadmap, and risk assessment.
>
> **Repo state update (post-analysis):** the maintainer has since (a) populated
> `confs/OAuthConfig.ini.example` with the real **non-secret** values — resolving Open Question Q1
> (secrets verified as never committed, in any branch/history blob); (b) **deleted** the legacy
> `public_html/oauth.php` (commit `3d2fffb`, closing audit finding S17) and `public_html/auth/api.php`
> (commit `97ffadc`, removing the broken legacy API); and (c) updated `auth/load.php` (commit
> `f9e0cfc`): commented out the `?test` display-errors block (partially mitigates S12) and trimmed
> the action whitelist to `login, logout, callback, index, userinfo, upload, user_infos` (removes
> the dead `edit`/`api` actions of S19; `userinfo` still points at a non-existent file). Documents
> below mark these where relevant; line references are to the analyzed snapshot unless noted.

---

## 1. Executive Summary

**NCC2Commons** is a small Wikimedia Toolforge web tool (author: _Mr. Ibrahem_) that imports files
from **NC Commons** (`nccommons.org`, a MediaWiki site) into **Wikimedia Commons**
(`commons.wikimedia.org`) using the authenticated user's **MediaWiki OAuth 1.0a** identity.

### What the tool does (verified from source)

1. The user logs in via MediaWiki OAuth 1.0a against `commons.wikimedia.org`
   ([`auth/login.php`](../../public_html/auth/login.php), [`auth/callback.php`](../../public_html/auth/callback.php))
   using the official `mediawiki/oauthclient` PHP library. Access tokens are stored in
   **Defuse-encrypted cookies** (2-year lifetime), not server-side sessions.
2. On the main page ([`ncc_to_c/index.php`](../../public_html/ncc_to_c/index.php)) the user enters an
   NC Commons page title (with jQuery-UI autocomplete fed directly from the nccommons.org API) and
   clicks **get files**; [`ncc_to_c/apis/get_text.php`](../../public_html/ncc_to_c/apis/get_text.php)
   fetches the raw wikitext and [`js/ncc.js`](../../public_html/ncc_to_c/js/ncc.js) extracts
   `File:*.jpg|png|gif|jpeg` names into a textarea.
3. Submitting the form posts to [`ncc_to_c/up2.php`](../../public_html/ncc_to_c/up2.php), which
   renders a status table, logs the job to `jobs/<uniqid>.json`
   ([`ncc_to_c/log.php`](../../public_html/ncc_to_c/log.php)), and starts a **fully client-driven
   upload loop**:
    - [`js/info.js`](../../public_html/ncc_to_c/js/info.js) resolves each file's real image URL on
      nccommons.org via [`ncc_to_c/apis/get_img_info.php`](../../public_html/ncc_to_c/apis/get_img_info.php).
    - [`js/up2.js`](../../public_html/ncc_to_c/js/up2.js) then calls, per file,
      `auth.php?a=upload&by=file&filename=…&url=<image URL>` which routes to
      [`auth/upload.php`](../../public_html/auth/upload.php).
    - `auth/upload.php` downloads the image into `public_html/files/`, fetches the original file
      wikitext from nccommons and transforms it ([`ncc_to_c/text.php`](../../public_html/ncc_to_c/text.php):
      source link injection, `{{PD-medical}}` handling, category rewrite), obtains a Commons CSRF
      token, and performs an OAuth-signed `action=upload` multipart POST to the Commons API.
4. Results (Success / warnings / errors) are rendered per row by the JS.

### Codebase size and condition

- ~2,443 lines total (PHP + JS + CSS), 30 non-vendor files.
- Contains a **significant amount of legacy/dead code**: the standalone
  `public_html/oauth.php` (573-line MediaWiki "OAuth Hello World" demo, **deleted in commit
  `3d2fffb`**), `auth/api.php` — broken, reads session tokens that the callback
  never sets (**deleted in commit `97ffadc`**), [`ncc_to_c/up.php`](../../public_html/ncc_to_c/up.php)
  (superseded by `up2.php`), plus dispatcher entries for deleted files (`a=edit`, `a=userinfo` —
  since trimmed from the whitelist in commit `f9e0cfc`, which also commented out the `?test`
  debug-display block in `load.php`).
- Composer dependencies (locked): `mediawiki/oauthclient 1.2.0`, `defuse/php-encryption v2.4.0`
  (+ `paragonie/random_compat`, `psr/log`).
- Deployment: Toolforge Kubernetes webservice; `service.manifest` declares `web: php7.4` while its
  own header comment says the tool was started with `php8.2` (inconsistency documented in
  [11-toolforge-deployment.md](11-toolforge-deployment.md)).

### Migration verdict

**The migration is feasible with Medium overall complexity.** The application is small, stateless
(no database), and its two hard parts — MediaWiki OAuth 1.0a and the Commons `action=upload`
workflow — both have well-understood Python implementations (`requests-oauthlib`'s `OAuth1Session`,
or `mwclient`). The frontend (jQuery/Bootstrap + 3 small JS files) can be preserved nearly
unchanged if the Flask app keeps the same URL contract (`auth.php?a=…`, `apis/get_text.php`,
`apis/get_img_info.php`, `up2.php`) or the JS is updated to new endpoints in one pass.

The main risks are behavioral, not technical: replicating the encrypted-cookie token storage
(recommended: replace with Flask server-side sessions), the exact wikitext transformation in
`text.php`, and the upload semantics (multipart `CURLFile` vs. URL upload). These are covered in
[13-risk-assessment.md](13-risk-assessment.md).

The security audit found **4 High** and several Medium issues in the PHP implementation
(SSRF, CSRF-on-upload, disabled TLS verification, cookie decryption fallback). They must **not** be
carried into the Python implementation; see [07-security-audit.md](07-security-audit.md).

---

## 2. Document Map

| #   | Document                                                                                | Contents                                                                                                                                                  |
| --- | --------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| —   | **README.md** (this file)                                                               | Executive summary, project overview, navigation                                                                                                           |
| 1   | [Existing Application Architecture](01-existing-architecture.md)                        | Entry points, request routing, include graph, request-flow diagrams, sync/async model                                                                     |
| 2   | [Functional Inventory](02-functional-inventory.md)                                      | Feature-by-feature table: entry points, params, outputs, auth, external services; active vs. legacy code                                                  |
| 3   | [Authentication & OAuth Analysis](03-authentication-oauth.md)                           | OAuth 1.0a flow, cookie encryption, identity, Python alternatives (`requests-oauthlib` etc.)                                                              |
| 4   | [MediaWiki API Integration](04-mediawiki-api-integration.md)                            | Every API call: endpoints, actions, signing, CSRF tokens, response handling                                                                               |
| 5   | [File Processing & Upload Workflow](05-file-upload-workflow.md)                         | Full file lifecycle: select → validate → download → transform → upload → cleanup                                                                          |
| 6   | [Frontend Analysis](06-frontend-analysis.md)                                            | HTML/JS/CSS inventory, AJAX contract, what can be preserved unchanged                                                                                     |
| 7   | [Security Audit](07-security-audit.md)                                                  | Findings with severity, file/line references, impact, mitigations                                                                                         |
| 8   | [Proposed Flask Architecture](08-proposed-flask-architecture.md)                        | Blueprints, services, app factory, config, sessions, error handling, logging                                                                              |
| 9   | [PHP → Python Migration Mapping](09-php-to-python-mapping.md)                           | File-by-file mapping table with complexity ratings; preserved frontend assets                                                                             |
| 10  | [Python Dependencies](10-python-dependencies.md)                                        | Library choices, justification, essential vs. optional                                                                                                    |
| 11  | [Toolforge Deployment Plan](11-toolforge-deployment.md)                                 | Current vs. target webservice config, WSGI entry, env vars, paths, limits                                                                                 |
| 12  | [Testing Strategy](12-testing-strategy.md)                                              | Test architecture, categories, functional-equivalence acceptance criteria                                                                                 |
| 13  | [Risk Assessment](13-risk-assessment.md)                                                | Migration risks: impact, likelihood, mitigations                                                                                                          |
| 14  | [Recommendations, Open Questions & Readiness](14-recommendations-and-open-questions.md) | Technical recommendations, unknowns, final migration-readiness verdict                                                                                    |
| 15  | [NEXT PLAN — Database-Backed Token Storage](15-next-plan-database-token-storage.md)     | **Post-migration plan (not in phases 1-11):** `database/` package, `UserRecord`/`UserTokenRecord` models, ToolsDB backend, encrypted-token-at-rest review |
| R   | [Migration Roadmap](roadmap/README.md)                                                  | 11 phases, each in its own document with objectives, tasks, acceptance criteria                                                                           |

### Roadmap phases

| Phase                                                                                         | Document                                                                         | Complexity                      |
| --------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- | ------------------------------- |
| 1. Repository analysis & baseline documentation                                               | [phase-01-analysis-baseline.md](roadmap/phase-01-analysis-baseline.md)           | Low (completed by this doc set) |
| 2. Python project foundation & Flask configuration                                            | [phase-02-flask-foundation.md](roadmap/phase-02-flask-foundation.md)             | Low                             |
| 3. Wikimedia OAuth implementation                                                             | [phase-03-oauth.md](roadmap/phase-03-oauth.md)                                   | High                            |
| 4. MediaWiki API service                                                                      | [phase-04-mediawiki-service.md](roadmap/phase-04-mediawiki-service.md)           | Medium                          |
| 5. File download & processing services                                                        | [phase-05-download-processing.md](roadmap/phase-05-download-processing.md)       | Medium                          |
| 6. File upload functionality                                                                  | [phase-06-upload.md](roadmap/phase-06-upload.md)                                 | High                            |
| 7. API routes & frontend integration                                                          | [phase-07-api-frontend.md](roadmap/phase-07-api-frontend.md)                     | Medium                          |
| 8. User interface integration                                                                 | [phase-08-ui-integration.md](roadmap/phase-08-ui-integration.md)                 | Low                             |
| 9. Testing & security hardening                                                               | [phase-09-testing-hardening.md](roadmap/phase-09-testing-hardening.md)           | Medium                          |
| 10. Toolforge deployment                                                                      | [phase-10-toolforge-deployment.md](roadmap/phase-10-toolforge-deployment.md)     | Medium                          |
| 11. Production validation & PHP retirement                                                    | [phase-11-production-validation.md](roadmap/phase-11-production-validation.md)   | Medium                          |
| **NEXT PLAN** (after phase 11, not part of the first migration): DB-backed user/token storage | [15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md) | Medium                          |

---

## 3. Evidence conventions

Throughout this documentation:

- **[V]** = _Verified finding_, directly traceable to source code (file + line references given).
- **[A]** = _Assumption/inference_ — reasonable but not provable from the repository alone.
- **[R]** = _Recommendation_ — a proposed change, explicitly justified.
- Items that cannot be established from the repository are listed as **open questions** in
  [14-recommendations-and-open-questions.md](14-recommendations-and-open-questions.md).

No credentials, tokens, or secret values are reproduced anywhere in this documentation. The real
config file (`confs/OAuthConfig*.ini`) is git-ignored and was not present in the working tree;
only [`confs/OAuthConfig.ini.example`](../../confs/OAuthConfig.ini.example) was inspected.

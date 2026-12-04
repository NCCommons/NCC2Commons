# 13. Risk Assessment

Risks to the migration itself (product risks), each with impact, likelihood, and mitigation.
Security vulnerabilities of the *existing* app are covered separately in
[07-security-audit.md](07-security-audit.md).

Scale: Impact / Likelihood ∈ {Low, Medium, High}.

## 13.1 Risk register

| ID | Risk | Impact | Likelihood | Mitigation |
|----|------|--------|------------|------------|
| R1 | **OAuth 1.0a incompatibility surprises** — `requests-oauthlib`/`oauthlib` signing or response parsing differs from `mediawiki/oauthclient` against real Commons (callback prefix rules, JSON vs form-encoded token responses, identify JWT quirks) | High (login = app unusable) | Medium | Phase-3 verification tasks; early live test with a scratch consumer registration on a test wiki (Q9); identify handled explicitly with PyJWT incl. negative tests; fallback option: `mwclient` (already OAuth1-capable) |
| R2 | **Encrypted-cookie → session transition** — users hold 2-year Defuse cookies; Flask cannot read them, so all users are logged out at cutover; if 2-year persistence is a hard product requirement, a Fernet-cookie compatibility layer is needed | Medium | High (certain logout) / Low (persistence requirement) | Announce re-login in phase 11; tokens are *not* portable across crypto schemes anyway, so re-login is unavoidable → accept one-time logout. **Long-term fix already planned:** the NEXT PLAN's DB-backed token storage ([15](15-next-plan-database-token-storage.md)) restores long-lived persistence server-side |
| R3 | **Upload semantics drift** — multipart field names/order, `text` + `file` combination, warnings handling (`exists`, `was-deleted`, `duplicate`) differ subtly between CURLFile and `requests` `files=` | High (core feature) | Medium | Golden JSON parity tests (phase 6); one live side-by-side upload with description-text byte-diff (phases 6 & 11); keep response passthrough untouched so `up2.js` logic is unchanged |
| R4 | **`make_file_text` behavior differences** — PHP string-offset quirks (`substr_replace` at +10), regex case-sensitivity (`[[Category:` only), `strpos` on `false` fetch results | Medium (bad descriptions published publicly) | Medium | 100 % golden-fixture parity (phase 5) captured from the live PHP app *before* retirement; explicit decision on fetch-failure behavior |
| R5 | **Large file handling** — PHP buffered whole files in memory; Python streaming changes failure modes (timeouts, partial downloads); Toolforge worker/memory limits during long sequential uploads | Medium | Medium | Streamed downloads with size cap + timeouts (phase 5); measure largest realistic nccommons file (phase 1); uwsgi timeout tuning + observed production run (phase 10) |
| R6 | **Remote download source changes** — nccommons.org image URLs may redirect to hosts not on the new allowlist (SSRF fix could break legitimate downloads) | High (feature breakage) | Low/Medium | Capture real redirect chains in phase 1 golden capture; allowlist by observed hosts; redirect re-validation instead of blanket block |
| R7 | **Frontend contract breakage** — relative URLs (`auth.php`, `apis/*.php`), JSONP autocomplete, DOM-id coupling between PHP-rendered rows and JS | Medium | Medium | Full alias routes (phase 7); DOM-contract tests (phase 8); contract tests pinning each JS fetch (phase 7) |
| R8 | **Toolforge deployment differences** — python webservice venv build, uwsgi worker model vs php-fpm, `INIFILE` env injection, toolinfo.json relocation | Medium | Medium | Phase-10 staged deploy with rollback drill; runbook; all deps pure-python/wheel-friendly; fail-fast config loading surfaces env issues instantly |
| R9 | **PHP↔Python behavioral deltas** — string encodings (PHP bytes vs Python str; wikitext is UTF-8), `explode("\r\n")` vs `split`, HTML-escaping differences (`htmlspecialchars` vs Jinja autoescape entity sets), URL-encoding differences (`rawurlencode` vs `quote`) | Medium | Medium | Golden tests pin byte-level outputs; use `splitlines()`-careful parity for job logs; escaping differences are intentional improvements (documented deviations) |
| R10 | **Unknown production config** — ~~real INI schema/values never seen (Q1)~~ **mostly resolved**: the example file now carries the real non-secret values (domains, `tool_folder`, UA); only the secret trio remains server-side, as it should. Residual risk: server INI could still drift from the example | Low | Low | Phase-2 config loader tolerant of unknown keys; fail-fast on missing required keys; diff example vs server INI keys once at deploy time |
| R11 | **Legacy code assumptions wrong** — something believed dead (`oauth.php`, `api.php`, `up.php`, `save.php` consumer, jobs worker) is actually used by an external process or another tool sharing the codebase (`oauth.php` references mdwiki/nccroptool) | Medium | Low/Medium | Maintainer confirmation (Q2/Q4) before deletion; deletions happen only in phase 11 after parallel run; `oauth.php` multi-tool config suggests **copy-paste sharing** — deleting here does not affect other tools' own copies |
| R12 | **Scope creep / overengineering** — pressure to add queues, DBs, OAuth2, server-side batch mode during migration | Medium (delays, new bugs) | Medium | Roadmap explicitly parity-first; improvements are tagged **[R]** and scheduled post-migration (see 14 §2) |
| R13 | **Single-maintainer bus factor** — repo shows one author; migration knowledge concentrated | Medium | Low | This documentation set is the mitigation: every decision references file+line evidence |
| R14 | **CSRF/POST change breaks users' bookmarks/bookmarklets** relying on GET upload URLs | Low | Low | GET alias kept until phase 9; documented as intentional security change |

## 13.2 Hardest parts of the migration (ranked)

1. **OAuth flow fidelity (R1)** — the only externally-protocol-bound component where mocks can
   hide real-world mismatches; mitigated by early live testing.
2. **Upload pipeline byte-parity (R3+R4)** — publicly visible output (Commons file descriptions);
   mitigated by golden corpora and side-by-side diffs.
3. **Session/token model change (R2)** — architecturally the largest *intentional* deviation;
   contained to a one-time user re-login.
4. Everything else is mechanical translation of ~800 lines of active PHP into well-understood
   Flask patterns.

## 13.3 Residual risk after mitigation

With the roadmap executed as written, residual risk concentrates in R6 (source-site behavior
changes over time — outside the project's control) and R8 (Toolforge platform evolution). Both are
operational, monitorable, and rollback-able; neither blocks the migration.

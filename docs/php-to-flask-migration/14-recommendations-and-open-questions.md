# 14. Technical Recommendations, Open Questions & Final Readiness Assessment

## 14.1 Technical recommendations **[R]**

### Must-do during migration (security parity floor)
1. Implement every High/Medium audit mitigation (S1-S11) — non-negotiable; the SSRF (S1) and
   upload-CSRF (S2) issues are exploitable today and must not be ported.
2. Replace Defuse-encrypted cookies with Flask server-side sessions; never accept undecryptable
   client data as identity (kills S4/S9 class of bugs permanently).
3. Make upload a POST + CSRF endpoint; server-side-resolve the image URL from the filename instead
   of trusting a client-supplied `url`.
4. Keep temp files out of the web root; deterministic cleanup via context managers.
5. Use Jinja2 autoescaping everywhere; remove all `display_errors`-style toggles; ship a generic
   error page + JSON error contract.

### Should-do (cheap, high value)
6. Do not migrate legacy code: `oauth.php`, `auth/api.php`, `up.php`, dead `save_it()` JS,
   DataTables CDN includes (loaded but never used), broken dispatcher actions.
7. Fix the upload `comment`: the JS currently sends the literal string `'comment'` — visible on
   every Commons upload; replace with e.g. `Imported from nccommons.org via NCC2Commons`
   (intentional deviation, needs maintainer OK).
7a. Fix the OAuth User-Agent: production INI uses the generic `MediaWikiOAuthClient/1.0`
   (library default) for all OAuth-signed Commons calls — non-compliant with Wikimedia's
   User-Agent policy. Set `gUserAgent` to
   `NCC2Commons/1.0 (https://ncc2commons.toolforge.org/; tools.NCC2Commons@toolforge.org)`
   (the string the proxies already use). This can be fixed **in the PHP INI immediately**, no
   migration needed.
8. URL-encode titles in outbound nccommons requests (S16) — also a correctness fix for filenames
   with `#`/`?`.
9. Add `/healthz` and structured logging (username, filename, result) for an audit trail the PHP
   app lacks.
10. Golden-test `make_file_text` **before** touching PHP (phase 1) — it is the only piece of the
    system whose output is published to a public wiki.

### Post-migration candidates (explicitly out of parity scope)
11. Server-side batch upload (replace the browser-driven sequential loop with a queued worker via
    `toolforge-jobs`) — matches the vestigial `jobs/*.json` design and survives tab closes.
12. Evaluate OAuth 2.0 consumer registration (simpler flow) once 1.0a parity is stable.
13. Consider `mwclient` consolidation if the hand-rolled service layer grows.
14. CSP enforcement, rate limiting with a shared store, Playwright e2e in CI.

## 14.2 Open questions & missing information

Items that **cannot be established from the repository** and need maintainer/server access. Each
is referenced from the analysis documents.

| ID | Question | Why it matters | Blocking? |
|----|----------|----------------|-----------|
| Q1 | ~~Actual contents/schema of the production INI~~ — **RESOLVED (2026-12)**: `confs/OAuthConfig.ini.example` was updated with the real non-secret values: `main_site = https://ncc2commons.toolforge.org`, `tool_domain = ncc2commons.toolforge.org`, `target_domain = commons.wikimedia.org`, `source_site = nccommons.org`, `tool_folder = ncc_to_c`, `gUserAgent = MediaWikiOAuthClient/1.0`; secrets (`consumerKey`, `consumerSecret`, `cookie_key`) remain redacted in git (verified across all history blobs). Schema now fully known for `app/config.py`. Side findings: the generic `gUserAgent` violates WMF UA policy ([04 §4.5](04-mediawiki-api-integration.md)) and the `by=url` path bug is confirmed ([05 §5.2](05-file-upload-workflow.md)). Remaining sub-question: is the *server* INI (`OAuthConfig_commons_new.ini`) identical to this example plus real secrets? | Config loader fidelity | Resolved (verify on server in phase 2) |
| Q2 | Confirm legacy disposition — **partially resolved**: `oauth.php` and `auth/api.php` were deleted by the maintainer (commits `3d2fffb`, `97ffadc`). Remaining: delete `ncc_to_c/up.php`, dead `save_it()` in `up2.js`, `tests/test_text.php` (replaced by pytest), unused DataTables includes? Also verify the deleted files are removed from the **deployed server copy**, not just the repo. | Scope; S17 | No — default: do not migrate, delete rest in phase 11 |
| Q3 | OAuth consumer registration details: consumer type (HMAC-SHA1 assumed from `consumerSecret` usage), registered callback URL(s) and prefix-matching behavior, granted rights (upload file edit page?), owner account | Phase 3/10; R1 | Yes for live login test |
| Q4 | Is/was there an external worker consuming `jobs/*.json` (the "bot will upload in the next minutes" text in `up.php`)? Any cron/`toolforge-jobs` on the tool account? | Whether job logging must be preserved beyond an audit trail; possible hidden active feature | No — default: keep writing logs, no worker |
| Q5 | Is the 2-year token-cookie persistence a product requirement, or is session-length login (re-login after browser close/expiry) acceptable? **Direction set:** the NEXT PLAN ([15-next-plan-database-token-storage.md](15-next-plan-database-token-storage.md)) delivers long-lived persistence via DB-backed tokens, so phases 1-11 can ship with plain session-length login. | Session design (plain Flask session now; DB tokens next plan); R2 | Phase 3 design decision (default: session-length) |
| Q6 | Is the `by=url` upload branch used by anything outside this repo? **Now strongly presumed dead**: with the real INI values it builds a 404 URL (`/ncc_to_c/files/…` vs actual `/files/…`, see [05 §5.2](05-file-upload-workflow.md)), so it cannot have worked in production as configured. | Whether to port it (with a secure redesign) or drop | No — default: **drop** |
| Q7 | The "get files" button inside the form also submits it (no `type="button"`, [06 §6.5](06-frontend-analysis.md)) — bug or intended? | UX parity vs fix | No — default: reproduce, then fix post-migration |
| Q8 | How is `INIFILE` injected into the PHP webservice today (`webservice --env`, manifest `env:`, wrapper script)? | Phase 10 replication | Phase 10 |
| Q9 | Which `python3.x` runtimes does Toolforge k8s currently offer, and is a test wiki available for a scratch OAuth consumer? | Phase 10 pin; R1 early testing | Phase 10 |
| Q10 | Does the consumer registration allow adding a second callback URL (`/auth/callback`) or must the legacy `auth.php?a=callback` alias remain permanently? | Phase 7/11 alias removal | Phase 10 |

Missing-information note: `vendor/` is git-ignored (only a broken `autoload.php` stub committed),
so `mediawiki/oauthclient` behavior was reasoned from its public API/known implementation and
marked **[A]** where relevant. The real INI files, server directories (`files/`, `jobs/`) and any
crontab were not inspectable from this working tree.

## 14.3 Final migration readiness assessment

| Dimension | Rating | Rationale |
|---|---|---|
| Codebase size & clarity | ✅ favorable | ~2,400 lines; 9 active endpoints; no framework magic; fully traced in this doc set |
| Data migration | ✅ none | No database; only append-only job logs (Q4) |
| Hard-dependency risk | ⚠️ moderate | MediaWiki OAuth 1.0a fidelity (R1) — mitigated, well-trodden path |
| Behavior-parity risk | ⚠️ moderate | `make_file_text` + upload JSON contract (R3/R4) — mitigated by golden tests |
| Frontend risk | ✅ low | 4 small JS files; 3 unchanged, 1 small edit; alias routes bridge |
| Deployment risk | ⚠️ moderate | PHP→Python webservice switch on Toolforge (R8) — staged cutover + rollback drill |
| Security posture gain | ✅ large | 4 High + 7 Medium findings eliminated by design in the Flask target |
| Overall complexity | **Medium** | No single Very-High component; the sum is a well-bounded, phased effort |

**Verdict: READY TO MIGRATE**, conditional on (a) maintainer answers to Q1-Q5 before phase 3
design freeze, and (b) execution of phase 1's golden-output capture while the PHP app is still
live. The recommended execution order is exactly the
[roadmap](roadmap/README.md): foundation → OAuth → API service → download/text services → upload
endpoint → frontend → hardening → deploy → parallel-run → retire PHP.

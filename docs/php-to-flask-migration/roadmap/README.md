# Migration Roadmap — Overview

Phased plan to migrate NCC2Commons from PHP to Python/Flask with minimal disruption. Each phase is
independently validatable; the PHP app remains deployable until phase 11 sign-off (rollback =
`webservice --backend=kubernetes php8.2 start`).

| Phase | Title | Complexity | Depends on | Deliverable summary |
|-------|-------|------------|------------|---------------------|
| 1 | [Repository analysis & baseline documentation](phase-01-analysis-baseline.md) | Low | — | **This documentation set** (completed) + golden-output captures |
| 2 | [Python project foundation & Flask configuration](phase-02-flask-foundation.md) | Low | 1 | Repo skeleton, config layer, factory, CI-ready pytest |
| 3 | [Wikimedia OAuth implementation](phase-03-oauth.md) | High | 2 | Login/callback/logout/identify working against mocked + real Commons |
| 4 | [MediaWiki API service](phase-04-mediawiki-service.md) | Medium | 3 | Signed API client: CSRF, query proxies, upload call primitive |
| 5 | [File download & processing services](phase-05-download-processing.md) | Medium | 4 | Validated streamed downloader + `make_file_text` port w/ golden tests |
| 6 | [File upload functionality](phase-06-upload.md) | High | 3-5 | `POST /api/upload` end-to-end with mocked wikis; JSON parity |
| 7 | [API routes & frontend integration](phase-07-api-frontend.md) | Medium | 6 | All JSON endpoints + JS updated (POST/CSRF) + aliases |
| 8 | [User interface integration](phase-08-ui-integration.md) | Low | 7 | Jinja templates for index/up2/navbar; DOM-contract parity |
| 9 | [Testing & security hardening](phase-09-testing-hardening.md) | Medium | 2-8 | Full test suite green; every audit S1-S13 regression-tested |
| 10 | [Toolforge deployment](phase-10-toolforge-deployment.md) | Medium | 9 | Python webservice live (staged), smoke-tested, runbook written |
| 11 | [Production validation & PHP retirement](phase-11-production-validation.md) | Medium | 10 | Parallel-run diff sign-off; cutover; legacy code deleted |

### Next plan (after phase 11 — not part of the first migration)

| Item | Document | Complexity |
|------|----------|------------|
| Database-backed user & token storage (`database/` package: `UserRecord`/`UserTokenRecord`, ToolsDB, encrypted tokens at rest) | [15-next-plan-database-token-storage.md](../15-next-plan-database-token-storage.md) | Medium |

The phase-2 skeleton reserves the `src/main_app/database/` directory (empty package only — no
SQLAlchemy dependency, no imports) so the next plan drops in without restructuring.

## Sequencing rationale

- Phases 3→4→5→6 are strictly layered: OAuth tokens are a precondition for signed API calls;
  the upload endpoint is the composition of download + text + API services. Each layer is
  unit-testable before the next starts.
- Frontend work (7-8) comes after the JSON contract is stable so the JS is touched once.
- Hardening (9) is a consolidation phase — the fixes themselves are implemented *within* phases
  3-8 (they are cheaper to build in than to retrofit); phase 9 verifies and closes gaps.
- Deployment (10) precedes retirement (11) with a parallel-run window; no big-bang cutover.

## Global completion criteria

1. Functional-equivalence acceptance criteria met ([12-testing-strategy.md §12.5](../12-testing-strategy.md)).
2. Zero High/Medium security findings reproducible on the Flask app.
3. Toolforge Python webservice stable for the observation window defined in phase 11.
4. Maintainer sign-off on the disposition of legacy features (Open Questions Q1-Q10 resolved).

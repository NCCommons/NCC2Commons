# Phase 7 — API Routes & Frontend Integration

**Complexity:** Medium — **Depends on:** Phase 6

## Objectives
Wire the browser side to the Flask backend: finalize all JSON endpoints, port/adjust the JS, and
provide transition aliases so old URLs keep working.

## Scope / tasks
1. Finalize public proxies (started in phase 4): `/api/get_text`, `/api/get_img_info` + aliases
   `/ncc_to_c/apis/get_text.php`, `/ncc_to_c/apis/get_img_info.php` (same query params, same
   bodies).
2. Port JS to `app/static/js/`:
   - `ncc.js`, `info.js`, `auto_comp.js`: **unchanged** except endpoint constants if aliases are
     dropped (keep aliases for now).
   - `up2.js`: `upload_api()` → `POST /api/upload` with
     `X-CSRFToken` (read from a `<meta name="csrf-token">` tag rendered by the base template) and
     JSON/form body `{filename, comment}`; drop the `url` param (server resolves) unless phase 6
     kept it; delete dead `save_it()`; keep all DOM id conventions and retry-free sequential loop
     (parity).
   - Extract duplicated `idElement_err()` into `common.js` (optional).
3. Transition aliases for auth URLs: `/ncc_to_c/auth.php?a=login|callback|logout` → new routes
   (301/302 or direct handling), so bookmarks and the registered OAuth callback keep working
   until phase 11.
4. `utils/cdn.py`: port `get_host()` health check with per-process TTL cache (30 min) instead of
   per-request static cache.

## Deliverables
- A browser pointed at the Flask dev server can run the complete flow with mocked wikis
  (Playwright/manual), and against real wikis with a logged-in test account.

## Testing requirements
- Integration: alias routes return identical payloads to canonical routes.
- Contract tests: for each JS fetch call, a test asserting method/URL/params/response-shape
  (guards future JS/Python drift).
- Manual browser checklist: autocomplete, get files, table rendering, per-row states.

## Risks
- **R:** relative URL assumptions in JS (`auth.php`, `apis/…` resolved against `/ncc_to_c/`) break
  under new paths. *Mitigation:* aliases + template-rendered absolute URLs via `url_for`.
- **R:** JSONP autocomplete (auto_comp.js) unaffected by backend — verify CSP (if introduced)
  allows `nccommons.org` script sources.

## Completion criteria
- [ ] Full flow works end-to-end in a browser against the Flask app; [ ] aliases verified;
- [ ] `save.php`/`mass/files` dead references gone.

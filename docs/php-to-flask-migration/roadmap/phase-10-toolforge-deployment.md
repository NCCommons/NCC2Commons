# Phase 10 — Toolforge Deployment

**Complexity:** Medium — **Depends on:** Phase 9

## Objectives
Run the Flask app as the tool's public webservice on Toolforge Kubernetes, with runbook and
rollback ready.

## Scope / tasks
1. Repository/branch prep: deployment layout per
   [11-toolforge-deployment.md §11.2](../11-toolforge-deployment.md) (`~/www/python/src`).
2. Confirm runtime: `webservice --help` → available `python3.x` (Q9); pin in docs.
3. Generate secrets: run `scripts/generate_secret.py` on the tool account → append `session_key`
   to `~/confs/OAuthConfig_commons_new.ini` (0600); confirm `INIFILE` injection method (Q8):
   `webservice --backend=kubernetes python3.11 start --env INIFILE=…` or manifest `env:`.
4. OAuth consumer registration check (Q3/Q10): callback URL compatibility — if the registered
   callback is exactly `https://ncc2commons.toolforge.org/ncc_to_c/auth.php?a=callback`, either
   keep the alias route permanently (cheapest) or update the registration on Meta to also allow
   `/auth/callback`.
5. Deploy sequence (staged):
   - **Preferred:** if a second (staging) tool account can be requested in advance, deploy the
     Flask app there first and run the full live checklist + parallel-run diffs against the PHP
     production tool with zero downtime; only then switch `ncc2commons.toolforge.org` over.
   - Single-tool fallback: `webservice stop` (PHP) → `webservice --backend=kubernetes python3.11 start --env …`
   - immediate smoke: `/healthz`, `/`, `/toolinfo.json` (route or static), login round-trip with
     maintainer account, one test upload (small, freely licensed, deletable).
   - monitor `~/uwsgi-web.log`, `webservice status`, memory during a real multi-file import.
6. Rollback drill: `webservice stop && webservice --backend=kubernetes php8.2 start` — verify PHP
   tree still intact and functional (it is untouched until phase 11).
7. Runbook document: start/stop/logs/env/secret-rotation (consumer secret + session_key),
   quota cleanup (`~/tmp`, `jobs` dir retention), known limits (upload size, worker count).

## Deliverables
- Live Python webservice; runbook; executed rollback drill; smoke-test record.

## Testing requirements
- Manual live checklist from [12 §12.4](../12-testing-strategy.md) (login, upload, description-text
  diff vs PHP-produced upload, logout, dark mode, autocomplete, mobile layout).
- Observe one full import job of ≥ 5 files (the real workload shape).

## Risks
- **R:** uwsgi worker starvation during long sequential uploads (each upload holds a worker for
  download+upload duration). *Mitigation:* measure; tune harakiri/timeouts; if problematic,
  cap file size and document.
- **R:** `requirements.txt` build failure on Toolforge (wheel availability). *Mitigation:* all
  chosen deps are pure-python/mostly wheels; pre-test with `webservice … shell` + fresh venv.
- **R:** INIFILE not injected → app fails fast at startup (by design) — visible in logs
  immediately.

## Completion criteria
- [ ] Public URL serves the Flask app; [ ] smoke + live upload verified; [ ] rollback drill
  executed successfully; [ ] runbook committed.

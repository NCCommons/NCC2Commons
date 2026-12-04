# Phase 9 — Testing & Security Hardening

**Complexity:** Medium — **Depends on:** Phases 2-8 (consolidation)

## Objectives
Close the test matrix, verify every audit mitigation, and remove transition crutches that weaken
security.

## Scope / tasks
1. Complete the suite per [12-testing-strategy.md](../12-testing-strategy.md): unit ≥ 90 %,
   every route happy + error paths, all golden parity tests.
2. Security regression tests, one per finding: S1 (SSRF allowlist incl. redirect re-validation),
   S2 (CSRF: missing/forged/replayed tokens rejected; upload is POST-only now — **drop the GET
   alias here**), S3 (TLS verify: assert no `verify=False` anywhere via lint rule + test),
   S4 (no plaintext cookie/session fallback), S5/S6 (XSS escaping), S7 (temp path outside served
   tree), S8 (logout fixed redirect), S9 (no token material in any response — scan test),
   S10 (`login_required` on upload), S11 (temp/job cleanup), S12 (debug off: `?test` no longer
   flips verbosity — keep `test` param only as a harmless UI flag), S13 (validation allowlists),
   S15 (error JSON contains no exception internals).
3. Hardening config pass:
   - Session cookies: `Secure`, `HttpOnly`, `SameSite=Lax`; session lifetime decision (Q5).
   - Security headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`, minimal CSP allowing
     CDN hosts + nccommons JSONP (`after_request` hook or Flask-Talisman if justified).
   - Rate limiting consideration for `/api/upload` (in-process counter per session; Toolforge has
     no shared store — document limits of this approach).
   - Request body size cap (`MAX_CONTENT_LENGTH`) even though uploads are URL-based.
4. Static analysis in CI: `ruff`, `bandit`, `pip-audit`.
5. Remove dead code paths carried over for parity (GET upload alias, `by=url` self-hosted branch
   if unused, `test` display-error behavior).

## Deliverables
- Green hardened build; security test report mapping tests → audit finding IDs.

## Testing requirements
- The security suite **is** this phase's deliverable; plus a full regression run of phases 3-8
  suites.

## Risks
- **R:** CSP breaks CDN/JSONP. *Mitigation:* report-only mode first (`Content-Security-Policy-
  Report-Only`), enforce in phase 11 after observing.

## Completion criteria
- [ ] All S1-S13 mitigations covered by failing-if-removed tests; [ ] bandit/pip-audit clean
  (or waivers documented); [ ] coverage targets met.

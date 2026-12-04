# Phase 1 — Repository Analysis & Baseline Documentation

**Complexity:** Low — **largely completed by this documentation set.**
**Depends on:** —

## Objectives
- Understand the full PHP implementation, separate active from legacy code, and record the
  behavior that the migration must preserve.
- Capture machine-checkable baselines *while the PHP app still runs*.

## Scope / tasks
1. Static analysis of all 30 source files — **done**: see
   [01](../01-existing-architecture.md), [02](../02-functional-inventory.md),
   [03](../03-authentication-oauth.md), [04](../04-mediawiki-api-integration.md),
   [05](../05-file-upload-workflow.md), [06](../06-frontend-analysis.md).
2. Security audit — **done**: [07](../07-security-audit.md).
3. Resolve/record unknowns — **done** (list): [Open Questions Q1-Q10](../14-recommendations-and-open-questions.md).
4. **Golden-output capture (remaining actionable task, needs server/PHP access):**
   - Run `make_file_text()` over 8-15 representative nccommons file descriptions (via
     `ncc_to_c/tests/test_text.php` or `php -r`) and store outputs in `tests/parity/golden/`.
   - Save example JSON responses of `apis/get_img_info.php` (existing / missing / redirect cases)
     and one real `action=upload` success + one `warnings` response (redacted).
   - Record **raw HTTP fixtures** (request + response pairs) of the proxy endpoints and one real
     Commons `meta=tokens` + `action=upload` exchange, replayable with the `responses` library in
     phases 4-6 (recorded-fixture testing, not just hand-written mocks).
   - Screenshot/DOM snapshots of `index.php` and `up2.php` states (checking / success / error /
     warning rows).
5. Copy the production INI **schema** (keys only, no values) into the updated
   `confs/OAuthConfig.ini.example` draft (answers Q1).

## Dependencies
- Read access to the Toolforge tool account (for step 4) — the repo alone is insufficient.

## Deliverables
- This documentation set (14 docs + roadmap).
- `tests/parity/golden/` baseline corpus committed to the repo (or attached to the migration branch).

## Testing requirements
- None (analysis phase). Golden files themselves become test fixtures.

## Risks
- **R:** golden capture forgotten after PHP retirement → parity unverifiable. *Mitigation:* step 4
  is a hard exit criterion.
- **R:** maintainer unavailable to answer Q1-Q10. *Mitigation:* proceed with documented
  assumptions; each assumption is tagged **[A]** and revisited in phase 11.

## Completion criteria
- [x] Architecture, inventory, auth, API, upload, frontend, security documents written.
- [ ] Golden-output corpus captured and committed.
- [ ] Open questions sent to maintainer.

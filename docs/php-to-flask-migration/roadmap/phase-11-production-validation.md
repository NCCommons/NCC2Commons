# Phase 11 — Production Validation & PHP Retirement

**Complexity:** Medium — **Depends on:** Phase 10

## Objectives
Prove functional equivalence in production, then retire the PHP implementation and its legacy
surface.

## Scope / tasks
1. **Parallel-run window** (≥ 1-2 weeks of real usage, or a representative scripted session if
   traffic is low — **[A]** traffic volume unknown):
   - Flask app is primary; PHP kept startable for instant rollback.
   - Diff harness: same inputs through both stacks (per
     [12 §12.6](../12-testing-strategy.md)): page HTML (normalized), proxy JSON, and one
     side-by-side test upload's Commons description text (byte diff).
   - Collect deviations; classify each as *bug* (fix) or *intentional change* (record in sign-off
     table: e.g. POST+CSRF upload, escaped title, fixed logout redirect, no `?test` debug output,
     meaningful upload comment).
2. **User-visible notices**: brief banner/README note about the rework (optional, maintainer's
   call); update `toolinfo.json` if URLs changed.
3. **Legacy removal** (after sign-off):
   - Already deleted by maintainer: `oauth.php` (`3d2fffb`), `auth/api.php` (`97ffadc`) — verify
     removal from the **deployed server copy** too, not just the repo.
   - Delete remaining `public_html/` PHP tree, `up.php`, `tests/test_text.php`, `.lighttpd.conf`,
     `composer.*`, `vendor/`, `generate-key.php`.
   - Remove transition aliases (`*.php` routes) once bookmarks/monitoring no longer need them —
     **except** the OAuth callback alias if the consumer registration still points at it (Q10).
   - Remove CSP report-only → enforcing.
   - Clean server-side leftovers: `public_html/files/`, `jobs/` archives (after backing up any
     job logs worth keeping).
4. **Docs & repo hygiene**: README rewritten for the Flask app; this migration doc set linked from
   README; `.gitignore` updated; CI badges.
5. **Sign-off record**: checklist mapping every feature F1-F15 to its verified Python equivalent,
   every S-finding to its regression test, and every intentional deviation to maintainer approval.

## Deliverables
- Production-only Flask app; PHP deleted from the deployment (kept in git history);
  signed equivalence record.

## Testing requirements
- Parallel-run diffs (above); full regression suite re-run on the deployed commit; 48 h log review
  for anomalous 5xx/4xx patterns.

## Risks
- **R:** rare edge-case wikitext shapes produce different descriptions (regex quirks). *Mitigation:*
  golden corpus from phase 1 + diff of live uploads during parallel run.
- **R:** users' 2-year encrypted cookies become invalid at cutover → everyone must re-login once.
  **[A]** acceptable; announce in advance (session tokens can't be transparently converted —
  different crypto/keys).
- **R:** OAuth consumer callback mismatch locks out login. *Mitigation:* phase-10 item 4 resolves
  this **before** cutover.

## Completion criteria
- [ ] Parallel-run deviations all classified & resolved; [ ] legacy files deleted;
- [ ] 2 weeks error-free production operation (or maintainer-accepted shorter window);
- [ ] sign-off record committed → **migration complete**.

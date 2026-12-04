# Phase 5 — File Download & Processing Services

**Complexity:** Medium — **Depends on:** Phase 4 (`raw_text`)

## Objectives
Port `downloadFile()` (fixed) and `make_file_text()` (exact), plus job logging.

## Scope / tasks
1. `services/download_service.py`:
   - `download(url, *, max_bytes, dest_dir) -> Path`
     - `validate_url()`: scheme `https` only; host in allowlist `{nccommons.org}` (config);
       parsed with `urllib.parse`; **fixes S1**.
     - `requests.get(stream=True)` + `shutil.copyfileobj` in chunks; abort past `max_bytes`
       (default 100 MB, config) — **fixes S14**.
     - `allow_redirects=False`; on 3xx, re-validate the Location host/scheme, max 3 hops.
     - TLS verification ON (default) — **fixes S3**.
     - Write into `tempfile.TemporaryDirectory` rooted at `Config.TMP_DIR` (never the served tree)
       — **fixes S7**; context-managed by the caller so cleanup is deterministic — **fixes S11**.
     - Post-download sniff: first bytes must match image magic numbers consistent with
       jpg/png/gif (aligns with the client-side extension regex; configurable strictness).
   - Optionally `resolve_image_url(filename)`: server-side `imageinfo()` lookup so the client no
     longer needs to pass `url` at all (preferred S1 kill; keep accepting a validated `url` during
     transition).
2. `services/filetext_service.py` — **1:1 port of `ncc_to_c/text.php`**:
   - filename normalize (trim, ` `→`_`, strip leading `File:`);
   - fetch raw description via `mediawiki_service.raw_text`;
   - insert `* [https://nccommons.org/wiki/File:<name> nccommons.org] \n*` after `|Source =`
     (exact offset semantics: search substring `|Source =`, insert at index+10), else append
     `\n\n* <link>\n`;
   - PD-medical branch: remove `{{CC-BY-NC-SA-3.0}}`, replace `|Permission =` with
     `|Permission ={{PD-medical}} `;
   - strip `\[\[Category:(.*?)\]\]` (same non-greedy regex — keep PHP semantics, incl. its
     lowercase-miss quirk, unless Q-parity says otherwise);
   - append `[[Category:Files imported from NC Commons]]\n`;
   - decide behavior when the fetch fails: PHP produced a degraded text (link+category only).
     **[R]** return an explicit error instead, and surface it per-row; record as an intentional
     deviation in phase 11 sign-off (or keep degraded parity if maintainer prefers).
3. `services/joblog_service.py`: `log_files_to_json(title, files)` → `uuid4().json` under
   `Config.JOBS_DIR` (non-served), `files` split on `\r\n` (log.php parity), best-effort (errors
   logged, never fail the request).

## Deliverables
- Three services with full unit coverage; golden-file parity for `make_file_text`.

## Testing requirements ([12 §12.3 #1,#7,#10](../12-testing-strategy.md))
- Golden tests: every phase-1 fixture byte-identical to PHP output.
- Download: allowlist rejection (http, other host, redirect off-host), size cap abort, streaming
  (memory profile test optional), tempdir cleanup on success/exception, magic-byte rejection.
- Joblog: JSON shape, `\r\n` split, write failure contained.

## Risks
- **R:** hidden differences in PHP string offsets (`substr_replace` at +10 assumes exactly
  `|Source =` with one space). *Mitigation:* golden fixtures include `|Source=` (no space) and
  `|Source  =` variants to pin behavior.
- **R:** nccommons image URLs redirect to a CDN host not in the allowlist. *Mitigation:* capture
  real redirect chains in phase 1 and extend the allowlist accordingly.

## Completion criteria
- [ ] 100 % golden parity; [ ] all S1/S3/S7/S11/S14 mitigations implemented and tested;
- [ ] no filesystem writes outside configured dirs (test asserts).

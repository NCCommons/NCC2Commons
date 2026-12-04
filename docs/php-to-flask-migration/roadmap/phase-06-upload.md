# Phase 6 — File Upload Functionality

**Complexity:** High — **Depends on:** Phases 3, 4, 5

## Objectives
Compose the end-to-end upload endpoint (`auth/upload.php` → `POST /api/upload`) with full JSON
parity for `up2.js` and all security gates in place.

## Scope / tasks
1. `blueprints/api/routes.py::upload()`:
   - `POST` only (transition alias may accept GET during phase 7 behind a flag — removed in 9);
     `@login_required` (session access token + verified username — fixes S10); CSRF-protected
     (fixes S2).
   - Inputs: `filename` (validated: MediaWiki title charset, length ≤ 240, `File:` prefix
     tolerated/stripped consistently with `text.php`), `comment` (length-capped; note the JS sends
     the literal `'comment'` — consider a meaningful default like
     `Imported from nccommons.org via NCC2Commons`, flagged as intentional change), optional
     `url` (allowlist-validated) or server-side resolution via
     `download_service.resolve_image_url(filename)`.
   - Orchestration (mirrors upload.php order, with fixes):
     1. `text = filetext_service.make_file_text(filename)`
     2. `token = mediawiki_service.csrf_token()`
     3. `with tempfile…: path = download_service.download(url)`
     4. `resp = mediawiki_service.upload(filename, text, comment, fileobj=open(path,'rb'))`
     5. return `jsonify(resp)` — **passthrough**: `{"upload":…}` / `{"error":…}` exactly as
        Commons answered (parity with upload.php:120-129 incl. the `{"error":{code,info}}` and
        `{"error":"Invalid"}`/`{"error":"Failed to upload the file"}` legacy shapes mapped from
        the corresponding failure points).
   - All temp cleanup via context manager (fixes S11).
   - Structured log line per attempt: username, filename, result/warning codes (audit trail).
2. `by=url` legacy branch (upload.php:95-97 — Commons fetches from the tool's own `/files/`):
   **do not port** unless Q6 says it is still used; if kept, serve the temp copy from a
   short-lived signed route instead of a public dir.
3. Concurrency guard: reject if the same session already has N in-flight uploads (uwsgi worker
   protection; PHP had none — document as intentional, low-risk improvement).

## Deliverables
- `POST /api/upload` with mocked-wiki integration tests green and JSON contract frozen.

## Testing requirements ([12 §12.3 #2,#8,#9](../12-testing-strategy.md))
- Success path: assert multipart fields (`action,format,filename,comment,text,token` + `file`
  part), response passthrough.
- Warning path (`result:"Warning"`, `warnings.exists`/`was-deleted`) passthrough — drives
  `upload_Success` JS branches.
- Error paths: empty/invalid filename → `{"error":"Invalid",…}` shape; download failure;
  Commons `error` object; csrf fetch failure → clean JSON error, no 500 HTML.
- Security: anonymous → 401/403 JSON; missing CSRF → 400; GET → 405 (after transition).
- Temp dir empty after every test (leak assertion).

## Risks
- **R:** multipart + OAuth1 signature mismatch vs PHP's CURLFile behavior (MediaWiki expects form
  fields signed, file bytes not). *Mitigation:* one live upload with the maintainer's test file
  early in this phase; compare against a PHP-produced upload of the same file (description text
  diff).
- **R:** large-file uploads exceed uwsgi/Toolforge limits. *Mitigation:* measure biggest realistic
  nccommons file in phase 1; set `MAX_DOWNLOAD_BYTES` and upload timeout accordingly; document
  limit in UI (new, small footer note).

## Completion criteria
- [ ] JSON parity tests green; [ ] live single-file upload verified once;
- [ ] S2/S10/S11 fixes regression-tested; [ ] description text of live upload byte-identical to
  PHP-produced equivalent.

# Phase 4 — MediaWiki API Service

**Complexity:** Medium — **Depends on:** Phase 3 (needs a working `OAuth1Session` factory)

## Objectives
Centralize every MediaWiki/nccommons HTTP interaction (inventory A1-A9 in
[04-mediawiki-api-integration.md](../04-mediawiki-api-integration.md)) in one tested service layer.

## Scope / tasks
1. `services/mediawiki_service.py`:
   - `MediaWikiService(access_token=None)` building an `OAuth1Session` (signed) or plain
     `requests.Session` (public proxies); shared timeout defaults (5 s proxies, 30 s API,
     configurable upload timeout); bounded retry (3× on network/5xx with backoff; none on 4xx).
   - `csrf_token()` — `action=query&meta=tokens&format=json` → `query.tokens.csrftoken`;
     **explicit error** (domain exception) when absent, replacing upload.php's silent `null`.
   - `upload(filename, text, comment, fileobj=None, file_url=None)` — multipart `files={"file":
     (filename, fileobj)}` when streaming a file object, else `data["url"]=file_url`; returns the
     parsed JSON **unchanged** (passthrough parity for `up2.js`).
   - `imageinfo(title)` — POST to `https://nccommons.org/w/api.php` with the exact params of
     `get_img_info.php:47-53` (`prop=imageinfo&iiprop=url&formatversion=2`, `File:` prefixing);
     passthrough JSON.
   - `raw_text(title)` — GET `https://nccommons.org/wiki/<quote(title)>?action=raw`; returns text;
     URL-encoding fix (S16); raises on HTTP error instead of returning `'{}'` (route layer maps to
     the legacy error body if parity demands).
   - `page_exists(title)` — optional port of api.php `find_exists()` (only if Q2 keeps it).
2. User-Agent policy: `Config.USER_AGENT` on every outbound call (parity with `$usr_agent` /
   `$gUserAgent`).
3. Route stubs `GET /api/get_text`, `GET /api/get_img_info` + transition aliases
   `/ncc_to_c/apis/*.php` (public, no auth — same as today).

## Deliverables
- Service + two public proxy routes with wire-shape parity.

## Testing requirements
- Unit (mocked): CSRF success/missing; upload param assembly (with/without file/url); imageinfo
  param parity incl. `File:` prefix; raw_text quoting (`#`, spaces, unicode); retry/backoff;
  timeout propagation; UA header present.
- Integration: proxy endpoints return the mocked wiki body **byte-identically** (get_text as raw
  text; get_img_info as JSON passthrough) — golden files from phase 1.

## Risks
- **R:** multipart signing subtleties (OAuth body-hash not used by MediaWiki; params must be
  signed — oauthlib signs form fields automatically when using `data=`, but **not** `files=`
  contents, which matches PHP behavior where only POST fields were signed via
  `sign_request('POST', $apiUrl, $post + $headerArr)` including `token` etc.). *Mitigation:* one
  early live upload test (phase 6) confirms signature validity.
- **R:** nccommons.org rate limits/UA filtering. *Mitigation:* keep tool UA, sequential client
  loop unchanged.

## Completion criteria
- [ ] All A4-A8 interactions implemented and unit-tested; [ ] proxy parity tests green;
- [ ] no direct `requests` calls outside this service (enforced by review checklist).

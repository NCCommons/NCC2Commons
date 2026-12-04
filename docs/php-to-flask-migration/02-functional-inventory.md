# 2. Complete Functional Inventory

Every user-facing feature and backend operation found in the repository. **[V]** = verified by
reading the implementation; line numbers refer to the current working tree.

## 2.1 Feature inventory table

| # | Feature | Purpose | Entry point | Related files | JS deps | Auth required | External services | Output |
|---|---------|---------|-------------|---------------|---------|---------------|-------------------|--------|
| F1 | Root redirect | Send `/` to the tool UI | `public_html/index.php` (2 lines) | — | — | No | — | HTTP 302 → `ncc_to_c/index.php` |
| F2 | Main page & file list form | Enter an NC Commons page title, fetch its file list, edit it, start the import | `ncc_to_c/index.php` | `header.php`, `auth/user_infos.php`, `helps/*` | `ncc.js` (get_files), `auto_comp.js` (autocomplete) | View: no. **Submit button disabled when `$username == ''`** (except localhost) `index.php:28-30` | nccommons.org API (browser-direct JSONP for autocomplete) | HTML form (POST → `up2.php`) |
| F3 | Title autocomplete | jQuery-UI autocomplete of nccommons page titles | browser → `https://nccommons.org/w/api.php` (JSONP, `list=allpages&apfrom=`) | `js/auto_comp.js` | — | No | nccommons.org | JSONP consumed by jQuery-UI |
| F4 | Page text proxy | Server-side fetch of raw wikitext for a title | `ncc_to_c/apis/get_text.php?title=…` | — | `ncc.js` (`get_files_api`) | **No** (public proxy) | `https://nccommons.org/wiki/<title>?action=raw` | Raw wikitext echoed as-is (`Content-type: application/json` header, but body is wikitext — mismatch **[V]**) |
| F5 | Image info proxy | Server-side nccommons API query returning image URL / missing flag | `ncc_to_c/apis/get_img_info.php?title=…` | — | `info.js` (`check_image_exist`) | **No** (public proxy) | `https://nccommons.org/w/api.php` (`action=query&prop=imageinfo&iiprop=url&formatversion=2`) | JSON passthrough |
| F6 | Import job page & progress table | Render one row per file; drive check→upload loop; log the job | `ncc_to_c/up2.php` (POST `title`, `files`, optional `test`) | `header.php`, `log.php`, `text.php` (indirect) | `info.js` (`do_files`), `up2.js` (`up_files`) | Auto-start script only emitted if `$username != ''` or localhost (`up2.php:109`) | — | HTML table; `jobs/<uniqid>.json` side effect |
| F7 | Job logging | Persist `{title, files[]}` for auditing / (historically) a worker | `ncc_to_c/log.php::log_files_to_json()` | called from `up2.php:100`, `up.php:31` | — | No | — | File `jobs/<uniqid>.json` (relative to CWD = `ncc_to_c/`) |
| F8 | OAuth login (initiate) | Get request token + redirect to Commons authorize page | `ncc_to_c/auth.php?a=login` → `auth/login.php` | `auth/config.php`, `mediawiki/oauthclient` | — | No | `https://commons.wikimedia.org/w/index.php?title=Special:OAuth/initiate` | HTTP 302 to authorize URL; request token in PHP session |
| F9 | OAuth callback | Exchange verifier → access token; identify user; set encrypted cookies | `ncc_to_c/auth.php?a=callback&oauth_verifier=…` → `auth/callback.php` | `auth/helps.php` (`add_to_cookie`), oauthclient `complete()`/`identify()` | — | No (this *establishes* auth) | Commons `Special:OAuth/token`, `Special:OAuth/identify` | Cookies `access_key`, `access_secret`, `username`; redirect → `/$tool_folder/index.php` |
| F10 | Logout | Destroy session, expire the 3 cookies, go back | `auth.php?a=logout` → `auth/logout.php` | — | navbar links | No | — | 302 → `HTTP_REFERER` (fallback `/index.php`) |
| F11 | Per-page auth state | Decrypt `username` cookie → global `$username`; clear cookies when tokens missing; localhost falls back to `$_SESSION['username']` | `auth/user_infos.php` (included by `ncc_to_c/header.php:15`) | `auth/helps.php`, `auth/config.php` | navbar JS in `header.php:139-150` | — | — | `$username` global; hidden `<span id='myusername'>` |
| F12 | **File upload to Commons** | Download file from nccommons, transform wikitext, upload to Commons as the OAuth user | `ncc_to_c/auth.php?a=upload&by=file&filename=…&comment=…&url=…` → `auth/upload.php` | `text.php::make_file_text()` (only via `ncc_to_c/auth.php`), `helps.php`, oauthclient | `up2.js::upload_api/start_up` | **Yes** — access token read from encrypted cookies; no server-side gate, invalid tokens fail at the API call | nccommons.org (raw text + file download), Commons API (`meta=tokens`, `action=upload`) | JSON (`{"upload":{…}}` or `{"error":…}`) |
| F13 | Wikitext transformation | Prepare original file description for Commons: inject nccommons source link after `\|Source =`, `{{PD-medical}}` → strip `{{CC-BY-NC-SA-3.0}}` & fill Permission, remove all `[[Category:…]]`, append `[[Category:Files imported from NC Commons]]` | `ncc_to_c/text.php::make_file_text()/get_from_nc_commons()` | used by `auth/upload.php:70`, tested by `tests/test_text.php` | — | No | `https://nccommons.org/wiki/File:<name>?action=raw` via `file_get_contents` | string |
| F14 | Dark/light mode | Bootstrap color-mode switcher | `helps/darkmode.php` + `helps/color-modes.js` | `header_nav.php` | — | No | — | UI only (localStorage `theme`) |
| F15 | Navbar / shared chrome | Site header, CDN selection with health check | `ncc_to_c/header.php`, `helps/header_nav.php` | — | inline JS in `header.php` | — | tools-static.wmflabs.org / cdnjs.cloudflare.com | HTML |
| F16 | Legacy OAuth demo — **DELETED** (commit `3d2fffb`) | Standalone Hello-World: authorize/edit-talk-page/identify/testspecial | ~~`public_html/oauth.php?action=…`~~ | none (self-contained) | — | session-based | configurable wiki by `SERVER_NAME` (mdwiki/ncc2commons/nccroptool) | HTML debug output |
| F17 | Legacy JSON API — **DELETED** (commit `97ffadc`) | `?do=upload` (local file **or** URL) and `?do=exists` (File: page existence on target wiki) | ~~`auth/api.php`~~ | `load.php` (`?a=api` — removed from whitelist in `f9e0cfc`) | none found | Reads `$_SESSION['access_key']` — **never set by callback.php ⇒ broken in the active flow** **[V]** | Commons API | JSON |
| F18 | Legacy simple upload page | Older version of F6 without per-file checks | `ncc_to_c/up.php` | `log.php`, `header.php` | loads `up2.js` but no auto-start | — | — | HTML |
| F19 | Key generation (CLI) | Create a new Defuse `secret-key.txt` (0600), refuse to overwrite | `generate-key.php` | vendor | — | — | — | file |
| F20 | Text-transform test harness | Browser form to run `make_file_text()` on a filename | `ncc_to_c/tests/test_text.php` | `text.php` | — | **No** | nccommons.org | raw text echo |

## 2.2 Input parameters per active endpoint **[V]**

| Endpoint | Method | Parameters | Validation |
|---|---|---|---|
| `ncc_to_c/index.php` | GET | `start`, `test`, `title`, `files` | `title` → `htmlentities` for the input value only |
| `ncc_to_c/up2.php` | POST (also GET-able) | `title`, `files` (`\n`-separated, `\|` stripped), `test` | per-file `htmlspecialchars` + `trim`; **`title` unescaped** (XSS, see audit) |
| `apis/get_text.php` | GET | `title` | `FILTER_SANITIZE_STRING` (deprecated); interpolated into URL without encoding |
| `apis/get_img_info.php` | GET | `title`, `test` | `FILTER_SANITIZE_STRING`; `File:` prefix auto-added |
| `auth.php?a=login` | GET | `test` (propagated into callback URL) | whitelist on `a` |
| `auth.php?a=callback` | GET | `oauth_verifier` (required), `test`, `return_to` (read but unused) | verifier passed to oauthclient |
| `auth.php?a=upload` | GET (JS) | `a=upload`, `by` (`file`\|`url`), `filename`, `comment`, `url` | `FILTER_SANITIZE_STRING` on filename/comment; `url` **unvalidated** (SSRF) |
| `auth.php?a=logout` | GET | — | — |

## 2.3 Error-handling behavior **[V]**

- `auth/config.php:11-23` — 500 + plaintext message if INI unreadable / missing consumer keys.
- `auth/upload.php` — `{"error":"Invalid",…}` when `url` empty (line 84); `{"error":"Failed to
  upload the file"}` when the OAuth call returns falsy (line 112); `{"error":{…}}` when the Commons
  API responds with an `error` object (line 120); otherwise the raw API JSON is echoed. Temp file
  is **not** unlinked on the error paths (lines 110-123 `exit` before `unlink` at 125).
- `apis/get_text.php` / `get_img_info.php` — cURL failure → `error_log` + return `'{}'`;
  `get_img_info.php` also catches exceptions and echoes `json_encode(["Exception"=>$e])` (serializes
  poorly; leaks internals).
- JS (`up2.js`) — per-row: `data.error` → red `false: <code>: <info>`; `upload.result=="Success"`
  → green + "New file" link to Commons; warnings (`exists`, `was-deleted`) → `false, warnings: …`.
  Network errors resolve (not reject) and are displayed as `false: Error occurred`.
- PHP fatal errors surface to the client whenever `?test` is present or on localhost
  (`display_errors` toggles in `index.php:5-9`, `up2.php:5-9`, `auth.php:3-7`, `load.php:3-7`).

## 2.4 Feature-parity checklist for the migration

The Python app must reproduce, at minimum: F1, F2, F3 (unchanged JS), F4, F5, F6, F7 (decide
keep/drop — [Open Question Q4](14-recommendations-and-open-questions.md)), F8, F9, F10, F11, F12,
F13 (exact string transforms — unit-testable from `text.php`), F14, F15.
F16/F17 are now **deleted from the repo** (commits `3d2fffb`, `97ffadc`); F18 (`up.php`) remains
and is recommended **not** to be migrated — confirm with the maintainer
([Open Question Q2](14-recommendations-and-open-questions.md)).

# 5. File Processing & Upload Workflow

Complete lifecycle of one file, from user selection to Commons, with every transformation step
verified in source. Line numbers refer to the current working tree.

## 5.1 Lifecycle overview

```mermaid
flowchart TD
    A[User enters page title on index.php] --> B[js/ncc.js get_files → apis/get_text.php]
    B --> C[Regex-extract File:*.jpg/png/gif/jpeg names into textarea]
    C --> D[User edits list, submits POST → up2.php]
    D --> E[up2.php: strip '|' chars, split lines, render table rows]
    E --> F[log.php: jobs/uniqid.json side-effect]
    E --> G[js/info.js do_files: per file → apis/get_img_info.php]
    G -->|exists + imageinfo url| H[Mark span name=toup url=… idt=row]
    G -->|missing| I[Row error: 'File not exists in nccommons']
    H --> J[js/up2.js up_files → start_up → GET auth.php?a=upload&by=file&filename&comment&url]
    J --> K[auth/upload.php]
    K --> L[Decrypt access_key/access_secret cookies]
    L --> M[identify — result ignored]
    M --> N[Fetch CSRF token from Commons API]
    N --> O[make_file_text: fetch + transform original description wikitext]
    O --> P[downloadFile url → public_html/files/downloaded_file_XXXXXX]
    P --> Q{by == 'url'?}
    Q -->|no active path| R[multipart CURLFile upload to Commons action=upload]
    Q -->|yes dead path| S[upload by url pointing at tool's own /files/ copy]
    R --> T{result ok?}
    T -->|error| U[JSON error echoed — tmp file NOT deleted]
    T -->|success| V[unlink tmp file, echo Commons JSON]
    V --> W[JS renders Success / New file link / warnings]
    U --> W
```

## 5.2 Step-by-step detail

### 1. Source selection
- Files are **never uploaded from the user's machine**. The only file source is a URL on
  `nccommons.org` resolved server-side by A6 (`apis/get_img_info.php` → `imageinfo[0].url`, the
  direct `https://nccommons.org/w/index.php?title=Special:FilePath/…`-style URL returned by the
  API). The user only supplies names/titles. **[V]**
- Name extraction is client-side regex `File:(.*)\.(jpg|png|gif|jpeg)` in `js/ncc.js:12` — only
  these four extensions are ever offered; the textarea is free-form afterwards (users can type any
  name; the server does not re-validate extensions). **[V]**

### 2. Input validation (server side, `auth/upload.php`)
- `filename`, `comment`: `FILTER_SANITIZE_STRING` (strips/encodes tags; **deprecated in PHP 8.1**,
  not a real validator) — lines 62-63.
- `url`: **no validation whatsoever** (scheme, host, redirects all unrestricted) — line 60 +
  `downloadFile()` lines 34-57. Empty `url` → JSON `{"error":"Invalid"}` (lines 81-85).
- No MIME/extension/content checks; no size limit in code (only PHP/cURL defaults).
- No authentication check beyond possession of *some* token cookies (see
  [03 §Step 5](03-authentication-oauth.md)).

### 3. Remote download (`downloadFile`, upload.php:34-57)
- `tempnam(__DIR__ . '/../files', 'downloaded_file_')` → file created in
  **`public_html/files/`** (web-accessible) with a random-ish name. The directory is not in the
  repo and not in `.gitignore`; it must exist on the server or `tempnam` falls back to
  `/tmp` with a warning (**[A]** — behavior if missing is untested here).
- `CURLOPT_RETURNTRANSFER` → **entire file buffered in PHP memory**, then written with
  `file_put_contents` (lines 51-53). Memory limit = large-file ceiling.
- `CURLOPT_FOLLOWLOCATION` **true**, `CURLOPT_SSL_VERIFYPEER` **false** (lines 50, 47) → SSRF +
  MITM surface ([audit F1/F3](07-security-audit.md)).
- No content-type or size enforcement; no streaming.

### 4. Metadata processing (`make_file_text`, [`ncc_to_c/text.php`](../../public_html/ncc_to_c/text.php))
Executed only when the request entered through `ncc_to_c/auth.php` (function_exists guard,
upload.php:69-71). Exact transformations, in order:
1. `trim` filename; spaces → `_`; strip a leading `File:` (text.php:26-33).
2. `get_from_nc_commons()`: `file_get_contents("https://nccommons.org/wiki/File:$filename?action=raw")`
   (no URL-encoding of the filename — breaks for names containing `#`, `?`, `%`, non-ASCII is
   usually fine because PHP streams tolerate it, but `#` truncates). **[V]**
3. If `|Source =` exists: insert `* [https://nccommons.org/wiki/File:$filename nccommons.org] \n*`
   immediately after it (offset `start+10`); else append `\n\n* <link>\n` (text.php:12-19).
4. If text contains `{{PD-medical}}`: remove `{{CC-BY-NC-SA-3.0}}` and set
   `|Permission ={{PD-medical}} ` (text.php:37-40).
5. Remove **all** `[[Category:…]]` links via regex `/\[\[Category:(.*?)\]\]/` (non-greedy; does
   not catch `[[category:` lowercase or nested-bracket cases). (text.php:43)
6. Append `[[Category:Files imported from NC Commons]]\n` (text.php:46).

This function is **pure string logic on a fetched string** → trivially portable and unit-testable;
it is the single most important behavior to freeze with golden tests before migration
(see [12-testing-strategy.md](12-testing-strategy.md)).

### 5. Upload request construction (upload.php:73-104)
See [04 §4.4](04-mediawiki-api-integration.md) for the parameter table. Notes:
- `text` may be `""` when `get_from_nc_commons` failed silently (`file_get_contents` returns
  `false` → `strpos(false,…)` path still "works", producing a near-empty text with just the source
  link and category appended — **partial-failure produces broken descriptions rather than an
  error**). **[V]**
- The `by=url` branch rewrites the source URL to `$main_site/$tool_folder/files/<tmp_name>`
  (upload.php:95-97). **Confirmed bug [V]**: with the real INI values now known
  (`main_site = https://ncc2commons.toolforge.org`, `tool_folder = ncc_to_c`), the constructed URL
  is `https://ncc2commons.toolforge.org/ncc_to_c/files/<tmp_name>`, while `downloadFile()` writes
  to `public_html/files/` — served at `/files/<tmp_name>`, one segment off. `.lighttpd.conf`
  contains no active rewrite that could bridge this, so the `by=url` branch would give Commons a
  404 URL. It is dead in the JS flow (which always sends `by=file`) — additional evidence for
  dropping it in the migration ([Open Question Q6](14-recommendations-and-open-questions.md)).

### 6. Response handling (upload.php:106-129 + `js/up2.js`)
- Falsy cURL result → `{"error":"Failed to upload the file"}`.
- API-level `error` → `{"error":{code,info,…}}` passthrough; JS shows `false: <code>: <info>`.
- Success → Commons JSON `{"upload":{"result":"Success","imageinfo":{…}}}`; JS shows green
  "Success" + "New file" link to `https://<target_domain>/wiki/<file>`.
- Warnings (`result:"Warning"`, e.g. `exists`, `was-deleted`, `duplicate`) → JS shows
  `false, warnings: <json>`; the file may have a `filekey` for a follow-up (not implemented —
  warnings are terminal in this tool). **[V]**

### 7. Cleanup
- `unlink($tmp_file)` runs **only after** the success/error passthrough at line 125; the early
  `exit`s (lines 114, 122) skip it → **temp files accumulate in the web root on API errors**.
  Even on success, if `makeOAuthCall` returns falsy the file leaks (line 112-115 `exit`). **[V]**
- `jobs/*.json` files are never cleaned by anything in the repo. **[V]**

### 8. Error presentation to the user
Per-row DOM updates by `up2.js` (`idElement_err` red bold text; `#error_<i>`, `#success_<i>`,
`#new_<i>` toggles). No global summary, no server-side log of failures beyond PHP error log.

## 5.3 File-handling vulnerabilities & improvement opportunities

| Issue | Detail | Fix in Python **[R]** |
|---|---|---|
| Temp files in web root | `public_html/files/` served by lighttpd; names are `tempnam`-random but the directory is listable-or-guessable depending on server config; `by=url` mode *depends* on public exposure | Store under a non-served path (e.g. `~/tmp` or `tempfile.mkdtemp()`); drop the `by=url`-from-own-server trick |
| Whole-file memory buffering | `CURLOPT_RETURNTRANSFER` | Stream with `requests.get(..., stream=True)` + `shutil.copyfileobj` to disk |
| No size cap | unbounded download/upload | Enforce max bytes (e.g. 100 MB or Commons' chunk threshold) and read in chunks |
| Leak on error paths | `unlink` skipped | `try/finally` or `tempfile.TemporaryDirectory` per request |
| No content validation | any bytes accepted | Verify magic bytes/`Content-Type` against an image allowlist (jpg/png/gif per current extraction regex) |
| TLS verification off | MITM-able download whose content is published to Commons under a real user's name | `verify=True` (default) |
| Unencoded filenames in URLs | `#`/`?`/spaces break A7/A8 fetches | `urllib.parse.quote` |
| `FILTER_SANITIZE_STRING` | deprecated, misleading sense of safety | Explicit validation: MediaWiki title rules (`[^\\/:*?\"<>\\|]+`, length ≤ 240) |

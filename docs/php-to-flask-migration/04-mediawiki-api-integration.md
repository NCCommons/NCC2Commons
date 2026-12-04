# 4. MediaWiki API Integration Analysis

Every interaction with MediaWiki APIs in the repository, with signing mechanism and error handling.

## 4.1 Inventory of API interactions

| # | Caller (file:line) | Target | Transport | Auth/signing | Purpose |
|---|---|---|---|---|---|
| A1 | `auth/login.php:32` (`$client->initiate()`) | `https://<target_domain>/w/index.php?title=Special:OAuth/initiate` | oauthclient (cURL) | OAuth 1.0a, consumer-only signature | Obtain request token + authorize URL |
| A2 | `auth/callback.php:33` (`$client->complete()`) | `…/Special:OAuth/token` | oauthclient | OAuth 1.0a (request token + verifier) | Exchange for access token |
| A3 | `auth/callback.php:55`, `auth/upload.php:26` (`$client->identify()`) | `…/Special:OAuth/identify` | oauthclient | OAuth 1.0a (access token) | JWT identity (username) — **result ignored in upload.php** |
| A4 | `auth/upload.php:28-31` (`makeOAuthCall` GET) | `https://<target_domain>/w/api.php?action=query&meta=tokens&format=json` | oauthclient | OAuth 1.0a (access token) | Fetch **CSRF token** (`query.tokens.csrftoken`) |
| A5 | `auth/upload.php:106-111` (`makeOAuthCall(..., true, $data)`) | same `api.php` | oauthclient, POST multipart | OAuth 1.0a + `token=<csrftoken>` param | **`action=upload`** — file + text + filename + comment |
| A6 | `ncc_to_c/apis/get_img_info.php` (`get_url_params_result`) | `https://nccommons.org/w/api.php` | plain cURL POST | **none** (public wiki) | `action=query&prop=imageinfo&iiprop=url&formatversion=2&titles=File:<title>` — existence + direct image URL |
| A7 | `ncc_to_c/apis/get_text.php` (`get_url_result_curl`) | `https://nccommons.org/wiki/<title>?action=raw` | plain cURL GET | none | Raw wikitext of a page |
| A8 | `ncc_to_c/text.php:6` (`file_get_contents`) | `https://nccommons.org/wiki/File:<name>?action=raw` | PHP stream | none | Raw wikitext of the *file description page* (server-side, during upload) |
| A9 | `ncc_to_c/js/auto_comp.js` | `https://nccommons.org/w/api.php` | **JSONP from the browser** | none | `list=allpages&apfrom=<term>` autocomplete |
| A10 | `auth/api.php` (LEGACY) | `<target>/w/api.php` via oauthclient | session tokens (never set) | `do=upload`/`do=exists` (`action=query&titles=File:…` existence check) | dead in active flow |
| A11 | `public_html/oauth.php` (LEGACY demo) | domain by `SERVER_NAME` | hand-rolled `sign_request()` HMAC-SHA1 | `action=query&meta=userinfo`, `action=tokens&type=edit` (deprecated token API), `action=edit` (talk-page post), identify-JWT manual verify | not linked from UI |

`target_domain` = `commons.wikimedia.org`, `source_site` = `nccommons.org` — **confirmed** by the
real (non-secret) values now present in [`confs/OAuthConfig.ini.example`](../../confs/OAuthConfig.ini.example)
(`main_site = https://ncc2commons.toolforge.org`, `tool_domain = ncc2commons.toolforge.org`,
`tool_folder = ncc_to_c`). **[V]** (The secrets — `consumerKey`, `consumerSecret`, `cookie_key` —
are correctly redacted in that file; the real INI stays server-side only.)

## 4.2 OAuth signing mechanism (active path)

All authenticated calls go through `MediaWiki\OAuthClient\Client::makeOAuthCall()`
(vendor library, not in repo — behavior known from the library): it builds the
`Authorization: OAuth …` header (HMAC-SHA1, consumer + access token secrets), supports GET (params
in URL) and POST (`$post=true`, params as POST fields incl. multipart when `CURLFile` present).
The consumer/access secrets come from INI + encrypted cookies respectively
(`upload.php:20-23`).

## 4.3 CSRF token handling

`auth/upload.php:28-31`:
```php
$editToken = json_decode($client->makeOAuthCall(
    $accessToken, "$apiUrl?action=query&meta=tokens&format=json"
))->query->tokens->csrftoken;
```
- Fetched **once per upload request** (each file = one HTTP request from the browser, so one CSRF
  token per file — no caching across files).
- **No null/error handling**: if the response lacks `query.tokens.csrftoken` (e.g. invalid token →
  `mwoauth-invalid-authorization`), this emits a PHP warning and `$editToken` becomes `null`; the
  upload then fails with an API `badtoken` error which is passed through to the JS. **[V]**

## 4.4 The upload call (A5) in detail

Parameters built in `upload.php:73-79, 88-97, 104`:

| Param | Value |
|---|---|
| `action` | `upload` |
| `format` | `json` |
| `filename` | user-supplied, `FILTER_SANITIZE_STRING`, may lack `File:` prefix |
| `comment` | user-supplied (JS hard-codes the literal string `'comment'` — `up2.js:80`) |
| `text` | transformed original description (F13) **only when routed via `ncc_to_c/auth.php`**; else `""` |
| `file` | `new \CURLFile($tmp_file)` when `by != 'url'` (the active JS path always sends `by=file`) |
| `url` | when `by == 'url'`: `"$main_site/$tool_folder/files/<tmp_name>"` — i.e. Commons is told to fetch the file **from the tool's own web server** (the temp download made public). The JS currently never uses this branch. **[V]** |
| `token` | CSRF token from A4 |

Missing (deliberately or not): `ignorewarnings` is **not** set, so `exists` / `was-deleted` /
`duplicate` warnings come back as `result:"Warning"` and the JS surfaces them; `async` is not used;
`filekey`/`stash` chunked flow is not used — single-shot multipart upload only. **Large files are
fully buffered in PHP memory** during download (`CURLOPT_RETURNTRANSFER` → `file_put_contents`,
`upload.php:50-53`) before being re-streamed by CURLFile. **[V]**

## 4.5 Response processing & error handling

- `upload.php:106-129`: falsy cURL result → `{"error":"Failed to upload the file"}`; API `error`
  object → `{"error":{…}}` (whole error struct passed through); otherwise raw Commons JSON echoed
  (`{"upload":{"result":"Success"|…, "imageinfo":…, "warnings":…}}`).
- JS `up2.js:start_up/upload_Success` interprets `data.error` (shape `{code,info}`), `data.upload`,
  `result == "Success"`, `warnings.exists`.
- Proxies A6/A7: cURL failure → `error_log` + `'{}'`; connect/total timeouts 5 s; JSON from
  nccommons passed through untouched (A6), raw wikitext echoed (A7). **No retries anywhere except
  the dead `save_it()` JS function (3 attempts).** **[V]**
- User-Agent policy: INI `gUserAgent` for oauthclient calls; hard-coded
  `NCC2Commons/1.0 (https://NCC2Commons.toolforge.org/; tools.NCC2Commons@toolforge.org)` for A6/A7
  (`get_img_info.php:13`, `get_text.php:13`) and in JS `Api-User-Agent` headers. **Update:** the
  real INI value is now known to be `gUserAgent = 'MediaWikiOAuthClient/1.0'` — the generic
  library default, which does **not** comply with Wikimedia's User-Agent policy (no tool URL or
  contact info) for the OAuth-signed Commons calls (A1-A5). **[V]** The Flask app must use a
  compliant UA everywhere, e.g. the same `NCC2Commons/1.0 (…; tools.NCC2Commons@toolforge.org)`
  string the proxies already use.

## 4.6 Differences: local-file upload vs. remote-URL import

Two distinct mechanisms exist for getting bytes to Commons:

1. **Multipart upload (`file`)** — active path: tool downloads from nccommons (A/download step),
   then streams the local temp file to `action=upload` as multipart form data. Pros: works with any
   source; cons: double transfer, memory/disk on the tool, subject to upload size limits of a
   single POST.
2. **`url` upload** — Commons fetches the URL itself. The PHP supports it (`by=url`) but points
   Commons at the tool's own `public_html/files/` copy (a workaround presumably because
   `nccommons.org` hotlinking/UA filtering was unreliable — **[A]**). This makes the temp file
   **publicly downloadable** while present. Dead in the current JS flow but must be consciously
   kept or dropped in migration ([Open Question Q6](14-recommendations-and-open-questions.md)).

## 4.7 Python mapping of the API layer **[R]**

| PHP call | Python equivalent |
|---|---|
| oauthclient `makeOAuthCall` (GET/POST) | `requests_oauthlib.OAuth1Session.post(api_url, data=…, files=…)` with `resource_owner_key/secret` = access token, `client_key/secret` = consumer |
| `meta=tokens` CSRF fetch | `session.get(api_url, params={"action":"query","meta":"tokens","format":"json"})` → `["query"]["tokens"]["csrftoken"]`, **with explicit error handling** |
| `action=upload` multipart | `session.post(api_url, data={action,format,filename,comment,text,token}, files={"file": (filename, fh, mimetype)})` — streamed from disk (`open(...,'rb')`), never fully in memory |
| `action=upload` by URL | `data["url"]=…` instead of `files` (same call) |
| A6 imageinfo proxy | server-side `requests.post("https://nccommons.org/w/api.php", data=params)` — keep the JSON passthrough shape for `info.js` |
| A7 raw wikitext proxy | `requests.get(f"https://nccommons.org/wiki/{quote(title)}", params={"action":"raw"})` — **URL-encode the title** (fix) |
| A8 `file_get_contents` raw | same `requests.get`, with `raise_for_status()` and a timeout |
| A9 JSONP autocomplete | unchanged (browser-side); optionally later replaced by a same-origin JSON proxy to drop JSONP |
| identify JWT | `PyJWT.decode(jwt, consumer_secret, algorithms=["HS256"], audience=consumer_key)` with issuer/expiry validation |

Retry policy **[R]**: wrap Wikimedia calls in a small retry helper (e.g. 3 attempts with
backoff on 5xx/network errors, no retry on 4xx/API errors), matching MediaWiki's `Retry-After` /
`Maxlag` conventions only if needed; the PHP app has no retries, so adding them is a justified
improvement, not a parity requirement.

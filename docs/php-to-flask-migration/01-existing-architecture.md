# 1. Existing Application Architecture (PHP)

All findings in this document are **[V]** verified by reading the source, unless marked **[A]**.

> **Repo state note:** this analysis describes the snapshot at commit `18d73c1`. Since then the
> maintainer deleted `public_html/oauth.php` (`3d2fffb`) and `public_html/auth/api.php` (`97ffadc`)
> and trimmed `auth/load.php` (`f9e0cfc`). References to those files below describe the analyzed
> snapshot / git history.

## 1.1 Repository layout and Toolforge conventions

```
NCC2Commons/
├── confs/
│   └── OAuthConfig.ini.example      # example secrets (agent, consumerKey, consumerSecret, domain)
├── generate-key.php                 # one-off CLI: creates Defuse secret-key.txt (chmod 0600)
├── service.manifest                 # Toolforge webservice manifest (backend: kubernetes, web: php7.4)
├── .lighttpd.conf                   # entirely commented out (no active rewrites)
└── public_html/                     # == web root on Toolforge (~/www)
    ├── index.php                    # redirect → ncc_to_c/index.php
    ├── toolinfo.json                # Toolhub metadata
    ├── composer.json / composer.lock# mediawiki/oauthclient ^1.2, defuse/php-encryption ^2.4
    ├── vendor/                      # git-ignored except a stale autoload.php stub
    ├── auth/                        # OAuth + upload backend (the "engine")
    │   ├── load.php                 # front controller / action dispatcher (?a=…)
    │   ├── config.php               # reads INI (path from env INIFILE), builds OAuth client config
    │   ├── helps.php                # encrypted cookie helpers (Defuse Crypto)
    │   ├── login.php  callback.php  logout.php
    │   ├── user_infos.php           # per-page auth state (reads cookies, sets $username)
    │   ├── upload.php               # THE upload endpoint (download → transform → Commons upload)
    │   └── index.php                # require load.php
    ├── ncc_to_c/                    # the actual tool UI ("NC Commons → Commons")
    │   ├── index.php                # main form page
    │   ├── up2.php                  # ACTIVE upload-progress page (POST target of index.php)
    │   ├── auth.php                 # per-folder OAuth entry: sets INIFILE, includes text.php + ../auth/load.php
    │   ├── header.php               # shared <head>/navbar/user-state include
    │   ├── text.php                 # make_file_text(): wikitext transformation for imports
    │   ├── log.php                  # log_files_to_json(): writes jobs/<uniqid>.json
    │   ├── apis/get_text.php        # proxy: raw wikitext of an nccommons page
    │   ├── apis/get_img_info.php    # proxy: nccommons API imageinfo (file URL) query
    │   ├── js/{ncc.js,info.js,up2.js,auto_comp.js}
    │   └── tests/test_text.php      # dev harness for make_file_text()
    └── helps/                       # shared UI chrome
        ├── header_nav.php           # navbar builder (header_nav_tag())
        ├── darkmode.php             # Bootstrap color-mode dropdown + SVG symbols
        ├── color-modes.js           # stock Bootstrap color-modes script
        ├── styles.css               # small custom CSS
        └── index.php                # EMPTY file
```

Runtime-only directories (git-ignored, created on the server): `public_html/ncc_to_c/jobs/`
(job JSON logs) and `public_html/files/` (temporary downloads — **inside the web root**, see
[Security Audit §F7](07-security-audit.md)). **[A]** inferred from `log.php` and `upload.php` paths
plus `.gitignore`.

## 1.2 Entry points and routing model

There is **no framework and no central router**. Routing is a mix of:

1. **Direct script URLs** (lighttpd serves `public_html` as document root):
   `/index.php`, `/ncc_to_c/index.php`, `/ncc_to_c/up2.php`, `/ncc_to_c/apis/*.php`,
   `/helps/*`, `/oauth.php`.
2. **A hand-rolled front controller**: `auth.php?a=<action>` →
   [`ncc_to_c/auth.php`](../../public_html/ncc_to_c/auth.php) (or `auth/index.php`) →
   [`auth/load.php`](../../public_html/auth/load.php), which whitelists the action
   (`load.php:14`: `login, logout, callback, edit, api, index, userinfo, upload, user_infos`),
   falls back to `index` for anything else, then does `include_once __DIR__ . "/$actionFile.php"`.
   The whitelist prevents arbitrary file inclusion **[V]** — but two whitelisted actions point at
   **non-existent files** (`auth/edit.php` was deleted in commit `fb93e92`; `auth/userinfo.php`
   never existed — only `user_infos.php`), so `?a=edit` and `?a=userinfo` produce PHP fatal
   errors **[V]**.
3. **Environment bootstrapping**: `ncc_to_c/auth.php:5-13` and `ncc_to_c/header.php:5-13` each
   check `getenv('INIFILE')`; if unset (i.e., running from a checkout rather than Toolforge),
   they derive `<repo>/confs/OAuthConfig_commons_new.ini` and `putenv("INIFILE=…")`.
   [`auth/config.php:7`](../../public_html/auth/config.php) then reads `$inifile = getenv('INIFILE')`
   and `parse_ini_file()`s it. **The active INI schema** is: `consumerKey, consumerSecret,
tool_domain, target_domain, source_site, main_site, tool_folder, gUserAgent, cookie_key`
   **[V config.php:24-42]**. The committed example
   [`confs/OAuthConfig.ini.example`](../../confs/OAuthConfig.ini.example) has been **updated by
   the maintainer** to this schema with real non-secret values (`main_site =
https://ncc2commons.toolforge.org`, `tool_domain = ncc2commons.toolforge.org`,
   `target_domain = commons.wikimedia.org`, `source_site = nccommons.org`, `tool_folder =
ncc_to_c`, `gUserAgent = MediaWikiOAuthClient/1.0`) and redacted secrets — Q1 resolved, see
   [14 §14.2](14-recommendations-and-open-questions.md). (The old example schema
   `agent/consumerKey/consumerSecret/domain` matched only the since-deleted `oauth.php`.)

## 1.3 Include/dependency graph

```mermaid
graph TD
    subgraph "ncc_to_c (UI)"
        IDX[ncc_to_c/index.php]
        UP2[ncc_to_c/up2.php]
        NAUTH[ncc_to_c/auth.php]
        HDR[ncc_to_c/header.php]
        TXT[ncc_to_c/text.php]
        LOG[ncc_to_c/log.php]
        GT[apis/get_text.php]
        GII[apis/get_img_info.php]
    end
    subgraph "auth (engine)"
        LOAD[auth/load.php dispatcher]
        CFG[auth/config.php]
        HLP[auth/helps.php cookies]
        LOGIN[auth/login.php]
        CB[auth/callback.php]
        LO[auth/logout.php]
        UI[auth/user_infos.php]
        UPA[auth/upload.php]
        API[auth/api.php LEGACY]
    end
    subgraph "helps (chrome)"
        NAV[helps/header_nav.php]
        DM[helps/darkmode.php]
    end
    IDX --> HDR
    UP2 --> HDR
    UP2 --> LOG
    UPL --> HDR
    UPL --> LOG
    NAUTH --> TXT
    NAUTH --> LOAD
    HDR --> UI
    HDR --> NAV
    NAV --> DM
    LOAD --> HLP
    LOAD --> CFG
    LOAD --> LOGIN & CB & LO & UPA & API
    HLP --> CFG
    UI --> CFG
    UI --> HLP
    LOGIN --> CFG
    CB -. uses globals from .-> CFG
    CB -. add_to_cookie .-> HLP
    UPA --> CFG
    UPA --> HLP
    UPA -. function_exists make_file_text .-> TXT
    UI -. $username global .-> HDR
```

Key structural facts **[V]**:

- `auth/callback.php`, `auth/login.php`, `auth/logout.php`, `auth/upload.php` have **no includes of
  their own** (except `login.php`/`upload.php` → `config.php`); they rely on `load.php` having
  already included `helps.php` + `config.php` and on PHP globals
  (`$oauthUrl, $consumerKey, $consumerSecret, $gUserAgent, $apiUrl, $tool_domain, $main_site,
$tool_folder, $cookie_key, $source_site, $target_domain`).
- `auth/upload.php:69-71` uses `if (function_exists('make_file_text'))` — the wikitext
  transformation only applies when the request came through **`ncc_to_c/auth.php`** (which requires
  `text.php` first). Hit via `/auth/index.php?a=upload`, the same endpoint uploads with **empty
  `text`**. This is an implicit, path-dependent behavior contract.
- State is passed almost entirely through: superglobals (`$_REQUEST`, `$_COOKIE`, `$_SESSION`,
  `$_FILES`), PHP globals from includes, and the DOM/JS on the client.

## 1.4 Frontend/backend interaction model

The upload pipeline is **orchestrated by the browser**, not the server **[V]**:

```mermaid
sequenceDiagram
    participant B as Browser (jQuery)
    participant U as up2.php (server-rendered table)
    participant P as apis/get_img_info.php
    participant A as auth.php?a=upload (auth/upload.php)
    participant N as nccommons.org
    participant C as commons.wikimedia.org API

    Note over B: index.php form POST → up2.php
    U->>U: log_files_to_json(title, files) → jobs/*.json
    U-->>B: HTML table + <script> start()
    B->>P: GET ?title=File… (info.js do_files)
    P->>N: POST /w/api.php action=query prop=imageinfo iiprop=url
    N-->>P: image URL / missing flag
    P-->>B: JSON passthrough
    B->>B: mark row toup + url attribute (info.js)
    loop each existing file (up2.js up_files → start_up)
        B->>A: GET auth.php?a=upload&by=file&filename&comment&url
        A->>A: decrypt access_key/secret cookies (helps.php)
        A->>N: file_get_contents raw wikitext (text.php make_file_text)
        A->>C: OAuth GET action=query&meta=tokens (CSRF)
        A->>N: cURL download image → public_html/files/ (TLS verify OFF)
        A->>C: OAuth POST action=upload (multipart CURLFile + text)
        C-->>A: JSON result
        A->>A: unlink tmp (success path only)
        A-->>B: JSON (echoed)
        B->>B: render Success/Error per row
    end
```

## 1.5 Synchronous vs. asynchronous operations

- **All server-side PHP is synchronous** (classic shared-nothing request/response; each
  `auth.php?a=upload` call is one blocking PHP request that downloads + uploads one file). **[V]**
- **Asynchrony exists only in the browser**: `up2.js`/`info.js` use `async/await` with jQuery AJAX,
  processing files **sequentially** (`await start_up(...)` inside a `for` loop) — one file at a
  time, with retry logic only in the dead `save_it()` function. **[V]**
- `ncc_to_c/header.php:38-86` `get_host()` performs a **synchronous health-check cURL** (3 s
  timeout, statically cached per request) against `tools-static.wmflabs.org` on every page render to
  decide between the WMF CDN mirror and `cdnjs.cloudflare.com`. **[V]**
- The phrase in `up.php` "The bot will upload the files in the next minutes" plus
  `log_files_to_json()` writing `jobs/*.json` suggests an **out-of-band worker** consumed those job
  files; **no worker code exists in this repository** (git-ignored `jobs/` dir only). Marked as
  [Open Question Q4](14-recommendations-and-open-questions.md). The active `up2.php` flow uploads
  via the browser, so the job log is currently write-only. **[V/A]**

## 1.6 Shared configuration and utilities

| Concern           | Where                                                                             | Notes                                                                                                                                                            |
| ----------------- | --------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Secrets & domains | INI file via `INIFILE` env → `auth/config.php`                                    | consumer key/secret, cookie key, `target_domain` (commons.wikimedia.org), `source_site` (nccommons.org), `main_site`, `tool_folder`, `tool_domain`, `gUserAgent` |
| Cookie crypto     | `auth/helps.php` + `defuse/php-encryption`                                        | `add_to_cookie()` / `get_from_cookie()`; key from INI `cookie_key` (`Key::loadFromAsciiSafeString`)                                                              |
| OAuth client      | `mediawiki/oauthclient` `Client/ClientConfig/Consumer/Token`                      | constructed independently in `login.php`, `callback.php`, `upload.php`, `api.php` (4× duplicated)                                                                |
| User state        | `auth/user_infos.php` (included by `ncc_to_c/header.php`)                         | sets global `$username` from decrypted cookie; localhost uses `$_SESSION` instead                                                                                |
| UI chrome         | `ncc_to_c/header.php` + `helps/header_nav.php` + `helps/darkmode.php`             | Bootstrap 5.3.3 / jQuery 3.7.1 / jQuery-UI 1.13.2 / DataTables CSS+JS from CDN (DataTables JS is loaded but never used **[V]** — no `DataTable()` call anywhere) |
| User agent        | INI `gUserAgent`; hard-coded `NCC2Commons/1.0 (…)` in `apis/*.php` and JS headers | two different UA conventions                                                                                                                                     |

## 1.7 Active vs. legacy code classification **[V]**

| Classification       | Files                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Active core**      | `index.php`, `ncc_to_c/{index,up2,auth,header,text,log}.php`, `ncc_to_c/apis/{get_text,get_img_info}.php`, `auth/{load,config,helps,login,callback,logout,user_infos,upload}.php`, `auth/index.php`, all `ncc_to_c/js/*` except dead functions, `helps/{header_nav,darkmode}.php`, `helps/{color-modes.js,styles.css}`                                                                                                                                                                                                                                                                                      |
| **Legacy / dead**    | `oauth.php` (Hello-World demo; multi-tool `SERVER_NAME` switch for mdwiki/nccroptool — copy-paste ancestor), `auth/api.php` (reads `$_SESSION['access_key']` which `callback.php` never writes — the session lines are commented out; also `unlink($tmp_file)` at line 124 can reference an undefined variable), `ncc_to_c/up.php` (not linked from anywhere; `index.php` posts to `up2.php`), `up2.js:save_it()` (posts to non-existent `save.php`, references `/mass/files/`), `helps/index.php` (empty), `load.php` actions `edit`/`userinfo` (target files missing), `.lighttpd.conf` (fully commented) |
| **Dev/test tooling** | `ncc_to_c/tests/test_text.php` (manual browser harness for `make_file_text`), `generate-key.php` (CLI key generation), `jsconfig.json`                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| **Metadata/CI**      | `toolinfo.json`, `service.manifest`, `.coderabbit.yaml`, `.github/workflows/snorkell-auto-documentation.yml`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |

`vendor/` is git-ignored (`public_html/vendor/*/**`); only a stale `autoload.php` stub is committed
and it requires `vendor/composer/autoload_real.php`, which is **not** in the repo — a fresh clone
cannot run without `composer install`. **[V]**

## 1.8 Architecture assessment for migration

- The whole app is effectively **9 meaningful PHP endpoints** + 4 JS files + shared chrome → maps
  naturally onto a small Flask app with 3 blueprints (pages, auth, api) and 4 services.
- No database, no queue, no cron in-repo → no data migration needed.
- The browser-driven sequential upload loop can be preserved 1:1 (simplest, keeps frontend intact)
  or replaced by a server-side loop (recommended target, see
  [08-proposed-flask-architecture.md](08-proposed-flask-architecture.md)); the roadmap keeps the
  client-driven contract first for functional equivalence, then optionally improves it.

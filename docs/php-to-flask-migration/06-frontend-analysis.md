# 6. Frontend Analysis

## 6.1 Pages and UI surfaces

| Page            | File                                                                                                                              | Content                                                                                                             | Notes                                                                                                                                                                                                                                                                                                  |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Main form       | `ncc_to_c/index.php`                                                                                                              | Card with: Title input (+autocomplete), **get files** button with spinner, Files textarea (10 rows), `start` submit | Submit button `disabled` when not logged in (server-rendered, `index.php:28-29`); a hidden `test` input is added when `?test` present; on localhost a demo Radiopaedia title is prefilled (`index.php:19-21`); if `title` was in the query string, `get_files()` auto-runs on load (`index.php:77-82`) |
| Import progress | `ncc_to_c/up2.php`                                                                                                                | Card with title link to nccommons, 4-column table (#, File, Status, Result), one row per file                       | Auto-start script (`do_files(); up_files();`) only when logged in or localhost (`up2.php:109-121`)                                                                                                                                                                                                     |
| Legacy progress | `ncc_to_c/up.php`                                                                                                                 | Simpler variant of the above                                                                                        | Not linked; loads `up2.js` but has no auto-start — dead                                                                                                                                                                                                                                                |
| OAuth pages     | `auth/login.php` (redirect + link text), `auth/callback.php` (plaintext links + identity echo), `auth/logout.php` (pure redirect) | Minimal HTML                                                                                                        | Callback page briefly flashes ciphertext because `add_to_cookie()` echoes (helps.php:17)                                                                                                                                                                                                               |
| Test harness    | `ncc_to_c/tests/test_text.php`                                                                                                    | Raw form to run `make_file_text`                                                                                    | Dev-only                                                                                                                                                                                                                                                                                               |

## 6.2 Shared chrome

- [`ncc_to_c/header.php`](../../public_html/ncc_to_c/header.php): emits `<!DOCTYPE>`/`<head>`,
  CDN asset tags, inline `<style>`, then `require ../helps/header_nav.php` and `header_nav_tag()`
  with a custom login/username/logout `<li>` block; opens `<main id="body"><div id="maindiv"
class="container">`. It also:
    - includes `auth/user_infos.php` (auth state) and prints the hidden
      `<span id='myusername'>$username</span>` (header.php:16-19) — **unescaped** cookie-derived
      value (XSS vector, audit F6);
    - runs `get_host()` — a synchronous HTTP health check of `tools-static.wmflabs.org` (3 s
      timeout) to choose between WMF's cdnjs mirror and `cdnjs.cloudflare.com` (header.php:38-86);
    - ends with inline JS that toggles Login/Username/Logout nav items based on `#myusername`
      (header.php:139-150).
- [`helps/header_nav.php`](../../public_html/helps/header_nav.php): `header_nav_tag($title,$page,
$log_lis)` builds the Bootstrap navbar (links: nccommons.org, `../ncc_to_c/index.php`, GitHub);
  `is_active()` marks the current section.
- [`helps/darkmode.php`](../../public_html/helps/darkmode.php) + [`helps/color-modes.js`]
  (stock Bootstrap 2023 script) + `helps/styles.css`: light/dark/auto theme dropdown persisted in
  `localStorage('theme')`; SVG symbol sprite. `helps/index.php` is **empty**.

## 6.3 Third-party assets (CDN)

Loaded from `$hoste` (WMF tools-static mirror or cdnjs) in header.php:88-101:
font-awesome 6.5.2 (css), bootstrap 5.3.3 (css+js), popper.js 2.11.8, jquery 3.7.1,
jquery-ui 1.13.2 (js + base theme css), datatables.net 2.1.1 + datatables.net-bs5 1.13.1
(css+js). **The DataTables libraries are loaded but never used** — no `DataTable()` call exists
anywhere in the repo. **[V]** Candidate for removal (or a future results-table enhancement).

## 6.4 JavaScript inventory & AJAX contract

| File                      | Functions                                                                                                                    | Endpoints it calls                                                                                                                            | Behavior                                                                                                                                                                                                                                                                                                                                                                                                         |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `js/ncc.js` (44 ln)       | `get_files_api(title)`, `get_files()`                                                                                        | `GET /ncc_to_c/apis/get_text.php?title=…` (fetch, response as **text**)                                                                       | Regex `File:(.*)\.(jpg\|png\|gif\|jpeg)` over raw wikitext; fills `#files` textarea; updates `#filescount`; toggles `#load_files` spinner                                                                                                                                                                                                                                                                        |
| `js/auto_comp.js` (34 ln) | `initAutocomplete(selector)`                                                                                                 | `https://nccommons.org/w/api.php` **JSONP** `list=allpages&apfrom=term`                                                                       | jQuery-UI autocomplete; sends `Api-User-Agent` header (ineffective for JSONP)                                                                                                                                                                                                                                                                                                                                    |
| `js/info.js` (77 ln)      | `do_files()`, `find_info(id)`, `check_image_exist(name,site,cb)`, `idElement_err`                                            | `GET /ncc_to_c/apis/get_img_info.php?title=…` (jQuery AJAX, JSON)                                                                             | Per row: `data.query.pages[0]` — if `missing` → red "File not exists in nccommons"; else stores `imageinfo[0].url` and marks `#url_<i>` with `name=toup url=… idt=<i>`. Sequential (`await` in for-loop)                                                                                                                                                                                                         |
| `js/up2.js` (199 ln)      | `up_files()`, `start_up(file,img_url,id)`, `upload_api(...)`, `upload_Success(...)`, `idElement_err`, **`save_it()` (dead)** | `GET auth.php?a=upload&by=file&filename=…&comment=comment&url=…` (relative to `/ncc_to_c/`; jQuery AJAX JSON, custom `Api-User-Agent` header) | Uploads every `toup` element **sequentially**; renders Success (green + link `https://nccommons.org/wiki/<file>` — note: the "New file" link in `upload_Success` points at **nccommons**, while the separate `#new_<i>` link from up2.php points at Commons) / errors / warnings. `save_it()` posts FormData to nonexistent `save.php` with 3-retry logic and links `/mass/files/` — dead code from another tool |

Also: inline scripts in `index.php` (init autocomplete + conditional `get_files()`), `up2.php`
(`start()` orchestrator), `header.php` (nav toggling).

## 6.5 Forms & submission behavior

- `index.php` form: `action='up2.php' method='POST'`, fields `title` (text), `files` (textarea,
  `required`), optional hidden `test`, submit `name='start' value='start'` (server ignores
  `start`). The **get files** button is `type` default inside the form with
  `onclick="javascript:get_files();"` — clicking it also submits the form unless the JS event is
  cancelled; in practice `get_files()` runs and the page posts (observed behavior is a full page
  reload to `up2.php` with whatever files were in the textarea). **[V — quirky; preserve or fix
  consciously, see Open Question Q7]**
- `up2.php` mutates the received list minimally: strips `|` characters (`up2.php:18`), splits on
  `\n`, trims, skips empties, numbers rows.

## 6.6 Dynamic UI updates

Row lifecycle (DOM ids per row `i`): `#file_i` (number), `#url_i` (hidden toup marker), `#name_i`
(link, turns green on success), `#i` (status cell: "Checking" spinner → "Uploading.." → true/false
text), `#error_i`, `#success_i`, `#new_i`. No progress bars; no partial-page navigation; state is
not persisted across reloads.

## 6.7 Responsive design & styling dependencies

Bootstrap 5.3.3 grid/util classes + `data-bs-theme` dark mode; font-awesome icons; one inline
`<style>` (link decoration off); `helps/styles.css` (icon-list/color-mode tweaks). All served from
CDN — nothing to bundle. Layout is simple and responsive as-is.

## 6.8 What can stay unchanged during the backend migration **[R]**

| Asset                                         | Verdict                                                                                                                                                                                                                                                                             |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `js/auto_comp.js`                             | **Unchanged** — talks directly to nccommons.org, not to the tool backend                                                                                                                                                                                                            |
| `helps/*` (css, color-modes.js)               | **Unchanged** static files                                                                                                                                                                                                                                                          |
| CDN selection logic                           | Port `get_host()` or simplify to always WMF tools-static (it already falls back)                                                                                                                                                                                                    |
| `js/ncc.js`                                   | Unchanged **if** Flask serves `GET /ncc_to_c/apis/get_text.php?title=…` with the same raw-text body (route names can be aliased; Flask routes may literally end in `.php` during transition)                                                                                        |
| `js/info.js`                                  | Unchanged **if** `GET /ncc_to_c/apis/get_img_info.php?title=…` returns the same passthrough JSON (`query.pages[0]` with `missing`/`imageinfo[0].url`)                                                                                                                               |
| `js/up2.js`                                   | **Minimal change recommended**: switch the upload call from `GET auth.php?a=…` to `POST /api/upload` with a CSRF token header (security fix F2). If strict zero-JS-change is required first, keep a GET-compatible alias in phase 7 and harden in phase 9. Remove dead `save_it()`. |
| Server-rendered HTML of `index.php`/`up2.php` | Re-create as Jinja2 templates with the same element ids/classes/inline scripts so the JS above keeps working                                                                                                                                                                        |

The **URL contract** the browser depends on is small and fully enumerable
(`apis/get_text.php`, `apis/get_img_info.php`, `auth.php?a=login|callback|logout|upload`,
`index.php`, `up2.php`), which makes a behavior-preserving Flask re-implementation
straightforward.

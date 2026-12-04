# Phase 8 — User Interface Integration

**Complexity:** Low — **Depends on:** Phase 7

## Objectives
Recreate the server-rendered pages (index, up2 table, navbar/chrome) as Jinja2 templates with
exact DOM-contract parity.

## Scope / tasks
1. Templates:
   - `_base.html`: `<head>` (meta tags from `header.php:28-37` verbatim), CDN links via
     `cdn_base()`, CSRF meta tag, dark-mode partial (`helps/darkmode.php` → `_theme.html` incl.
     SVG sprite + `color-modes.js`), navbar (`helps/header_nav.php::header_nav_tag` →
     `_navbar.html` with `is_active` logic and the custom login/username/logout `<li>` block from
     `header.php:107-133`), `<main id="body"><div id="maindiv" class="container">` wrapper, nav
     toggle inline script (with `{{ username }}` autoescaped — fixes S6).
   - `index.html`: form (action `up2`, method POST), title input with preserved `?title` value
     (autoescaped — parity with `htmlentities`), hidden `test` input when present, files textarea,
     disabled-submit login gate, spinner, init scripts (`get_files()` conditional + autocomplete).
   - `up2.html`: title card (escaped — fixes S5), row loop with ids `file_i/url_i/name_i/i/
     error_i/success_i/new_i`, `|`-stripping of files server-side (parity with up2.php:18),
     conditional auto-start script when logged in.
2. Routes: `GET /`, `GET /ncc_to_c/` (+ alias `/ncc_to_c/index.php`), `POST /ncc_to_c/up2`
   (+ alias `up2.php`, also accept GET for bookmarked deep-links as PHP did).
3. Statics: `helps/styles.css` → `static/css/`; JS from phase 7.
4. DevConfig parity: localhost demo title prefill (index.php:19-21) behind `DEBUG` only.

## Deliverables
- Pixel/DOM-equivalent pages; screenshot diff vs PHP pages (phase-1 snapshots).

## Testing requirements ([12 §12.3 #6](../12-testing-strategy.md))
- Page tests: exact element ids/attributes present; login-gate behaviors (button disabled,
  auto-start script presence) for anon vs logged-in sessions; escaping assertions (crafted
  title/username render inert); `|` strip; empty-line skipping in row loop.

## Risks
- **R:** heredoc whitespace/markup quirks the CSS/JS accidentally depend on. *Mitigation:* diff
  rendered HTML against PHP-rendered HTML (normalized) in parallel run.

## Completion criteria
- [ ] DOM-contract tests green; [ ] visual check side-by-side with PHP pages;
- [ ] no unescaped user data in any template (lint pass: `|safe` forbidden without review).

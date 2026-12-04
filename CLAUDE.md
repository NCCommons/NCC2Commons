# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**NCC2Commons** is a Wikimedia Toolforge web application that imports files from NC Commons (nccommons.org) into Wikimedia Commons using authenticated MediaWiki OAuth 1.0a identity.

**Current technology:** PHP 7.4/8.2  
**Migration status:** Active migration to Python 3 + Flask in progress  
**Deployment:** Wikimedia Toolforge Kubernetes webservice

## What the Tool Does

1. User authenticates via MediaWiki OAuth 1.0a against commons.wikimedia.org
2. User enters an NC Commons page title
3. Application extracts `File:*.jpg|png|gif|jpeg` references from wikitext
4. For each file:
   - Download from nccommons.org
   - Transform wikitext (source link injection, license handling, category rewrite)
   - Upload to Wikimedia Commons via OAuth-signed API call

## Codebase Architecture

### PHP Application Structure (Current)

```
public_html/
├── index.php                    # Redirect to ncc_to_c/index.php
├── auth/                        # Authentication and upload handlers
│   ├── config.php              # OAuth config loader (reads INIFILE env var)
│   ├── load.php                # OAuth dispatcher (login/logout/callback/upload)
│   ├── upload.php              # File download + Commons upload
│   ├── helps.php               # Cookie encryption/decryption helpers
│   └── user_infos.php          # User identity extraction
├── ncc_to_c/                   # Main application
│   ├── index.php               # Main UI form
│   ├── header.php              # HTML header + CDN loader
│   ├── auth.php                # Auth action dispatcher
│   ├── up2.php                 # Upload orchestrator (renders status table)
│   ├── text.php                # Wikitext transformation
│   ├── log.php                 # Job logging (jobs/*.json)
│   ├── apis/                   # AJAX endpoints
│   │   ├── get_text.php        # Fetch raw wikitext
│   │   └── get_img_info.php    # Get image URL info
│   └── js/                     # Frontend JavaScript
│       ├── ncc.js              # File extraction logic
│       ├── info.js             # Image URL resolution
│       ├── up2.js              # Client-driven upload loop
│       └── auto_comp.js        # jQuery UI autocomplete
└── vendor/                     # Composer dependencies (git-ignored)

confs/                          # Configuration (git-ignored)
└── OAuthConfig*.ini            # OAuth credentials (set via INIFILE env var)
```

### Key Workflows

**Authentication flow:**
- `auth/login.php` → OAuth initiation
- `auth/callback.php` → Token exchange
- Encrypted cookies store access tokens (2-year lifetime)
- `auth/helps.php` → `get_from_cookie()` / `set_to_cookie()` handle Defuse encryption

**Upload workflow:**
- Client JS (`up2.js`) drives sequential uploads
- Per file: `get_img_info.php` → resolve URL → `upload.php` → download + transform + upload
- `text.php:make_file_text()` → wikitext transformation
- Upload uses multipart POST with `\CURLFile` to Commons API

**Configuration:**
- `INIFILE` environment variable points to OAuth config
- Fallback: `confs/OAuthConfig_commons_new.ini` (if env var not set)
- Config contains: `consumerKey`, `consumerSecret`, `target_domain`, `source_site`, `main_site`, `tool_folder`, `gUserAgent`, `cookie_key`

### Critical Code Paths

**OAuth signing:** `auth/upload.php:27-30` — CSRF token retrieval via OAuth-signed API call  
**File download:** `auth/upload.php:32-57` — `downloadFile()` with `CURLOPT_SSL_VERIFYPEER=false` (security issue)  
**Wikitext transformation:** `ncc_to_c/text.php:21-46` — `make_file_text()` handles license/category rewrite  
**Upload to Commons:** `auth/upload.php:71-100` — multipart POST with OAuth signing

## Development Commands

### Running Locally (PHP)

```bash
# Set environment variable for config
export INIFILE=/path/to/OAuthConfig.ini

# Start PHP development server
cd public_html
php -S localhost:8000

# Access at http://localhost:8000/ncc_to_c/index.php
```

### Running Tests

```bash
# PHP tests (if present)
cd public_html/ncc_to_c/tests
php test_*.php
```

### Deployment (Toolforge)

```bash
# Current deployment (PHP)
webservice --backend=kubernetes php8.2 start

# Note: service.manifest declares web: php7.4 but tool was started with php8.2
```

## Migration to Flask

Active migration documentation: `docs/php-to-flask-migration/`

**Proposed Flask architecture:**
```
ncc2commons/
├── app/
│   ├── __init__.py           # Application factory
│   ├── config.py             # Configuration classes
│   ├── extensions.py         # Flask extensions
│   ├── blueprints/
│   │   ├── main/             # Main UI routes
│   │   ├── auth/             # OAuth login/logout/callback
│   │   ├── api/              # AJAX endpoints
│   │   └── upload/           # File upload handlers
│   ├── services/
│   │   ├── oauth_service.py      # OAuth 1.0a (requests-oauthlib)
│   │   ├── mediawiki_service.py  # API interactions
│   │   ├── upload_service.py     # Upload orchestration
│   │   ├── download_service.py   # Remote file download
│   │   └── file_service.py       # File processing
│   ├── templates/
│   └── static/
├── tests/
├── requirements.txt
└── wsgi.py
```

**Migration phases:** 11 phases documented in `docs/php-to-flask-migration/roadmap/`

## Security Considerations

**Critical issues in PHP codebase (do NOT carry to Flask):**
- SSRF risk: `auth/upload.php` downloads arbitrary URLs with `CURLOPT_SSL_VERIFYPEER=false`
- Cookie decryption fallback in `auth/helps.php`
- CSRF-on-upload: no token validation before upload
- Disabled TLS certificate verification

**Recommended mitigations:**
- Use Flask server-side sessions instead of encrypted cookies
- Enable TLS verification for all HTTP clients
- Validate URLs before download (whitelist nccommons.org domain)
- Implement proper CSRF protection

## Dependencies

### PHP (Current)
- `mediawiki/oauthclient: ^1.2` — OAuth 1.0a client
- `defuse/php-encryption: ^2.4` — Cookie encryption

### Python (Proposed)
- `flask` — Web framework
- `requests-oauthlib` — OAuth 1.0a
- `requests` — HTTP client
- `mwclient` — MediaWiki API (alternative)
- `python-dotenv` — Environment config

## Key Files Reference

| File | Purpose |
|------|---------|
| `public_html/auth/config.php` | OAuth config loader |
| `public_html/auth/load.php` | Auth action dispatcher |
| `public_html/auth/upload.php` | File download + Commons upload |
| `public_html/ncc_to_c/text.php` | Wikitext transformation |
| `public_html/ncc_to_c/up2.php` | Upload orchestrator |
| `public_html/ncc_to_c/js/up2.js` | Client-driven upload loop |
| `confs/OAuthConfig.ini.example` | Config template |
| `service.manifest` | Toolforge deployment config |

## Important Notes

- **No database:** Application is stateless, tokens stored in encrypted cookies
- **Frontend preservation:** jQuery/Bootstrap UI can remain unchanged if Flask maintains same URL contract
- **File storage:** Temporary files in `public_html/files/`, job logs in `public_html/ncc_to_c/jobs/`
- **CDN fallback:** `header.php:get_host()` checks Toolforge CDN availability, falls back to cdnjs.cloudflare.com
- **Test mode:** Add `?test=1` to URL or use `localhost` to enable error display

## Migration Documentation

Complete technical assessment: `docs/php-to-flask-migration/README.md`

Key documents:
- `07-security-audit.md` — Security findings with severity ratings
- `08-proposed-flask-architecture.md` — Detailed Flask architecture
- `09-php-to-python-mapping.md` — File-by-file migration mapping
- `13-risk-assessment.md` — Migration risks and mitigations

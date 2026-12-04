# NCC2Commons

A Wikimedia Toolforge web application that imports files from [NC Commons](https://nccommons.org) into [Wikimedia Commons](https://commons.wikimedia.org) using authenticated MediaWiki OAuth 1.0a identity.

## Overview

NCC2Commons simplifies the process of transferring medical imaging files from NC Commons (a specialized MediaWiki site) to Wikimedia Commons. The tool:

1. Authenticates users via MediaWiki OAuth 1.0a
2. Extracts file references from NC Commons page wikitext
3. Downloads files from NC Commons
4. Transforms wikitext metadata (adds source links, handles licenses, rewrites categories)
5. Uploads files to Wikimedia Commons with proper attribution

**Author:** Mr. Ibrahem
**Live deployment:** https://ncc2commons.toolforge.org/
**Keywords:** commons, nccommons

## Status

**Current technology:** PHP 7.4/8.2
**Migration status:** Active migration to Python 3 + Flask
**Documentation:** See [docs/php-to-flask-migration/](docs/php-to-flask-migration/) for complete migration assessment

## Features

- **OAuth 1.0a Authentication:** Secure login via Wikimedia Commons
- **Batch File Import:** Extract and import multiple files from a single page
- **Automatic Metadata Transformation:**
    - Source link injection
    - License handling (e.g., `{{PD-medical}}` conversion)
    - Category rewriting
- **Client-Driven Upload Loop:** Sequential file processing with progress tracking
- **jQuery UI Autocomplete:** Quick page title selection

## Installation

### Requirements

- PHP 7.4 or higher (PHP 8.2 recommended)
- Composer
- Web server (Apache, nginx, or PHP built-in server)

### Setup

1. **Clone the repository:**

    ```bash
    git clone <repository-url>
    cd NCC2Commons
    ```

2. **Install PHP dependencies:**

    ```bash
    cd public_html
    composer install
    ```

3. **Configure OAuth credentials:**

    ```bash
    cp confs/OAuthConfig.ini.example confs/OAuthConfig.ini
    ```

    Edit `confs/OAuthConfig.ini` with your OAuth credentials:

    ```ini
    consumerKey = 'your_consumer_key'
    consumerSecret = 'your_consumer_secret'
    target_domain = 'commons.wikimedia.org'
    source_site = 'https://nccommons.org'
    main_site = 'https://commons.wikimedia.org'
    tool_folder = 'ncc2commons'
    gUserAgent = 'NCC2Commons/1.0'
    cookie_key = 'your_encryption_key'
    ```

4. **Generate encryption key:**

    ```bash
    php generate-key.php
    ```

    Copy the output to `cookie_key` in your config file.

5. **Set environment variable:**
    ```bash
    export INIFILE=/path/to/OAuthConfig.ini
    ```

### Running Locally

```bash
cd public_html
php -S localhost:8000
```

Access the application at: http://localhost:8000/ncc_to_c/index.php

## Usage

1. **Login:** Click "Login" to authenticate with Wikimedia Commons
2. **Enter page title:** Type an NC Commons page title (e.g., a Radiopaedia case)
3. **Get files:** Click "get files" to extract file references from wikitext
4. **Review files:** Check the extracted file list in the textarea
5. **Start import:** Click "start" to begin the upload process
6. **Monitor progress:** Watch the status table as files are processed

## Architecture

### PHP Application Structure

```
public_html/
├── auth/              # Authentication and upload handlers
│   ├── config.php     # OAuth configuration loader
│   ├── load.php       # OAuth action dispatcher
│   ├── upload.php     # File download + Commons upload
│   └── helps.php      # Cookie encryption helpers
├── ncc_to_c/          # Main application
│   ├── index.php      # Main UI form
│   ├── up2.php        # Upload orchestrator
│   ├── text.php       # Wikitext transformation
│   ├── apis/          # AJAX endpoints
│   └── js/            # Frontend JavaScript
└── vendor/            # Composer dependencies
```

### Key Components

- **Authentication:** MediaWiki OAuth 1.0a with encrypted cookie storage
- **File Processing:** Wikitext parsing, license handling, category rewriting
- **Upload Workflow:** Client-driven sequential uploads with progress tracking
- **Frontend:** jQuery, Bootstrap 5, jQuery UI

## Migration to Flask

This project is actively being migrated from PHP to Python Flask. Complete documentation:

- **[Migration Assessment](docs/php-to-flask-migration/README.md)** — Full technical analysis
- **[Security Audit](docs/php-to-flask-migration/07-security-audit.md)** — Security findings and mitigations
- **[Proposed Architecture](docs/php-to-flask-migration/08-proposed-flask-architecture.md)** — Flask architecture design
- **[Migration Roadmap](docs/php-to-flask-migration/roadmap/README.md)** — 11-phase implementation plan

### Migration Goals

- Replace PHP with Python 3 + Flask
- Use `requests-oauthlib` for OAuth 1.0a
- Implement server-side sessions (replace encrypted cookies)
- Maintain functional equivalence with PHP version
- Deploy to Wikimedia Toolforge

## Security

### Current Issues (PHP)

The PHP implementation contains several security issues that will be addressed in the Flask migration:

- **SSRF risk:** Arbitrary URL downloads with disabled TLS verification
- **Cookie decryption fallback:** Potential token exposure
- **CSRF-on-upload:** No token validation before upload
- **Disabled TLS verification:** `CURLOPT_SSL_VERIFYPEER=false`

### Recommended Practices

- Use Flask server-side sessions instead of encrypted cookies
- Enable TLS verification for all HTTP clients
- Validate URLs before download (whitelist domains)
- Implement proper CSRF protection

## Deployment

### Toolforge Deployment

```bash
# Current deployment (PHP)
webservice --backend=kubernetes php8.2 start
```

**Note:** `service.manifest` declares `web: php7.4` but the tool was started with `php8.2`.

### Environment Variables

- `INIFILE` — Path to OAuth configuration file

## Testing

### Test Mode

Add `?test=1` to any URL or access via `localhost` to enable error display:

```
http://localhost:8000/ncc_to_c/index.php?test=1
```

### Running Tests

```bash
cd public_html/ncc_to_c/tests
php test_*.php
```

## Configuration Reference

| Parameter        | Description                                   |
| ---------------- | --------------------------------------------- |
| `consumerKey`    | OAuth consumer key                            |
| `consumerSecret` | OAuth consumer secret                         |
| `target_domain`  | Target wiki domain (commons.wikimedia.org)    |
| `source_site`    | Source wiki URL (https://nccommons.org)       |
| `main_site`      | Main wiki URL (https://commons.wikimedia.org) |
| `tool_folder`    | Tool path on Toolforge                        |
| `gUserAgent`     | User agent string for API requests            |
| `cookie_key`     | Defuse encryption key for cookies             |

## Dependencies

### PHP

- `mediawiki/oauthclient: ^1.2` — MediaWiki OAuth 1.0a client
- `defuse/php-encryption: ^2.4` — Cookie encryption

### Frontend

- jQuery 3.7.1
- Bootstrap 5.3.3
- jQuery UI 1.13.2
- DataTables 1.13.1
- Font Awesome 6.5.2

## Contributing

This project is currently in migration from PHP to Flask. Please refer to the [migration documentation](docs/php-to-flask-migration/) for implementation guidance.

## License

This project is deployed on Wikimedia Toolforge and follows Wikimedia Foundation policies.

## Links

- **Live tool:** https://ncc2commons.toolforge.org/
- **NC Commons:** https://nccommons.org
- **Wikimedia Commons:** https://commons.wikimedia.org
- **Toolforge:** https://toolforge.org
- **Migration docs:** [docs/php-to-flask-migration/](docs/php-to-flask-migration/)

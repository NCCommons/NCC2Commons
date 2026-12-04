"""Application configuration.

Port of ``public_html/auth/config.php`` (INI loading + URL derivation) with
environment overrides, per
``docs/php-to-flask-migration/08-proposed-flask-architecture.md`` §8.6.

The INI file stays the secret store on Toolforge (path from the ``INIFILE``
env var, same practice as the PHP app).  Missing ``consumerKey`` /
``consumerSecret`` is a hard startup error (parity with the 500 emitted by
``config.php:16-22``).
"""

from __future__ import annotations

import configparser
import os
import tempfile
from pathlib import Path

# Wikimedia-compliant User-Agent (fixes the non-compliant generic
# ``MediaWikiOAuthClient/1.0`` default found in the production INI —
# see docs/php-to-flask-migration/04-mediawiki-api-integration.md §4.5
# and 14-recommendations-and-open-questions.md recommendation 7a).
COMPLIANT_USER_AGENT = (
    "NCC2Commons/1.0 (https://ncc2commons.toolforge.org/; "
    "tools.ncc2commons@toolforge.org)"
)

# The generic library default that must NOT be used for Wikimedia calls.
_GENERIC_UA = "MediaWikiOAuthClient/1.0"

# Repository root: www/src/main_app/config/settings.py -> parents[4]
REPO_ROOT = Path(__file__).resolve().parents[4]


class ConfigError(RuntimeError):
    """Raised when mandatory configuration is missing/unreadable."""


def _strip_ini_quotes(value: str) -> str:
    """Mimic PHP ``parse_ini_file`` single/double-quote stripping."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _parse_ini(path: str | os.PathLike[str]) -> dict[str, str]:
    """Parse the OAuth INI file.

    The production INI is a flat ``key = value`` file (no sections) with
    optionally quoted values, e.g.::

        consumerKey = '...'
        main_site = "https://ncc2commons.toolforge.org"

    Unknown keys are tolerated (R10 mitigation).
    """
    p = Path(path)
    if not p.is_file():
        raise ConfigError(f"The ini file:({p}) could not be read")
    raw = p.read_text(encoding="utf-8")
    parser = configparser.ConfigParser(interpolation=None)
    # Wrap the flat file in a dummy section so configparser accepts it.
    parser.read_string("[__ini__]\n" + raw)
    return {k: _strip_ini_quotes(v) for k, v in parser["__ini__"].items()}


def _resolve_inifile() -> str | None:
    """INIFILE env (parity with config.php) with the same repo fallback as
    ``ncc_to_c/auth.php:5-13`` / ``ncc_to_c/header.php:5-13``."""
    for var in ("NCC_INIFILE", "INIFILE"):
        value = os.environ.get(var)
        if value:
            return value
    fallback = REPO_ROOT / "confs" / "OAuthConfig_commons_new.ini"
    if fallback.is_file():
        return str(fallback)
    return None


class Config:
    """Base configuration — values from the INI with ENV overrides."""

    # --- environment selection -------------------------------------------
    ENV = os.environ.get("NCC_ENV", "production").lower()
    DEBUG = False
    TESTING = False

    # --- INI-backed values (populated by init_app_config) -----------------
    CONSUMER_KEY: str = ""
    CONSUMER_SECRET: str = ""
    SECRET_KEY: str = ""
    MAIN_SITE: str = "https://ncc2commons.toolforge.org"
    TOOL_DOMAIN: str = "ncc2commons.toolforge.org"
    TARGET_DOMAIN: str = "commons.wikimedia.org"
    SOURCE_SITE: str = "nccommons.org"
    TOOL_FOLDER: str = "ncc_to_c"
    USER_AGENT: str = COMPLIANT_USER_AGENT

    # --- derived URLs (parity with config.php:31-33) ----------------------
    @classmethod
    def oauth_url(cls) -> str:
        return f"https://{cls.TARGET_DOMAIN}/w/index.php?title=Special:OAuth"

    @classmethod
    def api_url(cls) -> str:
        return f"https://{cls.TARGET_DOMAIN}/w/api.php"

    @classmethod
    def source_api_url(cls) -> str:
        return f"https://{cls.SOURCE_SITE}/w/api.php"

    # --- runtime limits / paths -------------------------------------------
    MAX_DOWNLOAD_BYTES: int = int(
        os.environ.get("NCC_MAX_DOWNLOAD_BYTES", 100 * 1024 * 1024)
    )  # 100 MB (fixes S14)
    ALLOWED_DOWNLOAD_HOSTS: set[str] = {SOURCE_SITE}  # fix S1 (SSRF allowlist)
    MAX_REDIRECT_HOPS: int = 3
    STRICT_IMAGE_MAGIC_BYTES: bool = True

    PROXY_TIMEOUT: tuple[int, int] = (5, 5)   # parity with apis/*.php (5 s)
    API_TIMEOUT: tuple[int, int] = (10, 30)
    UPLOAD_TIMEOUT: tuple[int, int] = (10, 120)
    CDN_CHECK_TIMEOUT: tuple[int, int] = (2, 3)
    CDN_CACHE_TTL_SECONDS: int = 30 * 60

    TMP_DIR: str = os.environ.get("NCC_TMP_DIR", tempfile.gettempdir())
    JOBS_DIR: str = os.environ.get(
        "NCC_JOBS_DIR", str(REPO_ROOT / "www" / "data" / "jobs")
    )

    # --- Flask session/cookie hardening (fixes S18) -----------------------
    SESSION_COOKIE_NAME = "ncc2commons_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # request bodies are tiny (forms/JSON)
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8
    PROPAGATE_EXCEPTIONS = False  # fix S12 — never leak internals

    # --- misc ---------------------------------------------------------------
    # The literal ``'comment'`` sent by the old up2.js is replaced with a
    # meaningful default (intentional deviation — visible on Commons;
    # recommendation 7 in 14-recommendations-and-open-questions.md).
    DEFAULT_UPLOAD_COMMENT = "Imported from nccommons.org via NCC2Commons"
    UPLOAD_COMMENT_MAX_LENGTH = 240
    FILENAME_MAX_LENGTH = 240

    @classmethod
    def from_ini(cls, inifile: str | os.PathLike[str] | None = None) -> None:
        """Load INI values onto the class (mutates class attributes).

        Mirrors ``auth/config.php``; raises :class:`ConfigError` on missing
        mandatory keys (startup failure instead of a per-request 500).
        """
        path = str(inifile) if inifile else _resolve_inifile()
        if not path:
            raise ConfigError(
                "No OAuth configuration INI found. Set the INIFILE (or "
                "NCC_INIFILE) environment variable to the path of "
                "OAuthConfig*.ini."
            )
        ini = _parse_ini(path)
        if not ini.get("consumerKey") or not ini.get("consumerSecret"):
            raise ConfigError(
                "Required configuration directives not found in ini file"
            )
        cls.CONSUMER_KEY = ini["consumerKey"]
        cls.CONSUMER_SECRET = ini["consumerSecret"]
        # NEW key: Flask SECRET_KEY (session signing).  The Defuse
        # ``cookie_key`` is NOT reusable (different format/role — see
        # 08-proposed-flask-architecture.md §8.6).
        cls.SECRET_KEY = (
            os.environ.get("NCC_SESSION_KEY")
            or ini.get("session_key")
            or ""
        )
        cls.MAIN_SITE = _strip_ini_quotes(
            os.environ.get("NCC_MAIN_SITE", ini.get("main_site", cls.MAIN_SITE))
        )
        cls.TOOL_DOMAIN = ini.get("tool_domain", cls.TOOL_DOMAIN)
        cls.TARGET_DOMAIN = ini.get("target_domain", cls.TARGET_DOMAIN)
        cls.SOURCE_SITE = ini.get("source_site", cls.SOURCE_SITE)
        cls.TOOL_FOLDER = ini.get("tool_folder", cls.TOOL_FOLDER)
        ua = ini.get("gUserAgent", "").strip()
        # Replace the non-compliant generic UA (recommendation 7a).
        cls.USER_AGENT = COMPLIANT_USER_AGENT if (not ua or ua == _GENERIC_UA) else ua
        cls.ALLOWED_DOWNLOAD_HOSTS = {cls.SOURCE_SITE}
        if not cls.SECRET_KEY:
            raise ConfigError(
                "Missing session_key in the INI (or NCC_SESSION_KEY env). "
                "Generate one with scripts/generate_secret.py."
            )


class DevConfig(Config):
    """Localhost relaxations mirroring the PHP ``localhost`` branches."""

    ENV = "development"
    DEBUG = True
    SESSION_COOKIE_SECURE = False
    # Dev runs without a real INI: accept dummy secrets so `flask run` works
    # (parity with the PHP localhost demo behavior).
    CONSUMER_KEY = os.environ.get("NCC_DEV_CONSUMER_KEY", "dev_consumer_key")
    CONSUMER_SECRET = os.environ.get("NCC_DEV_CONSUMER_SECRET", "dev_consumer_secret")
    SECRET_KEY = os.environ.get("NCC_SESSION_KEY", "dev-session-key-not-for-production")


class TestConfig(Config):
    """In-memory, no network (HTTP mocked with `responses`)."""

    ENV = "test"
    TESTING = True
    DEBUG = False
    SESSION_COOKIE_SECURE = False
    CONSUMER_KEY = "test_consumer_key"
    CONSUMER_SECRET = "test_consumer_secret"
    SECRET_KEY = "test-session-key"
    WTF_CSRF_ENABLED = False  # toggled per-test when CSRF must be exercised
    CDN_CACHE_TTL_SECONDS = 0
    JOBS_DIR = ""  # set per-test to a tmp_path
    TMP_DIR = ""  # set per-test to a tmp_path


class ProdConfig(Config):
    """Toolforge production."""

    ENV = "production"
    DEBUG = False


_CONFIG_MAP = {
    "development": DevConfig,
    "test": TestConfig,
    "production": ProdConfig,
}


def get_config_class(env: str | None = None) -> type[Config]:
    return _CONFIG_MAP.get((env or Config.ENV or "production").lower(), ProdConfig)

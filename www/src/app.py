"""WSGI entry point for the Toolforge python webservice.

``webservice --backend=kubernetes python3.11 start`` (uwsgi) loads
``app.py`` from ``~/www/python/src`` — both ``application`` and ``app`` are
exposed to cover the usual callable conventions.  Local dev: ``flask run``
with ``NCC_ENV=development`` (optionally a ``.env`` via python-dotenv).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Make ``main_app`` importable when uwsgi loads this file directly.
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:  # local development convenience (not needed on Toolforge)
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # pragma: no cover
    pass

from main_app import create_app  # noqa: E402

application = create_app()
app = application  # alias for `uwsgi --callable app` / flask CLI

if __name__ == "__main__":  # pragma: no cover
    application.run(debug=os.environ.get("NCC_ENV", "") == "development")

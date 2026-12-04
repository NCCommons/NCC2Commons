"""Auth decorators (phase 3 task 3).

``login_required`` reads the ``services/auth`` seam (session-backed now,
DB-backed in the NEXT PLAN) and replaces the PHP pattern of *ignoring* the
``identify()`` result (audit S10).  Anonymous JSON-API callers get a clean
401 JSON body — never an HTML error page (fixes S15-style leakage too).
"""

from __future__ import annotations

from functools import wraps

from flask import jsonify

from main_app.services import auth as auth_seam


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        creds = auth_seam.get_current_credentials()
        if creds is None:
            return (
                jsonify(
                    {
                        "error": {
                            "code": "not-authenticated",
                            "info": "You must be logged in via OAuth to perform this action.",
                        }
                    }
                ),
                401,
            )
        return fn(*args, **kwargs)

    return wrapper

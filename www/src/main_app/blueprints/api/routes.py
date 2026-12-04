"""JSON API blueprint: public proxies + the upload endpoint + healthz.

Replaces ``ncc_to_c/apis/get_text.php``, ``ncc_to_c/apis/get_img_info.php``
and ``auth/upload.php``.  Route contract per
08-proposed-flask-architecture.md §8.4; wire shapes are passthrough-parity
with the PHP endpoints so ``ncc.js`` / ``info.js`` / ``up2.js`` keep working
(aliases included — removed in phase 11).
"""

from __future__ import annotations

import logging

from flask import (
    Blueprint,
    Response,
    current_app,
    jsonify,
    request,
    session,
)

from main_app.decorators.auth_decorators import login_required
from main_app.services import auth as auth_seam
from main_app.services.download_service import DownloadError, DownloadService
from main_app.services.filetext_service import FileTextError, make_file_text
from main_app.services.mediawiki_service import (
    CSRFTokenError,
    FetchError,
    MediaWikiService,
)
from main_app.utils.security import (
    ValidationError,
    validate_comment,
    validate_download_url,
    validate_filename,
    validate_image_extension,
)

log = logging.getLogger(__name__)

bp = Blueprint("api", __name__)

# Best-effort per-session concurrency guard (phase 6 task 3 — the PHP app had
# none).  Cookie-based sessions make this approximate across workers; it only
# needs to stop a single client from fanning out many parallel uploads.
MAX_IN_FLIGHT_UPLOADS = 2


def _config():
    return current_app.config["NCC_CONFIG"]


def _public_mw() -> MediaWikiService:
    return MediaWikiService(_config())


# --- health -------------------------------------------------------------------

@bp.get("/healthz")
def healthz():
    return Response("ok", mimetype="text/plain")


# --- public proxies (A7 / A6) ---------------------------------------------------

def _get_text():
    """Raw wikitext of an nccommons page — body-as-text parity with
    ``apis/get_text.php`` (the PHP ``Content-type: application/json`` header
    mismatch is intentionally fixed to text/plain; ``ncc.js`` reads the body
    with ``response.text()`` and is unaffected)."""
    title = (request.args.get("title") or "").strip()
    if not title:
        return jsonify({"error": "No title provided"})
    try:
        text = _public_mw().raw_text(title)
    except FetchError as exc:
        log.error("get_text failed for %r: %s", title, exc)
        return Response("{}", mimetype="text/plain; charset=utf-8")  # parity
    return Response(text, mimetype="text/plain; charset=utf-8")


def _get_img_info():
    """imageinfo passthrough — exact param/JSON parity with
    ``apis/get_img_info.php`` (incl. ``File:`` auto-prefix)."""
    title = (request.args.get("title") or "").strip()
    if not title:
        return jsonify({"error": "No title provided"})
    try:
        data = _public_mw().imageinfo(title)
    except FetchError as exc:
        # S15 fix: structured error instead of a serialized exception;
        # '{}' fallback kept for wire parity with the PHP proxies.
        log.error("get_img_info failed for %r: %s", title, exc)
        return Response("{}", mimetype="application/json")
    return jsonify(data)


bp.add_url_rule("/api/get_text", "get_text", _get_text)
bp.add_url_rule("/ncc_to_c/apis/get_text.php", "get_text_alias", _get_text)
bp.add_url_rule("/api/get_img_info", "get_img_info", _get_img_info)
bp.add_url_rule(
    "/ncc_to_c/apis/get_img_info.php", "get_img_info_alias", _get_img_info
)


# --- upload (F12) -----------------------------------------------------------------

def _request_value(name: str) -> str:
    if request.is_json:
        value = (request.get_json(silent=True) or {}).get(name, "")
    else:
        value = request.form.get(name, "")
    return str(value or "")


@bp.post("/api/upload")
@login_required
def upload():
    """``auth/upload.php`` replacement — POST + CSRF + login required
    (fixes S2/S10).  Orchestration order mirrors the phase-6 plan:
    text → CSRF token → streamed download → Commons upload → passthrough.

    The client no longer needs to send ``url``: the server resolves it from
    the filename via imageinfo (preferred S1 kill).  A client-supplied
    ``url`` is still accepted during transition but allowlist-validated.
    """
    config = _config()
    filename_raw = _request_value("filename")
    comment = _request_value("comment")
    url = _request_value("url")

    # The old up2.js sent the literal 'comment' — replace with the
    # meaningful default (intentional deviation, recommendation 7).
    if not comment or comment == "comment":
        comment = config.DEFAULT_UPLOAD_COMMENT
    comment = validate_comment(comment)

    try:
        filename = validate_filename(filename_raw)
        validate_image_extension(filename)
    except ValidationError as exc:
        log.warning("upload rejected (%s): filename=%r user=%s",
                    exc, filename_raw, auth_seam.get_username())
        # Parity shape with upload.php:84 — {"error":"Invalid", …}.
        return jsonify({"error": "Invalid", "filename": filename_raw, "url": url})

    in_flight = session.get("uploads_in_flight", 0)
    if in_flight >= MAX_IN_FLIGHT_UPLOADS:
        return jsonify(
            {
                "error": {
                    "code": "too-many-uploads",
                    "info": "Too many uploads in flight for this session.",
                }
            }
        ), 429

    creds = auth_seam.get_current_credentials()
    assert creds is not None  # guaranteed by @login_required
    mw = MediaWikiService(config, access_token=(creds[0], creds[1]))
    downloader = DownloadService(config)

    session["uploads_in_flight"] = in_flight + 1
    try:
        # 1. wikitext transformation (F13)
        try:
            file_text = make_file_text(filename, mw, source_site=config.SOURCE_SITE)
        except FileTextError as exc:
            log.error("file text fetch failed for %r: %s", filename, exc)
            return jsonify(
                {
                    "error": {
                        "code": "source-text-unavailable",
                        "info": "Could not fetch the original file description from nccommons.",
                    }
                }
            )

        # 2. CSRF token from Commons (A4)
        try:
            token = mw.csrf_token()
        except CSRFTokenError as exc:
            log.error("csrf token fetch failed for %r: %s", filename, exc)
            return jsonify(
                {
                    "error": {
                        "code": "token-fetch-failed",
                        "info": "Could not obtain an upload token from Commons.",
                    }
                }
            )

        # 3. resolve + download (S1/S3/S7/S11/S14 fixes)
        try:
            if url:
                validate_download_url(url)
                image_url = url
            else:
                image_url = downloader.resolve_image_url(filename, _public_mw())
        except (ValidationError, DownloadError) as exc:
            log.warning("download url rejected for %r: %s", filename, exc)
            return jsonify({"error": "Invalid", "filename": filename, "url": url})

        with downloader.temp_dir() as tmp:
            try:
                path = downloader.download(image_url, tmp)
            except (DownloadError, ValidationError) as exc:
                log.error("download failed for %r: %s", filename, exc)
                return jsonify(
                    {
                        "error": {
                            "code": "download-failed",
                            "info": "Could not download the file from nccommons.",
                        }
                    }
                )

            # 4. upload to Commons (A5) — multipart, file streamed from disk
            with open(path, "rb") as fh:
                result = mw.upload(filename, file_text, comment, token, fileobj=fh)
    finally:
        session["uploads_in_flight"] = max(0, session.get("uploads_in_flight", 1) - 1)

    # 5. passthrough + structured audit log (phase 6 task 1.5)
    upload_result = result.get("upload") if isinstance(result, dict) else None
    outcome = "error"
    if isinstance(upload_result, dict):
        outcome = str(upload_result.get("result", "?"))
        if upload_result.get("warnings"):
            outcome += f" warnings={sorted(upload_result['warnings'])}"
    elif isinstance(result, dict) and result.get("error"):
        err = result["error"]
        outcome = f"error={err.get('code') if isinstance(err, dict) else err}"
    log.info(
        "upload user=%s filename=%r outcome=%s", creds[2], filename, outcome
    )
    return jsonify(result)

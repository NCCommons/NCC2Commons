"""Server-rendered pages (phase 8) — ports of ``public_html/index.php``,
``ncc_to_c/index.php`` and ``ncc_to_c/up2.php`` with DOM-contract parity
(same element ids/classes the JS depends on) and Jinja2 autoescaping
(fixes S5/S6).
"""

from __future__ import annotations

import logging

from flask import (
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    send_from_directory,
)

from main_app.services import auth as auth_seam
from main_app.services.joblog_service import log_files_to_json
from main_app.utils.cdn import cdn_base

log = logging.getLogger(__name__)

bp = Blueprint("main", __name__)

def _config():
    return current_app.config["NCC_CONFIG"]


def _username() -> str:
    return auth_seam.get_username()


# --- context processor (phase 3 task 4) ------------------------------------------

@bp.app_context_processor
def inject_globals():
    config = _config()
    return {
        "username": _username(),  # verified session username, autoescaped (S6 fix)
        "cdn_base": cdn_base,
        "source_site": config.SOURCE_SITE,
        "target_domain": config.TARGET_DOMAIN,
        "tool_folder": config.TOOL_FOLDER,
        "is_localhost": config.DEBUG,  # PHP localhost branches → DevConfig
    }


# --- F1: root redirect ------------------------------------------------------------

@bp.get("/")
def root():
    return redirect(f"/{_config().TOOL_FOLDER}/")


# --- F2: main form page -------------------------------------------------------------

def _index():
    config = _config()
    test = request.values.get("test", "")
    title = request.values.get("title", "")
    files = request.values.get("files", "")
    # DevConfig parity with index.php:19-21 (localhost demo title prefill).
    if not title and config.DEBUG:
        title = (
            'Radiopaedia case "Malignant" anomalous interarterial course of '
            "the right coronary artery id: 172209 study: 139098"
        )
    return render_template(
        "index.html",
        title=title,
        files=files,
        test=test,
        username=_username(),
    )


bp.add_url_rule("/ncc_to_c/", "index", _index)
bp.add_url_rule("/ncc_to_c/index.php", "index_alias", _index)


# --- F6: import job page & progress table ----------------------------------------------

def _up2():
    config = _config()
    title = request.values.get("title", "")
    files = request.values.get("files", "")
    # Parity with up2.php:18 — strip '|' before anything else.
    files = files.replace("|", "")

    rows = []
    for file in (line.strip() for line in files.split("\n")):
        if not file:
            continue
        rows.append(
            {
                "i": len(rows) + 1,
                "file": file,
                "url_file": f"https://{config.SOURCE_SITE}/wiki/{file}",
                "url_file_new": f"https://{config.TARGET_DOMAIN}/wiki/{file}",
            }
        )

    # F7: job logging side effect (best-effort, non-served dir).
    log_files_to_json(title, files, config.JOBS_DIR)

    return render_template(
        "up2.html",
        title=title,
        rows=rows,
        username=_username(),
        test=request.values.get("test", ""),
        autostart=bool(_username()) or config.DEBUG,
    )


bp.add_url_rule("/ncc_to_c/up2", "up2", _up2, methods=["GET", "POST"])
bp.add_url_rule("/ncc_to_c/up2.php", "up2_alias", _up2, methods=["GET", "POST"])


# --- toolinfo (Toolhub scrapes the site root) ----------------------------------------

@bp.get("/toolinfo.json")
def toolinfo():
    return send_from_directory(current_app.static_folder, "toolinfo.json")


# --- favicon -----------------------------------------------------------------------------

@bp.get("/favicon.ico")
def favicon():
    return send_from_directory(current_app.static_folder, "favicon.ico")

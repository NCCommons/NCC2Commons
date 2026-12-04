"""Job logging — port of ``ncc_to_c/log.php::log_files_to_json()`` (F7).

Writes ``{"title": …, "files": […]}`` to ``<uuid4>.json`` under
``Config.JOBS_DIR`` (a **non-served** data dir — the PHP app wrote into
``ncc_to_c/jobs/`` inside the web root).  Best-effort: failures are logged,
never propagated (parity: log.php's result was ignored by up2.php).
"""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

log = logging.getLogger(__name__)


def log_files_to_json(title: str, files: str, jobs_dir: str | Path) -> Path | None:
    """Persist one import job.  Returns the written path, or None on failure.

    ``files`` is split on ``"\\r\\n"`` — exact parity with
    ``log.php::explode("\\r\\n", $files)`` (a single-OS-line list therefore
    lands as one array element, same as the PHP behavior).
    """
    try:
        jobs = Path(jobs_dir)
        jobs.mkdir(parents=True, exist_ok=True)
        path = jobs / f"{uuid.uuid4().hex}.json"
        data = {"title": title, "files": files.split("\r\n")}
        path.write_text(json.dumps(data), encoding="utf-8")
        return path
    except OSError as exc:
        log.warning("job logging failed (non-fatal): %s", exc)
        return None

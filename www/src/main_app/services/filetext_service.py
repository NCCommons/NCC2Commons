"""1:1 port of ``public_html/ncc_to_c/text.php`` (phase 5).

The transformation order is significant and frozen by golden tests
(12-testing-strategy.md §12.3 priority 1):

1. filename: ``trim`` → spaces→``_`` → strip ``File:`` (PHP ``str_replace``
   is global — kept 1:1);
2. fetch the raw description of ``File:<name>`` from nccommons.org
   (URL-encoded — fixes S16);
3. inject the nccommons source link after ``|Source =`` at offset
   ``start + 10`` (exact ``substr_replace`` semantics), else append
   ``"\\n\\n* <link>\\n"``;
4. if ``{{PD-medical}}`` present: remove ``{{CC-BY-NC-SA-3.0}}`` and set
   ``|Permission ={{PD-medical}} ``;
5. strip ``[[Category:…]]`` with the same non-greedy regex (keeps PHP's
   lowercase-miss quirk: ``[[category:…]]`` survives);
6. append ``[[Category:Files imported from NC Commons]]\\n``.

**Intentional deviation** (phase 5 task 2 [R], to be recorded in the phase
11 sign-off): when the description fetch fails, PHP produced a degraded
text (link + category only, because ``file_get_contents`` returned
``false``); this port raises :class:`FileTextError` instead so the failure
surfaces per-row rather than publishing a broken description.
"""

from __future__ import annotations

import logging
import re

from main_app.services.mediawiki_service import FetchError

log = logging.getLogger(__name__)

_CATEGORY_RE = re.compile(r"\[\[Category:(.*?)\]\]")
_SOURCE_MARKER = "|Source ="
_IMPORTED_CATEGORY = "[[Category:Files imported from NC Commons]]\n"


class FileTextError(RuntimeError):
    """The original description could not be fetched."""


def normalize_filename(filename: str) -> str:
    """Parity with text.php:26-33."""
    filename = (filename or "").strip()
    filename = filename.replace(" ", "_")
    filename = filename.replace("File:", "")
    return filename


def inject_source_link(file_text: str, nccommons_link: str) -> str:
    """Parity with ``get_from_nc_commons()`` (text.php:12-19).

    ``|Source =`` found → insert ``"* <link> \\n*"`` at ``start + 10``
    (PHP ``substr_replace`` at an offset one char past the 9-char marker);
    otherwise append ``"\\n\\n* <link>\\n"``.
    """
    start = file_text.find(_SOURCE_MARKER)
    if start == -1:
        return file_text + f"\n\n* {nccommons_link}\n"
    insert_at = start + 10
    insertion = f"* {nccommons_link} \n*"
    return file_text[:insert_at] + insertion + file_text[insert_at:]


def make_file_text(filename: str, mw_service, source_site: str = "nccommons.org") -> str:
    """Full ``make_file_text()`` port.  ``mw_service`` supplies ``raw_text``."""
    filename = normalize_filename(filename)
    nccommons_link = f"[https://{source_site}/wiki/File:{filename} {source_site}]"

    try:
        text = mw_service.raw_text(f"File:{filename}")
    except FetchError as exc:
        raise FileTextError(f"could not fetch description for {filename!r}: {exc}") from exc

    text = inject_source_link(text, nccommons_link)

    # PD-medical handling (must run BEFORE the category strip — order parity).
    if "{{PD-medical}}" in text:
        text = text.replace("{{CC-BY-NC-SA-3.0}}", "")
        text = text.replace("|Permission =", "|Permission ={{PD-medical}} ")

    # Remove categories (non-greedy, case-sensitive — PHP regex parity).
    text = _CATEGORY_RE.sub("", text)

    return text + _IMPORTED_CATEGORY

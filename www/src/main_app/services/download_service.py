"""Validated, streamed remote-file download (phase 5).

Port of ``downloadFile()`` (auth/upload.php:34-57) with every audit fix:

* S1  — https-only + host allowlist, redirects re-validated hop by hop
        (``allow_redirects=False``);
* S3  — TLS certificate verification stays ON (requests default);
* S7  — files are written into a caller-provided temp dir **outside** the
        served tree;
* S11 — the caller context-manages the temp dir, so cleanup happens on
        every path (success *and* error);
* S14 — streamed in chunks with a hard byte cap (default 100 MB).

Also provides the preferred S1 kill: server-side image-URL resolution from
the filename (``resolve_image_url``), so the client no longer needs to send
a URL at all.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from urllib.parse import urljoin, urlparse

import requests

from main_app.utils.security import ValidationError, validate_download_url

log = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024

# Magic-number sniffing aligned with the client-side extension regex
# (jpg/jpeg, png, gif — see 05-file-upload-workflow.md §5.2 step 1).
_MAGIC: dict[str, tuple[bytes, ...]] = {
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "gif": (b"GIF87a", b"GIF89a"),
}


class DownloadError(RuntimeError):
    """Download rejected or failed."""


class DownloadService:
    def __init__(self, config, http: requests.Session | None = None) -> None:
        self.config = config
        self.http = http or requests.Session()
        self.http.headers.setdefault("User-Agent", config.USER_AGENT)

    # -- public API ------------------------------------------------------------

    @contextmanager
    def temp_dir(self) -> Iterator[Path]:
        """Context-managed temp dir rooted at ``Config.TMP_DIR`` (never the
        served tree — S7/S11)."""
        root = self.config.TMP_DIR or None
        with tempfile.TemporaryDirectory(prefix="ncc2c_", dir=root) as d:
            yield Path(d)

    def download(self, url: str, dest_dir: Path) -> Path:
        """Validate + stream ``url`` into ``dest_dir``; return the file path."""
        validate_download_url(url)
        final_url = self._follow_validated_redirects(url)

        dest = dest_dir / "download.bin"
        max_bytes = self.config.MAX_DOWNLOAD_BYTES
        written = 0
        try:
            with self.http.get(
                final_url,
                stream=True,
                timeout=self.config.API_TIMEOUT,
                allow_redirects=False,
            ) as resp:
                resp.raise_for_status()
                with open(dest, "wb") as fh:
                    for chunk in resp.iter_content(CHUNK_SIZE):
                        if not chunk:
                            continue
                        written += len(chunk)
                        if written > max_bytes:
                            raise DownloadError(
                                f"download exceeds {max_bytes} byte cap"
                            )
                        fh.write(chunk)
        except requests.RequestException as exc:
            raise DownloadError(f"download failed: {exc}") from exc

        if written == 0:
            raise DownloadError("download produced an empty file")

        if self.config.STRICT_IMAGE_MAGIC_BYTES:
            self._check_magic_bytes(dest, url)
        log.info("downloaded %d bytes from %s", written, final_url)
        return dest

    def resolve_image_url(self, filename: str, mw_service) -> str:
        """Server-side resolution of the direct image URL from a filename
        via the source wiki's imageinfo API (preferred S1 fix — the client
        sends only the filename)."""
        if not filename.startswith("File:"):
            filename = "File:" + filename
        data = mw_service.imageinfo(filename)
        pages = (data.get("query", {}) or {}).get("pages", []) or []
        if not pages or pages[0].get("missing"):
            raise DownloadError(f"{filename!r} does not exist on the source wiki")
        imageinfo = pages[0].get("imageinfo") or []
        if not imageinfo or not imageinfo[0].get("url"):
            raise DownloadError(f"no imageinfo URL for {filename!r}")
        url = imageinfo[0]["url"]
        validate_download_url(url)
        return url

    # -- internals ----------------------------------------------------------------

    def _follow_validated_redirects(self, url: str) -> str:
        """Manual redirect walk: every hop re-validated (scheme+host)."""
        current = url
        for _ in range(self.config.MAX_REDIRECT_HOPS + 1):
            resp = self.http.get(
                current,
                stream=True,
                allow_redirects=False,
                timeout=self.config.PROXY_TIMEOUT,
            )
            resp.close()
            if resp.status_code not in (301, 302, 303, 307, 308):
                return current
            location = resp.headers.get("Location", "")
            if not location:
                raise DownloadError(f"redirect without Location from {current}")
            current = urljoin(current, location)
            try:
                validate_download_url(current)
            except ValidationError as exc:
                raise DownloadError(f"redirect rejected: {exc}") from exc
        raise DownloadError("too many redirects")

    @staticmethod
    def _check_magic_bytes(path: Path, url: str) -> None:
        ext = url.rsplit(".", 1)[-1].lower() if "." in url else ""
        # Special:FilePath-style URLs may lack a usable extension — sniff
        # against *all* allowed signatures then.
        candidates = _MAGIC.get(ext) or tuple(
            sig for sigs in _MAGIC.values() for sig in sigs
        )
        head = path.read_bytes()[:8]
        if not any(head.startswith(sig) for sig in candidates):
            raise DownloadError(
                f"content is not a jpg/png/gif image (host {urlparse(url).hostname})"
            )


def copy_to_temp(src: Path, dest_dir: Path) -> Path:
    """Small helper used by tests/callers that already hold bytes on disk."""
    dst = dest_dir / src.name
    shutil.copyfile(src, dst)
    return dst

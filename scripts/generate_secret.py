#!/usr/bin/env python3
"""Generate a random secret for the Flask ``session_key`` INI entry.

Replaces ``generate-key.php`` (Defuse ASCII key).  Usage:

    python3 scripts/generate_secret.py            # print a new secret
    python3 scripts/generate_secret.py --ini PATH # append session_key to INI

On Toolforge, append the printed value to
``~/confs/OAuthConfig_commons_new.ini`` as ``session_key = '...'``
(file mode 0600, outside the served tree — same practice as today).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "www" / "src"))

from main_app.core.crypto import generate_secret  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--ini",
        help="append 'session_key' to this INI file instead of printing",
    )
    args = ap.parse_args()

    secret = generate_secret()
    if not args.ini:
        print(secret)
        return

    path = Path(args.ini)
    if not path.is_file():
        ap.error(f"no such file: {path}")
    content = path.read_text(encoding="utf-8")
    if "session_key" in content:
        print("session_key already present — not overwriting (parity with "
              "generate-key.php's refuse-to-overwrite behavior).", file=sys.stderr)
        raise SystemExit(1)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"\nsession_key = '{secret}'\n")
    os.chmod(path, 0o600)
    print(f"session_key appended to {path} (mode 0600)")


if __name__ == "__main__":
    main()

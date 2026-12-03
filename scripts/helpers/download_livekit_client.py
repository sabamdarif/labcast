#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Download the livekit-client browser bundle for offline LAN use.

Run once (with internet access) before deploying to the classroom network:
    cd backend
    uv run python ../scripts/helpers/download_livekit_client.py

The file is saved to backend/static/js/livekit-client.umd.min.js and served
by Django's static files. The teacher and student pages will not work without it.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from asset_downloads import fetch_file, latest_npm

DEST = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "static"
    / "js"
    / "livekit-client.umd.min.js"
)


def main() -> None:
    version = latest_npm("livekit-client")["version"]
    url = f"https://cdn.jsdelivr.net/npm/livekit-client@{version}/dist/livekit-client.umd.min.js"
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DEST.parent) as temporary:
        bundle = Path(temporary) / DEST.name
        fetch_file(url, bundle)
        bundle.replace(DEST)


if __name__ == "__main__":
    main()

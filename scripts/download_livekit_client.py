# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Download the livekit-client browser bundle for offline LAN use.

Run once (with internet access) before deploying to the classroom network:
    cd backend
    uv run python ../scripts/download_livekit_client.py

The file is saved to backend/static/js/livekit-client.umd.min.js and served
by Django's static files. The teacher and student pages will not work without it.
"""

import urllib.request
from pathlib import Path

URL = "https://cdn.jsdelivr.net/npm/livekit-client/dist/livekit-client.umd.min.js"
DEST = (
    Path(__file__).resolve().parent.parent
    / "backend"
    / "static"
    / "js"
    / "livekit-client.umd.min.js"
)


def main() -> None:
    print(f"Downloading {URL}")
    urllib.request.urlretrieve(URL, DEST)
    size = DEST.stat().st_size
    print(f"Saved {size // 1024} KB → {DEST}")


if __name__ == "__main__":
    main()

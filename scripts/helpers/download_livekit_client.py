#!/usr/bin/env python3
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

import json
import shutil
import urllib.request
from pathlib import Path

DEST = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "static"
    / "js"
    / "livekit-client.umd.min.js"
)


def fetch_latest_version() -> str:
    print("Fetching latest livekit-client version...")
    urls = [
        "https://registry.npmjs.org/livekit-client/latest",
        "https://data.jsdelivr.com/v1/packages/npm/livekit-client/resolved",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                version = str(data["version"])
                print(f"Latest livekit-client version: {version}")
                return version
        except Exception:
            continue
    raise RuntimeError("Failed to determine latest livekit-client version")


def download_bundle(version: str) -> None:
    url = f"https://cdn.jsdelivr.net/npm/livekit-client@{version}/dist/livekit-client.umd.min.js"
    print(f"Downloading {url}")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp, open(DEST, "wb") as f:
        shutil.copyfileobj(resp, f)
    size = DEST.stat().st_size
    print(f"Saved {size // 1024} KB → {DEST}")


def main() -> None:
    version = fetch_latest_version()
    download_bundle(version)


if __name__ == "__main__":
    main()

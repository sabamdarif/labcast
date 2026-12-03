# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Resolve current asset releases and download their build files."""

import json
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

STATIC_VENDOR = Path(__file__).resolve().parents[2] / "backend" / "static" / "vendor"
NPM = "https://registry.npmjs.org"


def fetch_json(url: str, *, accept: str = "application/json"):
    request = Request(url, headers={"Accept": accept, "User-Agent": "LabCast asset updater"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def latest_npm(package: str):
    release = fetch_json(f"{NPM}/{package}/latest")
    print(f"{package} {release['version']}", flush=True)
    return release


def latest_github(repository: str):
    release = fetch_json(f"https://api.github.com/repos/{repository}/releases/latest")
    print(f"{repository} {release['tag_name']}", flush=True)
    return release


def fetch_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["curl", "-fsSL", "--retry", "3", "--connect-timeout", "10", "-o", str(dest), url],
        check=True,
    )
    size = dest.stat().st_size
    if not size:
        raise RuntimeError(f"Empty download from {url}")
    print(f"Downloaded ({size // 1024:>4} KB) -> {dest.name}", flush=True)

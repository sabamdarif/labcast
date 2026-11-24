#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Download Symbols Nerd Font and subset it to only the icons used by the templates.

Run once (with internet access) after adding a new icon to templates/css:
    cd backend
    uv run python ../scripts/helpers/download_icons.py

The result is backend/static/fonts/icons.woff2, served offline by Django's
static files. Add new glyphs to UNICODES (look them up in the Symbols Nerd Font
cmap) and add the matching class to backend/static/css/icons.css.
"""

import json
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

UNICODES = (
    "U+F26C,"
    "U+ED7B,"
    "U+F186,"
    "U+F185,"
    "U+F00C,"
    "U+F058,"
    "U+F00D,"
    "U+F057,"
    "U+F071,"
    "U+F05A,"
    "U+F129,"
    "U+F06A,"
    "U+F060,"
    "U+F061,"
    "U+F067,"
    "U+F021,"
    "U+F03D,"
    "U+F233,"
    "U+F023,"
    "U+F19D,"
    "U+F007,"
    "U+F0C5,"
    "U+F108,"
    "U+F06E,"
    "U+F1F8,"
    "U+F08B,"
    "U+F132,"
    "U+F1EB,"
    "U+F111,"
    "U+F013,"
    "U+F0F3,"
    "U+F044,"
    "U+F1A0"
)

SOURCE_TTF = "SymbolsNerdFont-Regular.ttf"
DEST = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "static"
    / "fonts"
    / "icons.woff2"
)


def fetch_latest_release() -> tuple[str, str]:
    print("Fetching latest Nerd Fonts version...")
    api_url = "https://api.github.com/repos/ryanoasis/nerd-fonts/releases/latest"
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        tag = str(data["tag_name"])
        print(f"Latest Nerd Fonts version: {tag}")
        for asset in data.get("assets", []):
            if asset.get("name") == "NerdFontsSymbolsOnly.zip":
                return tag, str(asset.get("url"))
        return tag, f"https://github.com/ryanoasis/nerd-fonts/releases/download/{tag}/NerdFontsSymbolsOnly.zip"
    except Exception:
        res = subprocess.run(
            [
                "curl",
                "-sIL",
                "-o",
                "/dev/null",
                "-w",
                "%{url_effective}",
                "https://github.com/ryanoasis/nerd-fonts/releases/latest",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        tag = res.stdout.strip().rstrip("/").split("/")[-1]
        if not tag or not tag.startswith("v"):
            tag = "v3.5.1"
        print(f"Latest Nerd Fonts version: {tag}")
        return tag, f"https://github.com/ryanoasis/nerd-fonts/releases/download/{tag}/NerdFontsSymbolsOnly.zip"


def download_zip(url: str, dest: Path) -> None:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/octet-stream", "User-Agent": "Mozilla/5.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
            shutil.copyfileobj(resp, f)
    except Exception:
        cmd = ["curl", "-sSL", "--fail", "--retry", "3", "-o", str(dest), url]
        subprocess.run(cmd, check=True)


def main() -> None:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    tag, download_url = fetch_latest_release()
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "symbols.zip"
        print(f"Downloading Nerd Fonts {tag} assets...")
        download_zip(download_url, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extract(SOURCE_TTF, tmp)
        ttf = Path(tmp) / SOURCE_TTF
        print(f"Subsetting {SOURCE_TTF} to {UNICODES}")
        subprocess.run(
            [
                "uvx",
                "--from",
                "fonttools",
                "--with",
                "brotli",
                "pyftsubset",
                str(ttf),
                f"--unicodes={UNICODES}",
                f"--output-file={DEST}",
                "--flavor=woff2",
            ],
            check=True,
        )
    print(f"Saved {DEST.stat().st_size // 1024} KB → {DEST}")


if __name__ == "__main__":
    main()

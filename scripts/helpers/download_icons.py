#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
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

import subprocess
import tempfile
import zipfile
from pathlib import Path

from asset_downloads import fetch_file, latest_github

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


def main() -> None:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    release = latest_github("ryanoasis/nerd-fonts")
    url = next(
        (
            asset["browser_download_url"]
            for asset in release["assets"]
            if asset["name"] == "NerdFontsSymbolsOnly.zip"
        ),
        None,
    )
    if not url:
        raise RuntimeError("The latest Nerd Fonts release has no Symbols Only archive.")
    with tempfile.TemporaryDirectory(dir=DEST.parent) as tmp:
        zip_path = Path(tmp) / "symbols.zip"
        fetch_file(url, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extract(SOURCE_TTF, tmp)
        ttf = Path(tmp) / SOURCE_TTF
        font = Path(tmp) / DEST.name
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
                f"--output-file={font}",
                "--flavor=woff2",
            ],
            check=True,
        )
        font.replace(DEST)
    print(f"Saved {DEST.stat().st_size // 1024} KB → {DEST}")


if __name__ == "__main__":
    main()

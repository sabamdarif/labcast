# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Download Symbols Nerd Font and subset it to only the icons used by the templates.

Run once (with internet access) after adding a new icon to templates/css:
    cd backend
    uv run python ../scripts/download_icons.py

The result is backend/static/fonts/icons.woff2, served offline by Django's
static files. Add new glyphs to UNICODES (look them up in the Symbols Nerd Font
cmap) and add the matching class to backend/static/css/icons.css.
"""

import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# Font Awesome codepoints as assigned in Symbols Nerd Font (see css/icons.css)
UNICODES = (
    "U+F26C,"  # fa-tv
    "U+ED7B,"  # fa-clipboard-list
    "U+F186,"  # fa-moon
    "U+F185,"  # fa-sun
    "U+F00C,"  # fa-check
    "U+F058,"  # fa-circle-check
    "U+F00D,"  # fa-xmark
    "U+F057,"  # fa-circle-xmark
    "U+F071,"  # fa-triangle-exclamation
    "U+F05A,"  # fa-circle-info
    "U+F129,"  # fa-info
    "U+F06A,"  # fa-circle-exclamation
    "U+F060,"  # fa-arrow-left
    "U+F061,"  # fa-arrow-right
    "U+F067,"  # fa-plus
    "U+F021,"  # fa-rotate-right
    "U+F03D,"  # fa-video
    "U+F233,"  # fa-server
    "U+F023,"  # fa-lock
    "U+F19D,"  # fa-user-graduate
    "U+F007,"  # fa-user
    "U+F0C5,"  # fa-copy
    "U+F108,"  # fa-desktop
    "U+F06E,"  # fa-eye
    "U+F1F8,"  # fa-trash
    "U+F08B,"  # fa-right-from-bracket
    "U+F132,"  # fa-shield-halved
    "U+F1EB,"  # fa-wifi
    "U+F111,"  # fa-circle
    "U+F013,"  # fa-gear
    "U+F0F3,"  # fa-bell
    "U+F044"   # fa-pen-to-square, fa-edit
)

FONT_URL = (
    "https://github.com/ryanoasis/nerd-fonts/releases/download/v3.5.0/"
    "NerdFontsSymbolsOnly.zip"
)
SOURCE_TTF = "SymbolsNerdFont-Regular.ttf"
DEST = (
    Path(__file__).resolve().parent.parent
    / "backend"
    / "static"
    / "fonts"
    / "icons.woff2"
)


def main() -> None:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "symbols.zip"
        print(f"Downloading {FONT_URL}")
        urllib.request.urlretrieve(FONT_URL, zip_path)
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

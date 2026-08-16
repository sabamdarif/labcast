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
UNICODES = "U+F26C,U+ED7B"  # fa-tv, fa-clipboard-list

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

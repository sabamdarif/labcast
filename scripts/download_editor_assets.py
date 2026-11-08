# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Download Monaco Editor minimal distribution and client runners for offline LAN use.

Run once (with internet access) before deploying to the classroom network:
    cd backend
    uv run python ../scripts/download_editor_assets.py

Assets are saved under backend/static/vendor/monaco/ and backend/static/vendor/runners/
and served offline by Django's static files.
"""

import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC_VENDOR = REPO_ROOT / "backend" / "static" / "vendor"
MONACO_DEST = STATIC_VENDOR / "monaco" / "vs"
RUNNERS_DEST = STATIC_VENDOR / "runners"
COMPILERS_DEST = STATIC_VENDOR / "compilers"

CDNJS_BASE = "https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.52.2/min/vs"

MONACO_FILES = [
    "loader.min.js",
    "editor/editor.main.js",
    "editor/editor.main.css",
    "base/worker/workerMain.js",
    "basic-languages/python/python.js",
    "basic-languages/cpp/cpp.js",
    "basic-languages/java/java.js",
    "base/browser/ui/codicons/codicon/codicon.ttf",
]

BRYTHON_URL = "https://cdnjs.cloudflare.com/ajax/libs/brython/3.12.4/brython.min.js"
BRYTHON_STDLIB_URL = (
    "https://cdnjs.cloudflare.com/ajax/libs/brython/3.12.4/brython_stdlib.min.js"
)
PICOC_URL = "https://unpkg.com/picoc-js@1.0.12/dist/bundle.umd.js"
MARKED_URL = "https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js"


def fetch_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "curl",
        "-sSL",
        "--fail",
        "--retry",
        "3",
        "--connect-timeout",
        "10",
        "-o",
        str(dest),
        url,
    ]
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        print(f"Failed to download {url}", file=sys.stderr)
        sys.exit(1)
    size_kb = dest.stat().st_size // 1024
    print(f"Downloaded ({size_kb:>4} KB) -> {dest.name}", flush=True)


def download_monaco() -> None:
    print(f"Fetching Monaco Editor assets from {CDNJS_BASE}...", flush=True)
    MONACO_DEST.mkdir(parents=True, exist_ok=True)
    for rel_path in MONACO_FILES:
        url = f"{CDNJS_BASE}/{rel_path}"
        dest = MONACO_DEST / rel_path
        fetch_file(url, dest)

    loader_alias = MONACO_DEST / "loader.js"
    if not loader_alias.exists() and (MONACO_DEST / "loader.min.js").exists():
        shutil.copyfile(MONACO_DEST / "loader.min.js", loader_alias)
    print("Monaco Editor files downloaded successfully.", flush=True)


def download_runners() -> None:
    print("Fetching in-browser Python runner...", flush=True)
    RUNNERS_DEST.mkdir(parents=True, exist_ok=True)
    fetch_file(BRYTHON_URL, RUNNERS_DEST / "brython.min.js")
    fetch_file(BRYTHON_STDLIB_URL, RUNNERS_DEST / "brython_stdlib.min.js")
    print("Runner assets downloaded successfully.", flush=True)


def download_compilers() -> None:
    print("Fetching in-browser WebAssembly compilers and runtimes...", flush=True)
    COMPILERS_DEST.mkdir(parents=True, exist_ok=True)
    fetch_file(PICOC_URL, COMPILERS_DEST / "c.wasm.js")
    shutil.copyfile(RUNNERS_DEST / "brython.min.js", COMPILERS_DEST / "python.min.js")
    print("Compilers downloaded and vendored successfully.", flush=True)


def download_markdown() -> None:
    print("Fetching marked.js for offline markdown preview...", flush=True)
    marked_dest = STATIC_VENDOR / "marked" / "marked.min.js"
    fetch_file(MARKED_URL, marked_dest)
    print("Marked.js downloaded successfully.", flush=True)


def main() -> None:
    STATIC_VENDOR.mkdir(parents=True, exist_ok=True)
    download_monaco()
    download_runners()
    download_compilers()
    download_markdown()
    print(
        "\nAll assets downloaded successfully and vendored for offline LAN use.",
        flush=True,
    )


if __name__ == "__main__":
    main()

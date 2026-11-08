#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Download Monaco Editor minimal distribution and client runners for offline LAN use.

Run once (with internet access) before deploying to the classroom network:
    cd backend
    uv run python ../scripts/helpers/download_editor_assets.py

Assets are saved under backend/static/vendor/monaco/ and backend/static/vendor/runners/
and served offline by Django's static files.
"""

import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_VENDOR = REPO_ROOT / "backend" / "static" / "vendor"
MONACO_DEST = STATIC_VENDOR / "monaco" / "vs"
RUNNERS_DEST = STATIC_VENDOR / "runners"
COMPILERS_DEST = STATIC_VENDOR / "compilers"
PYODIDE_DEST = COMPILERS_DEST / "pyodide"
CLANG_DEST = COMPILERS_DEST / "clang"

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


def fetch_latest_monaco_version() -> str:
    print("Fetching latest Monaco Editor version...", flush=True)
    try:
        req = urllib.request.Request(
            "https://api.cdnjs.com/libraries/monaco-editor?fields=versions",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        versions = [v for v in data.get("versions", []) if "-" not in v]
        for ver in versions:
            check_url = (
                f"https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/{ver}/min/vs/"
                "basic-languages/python/python.js"
            )
            check_req = urllib.request.Request(
                check_url,
                headers={"User-Agent": "Mozilla/5.0"},
                method="HEAD",
            )
            try:
                with urllib.request.urlopen(check_req, timeout=5) as r:
                    if r.status == 200:
                        print(f"Latest compatible Monaco Editor version: {ver}", flush=True)
                        return ver
            except Exception:
                continue
    except Exception:
        pass
    fallback = "0.52.2"
    print(f"Using Monaco Editor version: {fallback}", flush=True)
    return fallback


def fetch_latest_brython_version() -> str:
    print("Fetching latest Brython version...", flush=True)
    urls = [
        "https://api.cdnjs.com/libraries/brython?fields=version",
        "https://registry.npmjs.org/brython/latest",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                ver = str(data["version"])
                print(f"Latest Brython version: {ver}", flush=True)
                return ver
        except Exception:
            continue
    fallback = "3.12.4"
    print(f"Using Brython version: {fallback}", flush=True)
    return fallback


def fetch_latest_picoc_version() -> str:
    print("Fetching latest picoc-js version...", flush=True)
    urls = [
        "https://registry.npmjs.org/picoc-js/latest",
        "https://data.jsdelivr.com/v1/packages/npm/picoc-js/resolved",
    ]
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                ver = str(data["version"])
                print(f"Latest picoc-js version: {ver}", flush=True)
                return ver
        except Exception:
            continue
    fallback = "1.0.12"
    print(f"Using picoc-js version: {fallback}", flush=True)
    return fallback


def fetch_latest_marked_version() -> tuple[str, str]:
    print("Fetching latest marked.js version...", flush=True)
    urls = [
        "https://api.cdnjs.com/libraries/marked?fields=version",
        "https://registry.npmjs.org/marked/latest",
    ]
    version = ""
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                version = str(data["version"])
                break
        except Exception:
            continue
    if not version:
        version = "12.0.2"
    print(f"Latest marked.js version: {version}", flush=True)

    candidates = [
        f"https://cdnjs.cloudflare.com/ajax/libs/marked/{version}/lib/marked.umd.min.js",
        f"https://cdnjs.cloudflare.com/ajax/libs/marked/{version}/marked.min.js",
        f"https://cdn.jsdelivr.net/npm/marked@{version}/lib/marked.umd.js",
    ]
    for curl in candidates:
        try:
            req = urllib.request.Request(
                curl,
                headers={"User-Agent": "Mozilla/5.0"},
                method="HEAD",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return version, curl
        except Exception:
            continue
    return version, f"https://cdnjs.cloudflare.com/ajax/libs/marked/{version}/marked.min.js"


def download_monaco() -> None:
    version = fetch_latest_monaco_version()
    base_url = f"https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/{version}/min/vs"
    print(f"Fetching Monaco Editor assets from {base_url}...", flush=True)
    MONACO_DEST.mkdir(parents=True, exist_ok=True)
    for rel_path in MONACO_FILES:
        url = f"{base_url}/{rel_path}"
        dest = MONACO_DEST / rel_path
        fetch_file(url, dest)

    loader_alias = MONACO_DEST / "loader.js"
    if not loader_alias.exists() and (MONACO_DEST / "loader.min.js").exists():
        shutil.copyfile(MONACO_DEST / "loader.min.js", loader_alias)
    print("Monaco Editor files downloaded successfully.", flush=True)


def download_runners() -> None:
    version = fetch_latest_brython_version()
    brython_url = f"https://cdnjs.cloudflare.com/ajax/libs/brython/{version}/brython.min.js"
    brython_stdlib_url = (
        f"https://cdnjs.cloudflare.com/ajax/libs/brython/{version}/brython_stdlib.min.js"
    )
    print("Fetching in-browser Python runner...", flush=True)
    RUNNERS_DEST.mkdir(parents=True, exist_ok=True)
    fetch_file(brython_url, RUNNERS_DEST / "brython.min.js")
    fetch_file(brython_stdlib_url, RUNNERS_DEST / "brython_stdlib.min.js")
    print("Runner assets downloaded successfully.", flush=True)


def download_compilers() -> None:
    version = fetch_latest_picoc_version()
    picoc_url = f"https://unpkg.com/picoc-js@{version}/dist/bundle.umd.js"
    print("Fetching in-browser WebAssembly compilers and runtimes...", flush=True)
    COMPILERS_DEST.mkdir(parents=True, exist_ok=True)
    fetch_file(picoc_url, COMPILERS_DEST / "c.wasm.js")
    shutil.copyfile(RUNNERS_DEST / "brython.min.js", COMPILERS_DEST / "python.min.js")
    print("Compilers downloaded and vendored successfully.", flush=True)


def download_pyodide() -> None:
    print("Fetching in-browser Pyodide Python WebAssembly runtime...", flush=True)
    PYODIDE_DEST.mkdir(parents=True, exist_ok=True)
    base_url = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full"
    files = [
        "pyodide.js",
        "pyodide.asm.js",
        "pyodide.asm.wasm",
        "python_stdlib.zip",
        "pyodide-lock.json",
    ]
    for fname in files:
        fetch_file(f"{base_url}/{fname}", PYODIDE_DEST / fname)
    print("Pyodide assets downloaded successfully.", flush=True)


def download_clang() -> None:
    print("Fetching in-browser Clang C/C++ WebAssembly compiler...", flush=True)
    CLANG_DEST.mkdir(parents=True, exist_ok=True)
    base_raw = "https://raw.githubusercontent.com/binji/wasm-clang/demo"
    files = [
        "memfs",
        "sysroot.tar",
        "clang",
        "lld",
    ]
    for fname in files:
        fetch_file(f"{base_raw}/{fname}", CLANG_DEST / fname)
    print("Clang WebAssembly compiler assets downloaded successfully.", flush=True)


def download_markdown() -> None:
    _ver, marked_url = fetch_latest_marked_version()
    print("Fetching marked.js for offline markdown preview...", flush=True)
    marked_dest = STATIC_VENDOR / "marked" / "marked.min.js"
    fetch_file(marked_url, marked_dest)
    print("Marked.js downloaded successfully.", flush=True)


def main() -> None:
    STATIC_VENDOR.mkdir(parents=True, exist_ok=True)
    download_monaco()
    download_runners()
    download_compilers()
    download_pyodide()
    download_clang()
    download_markdown()
    print(
        "\nAll assets downloaded successfully and vendored for offline LAN use.",
        flush=True,
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Download the editor and browser runtimes for offline classroom use."""

import re
import shutil
from collections.abc import Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from asset_downloads import NPM, STATIC_VENDOR, fetch_file, fetch_json, latest_npm

MONACO_FILES = (
    "basic-languages/python/python.js",
    "loader.min.js",
    "editor/editor.main.js",
    "editor/editor.main.css",
    "base/worker/workerMain.js",
    "basic-languages/cpp/cpp.js",
    "basic-languages/java/java.js",
    "base/browser/ui/codicons/codicon/codicon.ttf",
)
PYODIDE_FILES = (
    "pyodide.asm.js",
    "pyodide.js",
    "pyodide.asm.wasm",
    "python_stdlib.zip",
    "pyodide-lock.json",
)


def available(url: str) -> bool:
    request = Request(url, headers={"User-Agent": "LabCast asset updater"}, method="HEAD")
    try:
        with urlopen(request, timeout=15):
            return True
    except HTTPError as error:
        if error.code == 404:
            return False
        raise


def stable_versions(versions: Iterable[str]) -> list[str]:
    stable = (v for v in versions if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v))
    return sorted(stable, key=lambda v: tuple(map(int, v.split("."))), reverse=True)


def monaco_base() -> str:
    api = "https://api.cdnjs.com/libraries/monaco-editor"
    versions = fetch_json(f"{api}?fields=versions")["versions"]
    required = {f"min/vs/{file}" for file in MONACO_FILES}
    # New Monaco releases no longer expose the AMD modules used by the editor.
    for version in stable_versions(versions):
        files = fetch_json(f"{api}/{version}?fields=files")["files"]
        if required.issubset(files):
            print(f"Monaco Editor {version}", flush=True)
            return f"https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/{version}/min/vs"
    raise RuntimeError("No stable Monaco release has the required AMD browser files.")


def download_monaco(vendor: Path) -> None:
    base = monaco_base()
    dest = vendor / "monaco" / "vs"
    for file in MONACO_FILES:
        fetch_file(f"{base}/{file}", dest / file)
    shutil.copyfile(dest / "loader.min.js", dest / "loader.js")


def download_runners(vendor: Path) -> None:
    version = latest_npm("brython")["version"]
    base = f"https://cdn.jsdelivr.net/npm/brython@{version}"
    for file in ("brython.min.js", "brython_stdlib.min.js"):
        fetch_file(f"{base}/{file}", vendor / "runners" / file)

    version = latest_npm("picoc-js")["version"]
    fetch_file(
        f"https://unpkg.com/picoc-js@{version}/dist/bundle.umd.js",
        vendor / "compilers" / "c.wasm.js",
    )
    shutil.copyfile(vendor / "runners" / "brython.min.js", vendor / "compilers" / "python.min.js")


def download_pyodide(vendor: Path) -> None:
    versions = fetch_json(f"{NPM}/pyodide", accept="application/vnd.npm.install-v1+json")["versions"]
    # The exam worker loads Pyodide's classic script with importScripts().
    for version in stable_versions(versions):
        base = f"https://cdn.jsdelivr.net/pyodide/v{version}/full"
        if all(available(f"{base}/{file}") for file in PYODIDE_FILES):
            print(f"Pyodide {version}", flush=True)
            for file in PYODIDE_FILES:
                fetch_file(f"{base}/{file}", vendor / "compilers" / "pyodide" / file)
            return
    raise RuntimeError("No stable Pyodide release has the required classic browser files.")


def download_clang(vendor: Path) -> None:
    branch = fetch_json("https://api.github.com/repos/binji/wasm-clang/branches/demo")
    revision = branch["commit"]["sha"]
    base = f"https://raw.githubusercontent.com/binji/wasm-clang/{revision}"
    print(f"wasm-clang {revision}", flush=True)
    for file in ("memfs", "sysroot.tar", "clang", "lld"):
        fetch_file(f"{base}/{file}", vendor / "compilers" / "clang" / file)


def download_markdown(vendor: Path) -> None:
    version = latest_npm("marked")["version"]
    fetch_file(
        f"https://cdn.jsdelivr.net/npm/marked@{version}/lib/marked.umd.js",
        vendor / "marked" / "marked.min.js",
    )


def main() -> None:
    with TemporaryDirectory() as temporary:
        vendor = Path(temporary)
        download_monaco(vendor)
        download_runners(vendor)
        download_pyodide(vendor)
        download_clang(vendor)
        download_markdown(vendor)
        shutil.copytree(vendor, STATIC_VENDOR, dirs_exist_ok=True)
    print("Editor and runner assets updated.", flush=True)


if __name__ == "__main__":
    main()

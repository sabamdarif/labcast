#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Run all asset download helpers, verify outputs, and optionally commit updates.

Usage:
    uv run python scripts/update_assets.py [--no-commit]
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HELPERS_DIR = REPO_ROOT / "scripts" / "helpers"
STATIC_DIR = REPO_ROOT / "backend" / "static"

SCRIPTS = [
    HELPERS_DIR / "download_livekit_client.py",
    HELPERS_DIR / "download_icons.py",
    HELPERS_DIR / "download_editor_assets.py",
    HELPERS_DIR / "download_terminal_assets.py",
]

VERIFIED_FILES = [
    STATIC_DIR / "js" / "livekit-client.umd.min.js",
    STATIC_DIR / "fonts" / "icons.woff2",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "loader.min.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "loader.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "editor" / "editor.main.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "editor" / "editor.main.css",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "base" / "worker" / "workerMain.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "basic-languages" / "python" / "python.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "basic-languages" / "cpp" / "cpp.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "basic-languages" / "java" / "java.js",
    STATIC_DIR / "vendor" / "monaco" / "vs" / "base" / "browser" / "ui" / "codicons" / "codicon" / "codicon.ttf",
    STATIC_DIR / "vendor" / "runners" / "brython.min.js",
    STATIC_DIR / "vendor" / "runners" / "brython_stdlib.min.js",
    STATIC_DIR / "vendor" / "compilers" / "c.wasm.js",
    STATIC_DIR / "vendor" / "compilers" / "python.min.js",
    STATIC_DIR / "vendor" / "compilers" / "pyodide" / "pyodide.js",
    STATIC_DIR / "vendor" / "compilers" / "pyodide" / "pyodide.asm.js",
    STATIC_DIR / "vendor" / "compilers" / "pyodide" / "pyodide.asm.wasm",
    STATIC_DIR / "vendor" / "compilers" / "pyodide" / "python_stdlib.zip",
    STATIC_DIR / "vendor" / "compilers" / "pyodide" / "pyodide-lock.json",
    STATIC_DIR / "vendor" / "compilers" / "clang" / "memfs",
    STATIC_DIR / "vendor" / "compilers" / "clang" / "sysroot.tar",
    STATIC_DIR / "vendor" / "compilers" / "clang" / "clang",
    STATIC_DIR / "vendor" / "compilers" / "clang" / "lld",
    STATIC_DIR / "vendor" / "compilers" / "clang" / "clang_runner.js",
    STATIC_DIR / "vendor" / "marked" / "marked.min.js",
    STATIC_DIR / "vendor" / "terminal" / "unkernel" / "web.mjs",
    STATIC_DIR / "vendor" / "terminal" / "unkernel" / "_chunks" / "core.mjs",
    STATIC_DIR / "vendor" / "terminal" / "unkernel" / "unkernel.wasm",
    STATIC_DIR / "vendor" / "terminal" / "unkernel" / "alpine.erofs",
    STATIC_DIR / "vendor" / "terminal" / "xterm" / "xterm.mjs",
    STATIC_DIR / "vendor" / "terminal" / "xterm" / "xterm.css",
    STATIC_DIR / "vendor" / "terminal" / "xterm" / "addon-fit.mjs",
]


def run_download_scripts() -> None:
    for script in SCRIPTS:
        print(f"\n=== Running {script.name} ===", flush=True)
        cmd = [sys.executable, str(script)]
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0:
            print(
                f"Error: {script.name} failed with exit code {res.returncode}",
                file=sys.stderr,
            )
            sys.exit(res.returncode)


def verify_files() -> bool:
    print("\n=== Verifying downloaded assets ===", flush=True)
    all_ok = True
    for file_path in VERIFIED_FILES:
        rel_path = file_path.relative_to(REPO_ROOT)
        if not file_path.exists():
            print(f"MISSING: {rel_path}", file=sys.stderr)
            all_ok = False
        elif file_path.stat().st_size == 0:
            print(f"EMPTY: {rel_path}", file=sys.stderr)
            all_ok = False
        else:
            size_kb = file_path.stat().st_size // 1024
            print(f"OK ({size_kb:>4} KB): {rel_path}", flush=True)
    return all_ok


def commit_changes(commit_message: str) -> None:
    print("\n=== Checking for changes to commit ===", flush=True)
    status = subprocess.run(
        ["git", "status", "--porcelain", str(STATIC_DIR)],
        capture_output=True,
        text=True,
        check=False,
    )
    if not status.stdout.strip():
        print("No asset changes to commit.", flush=True)
        return

    print("Staging updated static assets...", flush=True)
    subprocess.run(["git", "add", str(STATIC_DIR)], check=True)

    print(f"Committing changes: {commit_message}", flush=True)
    subprocess.run(["git", "commit", "-m", commit_message], check=True)
    print("Committed successfully.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Update and verify vendor assets.")
    parser.add_argument(
        "--no-commit",
        action="store_true",
        help="Skip committing updated assets to git",
    )
    parser.add_argument(
        "--message",
        default="chore(vendor): update offline assets to latest versions",
        help="Commit message to use when committing",
    )
    args = parser.parse_args()

    run_download_scripts()
    if not verify_files():
        print("Verification failed. Some assets are missing or empty.", file=sys.stderr)
        sys.exit(1)

    print("\nAll assets verified successfully.", flush=True)
    if not args.no_commit:
        commit_changes(args.message)


if __name__ == "__main__":
    main()

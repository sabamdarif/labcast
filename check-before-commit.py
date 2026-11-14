#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>

"""
Pre-commit checks runner.

Runs em dash checks, Ruff, Pyright, Mypy, and Pytest against the project,
stopping and exiting with a non-zero status if any check fails.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

GREEN = "\033[0;32m"
RED = "\033[0;31m"
BLUE = "\033[0;34m"
NC = "\033[0m"

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = (ROOT_DIR / "backend").resolve()

EM_DASH_PATTERN = re.compile(r"[\u2014\u2013]|[a-zA-Z]--[a-zA-Z]")
EXCLUDED_PATHS = {
    "backend/static/vendor",
    "backend/static/js/livekit-client.umd.min.js",
    ".git",
    ".labcast",
}
EXCLUDED_EXTS = {".png", ".ico", ".woff2", ".ttf", ".lock"}


def check_no_em_dash() -> None:
    """Check staged changes and repository files for em dashes."""
    print(f"\n{BLUE}Running Em Dash Check...{NC}")
    hits: list[str] = []

    try:
        diff_res = subprocess.run(
            ["git", "diff", "--cached", "-U0"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        if diff_res.returncode == 0 and diff_res.stdout:
            for line in diff_res.stdout.splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    added = line[1:]
                    if EM_DASH_PATTERN.search(added):
                        hits.append(f"staged: {added.strip()}")
    except Exception:
        pass

    try:
        ls_res = subprocess.run(
            ["git", "ls-files"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        files = ls_res.stdout.splitlines() if ls_res.returncode == 0 else []
    except Exception:
        files = []

    for rel_path in files:
        if any(rel_path == exc or rel_path.startswith(f"{exc}/") for exc in EXCLUDED_PATHS):
            continue
        if any(rel_path.endswith(ext) for ext in EXCLUDED_EXTS):
            continue

        file_path = ROOT_DIR / rel_path
        if not file_path.is_file():
            continue

        is_css = rel_path.endswith(".css")
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as fp:
                for line_num, line in enumerate(fp, 1):
                    pattern = re.compile(r"[\u2014\u2013]") if is_css else EM_DASH_PATTERN
                    if pattern.search(line):
                        hits.append(f"{rel_path}:{line_num}: {line.strip()}")
        except Exception:
            pass

    if hits:
        print(f"{RED}\u2717 Em Dash Check failed!{NC}")
        print("Em dash in added lines, a comma, a colon or two sentences says it:")
        for hit in hits:
            print(f"  {hit}")
        sys.exit(1)

    print(f"{GREEN}\u2713 Em Dash Check passed!{NC}")


def run_check(name: str, *command: str) -> None:
    """Run a check command and print its status, exiting on failure."""
    print(f"\n{BLUE}Running {name}...{NC}")
    env = os.environ.copy()
    env.setdefault("SECRET_KEY", "test-secret-key-at-least-32-chars-long-for-testing")
    env.setdefault("LIVEKIT_API_KEY", "devkey")
    env.setdefault("LIVEKIT_API_SECRET", "devsecret_labcast_jwt_secret_key_32b")
    env.setdefault("ALLOWED_HOSTS", "localhost,127.0.0.1")
    env.setdefault("LIVEKIT_URL", "ws://127.0.0.1:7880")
    if not (ROOT_DIR / ".env").is_file() and (ROOT_DIR / ".env.local").is_file():
        env.setdefault("LOCAL_TESTING", "1")
    result = subprocess.run(command, cwd=BACKEND_DIR, env=env, check=False)
    if result.returncode == 0:
        print(f"{GREEN}\u2713 {name} passed!{NC}")
    else:
        print(f"{RED}\u2717 {name} failed!{NC}")
        sys.exit(1)


def main() -> None:
    print(f"{BLUE}=== Starting Pre-Commit Checks ==={NC}")

    if not BACKEND_DIR.is_dir():
        print(f"{RED}Backend directory not found: {BACKEND_DIR}{NC}")
        sys.exit(1)

    check_no_em_dash()
    run_check("Ruff Check", "uv", "run", "ruff", "check", ".")
    run_check("Pyright Type Check", "uv", "run", "pyright", ".")
    run_check("Mypy Type Check", "uv", "run", "mypy", ".")
    run_check("Pytest (Unit Tests)", "uv", "run", "pytest")

    print(f"\n{GREEN}=== All checks passed. Ready to commit. ==={NC}")


if __name__ == "__main__":
    main()

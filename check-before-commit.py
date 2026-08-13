#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>

"""
Pre-commit checks runner.

Runs Ruff, Pyright, Mypy, and Pytest against the backend directory,
stopping and exiting with a non-zero status if any check fails.
"""

import subprocess
import sys
from pathlib import Path

# Color codes for pretty printing
GREEN = "\033[0;32m"
RED = "\033[0;31m"
BLUE = "\033[0;34m"
NC = "\033[0m"  # No Color

BACKEND_DIR = (Path(__file__).resolve().parent / "backend").resolve()


def run_check(name: str, *command: str) -> None:
    """Run a check command and print its status, exiting on failure."""
    print(f"\n{BLUE}Running {name}...{NC}")
    result = subprocess.run(command, cwd=BACKEND_DIR, check=False)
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

    run_check("Ruff Check", "uv", "run", "ruff", "check", ".")
    run_check("Pyright Type Check", "uv", "run", "pyright", ".")
    run_check("Mypy Type Check", "uv", "run", "mypy", ".")
    run_check("Pytest (Unit Tests)", "uv", "run", "pytest")

    print(f"\n{GREEN}=== All checks passed. Ready to commit. ==={NC}")


if __name__ == "__main__":
    main()

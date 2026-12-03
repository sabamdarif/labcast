# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Vendor the pinned browser terminal, kernel, and matching offline Alpine image."""

import argparse
import hashlib
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from download_editor_assets import STATIC_VENDOR, fetch_file

UNKERNEL = "0.3.0-261202-b033dc7"
REGISTRY = "https://registry.npmjs.org"
RELEASE = f"https://github.com/pithings/unkernel/releases/download/v{UNKERNEL}"
DEST = STATIC_VENDOR / "terminal"
ASSETS = {
    "unkernel.tgz": (
        f"{REGISTRY}/unkernel/-/unkernel-{UNKERNEL}.tgz",
        "8d080d9446794c444e5a86704781d23e7ce33638c795d2293338a728977a91c3",
        "unkernel",
        {
            "LICENSE": "LICENSE",
            "LICENSE-MIT": "LICENSE-MIT",
            "THIRD-PARTY.md": "THIRD-PARTY.md",
            "dist/web.mjs": "web.mjs",
            "dist/_chunks/core.mjs": "_chunks/core.mjs",
            "dist/unkernel.wasm": "unkernel.wasm",
        },
    ),
    "xterm.tgz": (
        f"{REGISTRY}/@xterm/xterm/-/xterm-6.0.0.tgz",
        "908e66e04af6c8dc6b00dd3b54de088e2e81e5ed866284fd6c2fb3c2d1c7a3f6",
        "xterm",
        {"LICENSE": "LICENSE", "css/xterm.css": "xterm.css", "lib/xterm.mjs": "xterm.mjs"},
    ),
    "fit.tgz": (
        f"{REGISTRY}/@xterm/addon-fit/-/addon-fit-0.11.0.tgz",
        "26003b4517a132b64e4ff228fd88a5fda3fff5e606c76093f6dcff772e9ecec0",
        "xterm",
        {"LICENSE": "LICENSE-addon-fit", "lib/addon-fit.mjs": "addon-fit.mjs"},
    ),
    "alpine.erofs": (
        f"{RELEASE}/alpine.erofs",
        "2826402c876e22d1ac0fa07d9324eb66273234aaaf8e81b8b8521db517e3c395",
        "unkernel",
        {},
    ),
}


def vendor(downloads: Path) -> None:
    for filename, (url, digest, _, _) in ASSETS.items():
        source = downloads / filename
        if not source.exists():
            fetch_file(url, source)
        with source.open("rb") as data:
            if hashlib.file_digest(data, "sha256").hexdigest() != digest:
                raise SystemExit(f"SHA-256 mismatch for {source}")

    for filename, (_, _, directory, members) in ASSETS.items():
        root = DEST / directory
        root.mkdir(parents=True, exist_ok=True)
        if not members:
            shutil.copyfile(downloads / filename, root / filename)
            continue
        with tarfile.open(downloads / filename) as archive:
            for member, name in members.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                data = archive.extractfile(f"package/{member}")
                if data is None:
                    raise SystemExit(f"Missing {member} in {filename}")
                with data, target.open("wb") as output:
                    shutil.copyfileobj(data, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, help="Directory with downloaded release assets")
    args = parser.parse_args()
    if args.downloads:
        args.downloads.mkdir(parents=True, exist_ok=True)
        vendor(args.downloads)
    else:
        with TemporaryDirectory() as temp:
            vendor(Path(temp))

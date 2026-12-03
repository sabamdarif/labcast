# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Vendor the current browser terminal and verified, matching Unkernel assets."""

import argparse
import base64
import hashlib
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from asset_downloads import STATIC_VENDOR, fetch_file, latest_github, latest_npm

DEST = STATIC_VENDOR / "terminal"
UNKERNEL_FILES = {
    "LICENSE": "LICENSE",
    "LICENSE-MIT": "LICENSE-MIT",
    "THIRD-PARTY.md": "THIRD-PARTY.md",
    "dist/web.mjs": "web.mjs",
    "dist/_chunks/core.mjs": "_chunks/core.mjs",
    "dist/unkernel.wasm": "unkernel.wasm",
}
XTERM_FILES = {"LICENSE": "LICENSE", "css/xterm.css": "xterm.css", "lib/xterm.mjs": "xterm.mjs"}
FIT_FILES = {"LICENSE": "LICENSE-addon-fit", "lib/addon-fit.mjs": "addon-fit.mjs"}


def matches(path: Path, algorithm: str, digest: bytes) -> bool:
    with path.open("rb") as data:
        return hashlib.file_digest(data, algorithm).digest() == digest


def verified_file(
    downloads: Path, temporary: Path, filename: str, url: str, algorithm: str, digest: bytes,
) -> Path:
    source = downloads / filename
    if source.is_file() and matches(source, algorithm, digest):
        return source
    candidate = temporary / filename
    fetch_file(url, candidate)
    if not matches(candidate, algorithm, digest):
        raise RuntimeError(f"{algorithm} mismatch for {url}")
    if candidate != source:
        shutil.copyfile(candidate, source)
    return source


def unpack(source: Path, dest: Path, members: dict[str, str]) -> None:
    with tarfile.open(source) as archive:
        for member, name in members.items():
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            data = archive.extractfile(f"package/{member}")
            if data is None:
                raise RuntimeError(f"{member} is not a file in {source.name}")
            with data, target.open("wb") as output:
                shutil.copyfileobj(data, output)


def vendor(downloads: Path | None = None) -> None:
    release = latest_github("pithings/unkernel")
    assets = {asset["name"]: asset for asset in release["assets"]}
    with TemporaryDirectory() as directory:
        temporary = Path(directory)
        downloads = downloads or temporary
        downloads.mkdir(parents=True, exist_ok=True)
        staging = temporary / "terminal"
        unkernel = staging / "unkernel"
        for filename in ("unkernel.tgz", "alpine.erofs"):
            asset = assets[filename]
            algorithm, digest = asset["digest"].split(":", 1)
            source = verified_file(
                downloads, temporary, filename, asset["browser_download_url"], algorithm,
                bytes.fromhex(digest),
            )
            if filename == "unkernel.tgz":
                unpack(source, unkernel, UNKERNEL_FILES)
            else:
                shutil.copyfile(source, unkernel / filename)

        for package, filename, members in (
            ("@xterm/xterm", "xterm.tgz", XTERM_FILES),
            ("@xterm/addon-fit", "fit.tgz", FIT_FILES),
        ):
            dist = latest_npm(package)["dist"]
            algorithm, digest = dist["integrity"].split("-", 1)
            source = verified_file(
                downloads, temporary, filename, dist["tarball"], algorithm,
                base64.b64decode(digest, validate=True),
            )
            unpack(source, staging / "xterm", members)

        shutil.copytree(staging, DEST, dirs_exist_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, help="Cache verified release downloads here")
    vendor(parser.parse_args().downloads)

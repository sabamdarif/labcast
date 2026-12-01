# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Version runtime assets and set isolation policies for workers and opaque runners."""

import os
import re
import shutil
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from whitenoise.storage import CompressedManifestStaticFilesStorage

WORKER = "js/workers/code_runner.js"
RUNTIME_SCRIPTS = (
    WORKER,
    "js/workers/linux_terminal.js",
    "js/workers/exam_sandbox.html",
    "js/workers/exam_worker.js",
    "js/workers/exam_harness.js",
    "js/exam_contract.js",
)
RUNTIME_DIRS = ("vendor/compilers", "vendor/runners", "vendor/monaco", "vendor/terminal")


def immutable_static_file(_path, url):
    return bool(re.search(r"/runtime/[a-f0-9]{12}/|\.[a-f0-9]{12}\.", url))


# Sandboxed frames have opaque origins even when their URL is local.
def runtime_headers(headers, _path, url):
    headers["Cross-Origin-Embedder-Policy"] = "require-corp"
    if re.search(r"/js/workers/exam_sandbox(?:\.[a-f0-9]{12})?\.html$", url):
        headers["Cross-Origin-Resource-Policy"] = "cross-origin"


class ProductionStaticStorage(CompressedManifestStaticFilesStorage):
    patterns = (("*.css", CompressedManifestStaticFilesStorage.patterns[0][1][:2]),)

    def runtime_prefix(self):
        files = (
            hashed for name, hashed in self.hashed_files.items()
            if name in RUNTIME_SCRIPTS
            or name.startswith(tuple(f"{path}/" for path in RUNTIME_DIRS))
        )
        digest = sha256("\n".join(sorted(files)).encode()).hexdigest()[:12]
        return f"runtime/{digest}/"

    def post_process(self, paths, dry_run=False, **options):
        yield from super().post_process(paths, dry_run=dry_run, **options)
        if dry_run:
            return
        root = Path(self.location)
        target = root / self.runtime_prefix()
        if target.exists():
            return
        target.parent.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as temp:
            staging = Path(temp) / target.name
            for directory in RUNTIME_DIRS:
                shutil.copytree(root / directory, staging / directory, copy_function=os.link)
            for script in RUNTIME_SCRIPTS:
                for version in (script, f"{script}.gz", f"{script}.br"):
                    if (root / version).exists():
                        (staging / version).parent.mkdir(parents=True, exist_ok=True)
                        os.link(root / version, staging / version)
            staging.rename(target)

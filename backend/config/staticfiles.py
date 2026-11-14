# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Hash and compress vendored assets without requiring development source maps."""

from whitenoise.storage import CompressedManifestStaticFilesStorage


class ProductionStaticStorage(CompressedManifestStaticFilesStorage):
    patterns = (("*.css", CompressedManifestStaticFilesStorage.patterns[0][1][:2]),)

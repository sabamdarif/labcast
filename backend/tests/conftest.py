# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Global pytest fixtures for backend tests.
"""

import pytest


@pytest.fixture(autouse=True)
def _disable_ssl_redirect(settings):
    """Test client talks HTTP directly to Django, not through Caddy's TLS
    termination, so SECURE_SSL_REDIRECT would redirect every request to HTTPS
    and break all tests.  Disable it here; Caddy's redirect is tested separately."""
    settings.SECURE_SSL_REDIRECT = False
    settings.LIVEKIT_API_SECRET = "devsecret_labcast_jwt_secret_key_32b"
    settings.WHITENOISE_USE_FINDERS = True

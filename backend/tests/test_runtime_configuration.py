# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Validate deployment requirements and the permitted local mode differences."""

import json
import os
import subprocess
import sys

import pytest


def inspect_settings(**overrides):
    env = dict(os.environ, **overrides)
    code = """
import json
from config import settings as s
keys = ['DEBUG', 'DATABASES', 'ACCOUNT_EMAIL_VERIFICATION', 'MAILERS',
        'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE', 'CACHES', 'RQ_QUEUES',
        'MIDDLEWARE', 'INSTALLED_APPS', 'STORAGES']
print(json.dumps({k: getattr(s, k) for k in keys}, default=str))
"""
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)


def test_only_database_debug_and_reload_differ():
    local = inspect_settings(LOCAL_TESTING="1")
    production = inspect_settings(
        LOCAL_TESTING="0", POSTGRES_HOST="db.example.test", POSTGRES_PORT="5432",
        POSTGRES_USER="labcast", POSTGRES_DB="labcast", POSTGRES_PASSWORD="test-secret",
    )
    assert local.returncode == production.returncode == 0
    a, b = json.loads(local.stdout), json.loads(production.stdout)
    assert a.pop("DEBUG") is True and b.pop("DEBUG") is False
    assert a.pop("DATABASES")["default"]["ENGINE"] == "django.db.backends.sqlite3"
    assert b.pop("DATABASES")["default"]["ENGINE"] == "django.db.backends.postgresql"
    for key in ("MIDDLEWARE", "INSTALLED_APPS"):
        a[key] = [value for value in a[key] if not value.startswith("django_browser_reload")]
    assert a == b


@pytest.mark.parametrize("key", [
    "SECRET_KEY", "DB_PATH", "REDIS_URL", "EMAIL_HOST", "EMAIL_HOST_PASSWORD",
    "DEFAULT_FROM_EMAIL", "MFA_ENCRYPTION_KEY", "LIVEKIT_URL", "LABCAST_TIME_ZONE",
])
def test_required_configuration_fails_clearly(key):
    response = inspect_settings(**{key: "", "LOCAL_TESTING": "1"})
    assert response.returncode != 0
    assert key in response.stderr


@pytest.mark.parametrize("overrides", [
    {"EMAIL_USE_TLS": "true", "EMAIL_USE_SSL": "true"},
    {"EMAIL_USE_TLS": "false", "EMAIL_USE_SSL": "false"},
    {"EMAIL_PORT": "70000"},
    {"LABCAST_TIME_ZONE": "Nowhere/College"},
    {"MFA_ENCRYPTION_KEY": "not-a-key"},
    {"RQ_REDIS_URL": os.environ["REDIS_URL"]},
    {"DEFAULT_FROM_EMAIL": "invalid"},
    {"GOOGLE_CLIENT_ID": "partial"},
    {"CSRF_TRUSTED_ORIGINS": "https://attacker.example"},
])
def test_inconsistent_configuration_is_rejected(overrides):
    assert inspect_settings(**overrides).returncode != 0

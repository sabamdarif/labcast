# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Isolate automated checks from deployment credentials and external services."""

import os

_TEST_ENV = {
    "LABCAST_ENV_FILE": "/dev/null",
    "LOCAL_TESTING": "1",
    "LABCAST_TIME_ZONE": "Asia/Kolkata",
    "DB_PATH": "/tmp/labcast-checks.sqlite3",
    "SECRET_KEY": "test-secret-key-at-least-32-chars-long-for-testing",
    "ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
    "CSRF_TRUSTED_ORIGINS": "https://localhost,https://testserver",
    "LIVEKIT_URL": "ws://127.0.0.1:7880",
    "LIVEKIT_API_KEY": "devkey",
    "LIVEKIT_API_SECRET": "devsecret_labcast_jwt_secret_key_32b",
    "REDIS_URL": "redis://127.0.0.1:6379/14",
    "RQ_REDIS_URL": "redis://127.0.0.1:6379/15",
    "EMAIL_HOST": "smtp.example.test",
    "EMAIL_PORT": "587",
    "EMAIL_HOST_USER": "test-user",
    "EMAIL_HOST_PASSWORD": "test-password",
    "EMAIL_USE_TLS": "true",
    "EMAIL_USE_SSL": "false",
    "DEFAULT_FROM_EMAIL": "LabCast <mail@example.test>",
    "MFA_ENCRYPTION_KEY": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    "GOOGLE_CLIENT_ID": "",
    "GOOGLE_CLIENT_SECRET": "",
}
for _key, _value in _TEST_ENV.items():
    os.environ[_key] = _value
if os.environ.get("TEST_POSTGRES_HOST"):
    os.environ["LOCAL_TESTING"] = "0"
    for _key in ("HOST", "PORT", "DB", "USER", "PASSWORD"):
        os.environ[f"POSTGRES_{_key}"] = os.environ[f"TEST_POSTGRES_{_key}"]

from .settings import *  # noqa: E402,F403

ROOM_EVENTS_REDIS_URL = os.environ.get("TEST_REDIS_URL", "")

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

if os.environ.get("TEST_REDIS_URL"):
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.environ["TEST_REDIS_URL"],
    }}

if os.environ.get("TEST_RQ_REDIS_URL"):
    RQ_QUEUES["maintenance"]["URL"] = os.environ["TEST_RQ_REDIS_URL"]  # noqa: F405

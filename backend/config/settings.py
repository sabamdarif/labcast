# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
LabCast Django Configuration
"""

import os
from pathlib import Path
from urllib.parse import urlparse

# /app inside Docker (WORKDIR); backend/ locally
BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-in-production")
DEBUG = os.environ.get("DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # LabCast apps
    "accounts",
    "devices",
    "classes",
    "attendance",
    "security",
    "broadcast",  # LiveKit integration — NOT named 'livekit' (clashes with pip package)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "devices.middleware.DeviceDetectionMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQLite with WAL mode — DB_PATH env var lets Docker override to /data/labcast.db
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(os.environ.get("DB_PATH", str(BASE_DIR / "data" / "labcast.db"))),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {
            "timeout": 20,
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# LiveKit — media plane (master_plan.md §2). LIVEKIT_URL is the server-side
# SDK URL (container-to-container). LIVEKIT_PUBLIC_URL is the WebSocket address
# browsers use; leave empty to derive from the HTTP Host header at request time.
LIVEKIT_URL = os.environ.get("LIVEKIT_URL", "ws://livekit:7880")
LIVEKIT_API_KEY = os.environ.get("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.environ.get("LIVEKIT_API_SECRET", "devsecret")
# ws://<server-ip>:7880 — what browsers use to reach LiveKit.
# If unset, each view derives it from the request's Host header.
LIVEKIT_PUBLIC_URL = os.environ.get("LIVEKIT_PUBLIC_URL", "")

# PAT — persistent device identity (master_plan.md §9, R16)
PAT_COOKIE_NAME = "labcast_pat"
PAT_LIFETIME_DAYS = 365  # R9: PATs expire and rotate yearly
# Secure is mandatory in production. Left off under DEBUG because a browser never
# sends a Secure cookie over plain HTTP — enabling it in dev breaks enrollment
# silently instead of protecting anything.
PAT_COOKIE_SECURE = not DEBUG

# Proxy hops whose X-Forwarded-For may be believed when resolving the client IP
# (devices/middleware.py). Django sees only Caddy's bridge address, so without
# this every browser looks like the same machine — see TRUSTED_PROXY_NETS below.
# Caddy is the sole hop and lives on the fixed bridge subnet from
# docker-compose.yml; the loopback entry covers running Django itself on the host.
TRUSTED_PROXY_NETS = ["127.0.0.0/8", "::1/128", "172.28.0.0/24"]

# Anti-spam enrollment (master_plan.md §4) — a device that creates more requests
# than ENROLL_RATE_LIMIT inside the window is blocked instead.
ENROLL_RATE_LIMIT = 3
ENROLL_RATE_WINDOW_MINUTES = 10

# Cloudflare TURN — optional cross-network relay (master_plan.md §2). When unset,
# broadcast/turn.py returns [] and browsers fall back to default STUN, so plain
# LAN usage is unaffected.
CLOUDFLARE_TURN_KEY_ID = os.environ.get("CLOUDFLARE_TURN_KEY_ID", "")
CLOUDFLARE_TURN_API_TOKEN = os.environ.get("CLOUDFLARE_TURN_API_TOKEN", "")

# Comma-separated origins allowed to send unsafe requests when the app is reached
# through a tunnel hostname (e.g. https://abc123.trycloudflare.com).
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o]

# A tunnel hostname has to clear two gates: CSRF_TRUSTED_ORIGINS for unsafe
# requests and ALLOWED_HOSTS for every request. Deriving the hostnames from the
# origins keeps it to one variable for the operator — add the tunnel URL to
# CSRF_TRUSTED_ORIGINS and it is accepted here too. Without this, opening the
# tunnel link answers 400 DisallowedHost before any view runs.
for _origin in CSRF_TRUSTED_ORIGINS:
    _host = urlparse(_origin).hostname
    if _host and _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)

# Security headers (hardened in production)
if not DEBUG:
    # Caddy terminates TLS and forwards plain HTTP to this app; trust its
    # X-Forwarded-Proto so SECURE_SSL_REDIRECT doesn't loop on the HTTPS path.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

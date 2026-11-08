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
DEBUG = os.environ.get("DEBUG", "True").strip().lower() in ("1", "true", "yes", "on")
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # LabCast apps
    "accounts",
    "classes",
    "attendance",
    "security",
    "broadcast",  # LiveKit integration: not named 'livekit' (clashes with pip package)
    "exams",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

if DEBUG:
    INSTALLED_APPS.append("django_browser_reload")
    MIDDLEWARE.append("django_browser_reload.middleware.BrowserReloadMiddleware")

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

# SQLite with WAL mode: DB_PATH env var lets Docker override to /data/labcast.db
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

# LiveKit — media plane. LIVEKIT_URL is the server-side
# SDK URL (container-to-container). LIVEKIT_PUBLIC_URL is the WebSocket address
# browsers use; leave empty to derive from the HTTP Host header at request time.
LIVEKIT_URL = os.environ.get("LIVEKIT_URL", "ws://livekit:7880")
LIVEKIT_API_KEY = os.environ.get("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.environ.get("LIVEKIT_API_SECRET", "devsecret")
# ws://<server-ip>:7880 — what browsers use to reach LiveKit.
# If unset, each view derives it from the request's Host header.
LIVEKIT_PUBLIC_URL = os.environ.get("LIVEKIT_PUBLIC_URL", "")

# Rosters are uploaded as CSV by the teacher. Limits are enforced before parsing
# so a stray large file cannot tie up a worker.
ROSTER_MAX_BYTES = 2 * 1024 * 1024
ROSTER_MAX_ROWS = 5000

# Cloudflare TURN — optional cross-network relay. When unset,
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
#
# These can be switched off with environment variables because the native
# (NO_DOCKER) deployment deliberately exposes a plain-http port on 8080: an
# unconditional redirect there would bounce every LAN client to :8443, and a
# student typing the advertised http:// URL would never reach the app. The
# defaults stay hardened: only an explicit env value relaxes them.
def _env_bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


if not DEBUG:
    # Caddy terminates TLS and forwards plain HTTP to this app; trust its
    # X-Forwarded-Proto so SECURE_SSL_REDIRECT doesn't loop on the HTTPS path.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = _env_bool("SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = _env_bool("SECURE_COOKIES", True)
    CSRF_COOKIE_HTTPONLY = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_HSTS_SECONDS = 31536000 if _env_bool("SECURE_SSL_REDIRECT", True) else 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0

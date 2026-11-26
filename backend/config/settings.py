# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""Share account and transport security across both database modes."""

import os
import sys
from email.utils import parseaddr
from operator import attrgetter
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import validate_email
from django.utils.csp import CSP
from dotenv import load_dotenv

from .staticfiles import runtime_headers

BASE_DIR = Path(__file__).resolve().parent.parent

LOCAL_TESTING = os.environ.get("LOCAL_TESTING") == "1"
load_dotenv(os.environ.get("LABCAST_ENV_FILE", BASE_DIR.parent / (
    ".env.local" if LOCAL_TESTING else ".env"
)))


def required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise ImproperlyConfigured(f"{name} environment variable is required.")
    return value


def env_bool(name: str) -> bool:
    value = required(name).lower()
    if value not in {"true", "false", "1", "0"}:
        raise ImproperlyConfigured(f"{name} must be true or false.")
    return value in {"true", "1"}

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY environment variable is required.")
DEBUG = LOCAL_TESTING
_allowed_hosts = os.environ.get("ALLOWED_HOSTS")
if not _allowed_hosts:
    raise ImproperlyConfigured("ALLOWED_HOSTS environment variable is required.")
ALLOWED_HOSTS = [h.strip() for h in _allowed_hosts.split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "allauth.usersessions",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "django_rq",
    "accounts",
    "classes",
    "attendance",
    "security",
    "broadcast",
    "exams",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "accounts.middleware.AccountSecurityMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

BROWSER_RELOAD = DEBUG and sys.argv[1:2] == ["runserver"]
if BROWSER_RELOAD:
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
                "django.template.context_processors.csp",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.authentication",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if LOCAL_TESTING:
    _db_path = Path(required("DB_PATH"))
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": _db_path,
        "CONN_MAX_AGE": 0,
        "OPTIONS": {
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }}
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": required("POSTGRES_HOST"),
        "NAME": required("POSTGRES_DB"),
        "USER": required("POSTGRES_USER"),
        "PASSWORD": required("POSTGRES_PASSWORD"),
        "PORT": required("POSTGRES_PORT"),
        "CONN_MAX_AGE": 0,
    }}

REDIS_URL = required("REDIS_URL")
ROOM_EVENTS_REDIS_URL = REDIS_URL
RQ_REDIS_URL = required("RQ_REDIS_URL")
_cache_url, _queue_url = urlparse(REDIS_URL), urlparse(RQ_REDIS_URL)
try:
    for _url in (_cache_url, _queue_url):
        if (_url.scheme not in {"redis", "rediss"} or not _url.hostname or not _url.port
                or not _url.path.removeprefix("/").isdigit() or _url.query):
            raise ValueError
    if (_cache_url.hostname, _cache_url.port, int(_cache_url.path[1:])) == (
        _queue_url.hostname, _queue_url.port, int(_queue_url.path[1:])
    ):
        raise ImproperlyConfigured("Cache and queue must use separate Redis databases.")
except ValueError as error:
    raise ImproperlyConfigured("Redis URLs require a host, port, and database number.") from error
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.redis.RedisCache",
    "LOCATION": REDIS_URL,
    "TIMEOUT": 300,
}}
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"
RQ_QUEUES = {"maintenance": {
    "URL": RQ_REDIS_URL,
    "DEFAULT_TIMEOUT": 30,
    "SERIALIZER": "rq.serializers.JSONSerializer",
}}
RQ = {"COMMIT_MODE": "on_db_commit"}

AUTHENTICATION_BACKENDS = ["allauth.account.auth_backends.AuthenticationBackend"]
ACCOUNT_ADAPTER = "accounts.invitations.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "accounts.invitations.GoogleAdapter"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_USER_DISPLAY = attrgetter("email")
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_ENABLED = True
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT = 900
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_MAX_ATTEMPTS = 3
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_FORMAT = {"length": 6, "numeric": True, "dashed": False}
ACCOUNT_EMAIL_VERIFICATION_SUPPORTS_RESEND = True
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_CHANGE_EMAIL = True
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_REAUTHENTICATION_REQUIRED = True
ACCOUNT_REAUTHENTICATION_TIMEOUT = 300
ACCOUNT_EMAIL_NOTIFICATIONS = True
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[LabCast] "
ACCOUNT_LOGIN_ON_PASSWORD_RESET = False
SOCIALACCOUNT_REAUTHENTICATION_REQUIRED = True
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes"]
MFA_RECOVERY_CODES_SHOW_ONCE = True
MFA_TOTP_ISSUER = "LabCast"
MFA_ADAPTER = "accounts.mfa.MFAAdapter"
MFA_ENCRYPTION_KEY = required("MFA_ENCRYPTION_KEY")

try:
    Fernet(MFA_ENCRYPTION_KEY.encode())
except (ValueError, TypeError) as error:
    raise ImproperlyConfigured("MFA_ENCRYPTION_KEY must be a Fernet key.") from error
SOCIALACCOUNT_LOGIN_ON_GET = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
SOCIALACCOUNT_STORE_TOKENS = False
ALLAUTH_TRUSTED_CLIENT_IP_HEADER = "X-LabCast-Client-IP"
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
if bool(GOOGLE_CLIENT_ID) != bool(GOOGLE_CLIENT_SECRET):
    raise ImproperlyConfigured("Configure both Google OAuth credentials or neither.")
if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET:
    SOCIALACCOUNT_PROVIDERS = {"google": {
        "EMAIL_AUTHENTICATION": False,
        "APPS": [{"client_id": GOOGLE_CLIENT_ID, "secret": GOOGLE_CLIENT_SECRET}],
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "OAUTH_PKCE_ENABLED": True,
    }}

_email_tls = env_bool("EMAIL_USE_TLS")
_email_ssl = env_bool("EMAIL_USE_SSL")
if _email_tls == _email_ssl:
    raise ImproperlyConfigured("Enable exactly one of EMAIL_USE_TLS and EMAIL_USE_SSL.")
try:
    _email_port = int(required("EMAIL_PORT"))
    if not 1 <= _email_port <= 65535:
        raise ValueError
except ValueError as error:
    raise ImproperlyConfigured("EMAIL_PORT must be from 1 to 65535.") from error
DEFAULT_FROM_EMAIL = required("DEFAULT_FROM_EMAIL")

try:
    validate_email(parseaddr(DEFAULT_FROM_EMAIL)[1])
except ValidationError as error:
    raise ImproperlyConfigured("DEFAULT_FROM_EMAIL must contain a valid email address.") from error
MAILERS = {"default": {
    "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "OPTIONS": {
        "host": required("EMAIL_HOST"),
        "port": _email_port,
        "username": required("EMAIL_HOST_USER"),
        "password": required("EMAIL_HOST_PASSWORD"),
        "use_tls": _email_tls,
        "use_ssl": _email_ssl,
        "timeout": 10,
    },
}}

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 15}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = required("LABCAST_TIME_ZONE")
try:
    ZoneInfo(TIME_ZONE)
except (ZoneInfoNotFoundError, ValueError) as error:
    raise ImproperlyConfigured("LABCAST_TIME_ZONE must be an IANA time zone.") from error
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STATIC_ROOT.mkdir(parents=True, exist_ok=True)
WHITENOISE_USE_FINDERS = False
WHITENOISE_IMMUTABLE_FILE_TEST = "config.staticfiles.immutable_static_file"
WHITENOISE_ADD_HEADERS_FUNCTION = runtime_headers
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.staticfiles.ProductionStaticStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LIVEKIT_URL = os.environ.get("LIVEKIT_URL")
if not LIVEKIT_URL:
    raise ImproperlyConfigured("LIVEKIT_URL environment variable is required.")
LIVEKIT_API_KEY = os.environ.get("LIVEKIT_API_KEY")
if not LIVEKIT_API_KEY:
    raise ImproperlyConfigured("LIVEKIT_API_KEY environment variable is required.")

LIVEKIT_API_SECRET = os.environ.get("LIVEKIT_API_SECRET")
if not LIVEKIT_API_SECRET:
    raise ImproperlyConfigured("LIVEKIT_API_SECRET environment variable is required.")
if len(LIVEKIT_API_SECRET.encode("utf-8")) < 32:
    raise ImproperlyConfigured(
        "LIVEKIT_API_SECRET must be at least 32 bytes long for RFC 7518 compliance."
    )
LIVEKIT_PUBLIC_URL = os.environ.get("LIVEKIT_PUBLIC_URL", "")

ROSTER_MAX_BYTES = 2 * 1024 * 1024
ROSTER_MAX_ROWS = 5000

CLOUDFLARE_TURN_KEY_ID = os.environ.get("CLOUDFLARE_TURN_KEY_ID", "")
CLOUDFLARE_TURN_API_TOKEN = os.environ.get("CLOUDFLARE_TURN_API_TOKEN", "")

CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o]

for _origin in CSRF_TRUSTED_ORIGINS:
    _parsed = urlparse(_origin)
    if _parsed.scheme != "https" or not _parsed.hostname or _parsed.hostname not in ALLOWED_HOSTS:
        raise ImproperlyConfigured("CSRF_TRUSTED_ORIGINS must use HTTPS and an allowed host.")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_HTTPONLY = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = False

X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    "img-src": [CSP.SELF, "data:", "blob:"],
    "media-src": [CSP.SELF, "blob:"],
    "worker-src": [CSP.SELF, "blob:"],
    "connect-src": [CSP.SELF, "wss:", "ws:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
    "form-action": [CSP.SELF, "https://accounts.google.com"],
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 3 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000

TURN_SECRET = os.environ.get("TURN_SECRET", "")

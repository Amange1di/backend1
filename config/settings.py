import importlib
import builtins
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy

# Compatibility for a legacy model module that still uses _() at import time.
builtins._ = gettext_lazy

# Load .env file first
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: don't run with debug turned on in production!
VERCEL_ENV = os.environ.get("VERCEL_ENV", "").strip().lower()
DEBUG = (
    os.environ.get("DEBUG", "False").lower() == "true"
    and VERCEL_ENV != "production"
)

# Synthetic courses are private unless deliberately enabled for local E2E runs.
MARKETPLACE_SHOW_E2E_COURSES = (
    DEBUG
    and os.environ.get("MARKETPLACE_SHOW_E2E_COURSES", "false").strip().lower() == "true"
)

# Never silently run production with a predictable signing key.
SECRET_KEY = os.environ.get("SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-local-development-only"
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY must be configured when DEBUG=False."
        )

ALLOWED_HOSTS_ENV = os.environ.get("ALLOWED_HOSTS", "")
VERCEL_HOST = os.environ.get("VERCEL_URL", "").strip()
VERCEL_PRODUCTION_HOST = os.environ.get(
    "VERCEL_PROJECT_PRODUCTION_URL",
    "",
).strip()
PUBLIC_BACKEND_HOST = os.environ.get(
    "PUBLIC_BACKEND_HOST",
    "backend1-rust.vercel.app",
).strip()

LOCAL_DEBUG_HOSTS = [
    "localhost",
    "127.0.0.1",
    # Android Emulator reaches the host machine through this alias.
    "10.0.2.2",
    # Current Mac LAN address for testing from phones/other devices.
    "10.81.24.178",
]

if ALLOWED_HOSTS_ENV:
    ALLOWED_HOSTS = [
        host.strip()
        for host in ALLOWED_HOSTS_ENV.split(",")
        if host.strip()
    ]
else:
    ALLOWED_HOSTS = LOCAL_DEBUG_HOSTS.copy()

# In development, keep local device access working even when .env overrides
# ALLOWED_HOSTS with a narrower list.
if DEBUG:
    for host in LOCAL_DEBUG_HOSTS:
        if host not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(host)

for host in (
    VERCEL_HOST,
    VERCEL_PRODUCTION_HOST,
    PUBLIC_BACKEND_HOST,
):
    if host and host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(host)

# Application definition
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "core",
    "finance",
    "telegram_bot",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "core.middleware.RateLimitMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Security headers for production
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

# Database. Production must have a PostgreSQL URL; never silently use SQLite
# there because serverless filesystems are ephemeral.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL:
    try:
        database_url = urlparse(DATABASE_URL)
        if database_url.scheme not in {"postgres", "postgresql"}:
            raise ValueError("scheme must be postgres or postgresql")
        if not database_url.hostname or not database_url.path or database_url.path == "/":
            raise ValueError("host and database name are required")

        query = parse_qs(database_url.query)
        options = {}
        if query.get("sslmode"):
            options["sslmode"] = query["sslmode"][0]

        DATABASES = {
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": unquote(database_url.path.lstrip("/")),
                "USER": unquote(database_url.username or ""),
                "PASSWORD": unquote(database_url.password or ""),
                "HOST": database_url.hostname,
                "PORT": database_url.port or "5432",
                "CONN_MAX_AGE": 60,
                "CONN_HEALTH_CHECKS": True,
                "OPTIONS": options,
            }
        }
    except (TypeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "DATABASE_URL must be a valid PostgreSQL connection URL."
        ) from exc
elif DEBUG:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    raise ImproperlyConfigured(
        "DATABASE_URL is required when DEBUG=False; refusing to use SQLite in production."
    )

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 4},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization
LANGUAGE_CODE = "ru"
TIME_ZONE = "Asia/Bishkek"
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = "static/"
# WhiteNoise serves build-time static files from the read-only Vercel bundle.
STATIC_ROOT = os.path.join(BASE_DIR, "staticfiles")
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"
MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "core.User"

# Telegram Bot
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")

# Frontend URL (for Telegram bot login button and other links)
FRONTEND_URL = os.environ.get("FRONTEND_URL", "https://eduosh1.vercel.app")

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

try:
    importlib.import_module("bcrypt")
except ImportError:
    pass
else:
    PASSWORD_HASHERS.insert(0, "django.contrib.auth.hashers.BCryptSHA256PasswordHasher")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "core.auth.RestrictedTokenAuthentication",
        "core.auth.CookieTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [
        "core.throttling.LocalAwareAnonRateThrottle",
        "core.throttling.LocalAwareUserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "100/hour",
        "user": "1000/hour",
        "login": "10/hour",
        "register": "5/hour",
    },
}

# CORS settings from environment variable or safe defaults.
LOCAL_DEBUG_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000",
    "http://10.81.24.178:3000",
    "http://10.81.24.178:8000",
]

CORS_ALLOWED_ORIGINS_ENV = os.environ.get("CORS_ALLOWED_ORIGINS", "")
if CORS_ALLOWED_ORIGINS_ENV:
    CORS_ALLOWED_ORIGINS = [
        origin.strip()
        for origin in CORS_ALLOWED_ORIGINS_ENV.split(",")
        if origin.strip()
    ]
elif DEBUG:
    CORS_ALLOWED_ORIGINS = LOCAL_DEBUG_ORIGINS + [
        "https://eduosh1.vercel.app",
    ]
else:
    CORS_ALLOWED_ORIGINS = [
        "https://eduosh1.vercel.app",
        "https://eduosh.kg",
    ]

if DEBUG:
    for origin in LOCAL_DEBUG_ORIGINS:
        if origin not in CORS_ALLOWED_ORIGINS:
            CORS_ALLOWED_ORIGINS.append(origin)

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_ALL_ORIGINS = False

CSRF_TRUSTED_ORIGINS_ENV = os.environ.get("CSRF_TRUSTED_ORIGINS", "")
if CSRF_TRUSTED_ORIGINS_ENV:
    CSRF_TRUSTED_ORIGINS = [
        origin.strip()
        for origin in CSRF_TRUSTED_ORIGINS_ENV.split(",")
        if origin.strip()
    ]
elif DEBUG:
    CSRF_TRUSTED_ORIGINS = LOCAL_DEBUG_ORIGINS + [
        "https://eduosh1.vercel.app",
    ]
else:
    CSRF_TRUSTED_ORIGINS = [
        "https://eduosh1.vercel.app",
        "https://eduosh.kg",
    ]

if DEBUG:
    for origin in LOCAL_DEBUG_ORIGINS:
        if origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(origin)

# Sync/import safety limits.
SYNC_SECRET = os.environ.get("SYNC_SECRET", "").strip()
SYNC_MAX_BYTES = int(os.environ.get("SYNC_MAX_BYTES", 10 * 1024 * 1024))
SYNC_MAX_OBJECTS = int(os.environ.get("SYNC_MAX_OBJECTS", "50000"))

# Request/file upload limits to reduce memory-exhaustion risk.
DATA_UPLOAD_MAX_MEMORY_SIZE = int(
    os.environ.get("DATA_UPLOAD_MAX_MEMORY_SIZE", 10 * 1024 * 1024)
)
FILE_UPLOAD_MAX_MEMORY_SIZE = int(
    os.environ.get("FILE_UPLOAD_MAX_MEMORY_SIZE", 5 * 1024 * 1024)
)

LANGUAGES = [
    ("ru", "Russian"),
    ("en", "English"),
    ("ky", "Kyrgyz"),
]

LOCALE_PATHS = [BASE_DIR / "locale"]

SPECTACULAR_SETTINGS = {
    "TITLE": "CRM API",
    "DESCRIPTION": "API documentation for the CRM.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

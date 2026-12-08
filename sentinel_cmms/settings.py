"""
Django settings for sentinel_cmms project.
Sentinel CMMS - Industrial Maintenance Management System
"""

import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Load a simple .env file without requiring extra dependencies."""
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue

        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv(BASE_DIR / '.env')


def env(name, default=None, *, cast=str):
    value = os.environ.get(name, default)
    if cast is bool:
        return str(value).strip().lower() in ('true', '1', 'yes', 'on')
    return value


def env_list(name, default=''):
    value = os.environ.get(name, default)
    if isinstance(value, (list, tuple)):
        return [item for item in value if item]
    return [item.strip() for item in str(value).split(',') if item.strip()]


DJANGO_ENV = str(env('DJANGO_ENV', 'development')).lower()
DEBUG = env('DJANGO_DEBUG', default='true' if DJANGO_ENV != 'production' else 'false', cast=bool)
IS_PRODUCTION = DJANGO_ENV in ('production', 'prod') or not DEBUG

SECRET_KEY = env('DJANGO_SECRET_KEY', get_random_secret_key() if DEBUG else None)
if not SECRET_KEY:
    raise ImproperlyConfigured('DJANGO_SECRET_KEY must be set when DEBUG is disabled.')

ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver')
if IS_PRODUCTION and not ALLOWED_HOSTS:
    raise ImproperlyConfigured('DJANGO_ALLOWED_HOSTS must be set in production.')

ADMIN_URL = f"{str(env('DJANGO_ADMIN_URL', 'admin')).strip('/')}/"
EXPOSE_API_DOCS = DEBUG or env('EXPOSE_API_DOCS', False, cast=bool)

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'django_filters',
    'corsheaders',
    'storages',
    # Project apps
    'core',
    'accounts',
    'assets',
    'maintenance',
    'inventory',
    'sync',
    'lubrication',
    'predictive',
    'shutdowns',
    'sap_connector',
    'notifications',
]

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.audit.AuditContextMiddleware',
]

ROOT_URLCONF = 'sentinel_cmms.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'sentinel_cmms.wsgi.application'

# ---------------------------------------------------------------------------
# Database – PostgreSQL
# ---------------------------------------------------------------------------
if IS_PRODUCTION:
    missing_db_settings = [
        key for key in ('DB_NAME', 'DB_USER', 'DB_PASSWORD', 'DB_HOST') if not os.environ.get(key)
    ]
    if missing_db_settings:
        raise ImproperlyConfigured(
            f"Missing required database settings in production: {', '.join(missing_db_settings)}",
        )

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('DB_NAME', 'sentinel_cmms'),
        'USER': env('DB_USER', 'postgres'),
        'PASSWORD': env('DB_PASSWORD', 'admin' if DEBUG else None),
        'HOST': env('DB_HOST', 'localhost'),
        'PORT': env('DB_PORT', '5432'),
    }
}

# ---------------------------------------------------------------------------
# Custom User Model
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = 'accounts.User'

# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'es'
TIME_ZONE = 'America/Santiago'
USE_I18N = True
USE_L10N = True
USE_TZ = True

LANGUAGES = [
    ('es', 'Español'),
    ('en', 'English'),
    ('pt', 'Português'),
]

LOCALE_PATHS = [
    BASE_DIR / 'locale',
]

# ---------------------------------------------------------------------------
# Static & Media files
# ---------------------------------------------------------------------------
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ),
    'DEFAULT_PAGINATION_CLASS': 'core.pagination.StandardPagination',
    'PAGE_SIZE': 25,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': env('DRF_THROTTLE_ANON', '120/hour'),
        'user': env('DRF_THROTTLE_USER', '1000/hour'),
        'auth': env('DRF_THROTTLE_AUTH', '10/hour'),
        'auth_user': env('DRF_THROTTLE_AUTH_USER', '30/hour'),
        'scada-ingest': env('DRF_THROTTLE_SCADA_INGEST', '300/min'),
    },
}

# ---------------------------------------------------------------------------
# Cache (used by DRF throttling, Django cache framework, etc.)
# ---------------------------------------------------------------------------
# Si REDIS_URL está seteada, usar Redis (production-like, sobrevive reload del
# proceso, se puede limpiar con `redis-cli -n <db> FLUSHDB`). Si no, fallback
# a LocMemCache (default Django, comportamiento histórico). En dev local sin
# Docker, levantar Redis dedicado para cache:
#     docker run --name sentinel-redis-cache -p 6379:6379 -d redis:7-alpine
# y exportar `REDIS_URL=redis://localhost:6379/1` en `.env`.
# Convención de DB Redis: 0 = Celery broker/result, 1 = Django cache (esto).
# Ver TODO.md §4.1 y docs/LOG-DEBUG.md (2026-04-21 throttle colgado).
_REDIS_URL = env('REDIS_URL', '')
if _REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': _REDIS_URL,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'sentinel-default',
        }
    }

# ---------------------------------------------------------------------------
# Simple JWT
# ---------------------------------------------------------------------------
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=8),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# ---------------------------------------------------------------------------
# drf-spectacular (OpenAPI / Swagger)
# ---------------------------------------------------------------------------
SPECTACULAR_SETTINGS = {
    'TITLE': 'Sentinel CMMS API',
    'DESCRIPTION': 'API for Industrial Maintenance Management System',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
    'SCHEMA_PATH_PREFIX': '/api/v1/',
}

# ---------------------------------------------------------------------------
# CORS & security headers
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    'http://localhost:5173,http://127.0.0.1:5173',
)
CSRF_TRUSTED_ORIGINS = env_list(
    'CSRF_TRUSTED_ORIGINS',
    ','.join(CORS_ALLOWED_ORIGINS),
)
CORS_ALLOW_CREDENTIALS = env('CORS_ALLOW_CREDENTIALS', True, cast=bool)

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

if IS_PRODUCTION:
    SECURE_SSL_REDIRECT = env('DJANGO_SECURE_SSL_REDIRECT', True, cast=bool)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env('DJANGO_SECURE_HSTS_SECONDS', 31536000))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env(
        'DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS', True, cast=bool,
    )
    SECURE_HSTS_PRELOAD = env('DJANGO_SECURE_HSTS_PRELOAD', True, cast=bool)
else:
    SECURE_SSL_REDIRECT = False
    SESSION_COOKIE_SECURE = False
    CSRF_COOKIE_SECURE = False
    SECURE_HSTS_SECONDS = 0
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False

# ---------------------------------------------------------------------------
# Celery (for auto-generation of work orders from maintenance plans)
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = env('CELERY_BROKER_URL', 'redis://localhost:6379/0')
CELERY_RESULT_BACKEND = env('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    'generate-work-orders': {
        'task': 'maintenance.tasks.generate_scheduled_work_orders',
        'schedule': 3600.0,  # Every hour
    },
    'expire-planning-proposals': {
        'task': 'maintenance.tasks.expire_pending_proposals',
        'schedule': 3600.0,  # Every hour
    },
}

# ---------------------------------------------------------------------------
# Sentry error tracking (only active when SENTRY_DSN is set)
# ---------------------------------------------------------------------------
SENTRY_DSN = env('SENTRY_DSN', '')
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.celery import CeleryIntegration
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        traces_sample_rate=0.1,
        environment=DJANGO_ENV,
        send_default_pii=False,
    )

# ---------------------------------------------------------------------------
# SAP credentials encryption (Fernet)
# ---------------------------------------------------------------------------
SAP_FERNET_KEY = env('SAP_FERNET_KEY', '')

# ---------------------------------------------------------------------------
# AI Assistant (Claude API)
# ---------------------------------------------------------------------------
ANTHROPIC_API_KEY = env('ANTHROPIC_API_KEY', '')
AI_MODEL = env('AI_MODEL', 'claude-sonnet-4-6')
AI_RATE_LIMIT_PER_HOUR = env('AI_RATE_LIMIT_PER_HOUR', '30', cast=int)
AI_CACHE_TTL_SECONDS = env('AI_CACHE_TTL_SECONDS', '3600', cast=int)

# ---------------------------------------------------------------------------
# Default primary key field type
# ---------------------------------------------------------------------------
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

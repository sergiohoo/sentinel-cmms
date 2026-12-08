"""
Test settings for sentinel_cmms.

Hereda todo de `sentinel_cmms.settings` y sobrescribe únicamente lo que
debe quedar aislado de la infraestructura local (Redis, Celery broker)
para que la suite corra en cualquier máquina o CI sin dependencias.

Uso:
    python manage.py test --settings=sentinel_cmms.settings_test --keepdb

Ver `docs/TESTING.md`.
"""

from .settings import *  # noqa: F401,F403

# ---------------------------------------------------------------------------
# Cache: LocMemCache en lugar de Redis.
# DRF throttling usa el cache backend; con Redis apagado, ~143 tests fallan
# con redis.exceptions.ConnectionError. LocMemCache es in-process, sin
# dependencias, y se limpia al final de cada proceso de test.
# ---------------------------------------------------------------------------
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'sentinel-tests',
    }
}

# ---------------------------------------------------------------------------
# Celery: ejecución sincrónica en memoria. Tests que disparen .delay() no
# dependen de un broker corriendo.
# ---------------------------------------------------------------------------
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'

# Testing — convenciones del proyecto

## Comando canónico

```powershell
python manage.py test maintenance accounts core notifications --keepdb --settings=sentinel_cmms.settings_test
```

Con esa flag la suite completa (204 tests al momento de escribir esto)
corre **sin necesidad de Redis ni Celery** levantados. Útil para CI,
máquinas nuevas y cuando solo se quiere iterar rápido.

`--keepdb` reutiliza la base de datos de tests entre corridas (acelera
arranque). Si cambian migraciones, agregar `--noinput` y dejar que la
recree, o borrarla manualmente.

## Por qué `--settings=sentinel_cmms.settings_test`

`sentinel_cmms/settings.py` usa Redis para el cache cuando `REDIS_URL`
está seteado en `.env` (el escenario habitual de desarrollo). DRF
throttling — activo por default en `REST_FRAMEWORK['DEFAULT_THROTTLE_CLASSES']`
— consulta el cache en cada request. Si el dev no tiene Redis prendido
al correr tests, ~143 tests fallan con
`redis.exceptions.ConnectionError: Error 10061`.

`sentinel_cmms/settings_test.py` hereda todo de `settings.py` y
sobrescribe sólo lo que toca infraestructura externa:

- `CACHES` → `LocMemCache` (in-process, sin red).
- `CELERY_TASK_ALWAYS_EAGER = True` y `CELERY_BROKER_URL = 'memory://'`,
  para que tests que disparen `.delay()` se ejecuten sincrónicamente
  sin broker.

Todo lo demás (DB Postgres, JWT, locale, apps, middleware) queda igual
que en desarrollo.

## Cuándo NO usar `settings_test`

Si se está testeando explícitamente la integración con Redis o con un
worker Celery real, correr sin la flag y con la infraestructura
levantada:

```powershell
docker run --name sentinel-redis-cache -p 6379:6379 -d redis:7-alpine
python manage.py test --keepdb
```

## Convenciones

- **Default**: usar `settings_test` para todo lo que no sea integración
  explícita.
- **Tests nuevos que toquen cache** (throttling, ratelimit, lock keys):
  usar `@override_settings(CACHES=...)` si se necesita un comportamiento
  específico, no asumir Redis.
- **Tests que usen tasks de Celery**: confiar en `ALWAYS_EAGER` o
  mockear el `.delay()` directamente. No introducir esperas.
- **Throttling en tests de API**: si un test legítimo dispara muchas
  requests y choca con `auth`/`anon` rate limits, limpiar el cache en
  `setUp`/`tearDown` con `cache.clear()` (la LocMemCache es por proceso,
  pero queda viva entre tests dentro del mismo run).

## Configurar editor / IDE

Para que VS Code o Pycharm corran tests con la flag automáticamente,
agregar `DJANGO_SETTINGS_MODULE=sentinel_cmms.settings_test` al
intérprete de tests (no al de runserver).

## Security audit (frontend)

Hay un script que valida que `npm audit` no reporte vulnerabilidades
nuevas no triajeadas:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File frontend/scripts/check-security.ps1
```

Qué hace el script:

1. Lee [docs/SECURITY-EXCEPTIONS.md](./SECURITY-EXCEPTIONS.md) y extrae
   los GHSA IDs de las excepciones aceptadas.
2. Corre `npm audit --json` desde `frontend/`.
3. Para cada advisory que aparezca, marca `[ACCEPTED]` o `[NEW]`
   según esté documentado o no.
4. Si hay alguna advisory `[NEW]` (sin documentar), exit 1.
5. Si todas las advisories están documentadas, exit 0.

Cuándo correrlo:

- En CI, después de `npm install` y antes de `npm run build`.
- Local, cuando se agregue/actualice una dependencia o cuando
  `npm install` muestre vulnerabilidades nuevas.
- Trimestralmente, junto con la revisión de excepciones vigentes
  (ver convención en
  [SECURITY-EXCEPTIONS.md](./SECURITY-EXCEPTIONS.md)).

Qué hacer si reporta una advisory nueva:

1. Identificar el GHSA / CVE.
2. Triajearla siguiendo la convención en SECURITY-EXCEPTIONS.md
   (¿hay path real de explotación dado cómo usamos el paquete?).
3. O bien aplicar el fix (si no rompe el ecosistema), o bien
   agregar la excepción documentada con racional y condición de
   revisión accionable.
4. NO usar `npm audit fix --force` sin entender qué propone — en
   este proyecto la "fix" automática suele ser un downgrade mayor
   que rompe más de lo que arregla.

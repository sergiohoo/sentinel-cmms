# Operación y despliegue de Sentinel CMMS

Este documento resume cómo desplegar, validar y operar Sentinel CMMS en un entorno serio de pruebas o producción.

---

## 1. Topología recomendada

### Componentes mínimos
- **Reverse proxy / TLS:** Nginx, IIS o equivalente
- **Backend web:** `gunicorn sentinel_cmms.wsgi:application`
- **Worker async:** `celery -A sentinel_cmms worker -l info`
- **Scheduler:** `celery -A sentinel_cmms beat -l info`
- **Base de datos:** PostgreSQL
- **Broker/result backend:** Redis
- **Frontend:** build estático de Vite servido por proxy o hosting web

### Flujo recomendado
`Browser/PWA -> Reverse Proxy -> Django API -> PostgreSQL`
`Celery/Beat -> Redis -> PostgreSQL`

---

## 2. Checklist previa a despliegue

### Seguridad
- [ ] `DJANGO_ENV=production`
- [ ] `DJANGO_DEBUG=false`
- [ ] `DJANGO_SECRET_KEY` rotada
- [ ] `DJANGO_ALLOWED_HOSTS` definido con hosts reales
- [ ] `DJANGO_ADMIN_URL` distinta del valor por defecto
- [ ] HTTPS y proxy reverso configurados
- [ ] `python manage.py check --deploy` sin hallazgos críticos

### Infraestructura
- [ ] PostgreSQL accesible y con respaldo programado
- [ ] Redis accesible y autenticado si aplica
- [ ] Worker y beat de Celery definidos como servicios
- [ ] build del frontend generado con `npm run build`

---

## 3. Variables de entorno clave

| Variable | Uso | Ejemplo |
|---|---|---|
| `DJANGO_ENV` | modo de ejecución | `production` |
| `DJANGO_DEBUG` | debug Django | `false` |
| `DJANGO_SECRET_KEY` | firma criptográfica | `replace-with-secret` |
| `DB_*` | conexión PostgreSQL | `DB_HOST=db.internal` |
| `CELERY_BROKER_URL` | broker Redis | `redis://host:6379/0` |
| `CELERY_RESULT_BACKEND` | resultados Celery | `redis://host:6379/0` |
| `CORS_ALLOWED_ORIGINS` | orígenes frontend | `https://app.midominio.com` |
| `CSRF_TRUSTED_ORIGINS` | CSRF seguro | `https://app.midominio.com` |
| `VITE_API_BASE_URL` | base API frontend | `/api/v1` |

Usar `.env.example` como plantilla y `secret-security.md` como checklist de endurecimiento.

---

## 4. Comandos operativos

### Backend
```bash
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn sentinel_cmms.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

### Celery
```bash
celery -A sentinel_cmms worker -l info
celery -A sentinel_cmms beat -l info
```

### Frontend
```bash
cd frontend
npm install --legacy-peer-deps
npm run build
```

---

## 5. Smoke test posterior al deploy

Validar al menos:

1. Login/logout con usuario real
2. Carga de dashboard por rol
3. Lista y detalle de órdenes de trabajo
4. Ejecución checklist y sincronización
5. Página de configuración mostrando salud de sync
6. Que `celery worker` procese tareas programadas sin error

Comandos útiles:

```bash
cd frontend && npm test && npm run typecheck && npm run build
cd .. && python manage.py test accounts maintenance sync
python manage.py check --deploy
```

---

## 6. Respuesta operativa ante incidentes

### Si falla la sincronización
1. Revisar `Settings -> Offline y Sincronización`
2. Confirmar `last sync`, `last attempt` y actividad reciente
3. Revisar conflictos/failed items y resolver con:
   - **Conservar cambio local** si el técnico debe prevalecer
   - **Usar dato del servidor** si el backend es la fuente de verdad
4. Verificar conectividad a API y Redis

### Si hay datos offline stale
1. Forzar `Sync now`
2. Verificar que el cliente vuelva a estar online
3. Revisar si `failedCount` o `conflictCount` siguen altos
4. Escalar si persiste más de un ciclo operativo

---

## 7. Backup y restauración

### Backup lógico recomendado
```bash
pg_dump -U postgres -d sentinel_cmms > backup_$(date +%F).sql
```

### Restaurar backup existente del repo
```bash
psql -U postgres -d sentinel_cmms < backup_sentinel_cmms_20260408.sql
```

> Ejecutar restauraciones primero en ambientes de prueba.

---

## 8. Criterio de salida a producción

Se recomienda considerar “go-live” solo si:
- la build del frontend pasa,
- los tests `accounts maintenance sync` pasan,
- `check --deploy` no muestra brechas severas,
- y el flujo offline/sync fue validado en campo o staging.

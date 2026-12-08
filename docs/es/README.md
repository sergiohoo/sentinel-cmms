# Sentinel CMMS

**Sistema de Gestión de Mantenimiento Computarizado** para la industria minera, especializado en **plantas de chancado** de cobre. Diseñado para operar en faenas con conectividad limitada, con sincronización offline-first y asistente de IA integrado.

---

## Características principales

### Gestión de mantenimiento completa
- **Órdenes de trabajo (OTs)** con máquina de estados de 10 transiciones (REQUESTED → PLANNED → SCHEDULED → IN_PROGRESS → COMPLETED → CLOSED), auditoría completa, prioridades, ventanas de ejecución
- **Planes de mantenimiento** preventivo (tiempo, uso, condición), correctivo (planificado, emergencia) y predictivo, con triggers automáticos por calendario, horómetro o condición
- **Checklists digitales** con pasos tipo check, medición, foto, texto, torque y selección, con dependencias entre pasos y generación automática de OTs por resultado fuera de rango
- **Códigos de falla / causa / remedio** alineados a ISO 14224 para análisis de causa raíz

### Operación offline-first
- **Funciona sin internet**: los técnicos en terreno ejecutan OTs, completan checklists, registran lecturas y reportan fallas sin conexión
- **Sincronización diferida** con cola local (IndexedDB/Dexie), resolución de conflictos por timestamp, y retry automático con backoff exponencial (30s → 2min → 10min → 1h → 6h)
- **PWA instalable** con Service Worker y Workbox para caching de API y assets

### Asistente de IA híbrido
- **Offline**: clasificador de intents por regex + fuzzy matching (Fuse.js) con diccionario de sinónimos mineros (chancador/crusher/britador, manto/mantle/liner, etc.). 14 handlers para tareas frecuentes por voz o texto
- **Online (Claude API)**: análisis de causa raíz, redacción de informes, sugerencias ISO 14224, consultas complejas. System prompt especializado en chancado de cobre con contexto inyectado por request (OTs activas, alertas, correctivos recientes)
- **Reconocimiento de voz** (Web Speech API) para técnicos con guantes en planta
- **Feedback loop**: cada corrección del usuario se registra para mejorar el sistema

### Lubricación
- Catálogo de lubricantes con especificaciones (ISO VG, NLGI, base mineral/sintética, rango de temperatura)
- Puntos de lubricación por equipo con método, cantidad, frecuencia y notas de acceso
- Rutas de lubricación con secuencia, ejecución en terreno y registro de cumplimiento
- Análisis de aceite con parámetros (viscosidad, TAN, TBN, agua, metales de desgaste, ferrografía) y umbrales de alerta

### Monitoreo predictivo
- Técnicas: vibración (ISO 10816-3), termografía (ASTM E1934), análisis de aceite (ISO 4406), ultrasonido estructural
- Puntos de medición con umbrales normal/warning/critical por equipo y técnica
- Rutas predictivas con ejecución, lecturas y tendencias históricas
- Alarmas SCADA configurables (temperatura, presión, vibración, corriente, CSS)

### Inventario y repuestos
- Catálogo de repuestos con SKU, código ERP/SAP, part number, criticidad A/B/C, lead time, costo
- Gestión multi-bodega con niveles de stock, punto de reorden, stock mínimo/máximo
- Movimientos (compra, consumo por OT, ajuste, transferencia) con trazabilidad completa
- Compatibilidad equipo-repuesto (M2M)

### Paradas programadas
- Planificación de paradas mayores con proveedores externos, actividades, recursos y cronograma
- Coordinación con OTs de mantenimiento (relación con WorkOrder)

### Integración SAP PM
- Conector OData con configuración por empresa (multi-tenant), autenticación Basic/OAuth2
- Sincronización de equipos (Functional Locations), órdenes de mantenimiento y materiales
- Modo simulación (SAP_USE_MOCK=true) para demos sin SAP real
- UI de configuración: prueba de conexión, sincronización manual, historial de ejecuciones, tabla de mapeos
- Auditoría completa de cada sync run (items procesados, creados, fallidos)

### Dashboard ejecutivo por rol
- **Superintendente**: KPIs de planta (DM, MTBF, MTTR, cumplimiento PM, mant. no programado), OTs críticas/vencidas, top 10 equipos con fallas, tendencia PM 12 meses, semáforo de divisiones, alertas predictivas, paradas próximas
- **Supervisor**: equipo de turno, OTs de la semana, por cerrar, backlog
- **Técnico**: mis tareas de hoy, checklist en progreso, esta semana

### Observabilidad
- Sentry (frontend @sentry/vue + backend sentry-sdk) para tracking de errores en producción
- Logger centralizado frontend (console + Sentry + localStorage para diagnóstico offline)
- Health endpoint `/api/v1/health/` con checks de DB y Redis

### Multi-idioma y multi-tenancy
- 3 idiomas completos: Español, English, Portugues (~630 keys cada uno)
- Aislamiento por empresa (Company) y división con permisos `HasCompanyAccess`
- Perfiles de industria (`Company.IndustryProfile`: MINING_CRUSHING, MINING_GRINDING, MINING_GENERAL, OTHER) que adaptan dashboard, KPIs y vocabulario del asistente IA. Extensible: para agregar un perfil nuevo (ej. `WATER_UTILITY`), tocar `core/models.py` (enum), migración aditiva, ramas en `maintenance/ai_service.py:_build_system_prompt`, dashboard cards condicionales en `SuperintendentDashboard.vue`, locales i18n y un seed equivalente al `seed_chancado_demo`.

### Infraestructura
- **Docker**: Dockerfile.backend + Dockerfile.frontend + docker-compose.yml (6 servicios) + overlay demo
- **Celery**: worker + beat para generación automática de OTs y tareas programadas
- **API documentada**: drf-spectacular con Swagger UI y ReDoc

---

## Stack tecnológico

| Capa | Tecnología |
|---|---|
| Backend | Django 5, Django REST Framework, SimpleJWT, Celery, Redis |
| Base de datos | PostgreSQL 16 |
| Frontend | Vue 3 (Composition API), Quasar 2, Pinia, TypeScript |
| Offline | Dexie.js (IndexedDB), Service Worker (Workbox), vite-plugin-pwa |
| IA | Anthropic Claude API (online), regex + Fuse.js (offline) |
| Observabilidad | Sentry, logger centralizado |
| Deploy | Docker Compose, Nginx, Gunicorn |

---

## Puesta en marcha

Ver **[START.md](../../START.md)** para instrucciones completas de configuración, usuarios de demo, y guía de la demo de planta de chancado.

### Quickstart (desarrollo local)

```powershell
# Backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_chancado_demo
python manage.py runserver

# Frontend (otra terminal)
cd frontend
npm install --legacy-peer-deps
npm run dev

# Celery (otra terminal)
celery -A sentinel_cmms worker -l info
celery -A sentinel_cmms beat -l info
```

### Quickstart (Docker)

```bash
docker compose -f docker-compose.yml -f docker-compose.demo.yml up
```

Esto levanta PostgreSQL, Redis, backend, Celery, frontend (Nginx) y carga el dataset de planta de chancado automáticamente.

- Frontend: http://localhost
- Backend API: http://localhost:8000
- API docs: http://localhost:8000/api/docs/

---

## Documentación adicional

- [START.md](../../START.md) — configuración inicial, usuarios, demo de planta de chancado y **guía de despliegue en Google Cloud** (sección 10)
- [.env.example](../../.env.example) — plantilla de variables de entorno

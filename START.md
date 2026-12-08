# Guía de inicio — Sentinel CMMS

Esta guía cubre todo lo necesario para levantar el sistema, entender el dataset de demo y preparar la demostración de planta de chancado.

---

## 1. Requisitos previos

| Componente | Versión mínima | Notas |
|---|---|---|
| Python | 3.11+ | Con pip |
| Node.js | 20+ | Con npm |
| PostgreSQL | 14+ | Crear BD `sentinel_cmms` |
| Redis | 7+ | Para Celery (colas async) |
| Docker (opcional) | 24+ | Para despliegue con un solo comando |

---

## 2. Configuración inicial (desarrollo local)

### 2.1 Backend

```powershell
# Crear y activar virtualenv
python -m venv .venv
.\.venv\Scripts\activate          # Windows
# source .venv/bin/activate       # Linux/Mac

# Instalar dependencias
pip install -r requirements.txt

# Configurar variables de entorno
copy .env.example .env            # Windows
# cp .env.example .env            # Linux/Mac

# Editar .env con tus credenciales de BD local:
#   DB_NAME=sentinel_cmms
#   DB_USER=postgres
#   DB_PASSWORD=tu_password
#   DB_HOST=localhost
#   DB_PORT=5432

# Aplicar migraciones
python manage.py migrate

# Cargar dataset de planta de chancado
python manage.py seed_chancado_demo

# Iniciar servidor
python manage.py runserver
```

### 2.2 Frontend

```powershell
cd frontend
npm install --legacy-peer-deps
npm run dev
```

### 2.3 Celery (procesos async)

```powershell
# En una terminal separada:
celery -A sentinel_cmms worker -l info

# En otra terminal (programador de tareas):
celery -A sentinel_cmms beat -l info
```

### 2.4 URLs locales

| Servicio | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| API Swagger | http://localhost:8000/api/docs/ |
| Admin Django | http://localhost:8000/admin/ |

---

## 3. Configuración con Docker (alternativa)

```bash
# Levantar todo con dataset de demo incluido:
docker compose -f docker-compose.yml -f docker-compose.demo.yml up

# Solo infraestructura (sin demo):
docker compose up
```

| Servicio | URL |
|---|---|
| Frontend (Nginx) | http://localhost |
| Backend API | http://localhost:8000 |
| PostgreSQL | localhost:5432 (sentinel / sentinel_dev_2026) |
| Redis | localhost:6379 |

---

## 4. Usuarios de demo

Todos los usuarios usan la contraseña: **`DemoLocal2026!`**

| Usuario | Nombre | Rol | Qué se ve al ingresar |
|---|---|---|---|
| `carlos.munoz` | Carlos Muñoz | **Superintendente** | Dashboard ejecutivo con KPIs de planta (DM, MTBF, MTTR), OTs críticas, alertas predictivas, semáforo de divisiones, tendencia PM 12 meses. Cards especiales de planta de chancado con metas de la industria. |
| `patricia.vega` | Patricia Vega | **Planificadora** | Vista de supervisora con backlog, OTs por programar, equipo de turno, pendientes por cerrar. |
| `ana.riquelme` | Ana Riquelme | **Supervisora Turno A** | Dashboard operacional: equipo de turno, OTs de la semana, por cerrar, técnicos disponibles/trabajando. |
| `diego.torres` | Diego Torres | **Supervisor Turno B** | Igual que Ana pero con el personal del turno B. |
| `juan.perez` | Juan Pérez | **Técnico Mecánico** | Mis tareas de hoy, OTs asignadas con checklist, progreso de ejecución. Tiene OTs IN_PROGRESS activas en chancadores. |
| `maria.soto` | María Soto | **Técnica Mecánica** | Tareas asignadas incluyendo inspección semanal CHT-303 (el equipo con temperatura intermitente alta). |
| `pedro.munoz` | Pedro Muñoz | **Técnico Lubricador** | Tareas de lubricación, engrase de rodillos, rutas de lubricación semanal. |
| `carlos.lagos` | Carlos Lagos | **Eléctrico/Instrum.** | Termografía mensual sala eléctrica, inspecciones eléctricas. |
| `roberto.salinas` | Roberto Salinas | **Analista PdM** | Análisis de vibración, rutas predictivas, tendencias de CHS-202. |
| `felipe.reyes` | Felipe Reyes | **Operador Planta** | Técnico turno B, tareas generales. |

### Recomendación para la demo

1. **Empezar como `carlos.munoz`** (Superintendente): mostrar dashboard ejecutivo, KPIs, alertas.
2. **Cambiar a `juan.perez`** (Técnico): mostrar ejecución de OT en terreno, checklist paso a paso, operación offline.
3. **Volver a `carlos.munoz`**: mostrar configuración SAP, chat IA.

---

## 5. Dataset de planta de chancado

El comando `python manage.py seed_chancado_demo` crea un dataset realista de una planta de chancado de cobre ficticia ("Minera Demo Norte S.A.") con:

### Estructura organizacional
- **1 empresa**: Minera Demo Norte S.A. (MDN)
- **1 división**: Faena Demo Norte
- **5 áreas**: Chancado Primario, Secundario, Terciario, Sistemas Auxiliares, Harneros y Cintas

### Equipos (16 principales + ~80 componentes)

| Código | Equipo | Modelo | Criticidad |
|---|---|---|---|
| CHP-001 | Chancador Giratorio Primario | Metso Superior MKIII 60-89, 600 kW | A - Crítico |
| CHS-201/202/203 | Chancadores Cono Secundarios (3) | Metso Nordberg MP1000, 750 kW | A - Crítico |
| CHT-301/302/303/304 | Chancadores Cono Terciarios (4) | Nordberg MP1000/HP800, 600 kW | B - Importante |
| HRV-401/402/403 | Harneros Vibratorios (3) | Metso ES-303 | B - Importante |
| CIN-501 a 505 | Cintas Transportadoras (5) | Continental Steel Cord | B - Importante |

Cada equipo tiene componentes hijo (motor, hidráulico, lubricación, manto, cóncavos, excéntrica, etc.).

### Storyline integrado para la demo

El dataset incluye anomalías realistas que cuentan una historia:

| Equipo | Situación | Lo que se ve |
|---|---|---|
| **CHS-202** | Vibración subiendo últimos 15 días (3.8 → 4.7 mm/s, límite ISO 4.5) | Alerta predictiva WARNING, OT correctiva IN_PROGRESS, trend en gráfico |
| **CHT-303** | Temperatura aceite intermitente >65 °C últimos 7 días | Alerta ALERT, lecturas con picos visibles |
| **CHP-001** | 8500 h de operación, overhaul programado a 10000 h | Alerta INFO "Próximo a horas para overhaul" |
| **CHS-201** | Filtro aceite con dP elevado (1.8 bar, límite 2.0) | Alerta WARNING |
| **CHS-203** | Análisis aceite con Fe 28 ppm (límite 25) | Alerta OIL_ANALYSIS |

### Datos incluidos
- **79 medidores** con 90 días de lecturas automáticas (7110 readings)
- **48 órdenes de trabajo**: 5 IN_PROGRESS, 15 SCHEDULED, 20 CLOSED, 5 emergencias, 3 de SAP
- **12 códigos de falla + 11 de causa + 10 de remedio** (alineados a ISO 14224)
- **5 planes de mantenimiento** con checklists: diario (12 pasos), semanal (12), mensual (14), semestral (14), cambio de manto (8 pasos)
- **9 puntos de lubricación** + ruta semanal + 12 semanas de ejecuciones (95% cumplimiento)
- **16 puntos predictivos** vibración + ruta mensual
- **25 repuestos** con códigos SAP simulados (MAT-12001 a MAT-12025)
- **5 alertas activas** precargadas

### Resetear el dataset

```powershell
python manage.py seed_chancado_demo --reset
```

Esto borra la empresa MDN y todos sus datos asociados, luego recrea todo desde cero. Es idempotente: correrlo sin `--reset` no duplica datos.

---

## 6. Integración SAP PM

### Cómo funciona

El módulo SAP (`/settings/integrations/sap`, solo Superintendente) permite conectar Sentinel CMMS con SAP PM vía protocolo OData REST.

**Entidades sincronizables:**
- **Equipos** (SAP Functional Locations → Sentinel Equipment): pull semanal
- **Materiales** (SAP Materials → Sentinel SpareParts): pull mensual
- **Órdenes de trabajo** (SAP Maintenance Orders ↔ Sentinel WorkOrders): bidireccional

### Modo simulación (demo)

Por defecto, `SAP_USE_MOCK=true` está activo. Esto significa:

1. **Probar conexión** → siempre retorna OK (sin llamar a SAP real)
2. **Sincronizar equipos** → crea 16 mappings ficticios (FUNC-LOC-CHP-001, etc.)
3. **Sincronizar materiales** → crea 5 mappings (MAT-12001, etc.)
4. **Sincronizar OTs** → crea 2 mappings de órdenes SAP

El historial de sincronización y los mappings se muestran en tablas dentro de la misma pantalla.

### Configuración real (producción)

Para conectar con un SAP real:

1. Obtener URL del gateway OData del cliente (ej: `https://sap.cliente.com/sap/opu/odata/sap/`)
2. Obtener credenciales (usuario técnico SAP + mandante)
3. En `.env`, configurar `SAP_USE_MOCK=false`
4. En la UI de configuración, ingresar URL, credenciales y mandante
5. Hacer clic en "Probar conexión"
6. Si es exitoso, usar los botones de sincronización manual

### Qué mostrar en la demo

1. Abrir `/settings/integrations/sap` como `carlos.munoz`
2. Mostrar que el formulario permite configurar URL, autenticación y mandante
3. Hacer clic en "Probar conexión" → banner verde "Conexión exitosa (modo simulación)"
4. Hacer clic en "Sincronizar equipos" → "16 EQUIPMENT(s) procesados"
5. Mostrar la tabla de mappings: cada equipo de chancado tiene su SAP ID
6. Explicar: "En producción esto se conecta al OData real de SAP PM. La sincronización de cierres de OT devuelve confirmaciones a SAP automáticamente."

---

## 7. Asistente de IA

### Cómo acceder

El botón flotante azul (esquina inferior derecha) abre el chat del asistente en cualquier pantalla.

### Modos de operación

| Modo | Cuándo | Qué hace |
|---|---|---|
| **Offline** | Sin internet o sin API key | Motor local con regex + fuzzy matching. Busca en IndexedDB. Rápido y predecible. |
| **Online (local)** | Con internet, consultas simples | Backend Django procesa con acceso directo a BD. Sin costo API. |
| **Online (Claude)** | Con internet + ANTHROPIC_API_KEY, consultas complejas | Claude Sonnet analiza con contexto del CMMS. Para análisis, informes, ISO, causa raíz. |

Cada respuesta muestra un indicador de fuente debajo del mensaje.

### Activar Claude

```env
# En .env:
ANTHROPIC_API_KEY=sk-ant-api03-...
```

Sin esta key, todo funciona igual pero sin Claude (fallback al motor local/offline).

### Qué probar en la demo

| Comando | Modo | Resultado esperado |
|---|---|---|
| "mis tareas" | Local | Lista de OTs del usuario con navegación |
| "info del CHS-202" | Local | Datos del equipo, modelo, estado, OTs abiertas |
| "iniciar tarea del chancador" | Local | Pregunta confirmación para iniciar OT |
| "la trituradora 2 vibra mucho" | Offline (sinónimos) | Reconoce "trituradora" como "chancador", reporta falla |
| "por qué vibra el CHS-202" | Claude | Análisis con causas probables ISO 14224, acciones recomendadas |
| "redacta un informe de cierre" | Claude | Genera informe técnico con datos de la OT |

El botón de micrófono permite dictar comandos por voz (Web Speech API, funciona en Chrome/Edge).

---

## 8. Variables de entorno importantes

| Variable | Default | Descripción |
|---|---|---|
| `DJANGO_SECRET_KEY` | (requerido) | Clave secreta Django |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` | sentinel_cmms / postgres | Base de datos PostgreSQL |
| `CELERY_BROKER_URL` | redis://localhost:6379/0 | Broker para Celery |
| `ANTHROPIC_API_KEY` | (vacío) | API key de Anthropic para Claude. Vacío = deshabilitado |
| `SAP_USE_MOCK` | true | true = modo simulación SAP, false = conectar a SAP real |
| `SAP_FERNET_KEY` | (vacío) | Clave de cifrado Fernet para credenciales SAP. Requerida si se guardan passwords. Generar con `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `SENTRY_DSN` | (vacío) | DSN de Sentry backend. Vacío = deshabilitado |
| `VITE_SENTRY_DSN` | (vacío) | DSN de Sentry frontend. Vacío = deshabilitado |
| `EXPOSE_API_DOCS` | true | Mostrar Swagger/ReDoc en /api/docs/ |

---

## 9. Verificación antes de la demo

```powershell
# Backend: tests + checks
python manage.py test accounts maintenance sync --keepdb
python manage.py check

# Frontend: tipos + tests
cd frontend
npm run typecheck
npm test
npm run build

# Verificar seed
python manage.py seed_chancado_demo
# → Debe mostrar: Company, 5 areas, 10 users, 16 equipment, 79 meters, etc.
```

### Checklist pre-demo

- [ ] BD con seed de chancado cargado (`seed_chancado_demo`)
- [ ] Login con `carlos.munoz / DemoLocal2026!` funciona
- [ ] Dashboard muestra cards MTBF/MTTR/Mant. no programado
- [ ] 5 alertas visibles (CHS-202, CHT-303, CHP-001, CHS-201, CHS-203)
- [ ] Chat IA responde a "mis tareas"
- [ ] Configuración SAP accesible desde /settings/integrations/sap
- [ ] "Probar conexión" SAP → OK
- [ ] (Opcional) ANTHROPIC_API_KEY configurada para demo de Claude
- [ ] (Opcional) Celery worker corriendo para generación automática de OTs

---

## 10. Despliegue en producción (piloto en Google Cloud)

> Deployment guide: see the generic notes below (the pilot-specific runbook is not part of the public release).
>

### 10.1 Por qué Compute Engine + Docker Compose en Santiago

Y no Cloud Run + Cloud SQL + Memorystore:
- El stack es un Docker Compose con 6 servicios muy acoplados (Nginx del frontend hace `proxy_pass http://backend:8000` dentro de la red Docker). Migrar a Cloud Run exigiría reescribir `nginx/default.conf` y publicar dos servicios separados.
- Cloud SQL db-f1-micro (~USD 9) + Memorystore Basic 1 GB (~USD 35) + 2× Cloud Run = **USD 60–90/mes mínimo**, sin tráfico.
- Una VM `e2-small` en `southamerica-west1` (Santiago) cuesta **~USD 13/mes**, tiene latencia <20 ms a una faena en el norte de Chile vs. 150–200 ms desde `us-central1`, y corre `docker compose up -d` sin modificar el repo. Para un piloto es claramente mejor costo-beneficio.


### 10.2 Costo estimado (piloto)

| Recurso | Mensual |
|---|---|
| VM `e2-small` (Santiago, 730 h) | ~USD 13.50 |
| Disco SSD 30 GB `pd-balanced` | ~USD 3.40 |
| IP estática | ~USD 2.90 |
| Egreso tráfico (<5 GB) | ~USD 0.60 |
| **Total GCP** | **~USD 20–22** |
| Anthropic API (uso moderado) | USD 5–20 |

### 10.3 Alternativas más baratas (si la latencia desde Chile no fuera crítica)

| Proveedor | Plan | USD/mes | Región más cercana | Notas |
|---|---|---|---|---|
| **Hetzner** | CX22 (2 vCPU, 4 GB) | **~5.80** | Alemania / Ashburn | La mejor relación precio/RAM; latencia 180 ms a Chile |
| **DigitalOcean** | Droplet Regular 2 GB | 12 | São Paulo | Buena opción LATAM, 60 ms a Chile |
| **Oracle Cloud** | Always Free (ARM 4 vCPU, 24 GB) | **0** | São Paulo / Santiago | Gratis permanente; requiere cuenta verificada con tarjeta |
| **GCP (recomendado)** | e2-small | 20 | **Santiago** | Latencia <20 ms a faena chilena — decisivo para demo en terreno |

**Recomendación**: para la demo con la minera, **usa GCP en `southamerica-west1`**. No es el más barato, pero la latencia a una faena en el norte de Chile es la diferencia entre "se siente nativo" y "parece lento". Si el piloto pasa a producción y el cliente no exige región local, migrar a Hetzner o a Oracle Always Free es trivial (mismo `docker compose`).


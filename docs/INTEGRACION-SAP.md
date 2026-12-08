# Guía de integración SAP PM — Sentinel CMMS

> Documentación técnica completa del conector SAP. Cubre la arquitectura actual (modo mock), cómo está implementado, qué falta para producción y el plan de despliegue real con un cliente que tiene SAP PM activo.

---

## 1. Estado actual del conector

### Lo que existe (commits `80b9a28`)

| Componente | Ubicación | Función |
|---|---|---|
| **App Django** | [sap_connector/](../sap_connector/) | Modelos, views, urls, serializers (en views.py) |
| **Modelos** | [sap_connector/models.py](../sap_connector/models.py) | SapConfiguration, SapEntityMapping, SapSyncRun, SapSyncError |
| **Endpoints** | [sap_connector/views.py](../sap_connector/views.py) | 5 endpoints REST (GET/PUT config, test, run sync, runs, mappings) |
| **URLs** | [sap_connector/urls.py](../sap_connector/urls.py) | Rutas montadas en `/api/v1/sap/` |
| **Migración inicial** | [sap_connector/migrations/0001_initial.py](../sap_connector/migrations/0001_initial.py) | 4 tablas |
| **API client frontend** | [frontend/src/api/sap.ts](../frontend/src/api/sap.ts) | Wrapper Axios |
| **Página UI** | [frontend/src/pages/settings/SapIntegrationPage.vue](../frontend/src/pages/settings/SapIntegrationPage.vue) | Form de configuración + sincronización manual |

### Lo que NO existe todavía (gaps conocidos)

1. **No hay item de menú** que apunte a `/settings/integrations/sap`. La página solo se accede tipeando la URL. Esto está pendiente para la próxima sesión (ver `docs/NEXT_SESSION_PROMPT.md` 1.1).
2. ~~**Las contraseñas se guardan sin cifrar**~~ ✅ **Resuelto**: cifrado Fernet implementado en `sap_connector/encryption.py`. Requiere `SAP_FERNET_KEY` en `.env`. Ver sección 7.
3. **El cliente HTTP real no existe**. Solo hay fixtures internas en `_get_mock_data()` que devuelven datos de chancado hardcodeados. Cuando `SAP_USE_MOCK=true` (default), todo es simulación.
4. **No hay tasks Celery programadas**. La sincronización es solo manual (botón en la UI). Falta el `sap_pull_equipment` periódico.
5. **No hay hooks de push**. Cuando una OT se cierra en Sentinel con `external_reference`, debería empujar la confirmación a SAP automáticamente. Eso falta.
6. **Sin manejo de errores SAP específicos**. Códigos como `BAPI_ALM_ORDER_MAINTAIN` errors no están parseados.

---

## 2. Arquitectura

### Diagrama lógico

```
┌─────────────────────┐         ┌────────────────────────┐         ┌──────────────────┐
│  Sentinel Frontend  │         │   Sentinel Backend     │         │   Cliente SAP    │
│   (Vue + Quasar)    │         │  (Django + DRF)        │         │   (SAP S/4 PM)   │
│                     │         │                        │         │                  │
│  SapIntegrationPage │────────▶│  /api/v1/sap/*         │────────▶│  /sap/opu/odata/ │
│    - Config form    │  REST   │    - SapConnector app  │  HTTPS  │     sap/         │
│    - Test btn       │   JSON  │    - Mock o real OData │  OData  │    EquipmentSet  │
│    - Sync btns      │         │    - Encryption Fernet │         │    OrderSet      │
│    - History table  │         │                        │         │    MaterialSet   │
│    - Mappings table │         │                        │         │                  │
└─────────────────────┘         └────────────────────────┘         └──────────────────┘
                                            │
                                            ▼
                                ┌────────────────────────┐
                                │   PostgreSQL           │
                                │                        │
                                │   sap_configuration    │
                                │   sap_entity_mapping   │
                                │   sap_sync_run         │
                                │   sap_sync_error       │
                                └────────────────────────┘
```

### Modelos involucrados — explicación de cada uno

#### `SapConfiguration` (uno por empresa)
Define cómo conectar al SAP del cliente. Es OneToOne con `Company` para forzar que cada empresa tenga **una y solo una** configuración SAP.

| Campo | Para qué sirve |
|---|---|
| `company` | OneToOne a `core.Company` — multi-tenant |
| `base_url` | URL del gateway OData del cliente, ej: `https://sap.example.com/sap/opu/odata/sap/` |
| `auth_type` | `BASIC` (usuario/contraseña) o `OAUTH2` (client credentials) |
| `username` | Usuario técnico SAP (no el de un humano) |
| `password_encrypted` | Cifrado Fernet vía `sap_connector.encryption.encrypt_secret` (requiere `SAP_FERNET_KEY`) |
| `client_id` / `client_secret_encrypted` | Para OAuth2 |
| `sap_client` | Mandante SAP (100, 200, etc.) — campo SAP-specific |
| `enabled` | Master switch para apagar la integración sin borrar config |
| `dry_run` | Si `True`, no escribe en SAP — útil para pruebas en producción |
| `last_test_at`, `last_test_status` | Cache del último test de conexión exitoso |

**Decisión de diseño**: una configuración por empresa permite que cada cliente del SaaS tenga su propio SAP independiente. Si un cliente operara dos plantas con SAPs distintos, habría que cambiar a `Company → Many SapConfiguration` (no es el caso hoy).

#### `SapEntityMapping` (uno por entidad sincronizada)
La pieza más importante de toda la integración. Mantiene la correspondencia bidireccional entre los IDs internos de Sentinel (UUIDs) y los IDs de SAP (strings tipo `MAT-12001` o `FUNC-LOC-CHP-001`).

| Campo | Para qué sirve |
|---|---|
| `company` | Filtro multi-tenant |
| `sentinel_entity_type` | `EQUIPMENT`, `WORK_ORDER`, `MATERIAL` |
| `sentinel_id` | UUID del registro en Sentinel (Equipment.id, WorkOrder.id, SparePart.id) |
| `sap_id` | ID externo en SAP (string) |
| `sap_entity_type` | Tipo de objeto SAP, ej: `FunctionalLocation`, `MaintenanceOrder`, `Material` |
| `last_synced_at` | Cuándo fue la última actualización exitosa |
| `data_hash` | SHA-256 del payload última vez sincronizado, para change detection |

**Constraint crítico**: `unique_together = [('company', 'sentinel_entity_type', 'sentinel_id')]`. Esto garantiza que un Equipment solo puede mapearse a un sap_id por empresa, evitando duplicación.

**Por qué importa**: sin esta tabla, cada sincronización tendría que adivinar si un equipo de SAP ya existe en Sentinel o es nuevo. Con esta tabla, hay un lookup directo en O(1).

#### `SapSyncRun` (auditoría de cada sincronización)
Cada vez que se ejecuta una sincronización (manual o programada), se crea un registro aquí. Es el log de qué pasó.

| Campo | Para qué sirve |
|---|---|
| `company`, `entity_type`, `direction` (PULL/PUSH) | Qué se sincronizó |
| `started_at`, `finished_at` | Duración total |
| `items_processed`, `items_created`, `items_updated`, `items_failed` | Métricas para mostrar al usuario |
| `status` | RUNNING / SUCCESS / PARTIAL / FAILED |
| `triggered_by` | Usuario que inició la sync (null si fue tarea programada) |
| `error_summary` | Resumen de errores si algo falló |

**Uso comercial**: el cliente puede mostrarle a su gerencia "tenemos 60 sincronizaciones exitosas con SAP el último mes, 0 fallidas".

#### `SapSyncError` (errores granulares por item)
Cuando un item específico falla durante una sync (no toda la sync), se registra aquí. FK al `SapSyncRun` padre.

| Campo | Para qué sirve |
|---|---|
| `run` | A qué sync pertenece |
| `item_external_id` | Cuál item de SAP causó el error |
| `item_payload` | El JSON completo del item, para debug |
| `error_code`, `error_message` | Código SAP + descripción |
| `retry_count` | Cuántas veces se intentó reintentar |

**Uso operativo**: el equipo de soporte puede entrar al admin Django y ver "el material `MAT-99999` está fallando porque la unidad de medida `EA` no tiene mapeo en Sentinel".

---

## 3. Endpoints actuales

Todos requieren autenticación JWT. Hoy están protegidos por `HasCompanyAccess` (cualquier usuario de la empresa puede acceder), pero **deberían moverse a `IsPlatformAdmin`** según el roadmap.

### `GET /api/v1/sap/config/`
Devuelve la configuración SAP de la empresa del usuario. **Nunca expone passwords** (campo `password_encrypted` excluido del serializer de lectura).

```json
{
  "id": "uuid...",
  "base_url": "https://sap.example.com/sap/opu/odata/sap/",
  "auth_type": "BASIC",
  "username": "SENTINEL_INT",
  "sap_client": "100",
  "enabled": false,
  "dry_run": true,
  "last_test_at": "2026-04-10T12:00:00Z",
  "last_test_status": "OK"
}
```

### `PUT /api/v1/sap/config/`
Actualiza la configuración. Acepta `password` y `client_secret` como write-only (no se devuelven).

### `POST /api/v1/sap/test-connection/`
Prueba la conexión. En modo mock siempre devuelve OK; en modo real haría una llamada HEAD al `base_url`.

```json
{
  "status": "ok",
  "message": "Conexión exitosa (modo simulación).",
  "mock": true,
  "sap_client": "100",
  "timestamp": "2026-04-10T12:34:56Z"
}
```

### `POST /api/v1/sap/run-sync/`
Ejecuta una sincronización manual. Body: `{ "entity": "EQUIPMENT|MATERIAL|WORK_ORDER", "direction": "PULL|PUSH" }`.

En modo mock: crea entradas en `SapEntityMapping` con datos hardcodeados. En modo real: llama al cliente OData (que aún no existe).

### `GET /api/v1/sap/sync-runs/`
Devuelve los últimos 50 `SapSyncRun` con campos serializados (status, contadores, usuario).

### `GET /api/v1/sap/mappings/`
Devuelve hasta 100 `SapEntityMapping`. Filtro opcional `?entity_type=EQUIPMENT`.

---

## 4. Modo mock (estado actual)

Activado por defecto vía `SAP_USE_MOCK=true` (o ausencia de la variable).

### Cómo funciona

1. `test_connection` ignora `base_url` y siempre devuelve `status='ok'`
2. `run_sync` no llama a ningún servicio externo. En su lugar invoca `_get_mock_data(entity_type)` que devuelve listas hardcodeadas:
   - 16 equipos de chancado matching el seed (CHP-001, CHS-201..203, CHT-301..304, HRV-401..403, CIN-501..505)
   - 5 materiales (MAT-12001 a MAT-12015 representativos)
   - 2 órdenes SAP simuladas
3. Por cada item, se crea un `SapEntityMapping` con un UUID aleatorio para `sentinel_id` y el `sap_id` del mock
4. Se crea un `SapSyncRun` con `items_processed=16`, `status='SUCCESS'`

### Limitaciones del mock

- **No relaciona los mappings con equipos reales**. Los `sentinel_id` son UUIDs random, no apuntan a Equipment.id reales del seed. Esto significa que la tabla de mappings se ve poblada en la UI pero no sirve para nada operacional. Para corregirlo: hacer lookup de Equipment por código en el mock, ej: matchear `FUNC-LOC-CHP-001` con `Equipment.objects.get(code='CHP-001').id`.
- **No actualiza Equipment con datos de SAP**. La sincronización debería traer descripción, criticidad, fecha de instalación desde SAP. El mock solo crea el mapping.
- **No simula errores**. Toda sync devuelve 100% éxito. Falta una opción `?simulate_errors=true` que tire 1 de cada 10 items a `SapSyncError`.

---

## 5. Plan para el modo real

### Componentes a implementar

#### 5.1 Cliente HTTP OData (`sap_connector/client.py`)
Falta crear este archivo. Estructura propuesta:

```python
import os
from typing import Any
import requests
from cryptography.fernet import Fernet
from tenacity import retry, stop_after_attempt, wait_exponential
from django.conf import settings

from .models import SapConfiguration


class SapODataClient:
    """Thin OData REST client for SAP PM gateway."""

    def __init__(self, config: SapConfiguration):
        self.config = config
        self._session: requests.Session | None = None

    def _get_session(self) -> requests.Session:
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update({
                'Accept': 'application/json',
                'sap-client': self.config.sap_client,
            })
            if self.config.auth_type == 'BASIC':
                password = self._decrypt(self.config.password_encrypted)
                self._session.auth = (self.config.username, password)
            elif self.config.auth_type == 'OAUTH2':
                token = self._fetch_oauth_token()
                self._session.headers['Authorization'] = f'Bearer {token}'
        return self._session

    def _decrypt(self, encrypted_value: str) -> str:
        key = settings.SAP_FERNET_KEY.encode()
        return Fernet(key).decrypt(encrypted_value.encode()).decode()

    def _fetch_oauth_token(self) -> str:
        # POST a token endpoint del SAP gateway con client_credentials
        ...

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
    def get(self, entity_set: str, top: int = 100, skip: int = 0,
            filter_expr: str | None = None, select: list[str] | None = None) -> dict:
        url = f'{self.config.base_url.rstrip("/")}/{entity_set}'
        params: dict[str, Any] = {'$top': top, '$skip': skip, '$format': 'json'}
        if filter_expr:
            params['$filter'] = filter_expr
        if select:
            params['$select'] = ','.join(select)
        response = self._get_session().get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
    def post(self, entity_set: str, payload: dict) -> dict:
        if self.config.dry_run:
            return {'dry_run': True, 'payload': payload}
        url = f'{self.config.base_url.rstrip("/")}/{entity_set}'
        # OData requires X-CSRF-Token fetched via GET first
        token_resp = self._get_session().get(url, headers={'X-CSRF-Token': 'Fetch'}, timeout=10)
        csrf_token = token_resp.headers.get('X-CSRF-Token', '')
        response = self._get_session().post(
            url, json=payload, headers={'X-CSRF-Token': csrf_token}, timeout=30,
        )
        response.raise_for_status()
        return response.json()
```

**Dependencias nuevas**: `requests`, `tenacity`, `cryptography` (Fernet ya incluido en cryptography).

#### 5.2 Servicios de sincronización (`sap_connector/services/`)
Tres archivos, uno por entidad:

- `equipment_sync.py::pull_equipment(company)`: lee `EquipmentSet` o `FunctLocSet` desde SAP, hace upsert en `Equipment` por `external_id`, registra resultados en `SapSyncRun`.
- `work_order_sync.py::pull_orders(company)`: lee `MaintenanceOrderSet`, crea `WorkOrder` en estado `PLANNED` con `external_reference=sap_order_no`. Solo nuevas (idempotente).
- `work_order_sync.py::push_completion(work_order)`: cuando una WO con `external_reference` cambia a `CLOSED` en Sentinel, hace POST a `MaintenanceConfirmationSet` con horas, técnico, notas.
- `materials_sync.py::pull_materials(company)`: lee `MaterialSet`, hace upsert en `SparePart` por `sku_erp`.

#### 5.3 Hook en `transition_work_order`
En [maintenance/services.py](../maintenance/services.py), después del cambio de estado a `CLOSED`, disparar la task asíncrona:

```python
from django.db import transaction

def transition_work_order(work_order, new_status, user, ...):
    # ... lógica existente ...
    if new_status == 'CLOSED' and work_order.external_reference:
        from sap_connector.tasks import sap_push_completed_workorder
        transaction.on_commit(
            lambda: sap_push_completed_workorder.delay(str(work_order.id))
        )
```

`transaction.on_commit` evita disparar la task si la transacción falla.

#### 5.4 Tasks Celery (`sap_connector/tasks.py`)

```python
from celery import shared_task
from .services import equipment_sync, work_order_sync, materials_sync
from .models import SapConfiguration

@shared_task
def sap_pull_equipment_all_companies():
    for config in SapConfiguration.objects.filter(enabled=True):
        equipment_sync.pull_equipment(config.company)

@shared_task
def sap_pull_orders_all_companies():
    for config in SapConfiguration.objects.filter(enabled=True):
        work_order_sync.pull_orders(config.company)

@shared_task
def sap_push_completed_workorder(work_order_id: str):
    from maintenance.models import WorkOrder
    wo = WorkOrder.objects.get(id=work_order_id)
    work_order_sync.push_completion(wo)
```

Programar en `sentinel_cmms/settings.py::CELERY_BEAT_SCHEDULE`:

```python
CELERY_BEAT_SCHEDULE = {
    # ... existentes ...
    'sap-pull-equipment-daily': {
        'task': 'sap_connector.tasks.sap_pull_equipment_all_companies',
        'schedule': crontab(hour=2, minute=0),
    },
    'sap-pull-orders-half-hour': {
        'task': 'sap_connector.tasks.sap_pull_orders_all_companies',
        'schedule': crontab(minute='*/30'),
    },
}
```

#### 5.5 Cifrado de credenciales
Esto es **bloqueante** para producción. Hoy se guardan en plaintext. Pasos:

1. Generar `SAP_FERNET_KEY` (32 bytes urlsafe base64): `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
2. Agregar a `.env` (NUNCA al repo) y a `settings.py`: `SAP_FERNET_KEY = env('SAP_FERNET_KEY')`
3. En `SapConfigurationWriteSerializer.update()`, antes de guardar el password:
   ```python
   from cryptography.fernet import Fernet
   if password:
       key = settings.SAP_FERNET_KEY.encode()
       instance.password_encrypted = Fernet(key).encrypt(password.encode()).decode()
   ```
4. Migration de datos: si ya hay configs con passwords en plaintext, hacer un migration que las cifre antes del próximo deploy.

#### 5.6 Mapeo de campos SAP → Sentinel

Esta es la parte más cliente-específica y donde se va a quemar más tiempo en el primer piloto. SAP tiene infinitas extensiones (Z-fields), cada cliente personaliza distinto.

**Recomendación**: hacer el mapping configurable vía un nuevo modelo `SapFieldMapping(company, sentinel_field, sap_field, transform_function)` en lugar de hardcodear. Para el primer cliente, hacerlo hardcodeado y ver qué piden.

Mapping inicial sugerido:

| Sentinel Equipment | SAP Functional Location |
|---|---|
| `external_id` | `FunctLoc` |
| `code` | `FunctLocLong` (o el último segmento) |
| `name` | `Description` |
| `manufacturer` | `Manufacturer` |
| `model` | `ModelNumber` |
| `criticality` | Heurística sobre `EquipCategory` |
| `area` | Lookup por nombre desde `MaintenancePlant` o `Location` |

| Sentinel WorkOrder | SAP Maintenance Order |
|---|---|
| `external_reference` | `OrderId` |
| `title` | `ShortText` |
| `description` | `LongText` (concatenado) |
| `priority` | Mapeo desde `Priority` (1=CRITICAL, 2=HIGH, etc.) |
| `equipment` | Lookup por `Equipment` o `FunctLoc` |
| `window_start` / `window_end` | `BasicStartDate` / `BasicEndDate` |
| `assigned_to` | Lookup por `MainWorkCenter` (más complejo, requiere mapping de centros de trabajo a usuarios) |

---

## 6. Pruebas con SAP real (preparación para piloto)

### Antes de tocar SAP del cliente

1. **Pedir un mandante de QA o Sandbox**. Nunca hacer pruebas iniciales contra el mandante productivo. La mayoría de clientes mineros tienen mandante 200 o 300 para testing.
2. **Pedir credenciales de un usuario técnico** dedicado a la integración (no usar credenciales humanas). El cliente probablemente lo cree con prefijo `INT_` o `SRV_`.
3. **Pedir documentación del Gateway OData del cliente**. Cada cliente expone servicios distintos. Pedir la URL exacta de los `EquipmentSet`, `MaintenanceOrderSet`, `MaterialSet` que ellos publican.
4. **Pedir un dump de 5-10 equipos reales** en formato JSON para entender la estructura antes de programar el mapping.

### Estrategia de validación

1. **Modo dry_run primero**. Siempre. Durante 1 semana. Sin escribir nada en SAP.
2. **Comparación lado a lado**. Para cada equipo importado, mostrar al cliente "esto es lo que dice SAP, esto es lo que quedó en Sentinel" y validar manualmente.
3. **Caso de prueba bidireccional controlado**. Crear una OT en SAP, sincronizar, ejecutarla en Sentinel, cerrarla, verificar que la confirmación llegó a SAP. Una sola OT, manual, supervisada.
4. **Activar modo real solo después** de validar 50+ items en dry_run sin discrepancias.

### Gotchas conocidas con SAP PM

1. **CSRF token obligatorio para escrituras OData**. Toda llamada POST/PUT requiere primero un GET con header `X-CSRF-Token: Fetch` para obtener el token, luego incluirlo en el POST.
2. **Cookies de sesión**. SAP devuelve `MYSAPSSO2` y otras cookies que deben mantenerse entre llamadas (por eso usar `requests.Session`).
3. **Paginación con $top/$skip**. SAP tiene un máximo (típicamente 1000 por respuesta). Implementar paginación en el cliente.
4. **Filtros con `$filter`**. Sintaxis OData específica, ej: `$filter=BasicStartDate ge datetime'2026-01-01T00:00:00'`.
5. **Decimales con punto, no coma**, incluso si el cliente está en es-CL.
6. **Unidades de medida**. SAP usa códigos ISO (`EA`, `KG`, `L`, `M`). Sentinel usa `UNIT`, `KG`, `LITER`, `METER`. Hay que mapear.
7. **Timeouts agresivos**. SAP puede tardar 30-60 segundos en consultas pesadas. No usar timeout <60s.
8. **Mandante en todas las llamadas**. Olvidarse de incluir `sap-client: 100` causa errores crípticos.
9. **Campos Z (extensiones del cliente)**. Cada cliente agrega campos custom. Estar preparado para hacer mapping específico.

### Aliado fundamental

**Trabajar con un consultor ABAP** del cliente o un colega con experiencia ABAP. Las cosas que un ABAP puede confirmar en 5 minutos pueden tomarte 5 horas adivinando:
- Qué entity sets están realmente expuestos
- Qué fields tienen, qué tipo, qué constraints
- Qué BAPIs están detrás del OData
- Cómo se comportan las transacciones (cuando un POST puede generar un dump)

---

## 7. Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `SAP_USE_MOCK` | `true` | `true` = modo simulación, `false` = llamar a SAP real |
| `SAP_FERNET_KEY` | (vacío) | Clave de cifrado para passwords. **Requerido en producción** |
| `SAP_TIMEOUT_SECONDS` | `60` | Timeout HTTP por llamada |
| `SAP_MAX_RETRIES` | `3` | Reintentos automáticos antes de marcar como error |

---

## 8. Checklist para activar SAP real con un cliente

- [x] ~~Implementar cifrado en `SapConfigurationWriteSerializer`~~ — hecho vía `sap_connector/encryption.py`
- [ ] Generar `SAP_FERNET_KEY` con `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` y guardarla en secret manager (preparación operacional)
- [ ] Si existen configs previas con passwords en plaintext, correr `python manage.py migrate_sap_credentials`
- [ ] Crear `sap_connector/client.py` con SapODataClient real (usar `decrypt_secret` del helper)
- [ ] Crear los 3 servicios en `sap_connector/services/`
- [ ] Crear `sap_connector/tasks.py` con tasks Celery
- [ ] Programar tasks en `CELERY_BEAT_SCHEDULE`
- [ ] Agregar hook `on_commit` en `transition_work_order` para push de cierres
- [ ] Decidir mapping de campos cliente-específico
- [ ] Cliente provee URL del Gateway OData de Sandbox
- [ ] Cliente provee credenciales de usuario técnico SAP
- [ ] Cliente confirma qué entity sets están expuestos
- [ ] Cliente provee 5-10 equipos de muestra en JSON
- [ ] Configurar `dry_run=true` y `enabled=true` en la SapConfiguration
- [ ] Ejecutar `sap_pull_equipment` manual y revisar resultados
- [ ] Validar mapping con cliente (1 hora de reunión)
- [ ] Activar tasks programadas
- [ ] Monitorear `SapSyncRun` y `SapSyncError` durante 1 semana
- [ ] Activar `dry_run=false` para empezar push de cierres
- [ ] Documentar el mapping específico del cliente en `docs/clients/<cliente>/sap_mapping.md`

---

## 8.1 Rotación de la `SAP_FERNET_KEY`

**Rotar la clave invalida todas las contraseñas guardadas**. Opciones:

1. **Clave estable (recomendado)**: guardar la clave en un secret manager (AWS Secrets Manager, GCP Secret Manager, Vault) y nunca rotarla, o hacerlo con ventana de mantenimiento.
2. **Rotación coordinada**:
   - Descifrar todas las configs con la clave vieja, conservando los plaintexts en memoria.
   - Cambiar la env var `SAP_FERNET_KEY` a la clave nueva.
   - Re-cifrar con la nueva clave y guardar.
   - Reiniciar workers.
   Se puede automatizar con un management command tipo `rotate_sap_fernet_key --old-key ... --new-key ...` (pendiente de implementar cuando exista demanda real).

---

## 9. Referencias

- Documentación oficial OData v2: https://www.odata.org/documentation/odata-version-2-0/
- SAP Gateway Foundation: https://help.sap.com/docs/SAP_NETWEAVER_750/68bf513362174d54b58cddec28794093
- SAP PM BAPIs: transacción `BAPI` en SAP GUI, módulo `PM-WOC`
- Cliente Python recomendado para alternativa RFC: `pyrfc` (requiere SAP NetWeaver RFC SDK instalado)

# PROMPT-DEFERRED-SAP-OData-Client — Sentinel CMMS

> **Para Claude Code.** Bloque DIFERIDO. NO ejecutar como parte del
> plan principal. Ejecutar SOLO cuando un cliente con SAP firme PO
> y dé acceso a su entorno QA SAP.
>
> **Disparador comercial:** PO firmada de Minera Andina Demo, Aguas del Valle Demo u
> otro cliente que requiera integración SAP real.
>
> **Esfuerzo estimado:** 80-100 horas.
>
> **Pre-requisito:** Plan principal de 5 phases completo (al menos
> Phase 1-2 mergeadas a main). Acceso al QA SAP del cliente
> (URL, credenciales, módulo PM habilitado).

---

## Contexto

El conector SAP actual (en `sap_connector/`) tiene la
infraestructura de configuración, encriptación de credenciales,
mapping de entidades, y sync history funcionando. Lo que NO tiene
es el cliente HTTP que hablaría con SAP — el modo real responde
501 Not Implemented porque ese código no existe.

Este prompt cubre la implementación de la capa de cliente OData
para conectar Sentinel con un SAP real. El plan asume:
- SAP S/4HANA o ECC con OData v2 o v4 (confirmar con cliente).
- Auth OAuth2 o BASIC (configurable según necesidad del cliente).
- Módulos SAP: PM (mantenimiento), MM (materiales), HR (personal).

**Antes de hacer cualquier cosa:**
1. Leer `docs/INTEGRACION-SAP.md` (estado actual del shell SAP +
   gaps documentados) y `docs/REFACTORING-PLAN.md` §10 (este bloque
   diferido y su disparador comercial).
2. Leer la documentación de SAP del cliente (versión exacta,
   endpoints disponibles, entity types accesibles).
3. Confirmar acceso a QA SAP funcional.

Crear rama: `refactor/deferred-sap-odata-client`.

## Autonomía

Mismas reglas que phases del plan principal.

---

## Bloques

### Bloque SAP.1 — Cliente OData base
**Esfuerzo: 25-30h**

#### Tareas

1. **Dependencias:**
   - `httpx` (cliente HTTP async-compatible) en requirements.txt.
   - `python-odata` o `requests-odata` (evaluar cuál soporta mejor
     la versión de SAP del cliente).

2. **Cliente base `sap_connector/clients/odata_client.py`:**
   ```python
   class SapODataClient:
       def __init__(self, config: SapConfiguration):
           self.base_url = config.base_url
           self.auth = self._build_auth(config)
           self.client_id = config.sap_client
           self.session = httpx.Client(timeout=30, ...)

       def get(self, entity_set, filters=None, expand=None,
               select=None, top=None, skip=None):
           ...
       def post(self, entity_set, payload):
           ...
       def patch(self, entity_set, key, payload):
           ...

       def _build_auth(self, config):
           if config.auth_type == 'OAUTH2':
               return self._oauth2_token_refresh()
           return BasicAuth(...)
   ```

3. **Manejo de OAuth2 con token refresh:**
   - Token cache en memoria con TTL.
   - Renovación automática 5 min antes de expirar.
   - Logging de intentos fallidos.

4. **Manejo de errores estándar SAP:**
   - 401 → retry con token nuevo.
   - 403 → log y propagate (problema de permisos en SAP).
   - 429 → retry con exponential backoff.
   - 500 → 3 retries, después propagate.

5. **Paginación automática** para gets que retornan colecciones
   grandes ($top + $skip o nextLink).

#### Tests

- Mock SAP server con responses canónicas.
- `test_oauth2_token_refresh_on_401`.
- `test_pagination_handles_nextlink`.
- `test_retry_on_429_with_backoff`.

### Bloque SAP.2 — Mappers y entity adapters
**Esfuerzo: 20-25h**

#### Tareas

1. **Adapter pattern por entity type.** Cada entity SAP tiene
   un adapter que mapea entre shape SAP y shape Sentinel:
   - `EquipmentAdapter`: SAP `EquipmentBO` ↔ Sentinel `Equipment`.
   - `WorkOrderAdapter`: SAP `MaintenanceOrderBO` ↔ Sentinel `WorkOrder`.
   - `MaterialAdapter`: SAP `MaterialBO` ↔ Sentinel inventory.
   - `UserAdapter`: SAP `EmployeeBO` ↔ Sentinel `User`.
   - `ShiftAdapter`: SAP `ShiftPattern` ↔ Sentinel turnos.
   - `NotificationAdapter`: SAP `MaintenanceNotification` ↔
     Sentinel WorkOrder correctiva.

2. **Cada adapter implementa interface:**
   ```python
   class EntityAdapter(Protocol):
       def to_sentinel(self, sap_data: dict) -> Model: ...
       def to_sap(self, sentinel_obj: Model) -> dict: ...
       def diff(self, sap_data: dict, sentinel_obj: Model) -> list[str]: ...
   ```

3. **Configurabilidad de mappings**: campos opcionales del cliente
   tienen mapping configurable per-tenant en SapEntityMapping
   (extender modelo con `mapping_config: JSONField`).

#### Tests

- Por cada adapter: test de roundtrip (to_sentinel → to_sap →
  to_sentinel devuelve igual).
- Test de diff: dos versiones con un campo distinto → reportado.

### Bloque SAP.3 — Sync orchestration
**Esfuerzo: 15-20h**

#### Tareas

1. **`sap_run_sync_view` real** (eliminar el 501).
   Coordina:
   - Pull de SAP de los entity types configurados.
   - Por cada entity recibido: llama al adapter, hace
     `update_or_create` en Sentinel.
   - Track en `SapSyncRun` con counters.
   - Errores per-item en `SapSyncError`.

2. **Manejo de PUSH** (Sentinel → SAP):
   - Solo para entity types donde el cliente lo pidió.
   - Con verificación de mapping bidireccional.

3. **Conflict resolution UI** (extiende Phase 5 SyncIssuesPage):
   - Si Sentinel y SAP tienen versiones distintas, conflicto
     marcado.
   - Owner resuelve.

4. **Celery beat schedule**: sync nocturno automático (configurable).

5. **Retry y dead-letter**:
   - `SapSyncError.retry_count` se incrementa en cada intento.
   - Después de N retries, queda en DLQ visible para admin.

#### Tests

- E2E sobre mock SAP: full PULL → entities creadas en Sentinel.
- Test de retry: simulate 503 → 3 retries → success en cuarto.
- Test de DLQ: 4 retries fail → entry en DLQ.

### Bloque SAP.4 — Formularios SAP por entidad
**Esfuerzo: 12-18h**

Decisión 17: formularios PDF descargables que el cliente usa para
coordinar con su equipo SAP.

#### Tareas

1. **Templates PDF por entidad:**
   - Equipos / Technical Objects: jerarquía deseada, naming
     conventions, characteristics custom (clases Z), modos de
     identificación, campos a mapear.
   - Órdenes de trabajo / Maintenance Orders: tipos de orden,
     codes de actividad, sync direction, manejo de cierres,
     manejo de costos.
   - Personal / HR Master Data: roles a sync, info por user,
     mapping de specialty.
   - Materiales / Material Master: groups, real-time stock vs
     catálogo, mapping a partes.
   - Turnos / Shifts: jornadas, rotaciones.
   - Notificaciones / SAP Notifications: filtrado, mapping a OT.

2. **Endpoint `POST /api/v1/sap/forms/<entity_type>/generate-pdf/`**
   con body `{custom_notes?: string}` que devuelve PDF
   personalizado al tenant.

3. **UI**: en SapIntegrationPage, sección "Formularios de
   coordinación" con botones "Descargar formulario [Entidad]"
   y "Enviar por email".

4. **Cada PDF incluye:**
   - Logo del tenant.
   - Sección "Qué necesitamos saber" — preguntas concretas.
   - Sección "Qué decisiones requerimos" — sí/no o opciones.
   - Sección "Espacio para comentarios".
   - Sección de firma para validación de ambas partes.

#### Tests

- Generar PDF para cada entity type → archivo válido.
- Custom notes inyectadas en el lugar correcto.

### Bloque SAP.5 — Auditoría y observabilidad
**Esfuerzo: 8-12h**

#### Tareas

1. **Audit log completo** de todas las syncs y cambios de
   configuración SAP.

2. **Dashboard SAP** dentro de Settings → Integraciones → SAP:
   - Última sync con resultado.
   - Histórico de runs (últimos 30 días).
   - Errors per entity type.
   - Latency promedio por endpoint.

3. **Alerts**: si último sync fail o si latency > umbral,
   notification a PLATFORM_ADMIN.

#### Mini-commits a lo largo de los 5 bloques

```
feat(sap): SAP.1.1 — httpx + python-odata + cliente base
feat(sap): SAP.1.2 — OAuth2 con refresh + retry strategy
feat(sap): SAP.2.1 — adapter EquipmentBO ↔ Equipment
feat(sap): SAP.2.2 — adapter MaintenanceOrderBO ↔ WorkOrder
... (uno por entity)
feat(sap): SAP.3.1 — sap_run_sync_view real
feat(sap): SAP.3.2 — push direction + retry + DLQ
feat(sap): SAP.3.3 — Celery beat schedule
feat(sap): SAP.4.1-6 — formularios PDF por entity (uno por commit)
feat(sap): SAP.5.1 — dashboard SAP + audit completo
feat(sap): SAP.5.2 — alerts y observabilidad
```

---

## Cierre

### Tests

- Backend: 100+ tests cubriendo client, adapters, orchestration.
- E2E: full sync sobre mock SAP server.
- Tests integration sobre QA real del cliente (subset).

### Smoke `docs/smoke/SMOKE-DEFERRED-SAP.md`

10-12 pruebas con QA real del cliente (no ejecutar contra
producción del cliente):

1. Configurar SapConfiguration con QA del cliente → test
   connection success.
2. Run sync PULL de equipment → N equipos importados.
3. Editar equipment en Sentinel → push a SAP → confirmar en SAP.
4. Conflicto: editar en SAP y Sentinel simultáneamente → resolver
   en UI.
5. Sync nightly programado → corre automáticamente.

### ADRs

- ADR-013 SAP integration architecture
- ADR-014 SAP entity mapping strategy

### Merge a main

Mismo flujo que phases regulares.

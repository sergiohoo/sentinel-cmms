# Sync troubleshooting

Covers the offline sync pipeline (`/api/v1/sync/download/`, upload queue, Dexie
offline cache) and the **delta sync** upgrade added in Etapa E of the
pre-pilot roadmap.

## Cómo funciona el delta sync

- La primera sincronización se hace **full** (sin `?since=`) y el servidor
  devuelve work_orders, equipos (con documentos inline), spare_parts y
  catálogos ISO 14224.
- A partir de la segunda sync, el cliente guarda un cursor
  `db.syncMeta.lastSyncAt = <server_time>` y lo envía como
  `?since=<iso_timestamp>` en la siguiente llamada.
- En modo delta (schema v3), el servidor responde con todo recurso cuyo
  `updated_at > since`: work_orders, equipos referenciados por ellas o
  tocados después del cursor, spare_parts, y catálogos
  failure/cause/remedy. Los binarios pesados NO viajan inline — se piden
  bajo demanda vía `GET /api/v1/sync/documents/`.
- La respuesta incluye `schema_version`. Si cambia respecto al último valor
  guardado, el cliente descarta el cursor y vuelve a pedir el dump completo.
- Los **documentos** de equipos salen por un endpoint dedicado,
  `GET /api/v1/sync/documents/?equipment_ids=<csv>`, para no cargar binarios
  pesados en cada sync incremental.

### Historial de schema_version

- **v2** (Etapa E inicial): cursor `?since` + endpoint separado de documentos.
  Catálogos y spare_parts se mandaban siempre full.
- **v3** (2026-04-21): se añadió columna `updated_at` a `Equipment`,
  `SparePart`, `FailureCode`, `CauseCode`, `RemedyCode`. Ahora el delta
  sync cubre también esas tablas. Clientes con cursor v2 disparan full
  resync automático al detectar el bump.
- **v4** (2026-04-21): hard-deletes se propagan vía `deleted_ids` usando
  la tabla `core.SyncTombstone`. Cuando el admin borra un FailureCode/
  SparePart/Equipment, un signal `post_delete` (wrapped en
  `transaction.on_commit`) escribe un tombstone que el endpoint
  devuelve filtrado por `deleted_at > since + company`. El cliente
  purga esos ids de Dexie antes del merge.

### Hard-deletes y tombstones (v4)

- Borrar un recurso con `DELETE /api/v1/<resource>/<id>/` escribe un
  registro en `core_sync_tombstone(company_id, model_name, object_id,
  deleted_at)`. La escritura se difiere a `transaction.on_commit`, así
  que un rollback de la transacción del delete descarta también el
  tombstone — nunca queda un "borrado fantasma".
- En modo delta, el payload incluye:
  ```json
  "deleted_ids": {
    "work_orders": ["uuid1", "uuid2"],
    "failure_codes": ["uuid3"],
    "equipment": ["uuid4"]
  }
  ```
  El cliente itera por cada grupo y llama `db.<tabla>.delete(id)` antes
  de hacer `put` de los recursos nuevos.
- Modelos cubiertos: `Equipment`, `SparePart`, `FailureCode`, `CauseCode`,
  `RemedyCode`. `WorkOrder` también aparece en el mapping de tombstones
  por si alguna futura iteración empieza a hard-deletearlas (hoy solo
  cambian de estado).
- **Retención**: la tabla crece sin tope por diseño. Los hard-deletes
  son raros en este dominio (el patrón preferido es `is_active=False`),
  así que el volumen real es trivial. Si alguna vez crece de más,
  agregar un management command `prune_sync_tombstones --older-than 90d`.

## Diagnóstico rápido desde DevTools

1. **Chrome/Edge DevTools → Application → IndexedDB → `SentinelOffline` →
   `syncMeta`.** Claves relevantes:
   - `lastSyncAt`: cursor ISO de la última sync exitosa. Si no existe, la
     próxima sync será full.
   - `syncSchemaVersion`: versión del payload aceptada por el cliente.
   - `lastSyncBytes`: tamaño del último payload descargado (bytes).
   - `lastSyncWasDelta`, `lastSyncWasEmpty`: metadatos del último pull.
2. **DevTools → Network → `/sync/download/`**. Si `since` está ausente, es
   full sync. Si devuelve <1 KB con `is_delta: true, work_orders: []`, está
   funcionando correctamente (sin cambios).

## Force full resync

Usar si se sospecha que el cache local quedó desincronizado (p.ej. el
servidor borró en masa o se modificó un catálogo que delta sync no cubre):

```js
// Desde DevTools console:
const db = await (await import('/src/offline/db.ts')).default
await db.syncMeta.delete('lastSyncAt')
await db.syncMeta.delete('syncSchemaVersion')
await db.syncMeta.delete('lastSyncWasDelta')
```

Luego disparar un sync manual desde el botón de la barra superior. También
está disponible programáticamente:

```ts
import { useOfflineStore } from '@/stores/offline'
await useOfflineStore().forceFullResync()
```

## Probar el delta sync con curl

Obtener un JWT de prueba:

```bash
curl -s -X POST http://localhost:8000/api/v1/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"juan.perez","password":"DemoLocal2026!"}' | jq -r .access
```

Full sync:

```bash
curl -s http://localhost:8000/api/v1/sync/download/ \
  -H "Authorization: Bearer $TOKEN" | jq '.schema_version, .is_delta, (.work_orders|length)'
```

Delta sync:

```bash
curl -s 'http://localhost:8000/api/v1/sync/download/?since=2026-04-20T00:00:00Z' \
  -H "Authorization: Bearer $TOKEN" | jq '.is_delta, (.work_orders|length)'
```

Lazy-load de documentos de un equipo:

```bash
curl -s 'http://localhost:8000/api/v1/sync/documents/?equipment_ids=<uuid1>,<uuid2>' \
  -H "Authorization: Bearer $TOKEN" | jq '.documents | length'
```

## Limitaciones conocidas

- El middleware `GZipMiddleware` está activo en Django; verificar en
  Network que la respuesta llega con `Content-Encoding: gzip` (ahorra
  ~70% en payloads JSON).
- Si un modelo NUEVO se suma al payload de `/sync/download/`, recordar
  (1) agregarle `updated_at = DateTimeField(auto_now=True)`, (2)
  registrarlo en `core.sync_tombstones.register_tombstoned_model` desde
  su `AppConfig.ready()` si puede hard-deletearse, (3) añadir su
  `model_name` al mapping `_TOMBSTONE_MODEL_TO_KEY` en
  [sync/views.py](../sync/views.py), y (4) bumpear `SYNC_SCHEMA_VERSION`.

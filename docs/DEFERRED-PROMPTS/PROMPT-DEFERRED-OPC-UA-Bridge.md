# PROMPT-DEFERRED-OPC-UA-Bridge — Sentinel CMMS

> **Para Claude Code.** Bloque DIFERIDO. NO ejecutar como parte
> del plan principal.
>
> **Disparador comercial:** Plant deployment en cliente con SCADA
> que requiere uno de estos protocolos: OPC-UA, Modbus TCP, o
> BACnet. Cada protocolo es un sub-bloque independiente que se
> ejecuta cuando ese cliente específico paga.
>
> **Esfuerzo estimado por protocolo:**
> - OPC-UA: 40-60 horas
> - Modbus TCP: 25-35 horas
> - BACnet: 35-50 horas
>
> **Pre-requisito:** Plan principal completo. Acceso al sitio del
> cliente o a un simulador del protocolo. Contrato firmado que
> cubra el desarrollo.

---

## Contexto

Decisión 16 cerrada: estrategia mixta. El sistema tiene REST
funcional. Cuando un cliente firma con plant deployment que
requiere OPC-UA / Modbus / BACnet, se construye un **bridge
agent** específico para ese cliente como entregable contractual.

Cada bridge es un proceso Python independiente (NO parte del repo
principal de Sentinel) que:
1. Conecta al SCADA / PLC / BMS del cliente con el protocolo
   nativo.
2. Lee tags configurados localmente.
3. POSTea las readings al endpoint REST de Sentinel
   `/api/v1/scada/readings/`.

El bridge se entrega como:
- Repositorio separado por cliente (ej. `sentinel-bridge-client`).
- Imagen Docker para deployment fácil.
- Documentación de instalación.
- Acceso de soporte para debugging.

**Antes de hacer cualquier cosa:**
1. Confirmar protocolo, versión, y vendor del SCADA del cliente.
2. Acceso a credenciales del SCADA en QA/staging del cliente.
3. Clarificar tags a leer (con ayuda del cliente).

Crear repo: `sentinel-bridge-<cliente-slug>` (NO usa la rama del
repo principal).

## Estructura de bridge agent

Independiente del protocolo, todos los bridges comparten esta
estructura:

```
sentinel-bridge-<client>/
├── src/
│   ├── main.py              # Entry point + orchestration
│   ├── config.py            # Lee .env / config.yml
│   ├── protocols/
│   │   ├── opcua.py         # Solo si bridge OPC-UA
│   │   ├── modbus.py        # Solo si bridge Modbus
│   │   └── bacnet.py        # Solo si bridge BACnet
│   ├── sentinel_client.py   # POST a Sentinel REST
│   ├── buffer.py            # SQLite local para offline
│   └── tag_mapper.py        # Mapea tag PLC → MeasurementPoint
├── tests/
├── config.example.yml
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── README.md (documentación)
```

## Funcionalidades comunes a todos los bridges

### F1 — Polling configurable per tag
Cada tag tiene su `polling_seconds` específico. El agente usa
asyncio para no bloquear cuando un tag tarda.

### F2 — Buffer offline (SQLite)
Si Sentinel no responde, el bridge persiste en SQLite local.
Cuando vuelve la conectividad, vacía el buffer en orden FIFO.

### F3 — Reconexión automática
Si el PLC se cae, retry exponencial con backoff. Logging
prominente.

### F4 — Health endpoint local
GET `http://localhost:9090/health` devuelve:
- `status`: ok / degraded / down
- `last_successful_post`
- `tags_active`: count
- `tags_failing`: list
- `buffer_size`: messages pending

### F5 — Configuración por archivo YAML
```yaml
sentinel:
  base_url: https://sentinel.example.com/api/v1
  ingestion_token: SENTINEL_TOKEN_XXX
  retry_max: 5
  buffer_db_path: /var/lib/sentinel-bridge/buffer.db

protocol:
  type: opc_ua  # o modbus, bacnet
  endpoint: opc.tcp://192.168.1.100:4840
  security_mode: SignAndEncrypt
  username: bridge_user
  password: ${BRIDGE_PASSWORD}

tags:
  - sentinel_tag: BMB-COY-101.MOTOR.TEMP
    protocol_tag: ns=2;s=Motor101.Temperature
    polling_seconds: 5
    measurement_point_id: <UUID>
  - ...
```

### F6 — Logging estructurado JSON
Stdout en formato JSON para integración con sistemas de log
agregation del cliente.

---

## Sub-bloque OPC-UA

### Esfuerzo: 40-60 horas

#### Tareas

1. **Dependencia `asyncua`** (cliente OPC-UA Python).

2. **`protocols/opcua.py`:**
   - Conexión con security policies y certificados.
   - Subscribe a tags configurados.
   - Callback async cada vez que un tag cambia.
   - Mapping de OPC-UA quality → severity.

3. **Manejo de OPC-UA específico:**
   - Browse helper para descubrir tags disponibles.
   - Manejo de NodeId formats (ns=X;s=Y, ns=X;i=Z, etc.).
   - Manejo de DataValue con StatusCode.

4. **Tests con simulador**: usar `opcua-asyncio` con servidor
   embebido para tests E2E del bridge.

#### Mini-commits (en repo separado)

```
feat(opcua): conexión segura + subscribe básico
feat(opcua): callback async + buffer offline
feat(opcua): tag mapping + envío a Sentinel
feat(opcua): browse helper + diagnóstico
feat(opcua): tests con servidor simulado
```

---

## Sub-bloque Modbus TCP

### Esfuerzo: 25-35 horas

#### Tareas

1. **Dependencia `pymodbus`** (cliente Modbus Python).

2. **`protocols/modbus.py`:**
   - Conexión TCP a IP + puerto del PLC.
   - Polling de registers (holding, input, coil) según
     configuración.
   - Conversión byte order (big-endian / little-endian /
     mixed).
   - Soporte para data types: int16, uint16, int32, uint32,
     float32, etc.

3. **Configuración específica de Modbus:**
   - slave_id por device.
   - register_type: holding / input / coil / discrete.
   - data_type: int16, uint16, int32, float32, etc.
   - byte_order: big_endian / little_endian.
   - word_order: para 32-bit values.

4. **Tests con simulador**: `pymodbus.server.ServerAsync`.

#### Mini-commits

```
feat(modbus): conexión TCP + read holding registers
feat(modbus): conversión data types + byte order
feat(modbus): polling per slave + buffer offline
feat(modbus): envío a Sentinel
feat(modbus): tests con servidor simulado
```

---

## Sub-bloque BACnet

### Esfuerzo: 35-50 horas

#### Tareas

1. **Dependencia `BAC0`** (BACnet Python).

2. **`protocols/bacnet.py`:**
   - Conexión a red BACnet (IP, MS/TP).
   - Discovery de devices.
   - ReadProperty / ReadPropertyMultiple para tags.
   - Subscribe via COV (Change Of Value) para tags que cambien
     poco.

3. **Configuración específica de BACnet:**
   - device_id del controller.
   - object_type: AnalogInput, AnalogValue, BinaryInput, etc.
   - object_instance: número.
   - property_id: PresentValue (default).

4. **Específico para Demo Sur** (si es cliente disparador):
   - Compatibilidad con Schneider EcoStruxure.
   - Compatibilidad con Siemens Desigo.
   - Tags típicos: temperatura sala, presión chiller, status
     ascensor, alarmas BMS.

5. **Tests con simulador**: BAC0 server simulator.

#### Mini-commits

```
feat(bacnet): conexión + device discovery
feat(bacnet): ReadProperty básico
feat(bacnet): subscribe COV para tags estáticos
feat(bacnet): polling configurable + buffer
feat(bacnet): envío a Sentinel
feat(bacnet): tests con simulador
```

---

## Cierre por cliente

Por cada bridge entregado a cliente real:

### Tests
- Unit tests del protocolo específico.
- Integration tests con simulator.
- E2E test con QA real del cliente (1-2 días en planta).

### Smoke en planta
1. Bridge instalado en máquina del cliente.
2. Configuración cargada con tags reales.
3. Verificación visual: lecturas llegan a Sentinel cada N segundos.
4. Forzar caída del bridge → buffer SQLite captura → al
   recuperar, datos sincronizan.
5. Forzar caída de Sentinel → bridge sigue leyendo del PLC y
   bufferea → al recuperar, vacía buffer.
6. Health endpoint responde correctamente.
7. Logs visibles en sistema de aggregation del cliente.

### Documentación de entrega
- `README.md` con instalación paso a paso.
- `OPERATIONS.md` con runbook (qué hacer si X, qué hacer si Y).
- `TROUBLESHOOTING.md` con problemas comunes.

### ADRs

- ADR-018 Bridge architecture (mismo ADR cubre todos los
  protocolos).
- ADR-019 Buffer strategy + idempotency con Sentinel.

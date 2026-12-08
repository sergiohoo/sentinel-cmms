---
title: "Sentinel CMMS — Manual de usuario · Rol Técnico"
subtitle: "Ejecución de OTs en terreno, offline y sincronización"
date: 2026-04-21
---

![Logo Sentinel CMMS](./manual-imagenes/T-000-logo.png)

> **Versión basada en commit `8efff1e` — 2026-04-22**
> Este manual describe la instancia de demostración poblada con
> `python manage.py seed_chancado_demo --reset`. Está pensado para que lo
> leas desde el celular — las capturas son de la vista móvil (ancho
> 390 px).

---

## Tabla de contenidos

1. Introducción
2. Primeros pasos
3. Sincronización offline
4. Abrir una OT asignada
5. Ejecutar el checklist paso a paso
6. Registrar lectura de medidor
7. Registrar lectura predictiva
8. Cerrar una OT correctiva con clasificación ISO 14224
9. Cerrar una OT preventiva
10. Alertas SCADA en el equipo
11. Histórico navegable
12. Glosario
13. Referencias cruzadas

---

## 1. Introducción

Sentinel CMMS es la plataforma donde vas a ejecutar tu trabajo en
terreno: órdenes de trabajo, checklists, fotos, mediciones y lecturas
predictivas. Está pensada para el celular y para trabajar sin señal:
cuando el nivel -120 de la planta no tiene 4G, tú sigues trabajando
normal y la información se sincroniza cuando vuelves arriba.

Este manual asume que usas el usuario de demostración
`juan.perez` / `DemoLocal2026!` (rol `TECHNICIAN`). No cubre tareas de
planificación (OTs nuevas, turnos, cuadrillas, inventario, reportes);
esas son del superintendente.

**Lo que NO puedes hacer como técnico** (por diseño; evita confusiones
en terreno):

- Crear una OT desde cero — la genera el planner / supervisor.
- Editar datos de un equipo.
- Cerrar una OT ejecutada por ti (el cierre final lo aprueba tu
  supervisor / superintendente).
- Ver inventario, paradas o reportes.

**Lo que sí puedes hacer**: ejecutar checklists, subir fotos, registrar
mediciones, ejecutar lubricación y predictivo, y reportar hallazgos.

---

## 2. Primeros pasos

### 2.1 Ingresar al sistema

**Objetivo:** autenticarte y llegar a tu panel de tareas del día.

1. Abre la URL de la instancia en tu celular.
2. Escribe tu usuario (`juan.perez` en la demo).
3. Escribe tu contraseña (`DemoLocal2026!` en la demo).
4. Toca **Ingresar**.

![T-01 · Login del técnico (mobile)](./manual-imagenes/T-01-login.png)

### 2.2 Tu panel de control del día

El dashboard del técnico es directo: dos tarjetas de resumen arriba y
tu lista de tareas abajo.

- **Tareas pendientes**: las OTs que tienes asignadas y aún no has
  completado.
- **Completadas hoy**: OTs que completaste durante el turno.
- **Mis Tareas de Hoy**: tarjetas con una OT cada una (prioridad,
  estado, equipo, EPP requerido, progreso del checklist).
- **Esta Semana**: las tareas próximas (los 7 días siguientes) para que
  puedas preparar herramientas y EPP con anticipación.

![T-02 · Panel de control del técnico](./manual-imagenes/T-02-dashboard-tecnico.png)

> **Tip:** cada tarjeta muestra un chip con el EPP requerido (casco,
> guantes, arnés, etc.). Revísalo antes de bajar a la planta.

---

## 3. Sincronización offline

Ésta es la sección más importante del manual. Confía en el sistema
cuando perdiste señal — pero entiende qué te está diciendo el
indicador.

### 3.1 El indicador de sincronización (barra superior)

El ícono de nube en la barra superior resume el estado de tu teléfono.
Tiene cuatro variantes:

| Ícono | Estado | Qué significa |
|-------|--------|---------------|
| ☁️ verde (`cloud_done`) | **En línea** | Conectado y sincronizado. |
| ⚠️ amarillo (`warning`) | **Atención** | Hay cambios pendientes o señal intermitente. |
| 🔄 rojo (`sync_problem`) | **Degradado** | Hay conflictos o errores que requieren tu acción. |
| ☁️ gris (`cloud_off`) | **Sin conexión** | Estás offline; sigue trabajando, se sincroniza después. |

Si hay cambios pendientes, el ícono lleva un **badge naranja con el
número** de cambios esperando sincronización.

Al tocar el ícono aparece un tooltip con:

- **Salud de sincronización**: el estado.
- **Última sincronización**: timestamp del último pull exitoso.
- **Descargado**: tamaño del último payload (por ejemplo
  `12.5 KB · incremental`) o `Sin cambios · hace 2 min` cuando el
  delta sync no trajo nada nuevo.
- **Cambios pendientes / Conflictos / Fallidos**: contadores por tipo
  de incidencia.
- **Actividad reciente**: últimos eventos de sync con hora.

![T-03 · Indicador de sincronización (estados)](./manual-imagenes/T-03-sync-indicator-estados.png)

### 3.2 Forzar una sincronización manual

Cuando vuelves de una zona sin señal y quieres asegurarte de que todo
se subió antes de cerrar la app:

1. Toca el ícono de nube.
2. En el menú toca **Sincronizar ahora**.
3. Verás el evento "Sincronización finalizada" en la actividad reciente
   con el resumen (`X enviados · Y fallidos`).

![T-04 · Sincronización manual forzada](./manual-imagenes/T-04-sync-manual.png)

### 3.3 Pantalla de configuración — registro detallado

Para un diagnóstico más completo, entra a **Configuración** desde el
sidebar. Ahí encuentras la sección **Datos Offline y Sincronización**
con:

- Tarjetas de **Salud de sincronización**, **Último intento**,
  **Estado de incidencias**, **Último evento**.
- Botones **Sincronizar ahora** y **Borrar datos offline**.
- Sección **Actividad reciente de sincronización** con los últimos
  eventos:
  - "Cambio guardado para sincronizar"
  - "Cambio sincronizado"
  - "Error al sincronizar cambio"
  - "Conflicto detectado"
  - "Snapshot offline actualizado"
  - "Sincronización finalizada"
  - "Conflicto resuelto"

![T-05 · Configuración — historial de sync](./manual-imagenes/T-05-settings-sync-log.png)

### 3.4 Force full resync (último recurso)

Si sospechas que tu cache local quedó desincronizado respecto al
servidor (por ejemplo, porque tu supervisor borró OTs antiguas y las
ves "fantasma" en tu app), puedes borrar los datos offline y forzar una
descarga completa:

1. En **Configuración → Datos Offline y Sincronización**, toca
   **Borrar datos offline**.
2. Confirma en el diálogo: *"Se borrarán todos los datos offline
   almacenados. ¿Continuar?"*.
3. Toca **Sincronizar ahora**. El sistema hace un **full resync**
   (descarga completa) y reconstruye tu cache local.

![T-06 · Borrar datos offline y re-sincronizar](./manual-imagenes/T-06-force-full-resync.png)

> **Alternativa técnica** (sólo si lo anterior no resuelve y estás con
> soporte): desde DevTools del navegador se puede limpiar `lastSyncAt`
> programáticamente. Ver
> [docs/sync-troubleshoot.md](./sync-troubleshoot.md) — no es un paso
> estándar del manual del técnico.

### 3.5 Resolver un conflicto de sincronización

Un conflicto ocurre cuando tú modificaste una OT offline **y** otra
persona (el supervisor, por ejemplo) modificó la misma OT en paralelo.
El sistema no puede decidir cuál versión conservar por sí solo.

1. En **Configuración → Estado de incidencias**, busca el item con
   badge naranja marcado como **Conflicto**.
2. Lee la descripción para entender qué cambió (por ejemplo "Estado de
   OT #1234").
3. Decide:
   - **Conservar cambio local**: tu modificación sobrescribe la del
     servidor.
   - **Usar dato del servidor**: descartas tu cambio y adoptas la
     versión del servidor.
4. El sistema registra el evento **Conflicto resuelto** en la
   actividad reciente.

![T-07 · Diálogo de conflicto de sync](./manual-imagenes/T-07-conflicto-dialogo.png)

> **Regla práctica**: si tu supervisor cerró la OT mientras tú seguías
> en terreno sin señal, normalmente quieres **Usar dato del servidor**.
> Si tú registraste mediciones y fotos importantes offline, y el
> servidor sólo cambió metadatos, quieres **Conservar cambio local**.

---

## 4. Abrir una OT asignada

### 4.1 Tocar una tarjeta de "Mis Tareas de Hoy"

En el dashboard, toca la tarjeta de la OT que vas a ejecutar. El sistema
te lleva al detalle.

![T-08 · Abrir OT desde mis tareas](./manual-imagenes/T-08-mis-tareas-tap.png)

### 4.2 Detalle de la OT — pestaña Detalles

La pestaña **Detalles** tiene todo lo que necesitas para entender el
trabajo antes de empezar:

- **Equipo**: código, nombre, marca, modelo.
- **Ventana de ejecución**: inicio, fecha ideal, deadline.
- **Métricas**: horas estimadas, horas reales (si ya iniciaste),
  downtime.
- **Análisis de falla** (si es correctiva): código de falla, causa y
  remedio sugerido según ISO 14224. Te dice qué buscar.
- **Seguridad**: chips con el EPP requerido y los permisos (trabajo en
  caliente, espacio confinado, trabajo en altura, LOTO).

![T-09 · Detalle de OT con sección de seguridad](./manual-imagenes/T-09-wo-detalle-seguridad.png)

> **Importante:** antes de tocar el equipo, verifica que tienes
> **todos** los EPP listados y los permisos vigentes. La sección de
> seguridad no es decorativa.

### 4.3 Detalle de la OT — pestaña Checklist

La pestaña **Checklist** muestra la pauta de trabajo en modo solo
lectura con el progreso de cada paso (completado / pendiente / actual).
Es útil para revisar antes de empezar.

![T-10 · Pestaña Checklist](./manual-imagenes/T-10-wo-checklist-tab.png)

---

## 5. Ejecutar el checklist paso a paso

### 5.1 Iniciar la OT

1. En el detalle de la OT, toca **Iniciar**.
2. El estado cambia a **En Progreso** y el sistema empieza a contar el
   tiempo (lo ves en la cabecera como "Tiempo en ejecución: X min").

![T-11 · Iniciar la OT](./manual-imagenes/T-11-wo-iniciar.png)

### 5.2 Navegación por pasos

Al entrar al modo ejecución ves:

- **Barra de progreso** con "X/Y pasos".
- **Botones numerados** para cada paso, agrupados por secciones si el
  procedimiento las define. Colores:
  - Verde: paso completado.
  - Azul: paso actual.
  - Gris oscuro: paso disponible, aún no tocado.
  - Gris claro: paso bloqueado (depende de uno previo). El tooltip dice
    *"Paso previo pendiente de completar"*.
- **Tarjeta del paso actual** con el tipo de paso (CHECK, MEASUREMENT,
  TEXT, SELECTION, PHOTO, TORQUE) y su interfaz específica.

![T-12 · Navegación de pasos del checklist](./manual-imagenes/T-12-execute-navegacion-pasos.png)

### 5.3 Paso tipo Verificación (CHECK)

Dos botones grandes: **OK** (verde) y **NO** (rojo). Toca el que
corresponda.

![T-13 · Paso tipo CHECK](./manual-imagenes/T-13-step-check.png)

### 5.4 Paso tipo Medición (MEASUREMENT / TORQUE)

1. Ingresa el valor numérico en el campo grande al centro.
2. El sistema muestra al instante si estás dentro de rango:
   - Ícono verde **check_circle** + barra verde → dentro de
     especificación.
   - Ícono rojo **error** + barra roja → fuera de especificación.
3. Arriba del campo ves el **Rango aceptable: X — Y** con la unidad.

![T-14 · Paso tipo MEASUREMENT con validación](./manual-imagenes/T-14-step-measurement-rango.png)

### 5.5 Paso tipo Texto (TEXT)

Área de texto libre etiquetada **Observaciones**. Escribe notas,
hallazgos cualitativos o contexto que no cabe en un valor numérico.

![T-15 · Paso tipo TEXT](./manual-imagenes/T-15-step-text.png)

### 5.6 Paso tipo Foto (PHOTO)

1. Toca el botón grande **Tomar Foto**. Se abre la cámara trasera del
   celular.
2. Toma la foto.
3. El sistema la comprime automáticamente (1600×1600 px, calidad 75%)
   y la adjunta al paso.
4. Ves la confirmación **Foto capturada** con un tick verde.

![T-16 · Paso tipo PHOTO](./manual-imagenes/T-16-step-photo.png)

### 5.7 Medición fuera de especificación — generar hallazgo

Algunos pasos están marcados como "Puede generar OT". Si tu resultado
indica un problema (medición fuera de rango o NO en una verificación),
aparece el diálogo **Hallazgo Detectado**:

> *Se detectó una condición que requiere atención: "{título del
> paso}". ¿Desea generar una orden de trabajo correctiva?*

Toca **Generar OT** para crear una OT correctiva vinculada al equipo y
al hallazgo. Si prefieres documentarlo sin crear OT, toca **Cancelar**.

![T-17 · Hallazgo — generar OT correctiva](./manual-imagenes/T-17-hallazgo-generar-ot.png)

### 5.8 Enviar checklist completo

Cuando todos los pasos obligatorios están en verde, se habilita el
botón grande **Enviar Checklist Completo** al final de la pantalla.

1. Toca **Enviar Checklist Completo**.
2. Verás el mensaje "Enviando checklist..." y después "Checklist
   enviado correctamente".

![T-18 · Enviar checklist completo](./manual-imagenes/T-18-checklist-enviar.png)

> **Importante:** si el botón está deshabilitado, revisa la barra de
> progreso — probablemente queda un paso obligatorio pendiente.

---

## 6. Registrar lectura de medidor

**Objetivo:** consultar la última lectura registrada de un horómetro /
contador de un equipo, y registrar una nueva cuando el procedimiento lo
exija.

### 6.1 Consultar la última lectura

1. Desde el detalle de la OT, toca el código del equipo para ir a su
   ficha.
2. Cambia a la pestaña **Medidores**.
3. Verás una fila por cada medidor definido (horómetro, cuentavueltas,
   consumo de lubricante, etc.) con:
   - Nombre del medidor.
   - Caption **Última lectura: DD Mmm**.
   - Valor actual en grande (ej. `12 480 h`).

![T-19 · Pestaña Medidores del equipo](./manual-imagenes/T-19-medidor-abrir.png)

### 6.2 Registrar una nueva lectura

La lectura nueva se registra como parte del checklist: un paso tipo
**MEASUREMENT** del procedimiento te pide el valor del horómetro al
momento de la intervención. Se guarda junto con la OT y actualiza la
lectura del equipo al cerrar.

![T-20 · Registrar lectura desde la OT](./manual-imagenes/T-20-medidor-registrar.png)

> **Nota:** si tu instancia expone un acceso directo "Registrar
> lectura" desde la pestaña **Medidores**, úsalo cuando no tengas OT
> activa. En la demo, el flujo estándar es vía la OT.

---

## 7. Registrar lectura predictiva

**Objetivo:** ejecutar una ruta predictiva — entrar a la ruta asignada,
recorrer sus puntos y registrar las lecturas.

### 7.1 Abrir una ruta predictiva

1. En el sidebar, toca **Predictivo**.
2. En la pestaña de rutas selecciona la que te corresponde (en la demo,
   `RD-01 — Predictivo Chancador`).
3. Verás el encabezado con la técnica (vibración / termografía /
   aceite / ultrasonido), división, número de puntos y tiempo
   estimado.

![T-21 · Abrir ruta predictiva](./manual-imagenes/T-21-ruta-predictiva-abrir.png)

### 7.2 Lectura normal

Cada tarjeta de punto muestra:

- Código y nombre del punto (ej. `VB-01 — Vibración eje motor`).
- Código del equipo, parámetro y unidad.
- **Rangos de alarma**:
  - `NORMAL: X–Y`
  - `ADVERTENCIA: X`
  - `CRÍTICO: X`
- Última lectura con badge de condición (NORMAL / WATCH / WARNING /
  ALERT / CRITICAL).

Ingresa el valor medido y guarda. Si cae en NORMAL, el badge queda
verde.

![T-22 · Lectura predictiva normal](./manual-imagenes/T-22-predictiva-lectura-normal.png)

### 7.3 Punto con `alarm_type=RANGE`

En puntos configurados como **RANGE** (por ejemplo temperatura de
aceite reductor, banda 40–60 °C), los rangos se muestran con ambos
lados:

- `CRÍTICO: ≤X / ≥Y`
- `ADVERTENCIA: ≤X / ≥Y`
- `NORMAL: X–Y`

Esto significa que el peligro es tanto por abajo como por arriba.

![T-23 · Lectura predictiva RANGE](./manual-imagenes/T-23-predictiva-range.png)

### 7.4 Lectura fuera de banda (warning / critical)

Cuando el valor ingresado sale de la banda NORMAL, el badge de
condición cambia de color:

- **ADVERTENCIA**: naranja — monitorear, notificar al superintendente.
- **CRÍTICO**: rojo — acción inmediata, genera alerta automática en el
  dashboard del superintendente.

Igual que en el checklist (§5.7), si el punto está configurado para
generar OT al cruzar umbral, aparece el diálogo de hallazgo.

![T-24 · Lectura predictiva fuera de banda](./manual-imagenes/T-24-predictiva-fuera-banda.png)

---

## 8. Cerrar una OT correctiva con clasificación ISO 14224

> **Disponibilidad:** esta validación aplica si tu instancia tiene
> cargada la taxonomía ISO 14224 (Etapa A del upgrade). Es obligatoria
> para OTs correctivas.

**Objetivo:** al completar una OT correctiva, clasificar la falla con
los tres códigos obligatorios: Falla, Causa, Remedio.

### 8.1 Completar el checklist y tocar "Completar"

1. Con el checklist 100% enviado (§5.8), vuelve al detalle de la OT.
2. Toca el botón **Completar**.

![T-25 · Botón Completar en OT correctiva](./manual-imagenes/T-25-wo-completar-btn.png)

### 8.2 Diálogo de clasificación

Se abre el diálogo **Completar orden** con tres selectores:

- **Código de falla** (Failure Code) — qué pasó.
- **Código de causa** (Cause Code) — por qué pasó.
- **Código de remedio** (Remedy Code) — qué hiciste para resolverlo.

Elige la opción correcta en cada uno y toca **Completar**.

![T-26 · Diálogo de clasificación](./manual-imagenes/T-26-dialogo-clasificar.png)

### 8.3 Intento de cerrar sin clasificar

Si intentas completar sin llenar los tres códigos, el backend rechaza
la operación con un error 400 y un mensaje claro. La validación es
**server-side** — no hay forma de saltarla desde la app.

![T-27 · Cierre bloqueado por clasificación faltante](./manual-imagenes/T-27-cierre-bloqueado.png)

> **Por qué importa**: el Pareto de modos de falla del superintendente
> se construye con estos tres códigos. Si nadie clasifica, el análisis
> mensual queda vacío. Tómate los 30 segundos extra.

### 8.4 OT cerrada

La OT pasa a estado **Completada** y queda con el timestamp de cierre.
El timeline registra tu acción con nombre y hora.

![T-28 · OT correctiva cerrada](./manual-imagenes/T-28-wo-cerrada-correctiva.png)

---

## 9. Cerrar una OT preventiva

Las OTs **preventivas** (tipo `PM_TIME`, `PM_USAGE`, `PM_CONDITION`) no
requieren clasificación ISO 14224. El cierre es directo:

1. Envía el checklist completo (§5.8).
2. Toca **Completar**.
3. La OT pasa a **Completada** sin diálogo intermedio.

![T-29 · OT preventiva cerrada directamente](./manual-imagenes/T-29-wo-cerrada-preventiva.png)

> **Nota:** si durante un preventivo detectas una falla, usa el
> hallazgo del paso (§5.7) para generar una OT correctiva; no fuerces
> la clasificación sobre la OT preventiva original.

---

## 10. Alertas SCADA en el equipo

> **Disponibilidad:** esta sección aplica si tu instancia tiene la
> ingesta SCADA configurada (Etapa C del upgrade). Si no la tiene, la
> pestaña puede aparecer vacía y no verás el banner rojo.

### 10.1 Banner rojo de alerta activa

Cuando abres la ficha de un equipo que tiene una alerta SCADA activa
(lectura cruzando el umbral `alarm_value` o `trip_value`), aparece un
**banner rojo** flotante arriba con el resumen de la alerta (tag,
severidad, timestamp).

![T-30 · Banner de alerta SCADA en equipo](./manual-imagenes/T-30-scada-banner-alerta.png)

### 10.2 Pestaña SCADA — últimas lecturas

La pestaña **SCADA** del equipo muestra:

- Tabla de **últimas 20 lecturas** con timestamp, tag, valor y **badge
  de severidad** (NORMAL / WARNING / ALERT / CRITICAL).
- Auto-refresh cada 10 s cuando la pestaña está visible (no necesitas
  recargar manualmente).

Si vas a trabajar en un equipo que tiene alertas SCADA recientes,
revisa esta pestaña antes de empezar — te adelanta el problema que vas
a encontrar.

![T-31 · Pestaña SCADA del equipo (técnico)](./manual-imagenes/T-31-scada-lecturas-tecnico.png)

---

## 11. Histórico navegable

**Objetivo:** consultar qué pasó con una OT y con el equipo antes de
intervenir.

### 11.1 Timeline de la OT

En el detalle de la OT, toca la pestaña **Timeline**. Verás la
secuencia cronológica de cambios de estado: quién inició, quién pausó
y por qué, quién completó. Cada entrada trae timestamp exacto y, si
aplica, el motivo (por ejemplo "Esperando repuesto").

![T-32 · Timeline de la OT](./manual-imagenes/T-32-timeline-ot.png)

### 11.2 Historial de OTs del equipo

Desde la ficha del equipo, cambia a la pestaña **Historial OTs**. Es
la lista de todas las OTs pasadas de ese equipo con estado, fechas y
técnico responsable. Útil para saber si el mismo problema ya se
resolvió antes y qué remedio se aplicó.

![T-33 · Historial de OTs del equipo](./manual-imagenes/T-33-equipment-historial-ot.png)

---

## 12. Glosario

| Término | Significado |
|---------|-------------|
| **EPP** | Equipo de Protección Personal (casco, guantes, arnés, respirador, lentes, botas, tapones, overol). |
| **LOTO** | Lockout / Tagout — bloqueo y etiquetado de energía. Permiso de seguridad crítico en minería. |
| **PM / CM** | Preventivo / Correctivo (tipos de mantenimiento). |
| **OT** | Orden de trabajo. |
| **Hallazgo** | Desviación detectada durante un paso del checklist que puede generar una OT correctiva nueva. |
| **Snapshot offline** | Copia local de tus datos que te permite trabajar sin señal. |
| **Cola de sincronización** | Lista de cambios que hiciste offline y esperan subir al servidor. |
| **Full resync** | Descarga completa del snapshot offline (lo que pasa tras "Borrar datos offline" + "Sincronizar ahora"). |
| **Delta sync** | Sincronización incremental: sólo se descargan los cambios desde la última sync exitosa. Más rápido y usa menos datos móviles. |
| **alarm_type UPPER** | Umbral que dispara al **subir** el valor medido (ej. vibración). |
| **alarm_type LOWER** | Umbral que dispara al **bajar** el valor medido (ej. presión de aceite). |
| **alarm_type RANGE** | Umbral con banda: dispara tanto al subir demasiado como al bajar demasiado. |
| **MTBF / MTTR** | Indicadores de planta (ver manual del superintendente) que se calculan automáticamente con tus timestamps de iniciar / completar. |

---

## 13. Referencias cruzadas

- **Troubleshooting avanzado de sincronización**: si estos pasos no
  resuelven un problema de sync y estás trabajando con soporte técnico,
  revisa [docs/sync-troubleshoot.md](./sync-troubleshoot.md). Cubre
  DevTools, curl manual y force full resync programático.
- **Manual del superintendente**:
  [docs/MANUAL-USUARIO-SUPERINTENDENTE.md](./MANUAL-USUARIO-SUPERINTENDENTE.md).
  Te sirve para entender qué ve tu supervisor y superintendente cuando
  tus OTs llegan a sus dashboards.

---

*Fin del manual. Si detectas que un paso ya no coincide con tu app,
revisa la leyenda de versión al inicio y pide a tu administrador que
te confirme en qué versión está tu instancia.*

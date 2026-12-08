---
title: "Sentinel CMMS — Manual de usuario · Rol Superintendente"
subtitle: "Planificación, KPIs, personal y auditoría"
date: 2026-04-21
---

![Logo Sentinel CMMS](./manual-imagenes/S-000-logo.png)

> **Versión basada en commit `8efff1e` — 2026-04-22**
> Este manual describe la instancia de demostración poblada con
> `python manage.py seed_chancado_demo --reset`. Si tu instancia tiene otra
> industria o módulos distintos, algunos pasos pueden variar — las
> diferencias relevantes se indican en cada sección.

---

## Tabla de contenidos

1. Introducción
2. Primeros pasos
3. Lectura de KPIs del panel de control
4. Pareto de modos de falla
5. Gestión de turnos
6. Asignación de cuadrillas
7. Creación de OT y asignación de cuadrilla
8. Umbrales predictivos
9. Inventario — mínimos, máximos y punto de reorden
10. Planificación de una parada mayor
11. Aprobaciones del superintendente
12. Auditoría
13. (Opcional) Tareas del supervisor
14. Glosario
15. Referencias cruzadas

---

## 1. Introducción

Sentinel CMMS es una plataforma de gestión de mantenimiento pensada para
plantas industriales. Este manual está dirigido a quien cumple el rol
**Superintendente de mantenimiento** (usuario de demostración
`carlos.munoz` / `DemoLocal2026!`): la persona que planifica el trabajo,
revisa KPIs, gestiona turnos y cuadrillas, audita el comportamiento del
sistema y aprueba el cierre de las órdenes. No cubre la operación en
terreno — para eso hay un manual separado del técnico.

Cada sección está organizada por flujo (login, dashboard, Pareto, turnos,
etc.). Los pasos están numerados; las capturas aparecen después del paso
correspondiente. Si un flujo depende de una feature que podría no estar
habilitada en tu instancia (por ejemplo el módulo SCADA o el reporte
Pareto), lo indicamos al inicio de la sección.

---

## 2. Primeros pasos

### 2.1 Ingresar al sistema

**Objetivo:** autenticarte como superintendente y llegar a tu panel de
control.

1. Abre la URL de la instancia (`https://<tu-dominio>` o
   `http://localhost:9000` si estás local).
2. En el formulario de acceso, escribe tu usuario (`carlos.munoz` en la
   demo).
3. Escribe tu contraseña (`DemoLocal2026!` en la demo).
4. Haz click en **Ingresar**.

![S-01 · Pantalla de login](./manual-imagenes/S-01-login.png)

> **Tip:** si olvidaste tu contraseña, pídele al administrador de la
> plataforma que te genere una nueva. El superintendente no puede cambiar
> contraseñas de otros usuarios con rol superior al suyo.

### 2.2 Tu panel de control

Al entrar, el sistema te deja directamente en **Panel de Control**. Esta
es tu pantalla de inicio como superintendente: resume en una sola vista
el estado de la planta, las OTs críticas, las paradas próximas y los
indicadores que tienes que reportar.

![S-02 · Panel de control del superintendente](./manual-imagenes/S-02-landing-dashboard.png)

---

## 3. Lectura de KPIs del panel de control

**Objetivo:** entender qué significa cada tarjeta y gráfico del dashboard
y qué acción te corresponde cuando un indicador está en rojo.

### 3.1 KPIs de planta (sólo perfil minería)

En instancias con perfil de industria **minería de chancado** aparecen
cuatro tarjetas grandes al tope del dashboard:

- **MTBF**: tiempo medio entre fallas, en horas. Más alto es mejor.
- **MTTR**: tiempo medio de reparación, en horas. Más bajo es mejor
  (meta típica < 4 h).
- **Mantenimiento no programado (%)**: porcentaje de horas-hombre
  gastadas en correctivo respecto al total. Meta típica < 15%.
- **Equipos gestionados**: total de equipos registrados, desglosado por
  tipo de chancado (primario / secundario / terciario).

![S-03 · KPIs de planta](./manual-imagenes/S-03-kpis-planta.png)

> **Nota:** si tu instancia no está configurada con perfil minero, estas
> cuatro tarjetas no aparecen y el dashboard muestra directamente los
> KPIs operacionales de la sección 3.2.

### 3.2 KPIs operacionales

Debajo aparece una fila con las tarjetas del día a día:

- **Disponibilidad**: porcentaje dial (verde ≥ 80%, amarillo 60–79%, rojo
  < 60%).
- **Cumplimiento PM**: porcentaje de OTs preventivas completadas a
  tiempo.
- **Correctivos totales (%)**: proporción de OTs correctivas sobre el
  total. Menor es mejor.
- **Backlog (hrs)**: horas acumuladas de trabajo pendiente.
- **Órdenes vencidas**: conteo de OTs con fecha límite pasada sin
  completar.
- **Stock bajo**: repuestos con existencias por debajo del mínimo.

![S-04 · KPIs operacionales](./manual-imagenes/S-04-kpis-operacionales.png)

### 3.3 Próximas paradas

Lista las paradas programadas con cuenta regresiva. Si una parada está a
menos de 30 días, aparece resaltada en naranja: es el aviso de que los
repuestos, contratistas y permisos deben estar confirmados.

![S-05 · Próximas paradas](./manual-imagenes/S-05-proximas-paradas.png)

### 3.4 Tendencia de cumplimiento (12 meses)

Gráfico de línea con la evolución mensual del cumplimiento PM. La
pregunta que resuelve: ¿tu plan preventivo está mejorando o
deteriorándose?

![S-06 · Tendencia de cumplimiento PM](./manual-imagenes/S-06-tendencia-pm-12m.png)

### 3.5 Distribución de OTs

Donut que muestra la proporción preventivo / correctivo del período. Un
donut mayoritariamente verde es signo de una planta sana.

![S-07 · Distribución de OTs](./manual-imagenes/S-07-donut-distribucion-ot.png)

### 3.6 Semáforo de divisiones

Tabla semáforo con una fila por división: cantidad de equipos, backlog,
OTs vencidas, cumplimiento PM y disponibilidad. Útil cuando gestionas
varias faenas; en la demo hay una sola (Faena Demo Norte).

![S-08 · Semáforo de divisiones](./manual-imagenes/S-08-semaforo-divisiones.png)

### 3.7 Top 10 equipos con fallas

Ranking de los equipos con más OTs correctivas. Suele revelar el
"top 3" que genera el grueso de la carga correctiva.

![S-09 · Top 10 equipos con fallas](./manual-imagenes/S-09-top-equipos-fallas.png)

### 3.8 Órdenes críticas y vencidas

Lista priorizada de las OTs que requieren tu atención hoy. Haz click en
cualquier fila para ir al detalle de la OT.

![S-10 · OTs críticas y vencidas](./manual-imagenes/S-10-ots-criticas-vencidas.png)

> **Tip:** revisa este panel como primer paso de cada mañana. Si ves más
> de 2–3 OTs vencidas nuevas respecto al día anterior, hay un problema
> de capacidad o priorización que tienes que tratar con el planner.

---

## 4. Pareto de modos de falla

> **Disponibilidad:** esta sección aplica si tu instancia tiene cargada
> la taxonomía ISO 14224 y existen OTs correctivas cerradas con
> clasificación (módulo introducido en la Etapa B del upgrade).

**Objetivo:** identificar los modos de falla más frecuentes del período
y bajar al detalle por equipo para priorizar inversiones en rediseño o
repuestos.

### 4.1 Abrir el reporte desde el dashboard

1. En el dashboard, busca la tarjeta **Modos de falla Pareto**.
2. Haz click en **Abrir reporte**.

![S-11 · Acceso al reporte Pareto](./manual-imagenes/S-11-pareto-acceso.png)

### 4.2 Vista por defecto (30 días)

La página abre filtrada en los últimos 30 días. En la parte superior
aparecen tres tarjetas resumen (OTs correctivas totales, clasificadas,
sin clasificar). Debajo está el gráfico Pareto con el top de modos de
falla ordenados por frecuencia.

![S-12 · Pareto 30 días](./manual-imagenes/S-12-pareto-30d.png)

### 4.3 Cambiar periodo a 90 días

1. En la barra de filtros, haz click en el selector **Período**.
2. Elige **90 días**.
3. El gráfico, la tabla principal y el donut se recalculan
   automáticamente.

![S-13 · Pareto 90 días](./manual-imagenes/S-13-pareto-90d.png)

### 4.4 Drilldown por equipo

Debajo del Pareto hay una tabla **Por Equipo** con columnas: código,
nombre, OTs correctivas, MTBF y modo de falla principal. Ordena por
MTBF ascendente para encontrar el equipo más "maltratado" del período.

![S-14 · Drilldown por equipo](./manual-imagenes/S-14-pareto-por-equipo.png)

### 4.5 Donut por categoría ISO

El donut de la derecha muestra la distribución por categoría ISO 14224
(mecánica, eléctrica, instrumentación, etc.). Te dice si tu problema es
principalmente mecánico o si hay un segundo frente.

![S-15 · Categorías ISO](./manual-imagenes/S-15-pareto-categorias.png)

### 4.6 Exportar a CSV

1. Haz click en **Exportar CSV** (arriba a la derecha de la tabla
   principal).
2. El archivo se descarga con las filas del Pareto filtradas al período
   y división activos.

![S-16 · Exportar Pareto a CSV](./manual-imagenes/S-16-pareto-export-csv.png)

---

## 5. Gestión de turnos

**Objetivo:** definir los turnos de operación de tu faena. Cada turno
tiene un horario (inicio/fin) y un patrón de rotación (días on / días
off).

### 5.1 Abrir el listado de turnos

1. En el sidebar, haz click en **Personal → Turnos**.
2. Verás la tabla de turnos existentes con columnas Nombre, División,
   Inicio, Fin, Patrón (días on × días off) y estado Activo.

![S-17 · Listado de turnos](./manual-imagenes/S-17-shifts-listado.png)

### 5.2 Crear un turno nuevo

1. Haz click en **Nuevo turno** (arriba a la derecha).
2. En el diálogo, completa los campos:
   - **Nombre**: por ejemplo `Turno A (día)`.
   - **División**: elige la división donde aplica el turno.
   - **Hora de inicio** y **Hora de fin**: por ejemplo `07:00` y
     `19:00`.
   - **Días on** y **Días off**: por ejemplo `7` y `7` para un patrón
     7×7 típico de minería.
   - **Activo**: déjalo en ON salvo que estés creando un turno
     histórico.
3. Haz click en **Guardar**.

![S-18 · Diálogo de nuevo turno](./manual-imagenes/S-18-shifts-dialog-nuevo.png)

### 5.3 Turno guardado

El turno aparece en la tabla. Puedes desactivarlo después (desde la
acción de la fila) sin borrarlo — se conserva para historial y para
cuadrillas que apuntaban a él.

![S-19 · Turno creado en la lista](./manual-imagenes/S-19-shifts-creado.png)

> **Nota:** el sistema no permite solapar nombres de turno dentro de la
> misma división. Si el formulario te rechaza el guardado, revisa que el
> nombre sea único.

---

## 6. Asignación de cuadrillas

**Objetivo:** asignar técnicos a un supervisor dentro de un turno. Las
cuadrillas se usan después en las órdenes de trabajo — en el formulario
de OT eliges cuadrilla, no técnicos sueltos.

### 6.1 Abrir la matriz de cuadrillas

1. En el sidebar, haz click en **Personal → Cuadrillas**.
2. Verás una matriz con:
   - **Filas**: los turnos activos de tu división.
   - **Columnas**: los supervisores (más una columna "Sin supervisor"
     para técnicos no asignados a supervisor).
   - **Celdas**: chips de técnicos asignados.
   - **Panel derecho**: "Técnicos disponibles" — el pool de los que aún
     no tienen cuadrilla activa.

![S-20 · Matriz de cuadrillas (inicial)](./manual-imagenes/S-20-crew-matriz-inicial.png)

### 6.2 Asignar un técnico

1. Haz click en la celda del cruce **turno × supervisor** donde quieres
   agregar al técnico.
2. Se abre el diálogo **Asignar técnico**.
3. Completa:
   - **Técnico**: elige del dropdown (solo aparecen los del pool
     disponible).
   - **Fecha de inicio**: hoy u otra fecha.
   - **Notas**: opcional.
4. Haz click en **Asignar**.

![S-21 · Diálogo de asignación](./manual-imagenes/S-21-crew-dialog-asignar.png)

### 6.3 Matriz con la nueva asignación

El técnico aparece como chip en la celda correspondiente. Para quitarlo,
usa la "X" del chip — la cuadrilla queda cerrada (con `end_date` hoy)
pero no se borra (preserva historial).

![S-22 · Matriz post-asignación](./manual-imagenes/S-22-crew-matriz-asignada.png)

> **Invariante importante:** un técnico solo puede estar en una
> cuadrilla activa a la vez. Si intentas asignarlo a una segunda, el
> sistema rechaza la operación con un 400.

---

## 7. Creación de OT y asignación de cuadrilla

**Objetivo:** generar una OT desde un plan preventivo y asignarle una
cuadrilla.

### 7.1 Generar OT desde un plan preventivo

1. En el sidebar, haz click en **Planes**.
2. Selecciona un plan activo y abre su detalle.
3. Usa la acción **Generar OT desde plan** (o equivalente según la
   versión). El sistema crea una OT en estado "Planificada" con el
   equipo, procedimiento y ventana del plan ya rellenos.

![S-23 · Generar OT desde plan](./manual-imagenes/S-23-wo-generar-desde-plan.png)

### 7.2 Datos básicos de la OT

El formulario de OT es un asistente en cuatro pasos: **Datos básicos →
Programación → Procedimiento → Revisión**. En el primer paso verifica:

- **Equipo**
- **Título** y **Descripción**
- **Tipo de mantenimiento** (preventivo planificado, correctivo
  planificado, emergencia, etc.)
- **Prioridad**

![S-24 · OT — datos básicos](./manual-imagenes/S-24-wo-form-equipo.png)

### 7.3 Asignar cuadrilla (paso de programación)

En el paso **Programación** encuentras:

- **Inicio ventana**, **Fecha ideal**, **Fin ventana**.
- **Horas estimadas**.
- **Asignado a** (técnico o supervisor líder).
- **Cuadrilla** — selector que lista las cuadrillas activas de la
  división. Elige la que corresponde al turno planificado.

![S-25 · OT — selector de cuadrilla](./manual-imagenes/S-25-wo-form-cuadrilla.png)

### 7.4 Crear la OT

Completa el paso **Procedimiento** (plan y checklist asociados; si la
OT es correctiva también los códigos de falla, causa y remedio) y en
**Revisión** confirma con **Crear OT**. La OT aparece en la lista con
número asignado.

![S-26 · OT creada en el listado](./manual-imagenes/S-26-wo-creada-listado.png)

> **Tip:** si el botón final dice **Guardar cambios** en lugar de
> **Crear OT**, es porque entraste en modo edición de una OT existente.

---

## 8. Umbrales predictivos

**Objetivo:** configurar los valores numéricos que disparan alertas de
advertencia y crítico en los puntos de medición de un equipo. El sistema
soporta tres modos de alarma: **UPPER** (dispara al subir), **LOWER**
(dispara al bajar) y **RANGE** (dispara fuera de banda por ambos lados).

### 8.1 Abrir la pestaña Predictivo del equipo

1. En el sidebar, haz click en **Equipos**.
2. Abre la ficha de un equipo crítico (por ejemplo `CHS-202` en la
   demo).
3. Cambia a la pestaña **Predictivo**. Verás la tabla de puntos de
   medición con columnas: Código, Nombre, Técnica, Parámetro, Frecuencia
   (días), Estado.

![S-27 · Pestaña Predictivo del equipo](./manual-imagenes/S-27-equipment-predictivo-tab.png)

### 8.2 Umbral UPPER (el valor alto es peligroso)

Ejemplo: vibración en el eje del chancador.

1. En la fila del punto de medición, haz click en **Editar** (o en el
   botón **Nuevo** si lo estás creando desde cero).
2. En **Tipo de alarma**, elige **UPPER**.
3. Completa:
   - **Normal min** y **Normal max**: rango donde el equipo opera
     normal.
   - **Warning value**: valor en el que el sistema emite advertencia.
   - **Critical value**: valor en el que el sistema emite alerta
     crítica.
4. Verifica que la app valide el orden: debe cumplirse
   `normal_min < normal_max < warning < critical`. Si ingresas los
   valores fuera de orden, el botón **Guardar** queda deshabilitado y
   se muestra un banner con el error exacto.
5. Haz click en **Guardar**.

![S-28 · Editar umbral UPPER](./manual-imagenes/S-28-mp-edit-upper.png)

### 8.3 Umbral LOWER (el valor bajo es peligroso)

Ejemplo: presión de aceite de lubricación — si cae, hay riesgo.

1. Repite el flujo anterior, pero en **Tipo de alarma** elige **LOWER**.
2. Los mismos campos (`warning_value`, `critical_value`) se
   interpretan al revés: el sistema alerta cuando la lectura **baja**
   del valor warning y vuelve a alertar si baja del crítico.
3. La validación de orden es la inversa: `critical < warning <
   normal_min < normal_max`.

![S-29 · Editar umbral LOWER](./manual-imagenes/S-29-mp-edit-lower.png)

### 8.4 Umbral RANGE (banda centrada, peligro por ambos lados)

Ejemplo: temperatura de aceite del reductor — tanto muy fría como muy
caliente es síntoma de falla.

1. En **Tipo de alarma**, elige **RANGE**.
2. Aparecen cuatro campos nuevos:
   - **Warning low** y **Critical low**: límites inferiores.
   - **Warning high** y **Critical high**: límites superiores.
3. La validación estricta exige:
   `critical_low < warning_low < normal_min < normal_max < warning_high < critical_high`.
4. Los campos escalares `warning_value` y `critical_value` quedan
   ocultos y deben permanecer vacíos — si mezclas los dos modos, el
   backend rechaza el guardado con un 400.

![S-30 · Editar umbral RANGE](./manual-imagenes/S-30-mp-edit-range.png)

### 8.5 Pestaña SCADA

Si tu instancia tiene la ingesta SCADA configurada (Etapa C del
upgrade), la pestaña **SCADA** del equipo lista las alarmas configuradas
por tag, con los valores de alarma y trip. También muestra las últimas
lecturas recibidas con su severidad.

![S-31 · Pestaña SCADA del equipo](./manual-imagenes/S-31-equipment-scada-tab.png)

> **Nota:** si tu instancia no tiene ingesta SCADA, la pestaña puede
> aparecer vacía o no aparecer; sigue siendo el lugar correcto para
> configurar los umbrales que consumirá el pipeline cuando se habilite.

---

## 9. Inventario — mínimos, máximos y punto de reorden

**Objetivo:** definir los niveles de stock de un repuesto crítico para
que el dashboard dispare la alerta de stock bajo a tiempo.

### 9.1 Abrir el módulo de inventario

1. En el sidebar, haz click en **Inventario**.
2. El módulo tiene cinco pestañas: Repuestos, **Niveles de stock**,
   Movimientos, Bodegas, Alertas.
3. Cambia a la pestaña **Niveles de stock**. Verás una fila por cada
   (repuesto × bodega) con columnas Repuesto, Bodega, En stock, Mín.,
   Máx., Reorden, Ubicación.

![S-32 · Inventario — niveles de stock](./manual-imagenes/S-32-inventory-listado.png)

### 9.2 Editar niveles de un repuesto

1. En la fila del repuesto, haz click en **Editar**.
2. Se abre el diálogo **Editar niveles** con el nombre del repuesto y
   la bodega en el encabezado. Campos:
   - **Stock mínimo**
   - **Stock máximo**
   - **Punto de reorden**
   - **Ubicación (bin)**

![S-33 · Diálogo de edición de niveles](./manual-imagenes/S-33-inventory-reorder-dialog.png)

### 9.3 Validación de orden

La regla es `mínimo ≤ reorden ≤ máximo`. Si los ingresas desordenados,
aparece un mensaje inline en el campo con el error exacto y el botón
**Guardar** queda deshabilitado — sin rondtrip al servidor.

![S-34 · Validación de orden min/reorden/max](./manual-imagenes/S-34-inventory-reorder-validacion.png)

### 9.4 Guardar los nuevos niveles

1. Corrige los valores hasta que la validación pase.
2. Haz click en **Guardar**.
3. La fila se actualiza con los nuevos niveles y queda un registro en
   el audit log con el diff (ver sección 12).

![S-35 · Niveles guardados](./manual-imagenes/S-35-inventory-reorder-guardado.png)

> **Permisos:** este diálogo solo está disponible para roles
> `PLANNER`, `SUPERINTENDENT` y `PLATFORM_ADMIN`. Si eres supervisor o
> técnico, el botón **Editar** no aparece.

---

## 10. Planificación de una parada mayor

**Objetivo:** crear una parada programada (semestral, anual, de
emergencia o de oportunidad) con su ventana de ejecución y su deadline
de planificación.

### 10.1 Abrir el listado de paradas

1. En el sidebar, haz click en **Paradas**.
2. El listado muestra las tarjetas de paradas con código, estado, tipo,
   nombre, división, coordinador, fechas planificadas, duración y HH
   estimadas.

![S-36 · Listado de paradas](./manual-imagenes/S-36-shutdowns-listado.png)

### 10.2 Crear una parada nueva

1. Haz click en **Nueva parada**.
2. Completa el formulario con código, nombre, tipo de parada, división,
   coordinador, fecha planificada de inicio y fin, y **deadline de
   planificación** (la fecha tope en la que todo — repuestos,
   contratistas, permisos — tiene que estar listo).

![S-37 · Formulario de nueva parada](./manual-imagenes/S-37-shutdown-nueva.png)

### 10.3 Validación del deadline

La regla es `planning_deadline ≤ planned_start`. No puedes planificar
después del inicio. Si inviertes las fechas, el formulario muestra el
error y no deja guardar.

![S-38 · Validación de deadline](./manual-imagenes/S-38-shutdown-validacion-deadline.png)

### 10.4 Planificar las fases (Gantt)

1. Una vez guardada la parada, se abre su detalle con cuatro pestañas:
   **Gantt**, **Readiness**, **Recursos**, **Equipos**.
2. En **Gantt** puedes agregar y mover las fases de la parada sobre la
   ventana planificada. La tabla **Readiness** va mostrando el
   porcentaje de preparación por equipo/área a medida que se vayan
   completando las tareas precursoras.

![S-39 · Planner Gantt de la parada](./manual-imagenes/S-39-shutdown-planner.png)

---

## 11. Aprobaciones del superintendente

**Objetivo:** cerrar el loop de las OTs — aprobar el paso de backlog a
planificación y validar el cierre de OTs donde intervino un proveedor
externo (OEM).

### 11.1 Aprobación de backlog

El backlog son las OTs en estado **Solicitada** — fueron creadas pero
todavía no se planificó fecha ni recursos.

1. En el sidebar, haz click en **Órdenes de Trabajo**.
2. Filtra por estado **Solicitada** (selector en la cabecera de la
   tabla).
3. Abre una OT y, en el detalle, completa los datos pendientes
   (ventana, cuadrilla, procedimiento). Al guardar avanza al siguiente
   estado.
4. La OT desaparece del filtro "Solicitada" y aparece en
   "Planificada" / "Programada" según corresponda.

![S-40 · Aprobar OT del backlog](./manual-imagenes/S-40-backlog-aprobar-ot.png)

### 11.2 OT con proveedor externo (OEM)

Cuando una OT requiere intervención del fabricante (por ejemplo un
overhaul de chancador a cargo de Metso), en el formulario de OT se
registra el **proveedor externo** responsable.

1. En el detalle de la OT, ve a la pestaña **Detalles**.
2. En la sección **Proveedor externo**, verifica que el proveedor esté
   asignado.
3. Al momento de cerrar la OT, el sistema revisa que exista el
   proveedor registrado antes de permitir el cambio de estado a
   **Cerrada**.

![S-41 · OT con proveedor externo](./manual-imagenes/S-41-ot-aprobar-oem.png)

> **Nota:** para dar de alta un proveedor externo nuevo, ve a
> **Configuración → Catálogos → Proveedores externos**. Requiere rol
> `PLANNER` o superior.

---

## 12. Auditoría

**Objetivo:** revisar cada cambio significativo que pasó por el sistema
— quién lo hizo, cuándo, desde qué IP, qué atributos cambiaron.

### 12.1 Abrir el registro de auditoría

1. En el sidebar, haz click en **Administración → Auditoría**.
2. Verás la tabla del registro con columnas: Fecha, Acción, Entidad,
   Detalle, Usuario, IP.

![S-42 · Registro de auditoría](./manual-imagenes/S-42-audit-log-abrir.png)

### 12.2 Filtrar por usuario, acción o entidad

Los filtros disponibles en la cabecera son:

- **Acción**: Todas, Creación, Actualización, Eliminación.
- **Entidad**: Todas, Empresa, División, Área, Equipo, OT, Plan,
  Usuario, etc.
- **Rango de fechas** (desde / hasta).
- **Usuario** (filtro por texto sobre el nombre).

Combínalos para acotar la búsqueda. Por ejemplo: todas las
**Actualizaciones** de tipo **OT** del usuario **carlos.munoz** en los
últimos 7 días.

![S-43 · Filtros del audit log](./manual-imagenes/S-43-audit-log-filtros.png)

### 12.3 Detalle de un cambio

1. Haz click en cualquier fila para expandir el **Detalle**.
2. Para acciones de tipo UPDATE, verás el diff: el valor anterior y el
   valor nuevo de cada campo cambiado.
3. El registro es inmutable: los cambios pasados no se pueden editar
   ni borrar.

![S-44 · Detalle de un cambio en audit log](./manual-imagenes/S-44-audit-log-detalle.png)

> **Importante:** algunos modelos de alta frecuencia (`StockMovement`,
> lecturas SCADA) no emiten audit log por diseño — inundarían la tabla
> y ocultarían los cambios importantes. Solo las acciones semánticas
> (por ejemplo ajustar niveles de reorden) quedan registradas.

---

## 13. (Opcional) Tareas del supervisor

> **Esta sección aplica solo al rol SUPERVISOR** (usuario
> `ana.riquelme` / `DemoLocal2026!` en la demo). Un superintendente puro
> puede saltarla — se incluye para que cuando tu supervisor te pida
> ayuda sepas qué ve él.

### 13.1 Ingresar como supervisora

1. Cierra sesión con el botón del avatar y vuelve a ingresar con
   `ana.riquelme` / `DemoLocal2026!`.

![SU-01 · Login como Ana Riquelme](./manual-imagenes/SU-01-login-ana.png)

### 13.2 Dashboard del supervisor

Ana ve un dashboard recortado: las OTs de su cuadrilla, el estado de
cada técnico en terreno, las OTs críticas del día.

![SU-02 · Dashboard del supervisor](./manual-imagenes/SU-02-dashboard-supervisor.png)

### 13.3 Cerrar una OT correctiva con clasificación ISO 14224

Cuando Ana cierra una OT correctiva, el sistema le exige clasificar la
falla (Etapa A del upgrade).

1. Abre una OT correctiva completada por el técnico.
2. Haz click en **Completar**.
3. Se abre el diálogo **Completar orden** con los tres selectores:
   - **Código de falla** (Failure Code).
   - **Código de causa** (Cause Code).
   - **Código de remedio** (Remedy Code).
4. Elige la opción correspondiente en cada uno.
5. Haz click en **Completar**.

![SU-03 · Diálogo de clasificación ISO 14224](./manual-imagenes/SU-03-wo-dialog-clasificar.png)

### 13.4 Intento de cerrar sin clasificar

Si Ana intenta completar sin llenar los tres códigos, el backend
rechaza el cierre con un 400 y un mensaje claro. La validación es
server-side — no hay bypass por rol.

![SU-04 · Cierre bloqueado por clasificación faltante](./manual-imagenes/SU-04-wo-cierre-bloqueado.png)

### 13.5 Aprobar la ejecución del técnico

Una vez que Juan (el técnico) envía el checklist completo, Ana revisa la
OT desde el listado y la marca como **Completada**. El sistema registra
la hora, calcula el MTTR y deja la OT lista para el cierre final por el
superintendente.

![SU-05 · Aprobar ejecución del técnico](./manual-imagenes/SU-05-aprobar-ejecucion-tecnico.png)

---

## 14. Glosario

| Término | Significado |
|---------|-------------|
| **Failure Code** | Código ISO 14224 que describe el **modo de falla** observado (qué pasó). |
| **Cause Code** | Código ISO 14224 que describe la **causa raíz** de la falla (por qué pasó). |
| **Remedy Code** | Código ISO 14224 que describe la **acción ejecutada** para resolver la falla. |
| **MTBF** | Mean Time Between Failures — tiempo medio entre fallas (horas). Más alto es mejor. |
| **MTTR** | Mean Time To Repair — tiempo medio de reparación (horas). Más bajo es mejor. |
| **DM** | Downtime — tiempo de indisponibilidad del equipo acumulado en el período. |
| **PMP** | Porcentaje de cumplimiento del Plan Preventivo. Meta de clase mundial ≥ 95%. |
| **Backlog** | Suma de horas estimadas de OTs pendientes. Mide la "deuda" de mantenimiento. |
| **Uptime** | Tiempo de operación del equipo (complemento del downtime). |
| **OT** | Orden de trabajo. |
| **PM / CM** | Preventivo / Correctivo (maintenance type). |
| **alarm_type UPPER** | Umbral que dispara al **subir** el valor medido. |
| **alarm_type LOWER** | Umbral que dispara al **bajar** el valor medido. |
| **alarm_type RANGE** | Umbral que dispara **fuera de una banda** (peligro por ambos extremos). |

---

## 15. Referencias cruzadas

- **Troubleshooting de sincronización offline**: si un usuario móvil
  reporta que su teléfono no sincroniza o muestra datos antiguos, el
  procedimiento completo está en
  [docs/sync-troubleshoot.md](./sync-troubleshoot.md). No dupliques
  esa información aquí — el sync es principalmente un flujo del
  técnico.
- **Manual del técnico**:
  [docs/MANUAL-USUARIO-TECNICO.md](./MANUAL-USUARIO-TECNICO.md). Léelo
  cuando te toque explicar a alguien de tu equipo cómo trabaja con la
  app en terreno.
- **Convenciones del proyecto**: las decisiones transversales de
  desarrollo (idioma primario, patrones de permisos, etc.) viven en el
  repositorio bajo `TODO.md` y `TODO-UPGRADE.md`.

---

*Fin del manual. Si detectas algún paso desactualizado respecto a la
versión de tu instancia, revisa la leyenda de versión al inicio y
consulta al administrador de la plataforma.*

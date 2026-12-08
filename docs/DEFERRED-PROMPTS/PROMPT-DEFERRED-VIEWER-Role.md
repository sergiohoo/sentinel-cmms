# PROMPT-DEFERRED-VIEWER-Role — Sentinel CMMS

> **Para Claude Code.** Bloque DIFERIDO. NO ejecutar como parte
> del plan principal.
>
> **Disparador comercial:** Cliente solicita rol read-only para
> auditores, gerencia, o stakeholders externos que necesitan
> visibilidad sin permisos de modificación.
>
> **Esfuerzo estimado:** 12-18 horas.
>
> **Pre-requisito:** Plan principal completo. Multi-rol funcional
> (Phase 1).

---

## Contexto

En la decisión 4 se eliminó el VIEWER role original porque caía
al SupervisorDashboard sin propósito claro. Sin embargo, en
discusión posterior surgió que el caso de uso real es:
"gerencia que quiere ver KPIs sin meterse en lo operacional".

Este bloque crea un VIEWER role nuevo, modelado correctamente
como rol con su propia landing y permisos específicos.

**Antes de hacer cualquier cosa:**
1. Confirmar con cliente cuál es el caso de uso exacto.
2. Identificar qué módulos/pantallas debe ver y cuáles no.
3. Revisar si necesita exportar reportes (típico de gerencia).

Crear rama: `refactor/deferred-viewer-role`.

## Bloques

### Bloque VIEW.1 — Modelo y permissions
**Esfuerzo: 4-6h**

#### Tareas

1. **Agregar VIEWER al enum `Role`** en `accounts/models.py`.

2. **Permission class `IsViewerOrAbove`** que se usa en
   endpoints read-only para incluir VIEWER.

3. **Refactor mecánico** de endpoints donde VIEWER debería leer:
   - GET de Equipment, WorkOrder, Procedure → permitido.
   - GET de KPIs y reportes → permitido.
   - POST/PUT/DELETE → siempre denied.
   - Endpoints sensibles (audit log, integraciones) → denied
     incluso para read.

4. **Frontend `usePermissions`**: agregar helper `isViewer()`.

#### Tests

- VIEWER hace GET de equipment → 200.
- VIEWER hace POST → 403.
- VIEWER intenta acceder a /admin → 403.

### Bloque VIEW.2 — ExecutiveViewerDashboard
**Esfuerzo: 6-8h**

#### Tareas

1. **Página `frontend/src/pages/dashboards/ExecutiveViewerDashboard.vue`**
   con KPIs ejecutivos:
   - Cards superiores: OTs en curso, OTs completadas (mes),
     compliance %, MTBF, PMP %.
   - Gauges principales: PMP por especialidad, MTBF por área,
     backlog edad.
   - Charts: tendencia mensual de OTs, costos por categoría
     (si tiene visibilidad), uptime crítico.
   - Top issues: top 5 equipos con más fallas.

2. **Sidebar reducido** para VIEWER:
   - Dashboard ejecutivo.
   - Reportes.
   - (Nada más — sin operación, sin admin, sin integraciones).

3. **Default landing**: VIEWER cae a este dashboard al login.

#### Tests

- E2E: VIEWER login → ve dashboard ejecutivo.
- E2E: VIEWER intenta navegar a /work-orders/new → bloqueado.

### Bloque VIEW.3 — Export de reportes
**Esfuerzo: 2-4h**

#### Tareas

1. **Botón "Exportar PDF"** en cada vista accesible al VIEWER.

2. **Plantilla PDF profesional** con logo del tenant, periodo
   reportado, secciones con gauges y charts.

3. **Endpoint `GET /api/v1/reports/<report_type>/export-pdf/`**
   accesible para VIEWER+.

#### Tests

- VIEWER puede exportar dashboard a PDF.
- PDF contiene los gauges visibles.

---

## Cierre

ADRs:
- ADR-021 VIEWER role for executive read-only access

Smoke ~5-6 pruebas:
1. Login VIEWER → ve ExecutiveDashboard.
2. VIEWER intenta crear OT → bloqueado.
3. VIEWER exporta dashboard a PDF.
4. VIEWER no ve sidebar de admin / operación.
5. VIEWER puede ver KPIs filtrados por su(s) división(es)
   asignada(s).

Mini-commits ~6-8.

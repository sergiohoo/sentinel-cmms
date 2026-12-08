# Onboarding automatizado — "Minera Demo Andina S.A."

Scripts Playwright que levantan un tenant demo **desde cero** en Sentinel,
grabando un video por fase para documentación y material comercial.

## Fases

| Fase | Archivo | Actor | Descripción |
|------|---------|-------|-------------|
| V1 | `v1-setup.ts` | Admin → Superintendente | Wizard de empresa, 3 fuentes SCADA (admin), equipo de 7 usuarios, 2 turnos, 2 cuadrillas |
| V2 | `v2-assets.ts` | Superintendente | 16 equipos, 11 puntos de medición predictiva, 5 alarmas SCADA + tags inline, 3 lubricantes, 3 puntos de lubricación, umbrales de aceite |
| V3 | `v3-plans.ts` | Planner | 5 planes de mantenimiento + procedimiento "Cambio de Revestimientos" (8 pasos) |
| V4 | `v4-work-orders.ts` | Planner | 5 OTs iniciales (2 institucionales + 3 para la jornada del técnico) |
| V5 | `v5-tech-daily.ts` | Técnico | Login, dashboard, apertura y arranque de las 3 OTs asignadas |
| — | `run-all.ts` | — | Orquestador que corre preflight + V1..V5 secuencial |

## Pre-requisitos

1. **Backend Django** corriendo en `http://127.0.0.1:8000`.
2. **Frontend Vite/Vue** corriendo. **Verifica el puerto** (`npm run dev`
   imprime el puerto real) — Vite salta a `5174` si `5173` está ocupado.
3. **Tenant ANDINA libre**. Si ya existe de un run anterior:
   ```bash
   cd backend && python manage.py reset_demo_andina_tenant
   ```
4. **Catálogo `UnitOfMeasure` seeded**. El preflight lo valida; si falla:
   ```bash
   cd backend && python manage.py seed_units_of_measure
   ```

## Variables de entorno

```bash
SENTINEL_URL=http://localhost:5174     # puerto real del Vite
API_BASE_URL=http://127.0.0.1:8000     # backend
SENTINEL_ADMIN_USER=admin
SENTINEL_ADMIN_PASSWORD=DemoLocal2026!
HEADLESS=0                             # 1 para correr sin ventana
SLOWMO=50                              # ms entre acciones
BROWSER_CHANNEL=msedge                 # msedge | chrome | chromium
```

## Uso

### Typecheck antes de correr

Regla de sesión: `npx tsc --noEmit` verde antes de lanzar cualquier script.

```bash
cd demo-automation
npm run onboarding:typecheck
```

### Corrida completa

```bash
SENTINEL_URL=http://localhost:5174 API_BASE_URL=http://127.0.0.1:8000 \
  npm run onboarding
```

Duración aproximada: **50–70 min** (dependiendo del `SLOWMO` y del perfil
de tipeo). Cada fase graba un `.webm` en `docs/manual-video/`.

### Fases individuales

```bash
SENTINEL_URL=http://localhost:5174 API_BASE_URL=http://127.0.0.1:8000 \
  npm run onboarding:v2
```

Útil para repetir una fase sin rehacer el setup. **Nota:** cada fase asume
que las anteriores ya corrieron (V2 requiere el tenant de V1, V4 requiere
los planes de V3, etc.). Para volver a correr desde cero, reiniciar con
`reset_demo_andina_tenant`.

### Preflight aislado

```bash
npm run onboarding:preflight
```

Verifica:
- login admin OK
- tenant ANDINA no existe
- `UnitOfMeasure` con ≥ 10 entradas

## Troubleshooting

### 429 en login (throttle de auth)

Si después de correr varias veces obtienes:
```
{"detail":"Solicitud fue regulada (throttled). Se espera que esté disponible en 2553 segundos."}
```

`cache.clear()` desde `manage.py shell` **no funciona** — LocMemCache es
per-process. Hay que **reiniciar `runserver`**.

Ver [`docs/LOG-DEBUG.md`](../../../docs/LOG-DEBUG.md) para más bugs conocidos.

### Vídeos quedan cortos / fallo a mitad de fase

- Screenshots de error en `screenshots/error_onboarding_v*_*.png`.
- `safeFlow` no aborta la fase (V1 sí re-lanza porque sus sub-flujos
  dependen entre sí).
- `run-all` continúa aunque una fase falle completa; al final imprime el
  resumen y el código de salida es 1 si hubo errores.

### No abras las herramientas de desarrollador del navegador mientras corre el script

Playwright asume el viewport pactado (1440×900). Abrir devtools (F12) reduce
el área útil y rompe portales `position: fixed` (q-menu, q-dialog) — el script
falla con `locator.click: Timeout 30000ms exceeded` sobre elementos que
quedan off-screen. `humanSelectOption` tiene fallbacks (`force: true`,
ArrowDown+Enter) pero lo ideal es dejar la ventana intacta.

Si necesitas inspeccionar el DOM mientras depuras, abre devtools en OTRA
ventana del browser, no en la que controla Playwright.

### Bugs conocidos (ver LOG-DEBUG)

- **q-time mask ignora `fill()`**: V1 usa `fillMaskedTime` con `data-testid`
  en los inputs del dialogo de turnos. Si agregas turnos en otros formularios
  con time mask, replica el patrón (testid + helper).
- **`q-dialog__backdrop` fantasma**: `waitDialogClosed` ahora neutraliza
  backdrops residuales con `pointer-events: none`. Si sigue ocurriendo, el
  siguiente click puede fallar — capturar screenshot y sumar entrada en
  LOG-DEBUG.
- **Puerto Vite**: asumir 5174 por convención; documentar en README cada vez
  que se ocupe un puerto distinto en la máquina de quien grabe.

## Flujo de datos

```
data.ts  (single source of truth del catálogo demo)
   ↓
preflight.ts  (API health checks)
   ↓
v1-setup.ts   → Company + SCADA sources + users + shifts + crews
v2-assets.ts  → Equipment + MPs + alarms + lubricants + lub points + oil thresholds
v3-plans.ts   → MaintenancePlan + Trigger + Procedure + ChecklistItem
v4-work-orders.ts → WorkOrder (stepper 4 pasos)
v5-tech-daily.ts  → Login técnico + dashboard + abrir OTs
   ↓
run-all.ts (orquestador)
```

Cada fase corre en **su propio `BrowserContext`** (así el video de cada
fase es editable independiente del resto; Playwright cierra el contexto y
flush-ea el `.webm`).

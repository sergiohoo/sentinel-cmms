# Sentinel CMMS — Demo MAD (automatización Playwright)

Script que simula a un usuario humano cargando en Sentinel CMMS el plan
completo de mantenimiento de la **planta de chancado Minera Andina Demo División
Andina Norte**, siguiendo la pauta MAD-MNT-CHANC-2025-01 Rev. 3.0.

El propósito es **grabar un video demostrativo** para presentar a clientes
mineros — por eso la interacción es deliberadamente lenta, con typing
carácter por carácter, pausas naturales y scrolls suaves.

---

## Qué hace

1. **Wizard de tenant (admin):** login como `admin` → wizard `/admin/tenants/new`
   → crea empresa MAD, división División Norte – Planta Demo, áreas
   (plantilla Chancado + extras) y el superintendente `carlos.munoz`.
2. **Equipos (superintendente):** 10 equipos — chancador primario giratorio,
   3 secundarios MP1000, 4 terciarios MP1000/HP800, 1 harnero, 1 cinta.
3. **Planes de mantenimiento:** 5 planes (diario, semanal, mensual,
   semestral, gran parada anual) con triggers calendario y equipos asociados.
4. **Procedimiento:** "Cambio de Revestimientos (Manto y Cóncavos) –
   Chancador de Cono" con 8 pasos tipados (CHECK / TEXT / PHOTO / TORQUE /
   MEASUREMENT) ligado al plan semestral.
5. **Lubricación:** 5 lubricantes en el catálogo (Mobil ISO VG 220, Shell
   ISO VG 68, SKF NLGI 2, Castrol NLGI 3, Molykote MoS2) + 8 puntos de
   lubricación distribuidos en la flota.
6. **Tour final:** recorrido por Panel de Control → Equipos → Planes →
   Procedimientos → Lubricación mostrando todo lo cargado.

---

## Requisitos

- Node.js 20+
- Una instancia de Sentinel CMMS **con base de datos limpia** (sin empresa
  MAD previa) y accesible en la URL configurada.
- El usuario `admin` debe existir con contraseña `DemoLocal2026!`. En el
  backend se puede sembrar con:
  ```bash
  python manage.py create_platform_admin --username admin --password 'DemoLocal2026!'
  ```

## Instalación

```bash
cd demo-automation
npm install
npx playwright install chromium
```

## Ejecución

### Demo completo (15-25 min)

```bash
# Contra producción / staging
SENTINEL_URL=https://sentinel.example.com npm run demo

# Contra instancia local
npm run demo:local          # usa http://localhost:9000
```

### Ejecutar sólo una fase

Útil mientras iteras los scripts:

```bash
PHASES=wizard tsx main.ts
PHASES=equipment,plans tsx main.ts
```

Fases disponibles: `wizard`, `equipment`, `plans`, `procedure`, `lubrication`, `tour`.

O correr un script aislado (crea su propio browser):

```bash
npm run demo:wizard
npm run demo:equipment
npm run demo:plans
npm run demo:procedure
npm run demo:lubrication
```

### Variables de entorno

| Variable             | Default                        | Descripción |
|----------------------|--------------------------------|-------------|
| `SENTINEL_URL`       | `https://sentinel.example.com`     | URL base de la instancia |
| `SENTINEL_ADMIN_USER`| `admin`                        | Usuario platform admin |
| `DEMO_PASSWORD`          | `DemoLocal2026!` (solo dev) | Contraseña única de usuarios demo |
| `SENTINEL_ADMIN_PASSWORD`| `$DEMO_PASSWORD`       | Contraseña del admin |
| `HEADLESS`           | (vacío)                        | `1` para correr sin UI visible (NO recomendado para video) |
| `SLOWMO`             | `50`                           | ms extra entre acciones del navegador |
| `PHASES`             | (todas)                        | CSV de fases a ejecutar |

### Captura sincronizada con los manuales (Etapa 9)

Distinto del demo MAD. Genera las capturas y videos que referencian
[`docs/MANUAL-USUARIO-SUPERINTENDENTE.md`](../docs/MANUAL-USUARIO-SUPERINTENDENTE.md)
y [`docs/MANUAL-USUARIO-TECNICO.md`](../docs/MANUAL-USUARIO-TECNICO.md).

**Precondición obligatoria:** seed aplicado.

```bash
# En otra terminal, en la raíz del repo:
python manage.py migrate
python manage.py seed_chancado_demo --reset
```

Después, desde `demo-automation/`:

```bash
npm run demo:manual            # full: super + tech + verify
npm run demo:manual:super      # solo Carlos + Ana (1440x900 desktop)
npm run demo:manual:tech       # solo Juan (390x844 mobile)
npm run demo:manual:verify     # grep manuales + check archivos en disco
npm run demo:manual:preflight  # solo verifica seed + login (sin browser)
```

**Salida:**

- Capturas: `docs/manual-imagenes/<S|SU|T>-NN-*.png` (84 archivos esperados).
- Videos: `docs/manual-video/demo-{superintendent,technician}-YYYY-MM-DD.webm`.
- Verify: si falta alguna captura, exit code 1 con la lista.

**Variables de entorno relevantes:**

| Variable | Default | Descripción |
|----------|---------|-------------|
| `SENTINEL_URL` | `http://localhost:5173` | URL del frontend (Vite/Quasar). |
| `API_BASE_URL` | igual a `SENTINEL_URL` | URL del backend Django si está en otro origen. |

## Salida

- **Video:** `./videos/*.webm` (uno por contexto de navegador)
- **Screenshots:** `./screenshots/NN_*.png` (checkpoints por fase)
- **Log:** stdout con timestamps `[HH:MM:SS]`

Para postproducción (agregar narración, zooms, música) se recomienda
complementar con grabación externa de pantalla (OBS Studio).

---

## Arquitectura

```
demo-automation/
├── config.ts                   # URL base, credenciales, timings
├── data/
│   └── andina-data.ts             # Fuente única de datos de la pauta MAD
├── helpers/
│   ├── human.ts                # humanType/humanClick/humanPause/humanSelect
│   ├── session.ts              # login/logout/sidebar/snap
│   └── runner.ts               # Helper para ejecutar una fase aislada
├── scripts/
│   ├── 01-wizard-tenant.ts     # Fase 1: wizard de admin
│   ├── 02-equipment.ts         # Fase 2: flota MAD
│   ├── 03-plans.ts             # Fase 3: 5 planes
│   ├── 04-procedure.ts         # Fase 4: cambio de revestimientos
│   ├── 05-lubrication.ts       # Fase 5: catálogo + puntos
│   └── 06-dashboard-tour.ts    # Fase 6: tour visual final
├── main.ts                     # Orquestador
└── README.md                   # Este archivo
```

### "Humanización" de la interacción

`helpers/human.ts` expone funciones que simulan comportamiento humano:

- `humanType(locator, text)` — escribe carácter por carácter con jitter
  (65ms base ± 55ms), pausas extra después de puntuación, y typos ocasionales
  (1/35 caracteres) que se corrigen con backspace.
- `humanClick(locator)` — scroll into view, hover, pausa breve, luego click.
- `humanPause('short'|'medium'|'long')` — `500-1500ms` / `1500-3000ms` /
  `3000-6000ms`. Úsalo entre secciones lógicas, no entre cada campo.
- `humanSelectOption(page, label, optionText)` — lidia con `q-select` de
  Quasar: click para abrir popup, espera `.q-menu`, click en la opción.
- `fillLabeled(page, label, value)` — atajo para encontrar un `q-input` por
  label visible y rellenarlo con `humanType`.

---

## Supuestos y limitaciones

- **Base de datos limpia:** el wizard fallará si ya existe una empresa con
  código `MAD`. Antes de re-ejecutar, borra el tenant o cambia el código en
  `data/andina-data.ts`.
- **Selectores basados en labels en español:** si el front cambia los
  textos o se traduce a inglés, los `getByLabel('Nombre')` fallarán. No hay
  `data-testid` en el código actual.
- **`use-input` + debounce 300ms:** los selects con búsqueda (equipos,
  lubricantes) esperan 500ms tras tipear. Si la instancia está lenta, ajustar
  en `config.ts` → `timing.typingBaseMs`.
- **Trigger por defecto = CALENDAR 30 días:** el script sólo ajusta
  `interval_days` — los triggers tipo METER/CONDITION no se configuran.
- **Cambio de usuario admin → super:** se usa un logout "duro" (clear
  cookies + localStorage + reload) por ser más robusto que depender del
  menú de usuario del MainLayout.
- **Role requerido:** el usuario superintendente debe tener permisos sobre
  Equipment/Plan/Procedure/Lubrication. El wizard lo crea con rol
  `SUPERINTENDENT` que ya tiene estos permisos según
  `frontend/src/router/index.ts`.

---

## Troubleshooting

**El script se cuelga en "Tipo de mantenimiento"** → el popup `.q-menu` no
se abrió. Subir `slowMo` a 100+ y verificar que la página no tenga un toast
cubriendo el q-select.

**"Equipment option not visible"** → el multi-select filtró sin resultados.
Confirmar que los equipos se crearon antes de los planes (orden de fases).

**"Lubricant not found"** → ejecutar Fase 5 siempre completa, nunca sólo
`lubrication` sin haber corrido antes la subfase del catálogo.

**Video en blanco / muy corto** → `recordVideo` de Playwright sólo graba al
cerrar el context. Si el script aborta con error, el video se trunca en el
último frame conocido. Revisar screenshots en `./screenshots/error_*.png`.

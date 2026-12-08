# Etapa SAN — Perfil sanitaria chilena (`WATER_UTILITY`) + tenant Aguas del Valle Demo

> **Para Claude Code.** Este documento contiene la spec completa de una etapa nueva del backlog. Seguí la convención de cierre de `05-convenciones-dev.md` al terminar (tests verdes + typecheck + memoria persistente actualizada + commit con Co-Authored-By + reporte al usuario). Al final hay deploy a producción GCP — ejecutá ese paso solo cuando el usuario lo confirme.

---

## 1. Contexto y objetivo

Sentinel CMMS hoy soporta minería (`MINING_CRUSHING`, `MINING_GRINDING`, `MINING_GENERAL`). Vamos a extender el producto a **empresas sanitarias chilenas**, con primer cliente target **Aguas del Valle Demo de Aysén S.A.** — sanitaria regional de la Región XI, ~24.000 clientes (~80.000 habitantes), 120 empleados, primera en ranking SISS de percepción de clientes recientes. Opera concesión Econssa a 30 años desde 2003, capitales 100% chilenos. Localidades atendidas (las principales): Coyhaique, Puerto Aysén/Chacabuco, Cochrane, Chile Chico, Puerto Cisnes, Villa O'Higgins, La Junta, Melinka.

**Entregables de esta etapa:**

1. Enum `IndustryProfile.WATER_UTILITY` en backend + migración aditiva.
2. System prompt del asistente IA (`maintenance/ai_service.py`) extendido con conocimiento normativo y de equipos sanitarios.
3. Mapping `INDUSTRY_PROFILE_MODULES` en frontend que oculta Lubricación y Paradas Programadas para `WATER_UTILITY`.
4. Cards de dashboard del Superintendente específicas para sanitaria (continuidad, ANRS, NCh 409, RIL DS 90, eficiencia energética).
5. Wizard `TenantWizardPage.vue` expone la nueva opción.
6. i18n en `es.json`, `en.json`, `pt.json`.
7. Seed `seed_sanitaria_demo` con tenant `APA` replicando estructura de Aguas del Valle Demo (4 localidades, ~110 equipos, storyline de 5 alertas).
8. Tests backend (5 escenarios + smoke del seed) y frontend (vitest del store + typecheck).
9. Deploy a producción GCP the production VM con `migrate` + seed ejecutados.

**Decisiones de diseño ya tomadas (no las cuestiones, ya están alineadas con Sergio Ortiz Ojeda):**

- **Lubricación NO aplica a sanitaria** — la lubricación se trata como un paso/checklist más dentro de OTs preventivas, no como módulo separado. **Esconder del sidebar.**
- **Paradas Programadas (Shutdowns) NO aplican** — las paradas en sanitaria son cortas (15 min), no programadas, por eventos puntuales (turbidez alta, falla equipo). Se modelan como OTs correctivas de emergencia, no como `PlannedShutdown`. **Esconder del sidebar.**
- **Backend de los módulos ocultos NO se borra** — los endpoints `/api/v1/lubrication-*` y `/api/v1/shutdowns/` siguen activos para otros tenants (MAD, MDN, ANDINA). El control es solo de visibilidad en el frontend.
- **El mecanismo de ocultar es por `industry_profile`**, NO por feature flags por Company. Si en el futuro un cliente sanitaria pide lubricación habilitada, agregamos feature flags. Por ahora, mapping fijo.
- **El seed usa el ORM directo** (no la API REST como hace `seed_demo_andina_tenant`). Es un seed de demo, no un onboarding real.
- **Todas las localidades como `Division`**, NO como Companies separadas. APA es una sola Company con 4 Divisions.

---

## 2. Convenciones del repo a respetar (no las rompas)

Estas vienen de `05-convenciones-dev.md`. Recordatorio rápido:

- **Multi-tenancy:** `get_queryset` filtra por `company_id`, `perform_create` inyecta company, `validate_<fk>()` rechaza cross-company, `code` es per-tenant (excepto `Company.code`).
- **Migraciones aditivas, una por feature.** Nombre descriptivo. Si Django pide default por `auto_now_add`/`auto_now` sobre data, `printf "1\n\n" | python manage.py makemigrations`.
- **Audit:** `register_audit_model(Model)` en `<App>Config.ready()`. Excepción para alta frecuencia (no aplica acá).
- **Tests backend, 5 escenarios mínimos por endpoint nuevo.** Comando: `python manage.py test <app> --keepdb`.
- **Frontend:**
  - `npm run typecheck` (vue-tsc). NO `npm run lint` (no existe).
  - Patrón tabla+dialog basado en `AreasAdmin.vue` para CRUDs nuevos.
  - i18n key en los **3 locales** (`es.json`, `en.json`, `pt.json`).
  - Si necesitas charts, usar **ECharts** (ya en `package.json`), NO Chart.js/ApexCharts.
- **Cierre de etapa:** marcar `[x]` en `TODO.md` (o crear sección "Etapa SAN" si no existe), commit único con `Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>`.

---

## 3. Backend

### 3.1. Enum + migración

**Archivo:** `core/models.py`

Agregar a `Industry` y a `IndustryProfile`:

```python
class Industry(models.TextChoices):
    MINING = 'MINING', 'Mining'
    ENERGY = 'ENERGY', 'Energy'
    MANUFACTURING = 'MANUFACTURING', 'Manufacturing'
    CONSTRUCTION = 'CONSTRUCTION', 'Construction'
    WATER_SANITATION = 'WATER_SANITATION', 'Water & Sanitation'   # nuevo
    OTHER = 'OTHER', 'Other'

class IndustryProfile(models.TextChoices):
    MINING_CRUSHING = 'MINING_CRUSHING', 'Mining - Crushing plant'
    MINING_GRINDING = 'MINING_GRINDING', 'Mining - Grinding plant'
    MINING_GENERAL = 'MINING_GENERAL', 'Mining - General'
    WATER_UTILITY = 'WATER_UTILITY', 'Water utility - Potable + wastewater'   # nuevo
    OTHER = 'OTHER', 'Other'
```

**Migración:**

```bash
python manage.py makemigrations core --name add_water_utility_profile
```

La migración solo cambia `choices=`, no toca datos. Si Django pidiera default, no debería en este caso (solo cambian opciones del CharField).

**Test mínimo en `core/tests.py` (al final, clase nueva):**

```python
class WaterUtilityProfileTests(TestCase):
    def test_company_can_be_created_with_water_utility_profile(self):
        company = Company.objects.create(
            name='Aguas del Valle Demo',
            code='APA-TEST',
            industry='WATER_SANITATION',
            industry_profile='WATER_UTILITY',
        )
        self.assertEqual(company.industry_profile, 'WATER_UTILITY')

    def test_water_utility_is_in_choices(self):
        choices = dict(Company.IndustryProfile.choices)
        self.assertIn('WATER_UTILITY', choices)
```

### 3.2. System prompt del asistente IA

**Archivo:** `maintenance/ai_service.py`, método `_build_system_prompt`.

Agregar una rama `elif profile == 'WATER_UTILITY':` (o el patrón existente — respetá el estilo del archivo). El bloque de texto a inyectar:

```
ESPECIALIZACIÓN: Empresa sanitaria chilena (potabilización agua + tratamiento aguas servidas).

Conocimiento normativo chileno:
- NCh 409/1.Of.2005 — Calidad del agua potable. Parámetros: turbidez ≤2 NTU, color ≤20 UC,
  cloro libre 0.2-2.0 mg/L (red distribución), flúor 0.6-1.5 mg/L, coliformes totales/fecales 0/100mL,
  parámetros químicos (As ≤0.01, Pb ≤0.05, NO3 ≤50 mg/L, etc.).
- NCh 1333.Of.78 mod 1987 — Calidad del agua para riego, recreación, vida acuática.
- DS N°90/00 SEGPRES — Norma de emisión para descarga de RIL a aguas marinas y continentales.
  Parámetros límite: DBO5, SST, pH 6-8.5, P total, N total, aceites y grasas, metales pesados.
- DS N°609/98 MOP — Norma de emisión para descargas a sistemas de alcantarillado público.
- DS N°50/02 MINSEGPRES — Reglamento de instalaciones domiciliarias APT/AS.
- DS N°594/99 MINSAL — Condiciones sanitarias mínimas en lugares de trabajo.
- Ley General de Servicios Sanitarios (DFL N°382/88).
- Reportería SISS mensual y anual obligatoria — capítulos: producción, calidad de agua,
  gestión técnica/comercial, RIL.
- NCh ISO 24512:2007 — Servicios de agua potable, directrices de gestión.
- NCh ISO 24511:2007 — Servicios de aguas residuales, directrices de gestión.

Equipos típicos:

PTAP (Planta de Tratamiento de Agua Potable):
- Captación / bocatoma (superficial río/embalse, o pozo profundo).
- Bombas captación centrífugas verticales/horizontales.
- Mezclador rápido (coagulación con Al2(SO4)3 o PAC).
- Floculador hidráulico o mecánico.
- Decantador laminar / convencional.
- Banco de filtros rápidos arena/antracita.
- Dosificadores: cloro gas o hipoclorito, flúor (NaF o H2SiF6), cal o soda cáustica.
- Estanque agua tratada.
- Bombas distribución a red.

PTAR (Planta de Tratamiento de Aguas Servidas):
- Reja gruesa + fina (limpieza automática o manual).
- Desarenador aireado.
- Bombas elevación influente.
- Reactor biológico aireado (lodos activados convencional, MBR, lagunas aireadas).
- Sopladores rotativos lobulares (Roots, Aerzen) o turbo (HV-Turbo, ABS).
- Decantador secundario.
- Desinfección UV o ClO2.
- Deshidratación lodos: centrífuga, filtro banda, o lechos secado (plantas pequeñas).
- Emisario submarino o descarga continental con monitoreo DS 90.

Redes:
- Estaciones de monitoreo en red (Cl residual, presión, caudal).
- VRP (Válvulas Reductoras de Presión).
- EBP (Estaciones Elevadoras de Presión - agua potable).
- EBA (Estaciones Elevadoras de Aguas Servidas).

Lubricantes característicos:
- Bombas agua potable: lubricantes grado alimentario NSF H1 (Klüber Synth GH, Mobil SHC Cibus).
- Sopladores: ISO VG 220-320 sintético (Mobil SHC 632, Shell Madrela S5).
- Reductores: Mobil 600XP serie, Shell Omala S2 G.

KPIs de referencia industrial:
- Continuidad del servicio ≥ 99.5% (horas servicio / horas totales).
- ANRS (Agua No Registrada del Sistema) < 30%, gold standard < 15%.
- Cumplimiento NCh 409 ≥ 99% (muestras conformes / total).
- Cumplimiento RIL DS 90 ≥ 98%.
- Eficiencia energética PTAP < 0.45 kWh/m³.
- Eficiencia energética PTAR < 0.55 kWh/m³.
- Cumplimiento reportería SISS = 100% (informes en plazo).
- Reclamos / 1000 clientes < 50/mes.
- Disponibilidad mecánica equipos críticos ≥ 95%.

Fallas frecuentes:
- Cavitación bombas captación por bajo NPSH (estiaje, taponamiento rejas, vórtices).
- Fuga sello mecánico en bombas (la falla #1 — causa: arrastre sólidos, mala alineación).
- Bulking lodo activado (filamentosas: Microthrix parvicella, Nocardia).
- Foaming superficial reactor biológico.
- Atasco impulsor bombas elevación AS por trapos / toallas húmedas.
- Agotamiento medio filtrante (turbidez de salida sube progresivamente).
- Cristalización líneas de cal o hipoclorito.
- Sobre/sub-fluoración por falla bomba dosificadora flúor (riesgo legal grave: NCh 409 + reportería SISS).
- Lámparas UV agotadas (típicamente cada 8000-12000 h).
- Sobrecalentamiento sopladores Roots por falta de aceite o filtro saturado.

Cuando el usuario reporte una falla, sugerí en este orden:
1. Acción inmediata. ¿Hay riesgo a la calidad del agua entregada al consumidor? ¿Hay riesgo de
   descarga RIL fuera de norma? Si sí, escalar y considerar notificación SISS.
2. Causa probable basada en taxonomía estándar de la industria.
3. Si corresponde, código de falla más probable (FM-CAV-01 cavitación, FM-SEL-01 sello,
   FM-BIO-01 bulking, FM-FIL-01 agotamiento medio, etc.).
4. Si la falla compromete cumplimiento normativo (Cl bajo, turbidez >2 NTU sostenida, RIL fuera),
   recordá obligación de notificación a SISS dentro del plazo establecido en el reglamento.

Tratá las "paradas" cortas (15-60 min) como OTs correctivas de emergencia, NO como
PlannedShutdown — en sanitaria las paradas mayores programadas son raras (mantención
anual de PTAR, o vaciado de filtros).
```

**Test:** agregar a `maintenance/tests.py`:

```python
class WaterUtilitySystemPromptTests(TestCase):
    def test_water_utility_prompt_includes_nch_409(self):
        company = Company.objects.create(
            code='APA-TEST', name='Test Sanitaria',
            industry='WATER_SANITATION', industry_profile='WATER_UTILITY',
        )
        user = User.objects.create_user(
            username='test', password='x',
            company=company, role='SUPERINTENDENT',
        )
        from maintenance.ai_service import AIService
        prompt = AIService()._build_system_prompt(user)
        self.assertIn('NCh 409', prompt)
        self.assertIn('PTAP', prompt)
        self.assertIn('SISS', prompt)
        self.assertIn('cavitación', prompt.lower())
```

---

## 4. Frontend

### 4.1. Mapping de módulos por profile

**Archivo nuevo:** `frontend/src/config/industryProfiles.ts`

```typescript
/**
 * Mapping de módulos habilitados por industry_profile.
 * Si en el futuro hay variabilidad dentro de un mismo profile (ej. una
 * sanitaria SÍ quiere lubricación), migrar a feature flags por Company.
 */

export type ModuleKey =
  | 'lubrication'
  | 'shutdowns'
  | 'predictive'
  | 'sap_connector'
  | 'inventory'
  // ...listar TODOS los módulos opcionales que aparecen en TENANT_NAV.
  // Los core (work_orders, equipment, dashboard) NO van acá — siempre habilitados.

const ALL_MODULES: ModuleKey[] = [
  'lubrication',
  'shutdowns',
  'predictive',
  'sap_connector',
  'inventory',
]

const PROFILE_MODULES: Record<string, ModuleKey[]> = {
  MINING_CRUSHING: ALL_MODULES,
  MINING_GRINDING: ALL_MODULES,
  MINING_GENERAL: ALL_MODULES,
  WATER_UTILITY: ['predictive', 'sap_connector', 'inventory'],
  // OTHER y default: todos habilitados (backward compatible con tenants existentes)
  OTHER: ALL_MODULES,
}

export function isModuleEnabled(profile: string | undefined, module: ModuleKey): boolean {
  if (!profile) return true
  const enabled = PROFILE_MODULES[profile] ?? ALL_MODULES
  return enabled.includes(module)
}
```

**Importante:** confirmá la lista exacta de módulos opcionales leyendo `frontend/src/layouts/MainLayout.vue` — la constante `TENANT_NAV` los enumera. Cualquier módulo "core" que el usuario siempre debe ver (Dashboard, Work Orders, Equipment, Settings) NO va al mapping. Solo los opcionales.

### 4.2. Filtro de `TENANT_NAV` en MainLayout

**Archivo:** `frontend/src/layouts/MainLayout.vue`

Donde se renderiza `TENANT_NAV` (probablemente con un `v-for`), filtrá por industry profile del usuario actual:

```typescript
import { isModuleEnabled, ModuleKey } from '@/config/industryProfiles'

// asumiendo que cada item de TENANT_NAV tiene una propiedad 'module' opcional:
// { label: 'nav.lubrication', icon: ..., to: '/lubrication', roles: [...], module: 'lubrication' }

const visibleNav = computed(() => {
  const profile = authStore.user?.company?.industry_profile
  return TENANT_NAV.filter(item => {
    if (!item.module) return true   // sin module = core, siempre visible
    return isModuleEnabled(profile, item.module as ModuleKey)
  })
})
```

Si los items de `TENANT_NAV` hoy NO tienen propiedad `module`, agregársela a los items de Lubricación, Paradas Programadas, y cualquier otro opcional. Mantené backward compat: items sin `module` siempre visibles.

### 4.3. Dashboard del Superintendente — cards sanitaria

**Archivo:** `frontend/src/pages/dashboard/SuperintendentDashboard.vue`

Patrón existente (replicá el `isMiningCrushing`):

```typescript
const isWaterUtility = computed(
  () => data.value?.company?.industry_profile === 'WATER_UTILITY'
)
```

Cards a mostrar cuando `isWaterUtility`:

| Card | Contenido | Componente sugerido |
|---|---|---|
| KPI Banner sanitaria | Continuidad servicio, ANRS, NCh 409 conformidad, RIL DS 90 conformidad | `WaterKpiBanner.vue` |
| Eficiencia energética | kWh/m³ por planta (PTAP y PTAR) últimos 30 días | `EnergyEfficiencyCard.vue` |
| Calidad de agua por localidad | Semáforo verde/amarillo/rojo de conformidad NCh 409 últimos 7 días | `WaterQualityByLocationCard.vue` |
| Reportería SISS | Informes obligatorios pendientes del mes | `SissReportingCard.vue` |
| Alertas RIL | Si DS 90 fuera de norma en alguna planta | `RilComplianceCard.vue` |

**Para esta etapa:** crear los componentes con datos placeholder (mock) que lean del seed. La integración real con cálculos de KPIs sanitarios queda como deuda para una etapa siguiente. **Lo importante es que la pantalla "se vea" sanitaria** — el cliente APA debe sentir su realidad reflejada al primer minuto del demo.

Estructura sugerida: `frontend/src/components/dashboards/water_utility/` con los 5 componentes.

Datos de los placeholders (consistentes con el seed):

```typescript
// WaterKpiBanner mock data
const kpis = {
  continuity: { value: 99.7, target: 99.5, unit: '%' },
  anrs: { value: 22.4, target: 30, unit: '%', lower_is_better: true },
  nch409: { value: 99.4, target: 99, unit: '%' },
  rilDs90: { value: 98.7, target: 98, unit: '%' },
}
```

### 4.4. Wizard expone la nueva opción

**Archivo:** `frontend/src/pages/admin/TenantWizardPage.vue`

```typescript
const profileOptions = [
  { label: t('industry.MINING_CRUSHING'), value: 'MINING_CRUSHING' },
  { label: t('industry.MINING_GRINDING'), value: 'MINING_GRINDING' },
  { label: t('industry.MINING_GENERAL'), value: 'MINING_GENERAL' },
  { label: t('industry.WATER_UTILITY'), value: 'WATER_UTILITY' },   // nuevo
  { label: t('industry.OTHER'), value: 'OTHER' },
]
```

Verificá si el wizard también pide `industry` (categoría macro). Si sí, agregar también `WATER_SANITATION` como opción.

### 4.5. i18n en 3 locales

**Archivos:** `frontend/src/i18n/{es,en,pt}.json`

`es.json`:
```json
{
  "industry": {
    "WATER_UTILITY": "Empresa sanitaria",
    "WATER_SANITATION": "Agua y saneamiento"
  },
  "water_utility": {
    "kpis": {
      "continuity": "Continuidad del servicio",
      "anrs": "Agua No Registrada (ANRS)",
      "nch409": "Cumplimiento NCh 409",
      "ril_ds90": "Cumplimiento RIL DS 90",
      "energy_efficiency": "Eficiencia energética"
    },
    "siss_reporting": "Reportería SISS",
    "water_quality_by_location": "Calidad de agua por localidad",
    "reports_pending": "Informes pendientes"
  }
}
```

`en.json`:
```json
{
  "industry": {
    "WATER_UTILITY": "Water utility",
    "WATER_SANITATION": "Water & sanitation"
  },
  "water_utility": {
    "kpis": {
      "continuity": "Service continuity",
      "anrs": "Non-Revenue Water",
      "nch409": "Drinking water compliance",
      "ril_ds90": "Wastewater discharge compliance",
      "energy_efficiency": "Energy efficiency"
    },
    "siss_reporting": "Regulator reporting",
    "water_quality_by_location": "Water quality by site",
    "reports_pending": "Reports pending"
  }
}
```

`pt.json`:
```json
{
  "industry": {
    "WATER_UTILITY": "Empresa de saneamento",
    "WATER_SANITATION": "Água e saneamento"
  },
  "water_utility": {
    "kpis": {
      "continuity": "Continuidade do serviço",
      "anrs": "Água não registrada",
      "nch409": "Conformidade água potável",
      "ril_ds90": "Conformidade descarte efluentes",
      "energy_efficiency": "Eficiência energética"
    },
    "siss_reporting": "Relatórios regulatórios",
    "water_quality_by_location": "Qualidade da água por localidade",
    "reports_pending": "Relatórios pendentes"
  }
}
```

**Cuidado vue-i18n:** strings con `@` no escapado (ej. "0.45 kWh@m³") rompen la compilación. Reemplazar `@` por `\\@` o reformular ("0.45 kWh por m³").

---

## 5. Seed `seed_sanitaria_demo`

**Archivo nuevo:** `core/management/commands/seed_sanitaria_demo.py`

Modelado sobre `seed_chancado_demo.py` — léelo para entender el estilo (locales, faker en español, transaction.atomic, storyline, alertas).

### 5.1. Argumentos

```python
def add_arguments(self, parser):
    parser.add_argument('--reset', action='store_true', help='Borra company APA antes de seed')
    parser.add_argument('--code', default='APA', help='Code de la company')
    parser.add_argument('--name', default='Aguas del Valle Demo de Aysén S.A.')
```

### 5.2. Estructura jerárquica

```
Company APA — "Aguas del Valle Demo de Aysén S.A."
  industry='WATER_SANITATION', industry_profile='WATER_UTILITY'
  timezone='America/Santiago', language='es'
  │
  ├── Division "Coyhaique"           (capital regional, mayor tamaño)
  │     ├── Area "PTAP Coyhaique"
  │     ├── Area "PTAR Coyhaique"
  │     └── Area "Redes Coyhaique"
  ├── Division "Puerto Aysén"         (puerto principal)
  │     ├── Area "PTAP Puerto Aysén"
  │     ├── Area "PTAR Puerto Aysén"
  │     └── Area "Redes Puerto Aysén"
  ├── Division "Cochrane"             (sur región)
  │     ├── Area "PTAP Cochrane"
  │     ├── Area "PTAR Cochrane"
  │     └── Area "Redes Cochrane"
  └── Division "Chile Chico"          (zona General Carrera)
        ├── Area "PTAP Chile Chico"
        ├── Area "PTAR Chile Chico"
        └── Area "Redes Chile Chico"
```

### 5.3. Equipment por localidad (template, cada localidad usa el mismo set)

Total estimado: ~28 equipos por localidad × 4 = ~112 equipos. Códigos prefijados con sigla localidad (`COY`, `PAY`, `COC`, `CCH`).

**PTAP (12-14 equipos por localidad):**

| Code | Equipo | Modelo placeholder | Criticidad |
|---|---|---|---|
| `CAP-{LOC}-001` | Captación / Bocatoma | — | A |
| `BMB-{LOC}-101` | Bomba captación principal | KSB Etanorm 80-200 | A |
| `BMB-{LOC}-102` | Bomba captación stand-by | KSB Etanorm 80-200 | A |
| `MEZ-{LOC}-201` | Mezclador rápido coagulación | — | B |
| `FLO-{LOC}-301` | Floculador hidráulico | — | B |
| `DEC-{LOC}-401` | Decantador laminar | — | B |
| `FIL-{LOC}-501` | Filtro rápido arena/antracita 1 | — | A |
| `FIL-{LOC}-502` | Filtro rápido arena/antracita 2 | — | A |
| `DOS-{LOC}-601` | Dosificador cloro gas / hipoclorito | Watson-Marlow 530 | A |
| `DOS-{LOC}-602` | Dosificador flúor | Prominent Beta | A |
| `DOS-{LOC}-603` | Dosificador cal / soda cáustica | — | B |
| `RES-{LOC}-701` | Estanque agua tratada | — | A |
| `BMB-{LOC}-801` | Bomba distribución 1 | Grundfos NB 100-250 | A |
| `BMB-{LOC}-802` | Bomba distribución 2 | Grundfos NB 100-250 | A |

**PTAR (10-12 equipos por localidad):**

| Code | Equipo | Modelo placeholder | Criticidad |
|---|---|---|---|
| `REJ-{LOC}-001` | Reja gruesa + fina automática | Huber RakeMax | B |
| `DES-{LOC}-101` | Desarenador aireado | — | B |
| `BMB-{LOC}-201` | Bomba elevación influente 1 | Flygt N-3171 | A |
| `BMB-{LOC}-202` | Bomba elevación influente 2 | Flygt N-3171 | A |
| `BIO-{LOC}-301` | Reactor biológico lodos activados | — | A |
| `SOP-{LOC}-401` | Soplador rotativo principal | Aerzen GM 25S | A |
| `SOP-{LOC}-402` | Soplador rotativo stand-by | Aerzen GM 25S | A |
| `DEC-{LOC}-501` | Decantador secundario | — | A |
| `DES-{LOC}-601` | Desinfección UV | Trojan UV3000 Plus | A |
| `DEH-{LOC}-701` | Deshidratación lodos (centrífuga o lechos) | Alfa Laval ALDEC G2 | B |
| `BMB-{LOC}-801` | Bomba lodos primarios | Seepex BN 70-12 | B |
| `EMI-{LOC}-901` | Punto descarga emisario / cuerpo receptor | — | A |

**Redes (3 equipos por localidad — simplificado):**

| Code | Activo | Función |
|---|---|---|
| `EBP-{LOC}-001` | Estación Elevadora Presión | Servicio cotas altas |
| `VRP-{LOC}-001` | Válvula Reductora Presión | Control presión zona |
| `ESM-{LOC}-001` | Estación de monitoreo (Cl, presión, caudal) | Telemetría red |

### 5.4. Catálogos ISO 14224 adaptados

**FailureCode (10):**
```
FM-CAV-01  Cavitación bomba
FM-SEL-01  Fuga sello mecánico
FM-MOT-01  Falla motor eléctrico
FM-VAL-01  Fuga válvula
FM-BIO-01  Bulking lodo activado
FM-FIL-01  Agotamiento medio filtrante
FM-DOS-01  Dosificación química fuera de rango
FM-COR-01  Corrosión interna
FM-OBS-01  Obstrucción tubería / impulsor
FM-INS-01  Falla instrumentación (sensor pH/Cl/turbidez)
```

**CauseCode (8):**
```
CA-NPSH-01   NPSH insuficiente
CA-WEAR-01   Desgaste normal
CA-CHEM-01   Ataque químico (Cl, sulfato, ácidos)
CA-FOUL-01   Ensuciamiento biológico
CA-ELEC-01   Falla aislación / sobretensión
CA-OPER-01   Operación fuera condiciones diseño
CA-MAT-01    Calidad material inadecuada
CA-SETUP-01  Mal montaje / alineación
```

**RemedyCode (8):**
```
RM-OVER-01   Overhaul completo
RM-SELO-01   Cambio sello mecánico
RM-IMP-01    Cambio impulsor
RM-CLN-01    Limpieza química
RM-MED-01    Cambio medio filtrante
RM-CAL-01    Calibración / cambio sensor
RM-COAT-01   Recubrimiento epóxico
RM-ALIGN-01  Alineación láser
```

### 5.5. PredictiveTechnique (per-tenant)

```
VIB    Vibración           ISO 10816-3
TERM   Termografía         ASTM E1934
OIL    Análisis aceite     ISO 4406
ULT    Ultrasonido         —
CHEM   Análisis químico    NCh 409 / DS 90
```

### 5.6. MeasurementPoint (~5-7 por planta, ~50 totales)

Por cada PTAP:
- Vibración bombas captación BMB-{LOC}-101 (UPPER, ISO 10816-3: warning 4.5 mm/s, critical 7.1 mm/s)
- Vibración bombas distribución BMB-{LOC}-801 (UPPER, similar)
- Cloro residual salida planta (RANGE, normal 0.8-1.5 mg/L, warning 0.3-2.0, critical 0.2-2.5)
- Turbidez salida (UPPER, normal <0.5 NTU, warning 1.0, critical 2.0)
- pH salida (RANGE, normal 6.8-8.0, warning 6.5-8.5, critical 6.0-9.0)

Por cada PTAR:
- Vibración soplador SOP-{LOC}-401 (UPPER, 4.5/7.1 mm/s ISO 10816-3)
- Temperatura aceite soplador (UPPER, warning 80°C, critical 95°C — escapar `@` en strings)
- Oxígeno disuelto reactor biológico BIO-{LOC}-301 (RANGE, normal 1.5-3.0 mg/L)
- DBO5 salida (UPPER, según DS 90: warning 35 mg/L, critical 50 mg/L)
- SST salida (UPPER, según DS 90: warning 60 mg/L, critical 80 mg/L)

### 5.7. SCADA tags + readings

`ScadaSourceSystem`: una por localidad, protocolo "OPC UA" sobre Wonderware o Citect (típico en sanitarias chilenas). Sembrar 4 sources (uno por localidad).

`ScadaTag`: 10-15 por planta, mapeados a equipos críticos (bombas, sopladores, dosificadores).

`ScadaReading`: NO sembrar histórico masivo (es append-only, costoso). Sembrar últimos 7 días para 5 tags clave por localidad. Suficiente para que el dashboard tenga datos visibles.

### 5.8. SparePart (~20-25 SKUs)

Repuestos típicos sanitarios:
- Sellos mecánicos John Crane T1, T7 (varios tamaños)
- Impulsores acero inoxidable AISI 316 (varias bombas)
- Lámparas UV TrojanUV (2 modelos)
- Mallas/cestas reja gruesa
- Medio filtrante arena sílica + antracita (m³)
- Cloro gas cilindros 68 kg
- Solución hipoclorito sodio 12% (l)
- Flúor (NaF granular kg)
- Coagulante PAC 18% (kg)
- Cal hidratada (saco 25 kg)
- Aceite Mobil SHC 632 (l) — sopladores
- Aceite Klüber Synth GH NSF H1 (l) — bombas agua potable
- Filtro aire soplador Aerzen
- Correa transmisión soplador
- Sensor pH Endress+Hauser Orbisint
- Sensor Cl libre Hach CL17
- Sensor turbidez Hach TU5300
- Válvula compuerta DN 100 / 150 / 200
- Caja reductora SEW Eurodrive (varios modelos)

Stock niveles realistas: punto reorden conservador (Aysén = lead time alto por geografía).

### 5.9. MaintenancePlan (5-6 planes por localidad)

```
PLAN-{LOC}-001  Inspección diaria PTAP                  (TIME, 1 día)
PLAN-{LOC}-002  Inspección diaria PTAR                  (TIME, 1 día)
PLAN-{LOC}-003  Mantención semanal sopladores           (TIME, 7 días)
PLAN-{LOC}-004  Cambio aceite trimestral sopladores     (TIME, 90 días)
PLAN-{LOC}-005  Mantención mensual bombas               (TIME, 30 días)
PLAN-{LOC}-006  Calibración trimestral sensores Cl/pH/turbidez (TIME, 90 días)
```

Cada plan con un `MaintenanceProcedure` con 5-8 pasos de checklist.

### 5.10. WorkOrder (~30-40 OTs en estados variados)

Distribución sugerida:
- 5 REQUESTED
- 4 PLANNED
- 6 SCHEDULED
- 4 IN_PROGRESS
- 12 COMPLETED
- 8 CLOSED

Mix de tipos: mayoría PREVENTIVE generadas por planes, algunas CORRECTIVE de emergencia (las "paradas cortas" que mencionó el usuario), alguna PREDICTIVE de ruta.

Storyline de 5 alertas activas (`Alert` con `is_resolved=False`):

```
1. ALERT crítica:  "Cavitación creciente bomba captación BMB-COY-101"
   Severity: CRITICAL. Equipment: BMB-COY-101.
   Description: "Vibración pasó de 3.2 a 5.8 mm/s en 72h. Posible bajo NPSH por estiaje
                 o taponamiento parcial reja captación. Inspección urgente."

2. ALERT warning: "Vibración soplador SOP-PAY-401 fuera de rango ISO 10816-3"
   Severity: WARNING. Equipment: SOP-PAY-401.
   Description: "Tendencia ascendente últimos 14 días. Programar overhaul en próxima
                 ventana de mantención."

3. ALERT warning: "dP filtro FIL-COY-501 elevado, cambio medio próximo"
   Severity: WARNING. Equipment: FIL-COY-501.
   Description: "Diferencial presión 1.8 bar (limit 2.0). Programar cambio de medio
                 filtrante (arena + antracita) en próximas 2 semanas."

4. ALERT warning: "Consumo Cl errático dosificador DOS-COC-601"
   Severity: WARNING. Equipment: DOS-COC-601.
   Description: "Variabilidad consumo cloro gas 35% últimos 7 días vs baseline. Posible
                 fuga conexión o falla sensor flujo. Inspeccionar."

5. ALERT info:    "Sello mecánico bomba BMB-CCH-201 fuga incipiente detectada"
   Severity: INFO. Equipment: BMB-CCH-201.
   Description: "Goteo ~2 ml/min observado en inspección rutinaria. Programar cambio
                 sello en próximo turno mantención (no urgente)."
```

### 5.11. Personal (Users, Shifts, CrewAssignment)

Modelar el equipo de APA (~120 empleados). Para el seed, sembrar:

- 1 SUPERINTENDENT (ej. `superintendente.apa@sentinel.example.com`).
- 4 SUPERVISOR (uno por localidad).
- 2 PLANNER (centralizados Coyhaique).
- 8 TECHNICIAN (2 por localidad).
- 1 VIEWER.

Total 16 usuarios. Suficiente para demo. Password único `DemoLocal2026!` para todos (idéntico patrón a otros seeds).

Shifts: Turno A 7×7 (7 días trabajo, 7 descanso) — patrón típico Aysén por geografía.

### 5.12. Lubricación NO se siembra

**Importante:** aunque el módulo `lubrication` queda en backend, este seed **NO crea** `LubricantCatalog`, `LubricationPoint`, ni `LubricationRoute`. Los lubricantes que se mencionan en SparePart son para inventario consumible, no como módulo formal. Es coherente con la decisión de diseño: la lubricación se trata como paso de checklist en OTs preventivas, no como módulo separado.

### 5.13. Shutdowns NO se siembra

Idem. El seed no crea `PlannedShutdown`. Las "paradas cortas" del seed están como `WorkOrder` correctivas con `priority=EMERGENCY` y `duration_actual_hours` chico (0.25-1h).

### 5.14. Idempotencia y comando `--reset`

```python
@transaction.atomic
def handle(self, *args, **opts):
    code = opts['code']
    if opts['reset']:
        Company.objects.filter(code=code).delete()  # cascade hace su trabajo
        self.stdout.write(self.style.WARNING(f'Company {code} eliminada (--reset)'))
    # ... seed
```

---

## 6. Tests

### 6.1. Backend

**`core/tests.py`** (escenarios para el enum):
1. Happy: company creada con `industry_profile='WATER_UTILITY'`.
2. Choices incluyen `WATER_UTILITY`.

**`maintenance/tests.py`** (system prompt):
3. Prompt para WATER_UTILITY incluye "NCh 409", "PTAP", "SISS", "cavitación".

**Smoke del seed:**
```python
class SeedSanitariaSmokeTests(TestCase):
    def test_seed_sanitaria_demo_runs_clean(self):
        from django.core.management import call_command
        call_command('seed_sanitaria_demo', '--reset', '--code=APA-SMOKE')
        company = Company.objects.get(code='APA-SMOKE')
        self.assertEqual(company.industry_profile, 'WATER_UTILITY')
        self.assertEqual(Division.objects.filter(company=company).count(), 4)
        self.assertGreaterEqual(
            Equipment.objects.filter(area__division__company=company).count(),
            100
        )
        self.assertEqual(
            Alert.objects.filter(company=company, is_resolved=False).count(),
            5
        )
```

Comando: `python manage.py test core maintenance --keepdb`.

### 6.2. Frontend

**`frontend/src/config/__tests__/industryProfiles.spec.ts`** (nuevo):

```typescript
import { describe, it, expect } from 'vitest'
import { isModuleEnabled } from '@/config/industryProfiles'

describe('isModuleEnabled', () => {
  it('hides lubrication for WATER_UTILITY', () => {
    expect(isModuleEnabled('WATER_UTILITY', 'lubrication')).toBe(false)
  })
  it('hides shutdowns for WATER_UTILITY', () => {
    expect(isModuleEnabled('WATER_UTILITY', 'shutdowns')).toBe(false)
  })
  it('shows predictive for WATER_UTILITY', () => {
    expect(isModuleEnabled('WATER_UTILITY', 'predictive')).toBe(true)
  })
  it('shows everything for MINING_CRUSHING', () => {
    expect(isModuleEnabled('MINING_CRUSHING', 'lubrication')).toBe(true)
    expect(isModuleEnabled('MINING_CRUSHING', 'shutdowns')).toBe(true)
  })
  it('defaults to all-enabled for unknown profile (backward compat)', () => {
    expect(isModuleEnabled('UNKNOWN_PROFILE', 'lubrication')).toBe(true)
    expect(isModuleEnabled(undefined, 'lubrication')).toBe(true)
  })
})
```

Comando: `cd frontend && npm run test && npm run typecheck`.

---

## 7. Cierre de etapa (no te lo saltes)

Antes del deploy:

1. `python manage.py test core maintenance --keepdb` → verde.
2. `cd frontend && npm run test && npm run typecheck` → verde.
3. Si hay `TODO.md`, agregar entrada (o crear la sección "Etapa SAN — Perfil sanitaria + tenant Aguas del Valle Demo"):
   ```markdown
   ## Etapa SAN — Perfil sanitaria + tenant Aguas del Valle Demo

   - [x] Enum `IndustryProfile.WATER_UTILITY` + migración aditiva.
   - [x] System prompt asistente IA con normativa chilena (NCh 409, DS 50, DS 90, SISS).
   - [x] Mapping `INDUSTRY_PROFILE_MODULES` frontend (oculta Lubricación + Shutdowns).
   - [x] Cards dashboard sanitaria (KPI banner, calidad agua por localidad, SISS, RIL, energía).
   - [x] Wizard expone WATER_UTILITY.
   - [x] i18n es/en/pt completo.
   - [x] Seed `seed_sanitaria_demo` (tenant APA, 4 localidades, ~110 equipos, storyline 5 alertas).
   - [x] Tests backend + frontend verdes.

   Commit: <hash>
   Fecha: <YYYY-MM-DD>
   ```
4. Actualizar memoria persistente (CLAUDE.md o equivalente) con:
   - "Sentinel ahora soporta `WATER_UTILITY`. Mecanismo de ocultar módulos: `frontend/src/config/industryProfiles.ts` mapping por profile (no feature flags por Company)."
   - "Seed `seed_sanitaria_demo` para tenant APA — replica Aguas del Valle Demo con 4 Divisions geográficas."
5. Commit único:
   ```
   feat(water_utility): industry profile + tenant Aguas del Valle Demo seed

   - WATER_UTILITY industry profile + migration
   - AI assistant prompt extended with NCh 409 / DS 90 / SISS / PTAP-PTAR
   - Frontend module visibility mapping per industry profile
   - Superintendent dashboard cards for water utilities
   - Tenant wizard exposes WATER_UTILITY option
   - i18n keys in es/en/pt
   - seed_sanitaria_demo command (APA tenant, 4 localities, ~110 equipos)

   Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
   ```
6. Reportar al usuario: commit hash, archivos nuevos/modificados, resultados de tests, instrucciones de deploy.

---

## 8. Deploy a producción (GCP Santiago)

**Ejecutá esto solo cuando el usuario confirme.** Es destructivo en el sentido de que actualiza el ambiente live.

```bash
# Push del commit a main
git push origin main

# SSH a la VM
ssh <your-vm>

# Dentro de la VM:
cd ~/sentinel
git pull origin main

# Rebuild backend y frontend (el frontend buildea durante el image build con su propio Dockerfile)
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build backend frontend

# Aplicar migración nueva
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend \
  python manage.py migrate

# Verificar que la migración se aplicó
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend \
  python manage.py showmigrations core | tail -10

# Sembrar tenant APA en producción
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend \
  python manage.py seed_sanitaria_demo --reset --code=APA

# Smoke test: verificar que el tenant existe y tiene equipos
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend \
  python manage.py shell -c "
from core.models import Company
from assets.models import Equipment
c = Company.objects.get(code='APA')
print(f'Company: {c.name} ({c.industry_profile})')
print(f'Equipos: {Equipment.objects.filter(area__division__company=c).count()}')
"

# Si todo OK, reportar al usuario:
# - URL: https://sentinel.example.com
# - Login: superintendente.apa@sentinel.example.com / DemoLocal2026!
# - Verificar visualmente: dashboard sanitaria, sidebar sin Lubricación/Shutdowns,
#   asistente IA responde con contexto sanitario.
```

**Rollback** (por si algo sale mal):
```bash
git revert <commit>
git push origin main
# Repetir build + migrate (la migración revertida también va aditiva)
```

---

## 9. Checklist de validación final (antes de avisar al usuario)

- [ ] Login con `superintendente.apa@sentinel.example.com` carga dashboard.
- [ ] Sidebar **NO** muestra Lubricación ni Paradas Programadas.
- [ ] Sidebar SÍ muestra Equipos, OTs, Inventario, Predictivo.
- [ ] Dashboard del Superintendente muestra cards específicas sanitaria (KPI banner con continuidad, ANRS, NCh 409, RIL DS 90).
- [ ] Listado de equipos muestra ~110 equipos con codes prefijados por localidad (`COY`, `PAY`, `COC`, `CCH`).
- [ ] 5 alertas activas visibles (cavitación BMB-COY-101, vibración SOP-PAY-401, etc.).
- [ ] Asistente IA, al preguntar "¿qué hago si la turbidez de salida sube de 1.5 NTU?", responde con contexto sanitario (NCh 409, posible agotamiento medio filtrante, escalamiento SISS).
- [ ] Wizard `/admin/tenants/new` muestra "Empresa sanitaria" como opción.
- [ ] Cambiar idioma a `en` y `pt` traduce las claves nuevas.
- [ ] Console del browser sin errores de vue-i18n por `@` no escapado.

---

## 10. Notas finales

- Si Aguas del Valle Demo pidiera, en una etapa posterior, **reportería SISS automatizada** (genera el informe XML mensual a partir de los datos del CMMS), eso es una extensión grande aparte. Ahora solo tenemos la card del dashboard que dice "informes pendientes" — placeholder.
- Si pidieran **modelado de redes de distribución** (presiones, caudales por sector, fugas), eso es otra extensión grande. Hoy solo modelamos EBP/VRP/ESM como Equipment puntual.
- Si en el demo el cliente pregunta por **lubricantes grado alimentario** (NSF H1), explicar que sí están como SparePart en inventario (Klüber Synth GH, Mobil SHC Cibus) — solo el módulo formal de "Rutas de Lubricación" está oculto, pero el inventario los maneja.
- El nombre **Aguas del Valle Demo** y los datos de la empresa son referenciales para hacer el demo creíble. Si el cliente real ve discrepancias con su realidad operativa, ajustar el seed con sus datos en una etapa siguiente.

---

**Convención final:** cuando termines, reportá al usuario en este formato:

```
✅ Etapa SAN cerrada

Commit: <hash>
Archivos nuevos: <count>
Archivos modificados: <count>
Tests backend: ✅ N tests passed
Tests frontend: ✅ N tests passed
Typecheck: ✅
Migración aplicada: 0NNN_add_water_utility_profile

Deploy a producción: <pendiente confirmación usuario | aplicado>

Próximos pasos sugeridos:
- Validar visualmente en sentinel.example.com con login APA.
- Capturas para video demo APA.
- (Opcional) Adaptar onboarding Playwright para tenant sanitaria (V1..V5 versión APA).
```
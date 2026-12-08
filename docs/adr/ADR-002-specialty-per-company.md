# ADR-002 — Specialty per-company

- **Estado:** Aceptado
- **Fecha:** 2026-05-03
- **Phase:** 1 — Foundations (Bloque 1.C)
- **Decisión cerrada del owner:** [docs/REFACTORING-PLAN.md §2 fila 6](../REFACTORING-PLAN.md)

## Contexto

Hasta Phase 1, `Specialty` era un enum global hardcoded en
`accounts/models.py` con 7 valores: MECHANICAL, ELECTRICAL,
INSTRUMENTATION, HYDRAULIC, WELDING, CIVIL, GENERAL. La M2M
`User.specialties` apuntaba a las filas de un modelo
`Specialty(code, name)` poblado por seed con esos 7 valores fijos.

Esto rompe en cuanto se agrega un tercer industry profile distinto
de mining/water:

- Aeropuerto Demo Sur (FACILITY_MANAGEMENT) necesita oficios
  específicos: HVAC, ELEVATOR, FIRE_SYSTEM, BMS, AUTOMATION,
  ELECTRICAL_LV, PLUMBING, GENERAL_BUILDING. El catálogo global no
  los tiene y agregarlos como globales contamina el dropdown de
  oficios para los tenants mining.
- Minera Andina Demo tiene oficios mineros que no usa Aguas del Valle Demo
  (un futuro pilote de mantención subterránea agregaría
  "PERFORACION", "VOLADURA"). Ningún tenant los necesita ver
  excepto el suyo.
- Los códigos como `MECHANICAL` son industry-agnostic en general
  pero en el catálogo per-tenant un Superintendent puede querer
  desambiguar (`MECHANICAL_CHANCADO` vs `MECHANICAL_PLANTA`).

## Opciones consideradas

### A. Mantener global + agregar tag `applicable_to_profile`
Mantener `Specialty` global pero filtrar el dropdown según el profile
de la company.

**Contras:**
- Sigue habiendo un único catálogo "fuente de verdad" para todas
  las companies — un Superintendent no puede agregar un oficio
  específico de su sitio sin pasar por PLATFORM_ADMIN.
- Si dos profiles distintos usan el mismo código (`HVAC` en
  facility, `HVAC` en water-utility refrigeración), el catálogo
  global tiene que decidir si son el mismo o crear `HVAC_FACILITY`
  y `HVAC_WATER`.

### B. Per-company con seeding por profile (elegida)
`Specialty(company FK, code, name, description)` con
`unique_together = (company, code)`. Cada company se seedea con un
catálogo base + extras según `industry_profile`. La M2M
`User.specialties` apunta a las filas per-company.

### C. Per-company sin seeding (catálogo vacío al onboarding)
Como B pero el wizard de onboarding deja al Superintendent
construir el catálogo a mano.

**Contras:**
- Fricción altísima en pilotos: nadie quiere recibir un sistema
  vacío y empezar tipeando "MECHANICAL".
- Pierde consistencia mínima entre tenants — un técnico que
  cambia de empresa ya no puede mapear su perfil al nuevo.
- Filtros y reportes cross-tenant (Phase 5+) se complican.

## Decisión

**Opción B**: per-company con `accounts.specialties.ensure_default_specialties(company)`
que aplica:

1. Set base universal (siempre): `MECHANICAL, ELECTRICAL,
   INSTRUMENTATION, HYDRAULIC, WELDING, CIVIL, GENERAL`.
2. Set incremental por profile:
   - `MINING_CRUSHING`: agrega `LUBRICATION` y `PREDICTIVE`.
   - `WATER_UTILITY`: agrega `WATER_TREATMENT`.
   - `FACILITY_MANAGEMENT`: agrega `HVAC, ELEVATOR, FIRE_SYSTEM,
     BMS, AUTOMATION, ELECTRICAL_LV, PLUMBING, GENERAL_BUILDING`.

El Superintendent del tenant puede agregar/editar specialties via
admin Django (Phase 1 no agrega UI tenant para esto — diferido a
Phase 3 si los pilotos lo piden).

### Detalles de implementación

- Modelo `Specialty(company FK CASCADE, code, name, description)`
  en [accounts/models.py](../../accounts/models.py).
- Constraint DB: `unique_together = ('company', 'code')` —
  cumple regla anti-pattern multi-tenant del feedback.
- Helper [accounts/specialties.py](../../accounts/specialties.py)
  exporta `ensure_default_specialties(company)` (idempotente,
  llamable desde wizard, seeds o data migrations).
- Migración 3-stage para evitar downtime:
  - `accounts.0009_specialty_per_company_schema`: agrega `company FK`
    nullable + nuevas filas.
  - `accounts.0010_specialty_per_company_data`: para cada Company,
    seedea el catálogo base + profile y migra `User.specialties`
    apuntando a la fila correcta del nuevo catálogo.
  - `accounts.0011_specialty_per_company_finalize`: drop del enum
    legacy + null=False en `company`.
- Admin Django: list_display incluye `company__code` para
  desambiguar cross-tenant.
- Seeds: `seed_chancado_demo`, `seed_sanitaria_demo`,
  `seed_airport_demo` llaman al helper en `_create_specialties()`.

## Consecuencias

### Positivas
- Cada tenant tiene su catálogo de oficios con código único en su
  scope. No hay colisiones entre tenants.
- Onboarding de un tenant nuevo arranca con un catálogo razonable
  según su profile, sin trabajo manual.
- Cuando un piloto futuro quiera oficios extra (subterránea,
  marítima, etc.), no impacta a los demás.
- Cumple la regla "code unique=True en multi-tenant es anti-pattern"
  del feedback de convenciones.

### Negativas
- Reportes cross-tenant que comparen "técnicos mecánicos por
  empresa" deben joinear por `code` y aceptar que el mismo `code`
  puede tener distinto `name` o no existir en una company.
- La M2M `User.specialties` tiene FK a una fila per-company, así
  que si en el futuro un usuario se transfiere de empresa hay que
  re-mapear sus oficios. Hoy los pilotos no contemplan transferencia
  cross-tenant — si aparece, hará falta una migración de datos.
- El admin Django muestra `Specialty` mezclando todos los tenants
  en una sola vista (filtrado por company en list_filter). Tolerable
  para PLATFORM_ADMIN; los Superintendents tenant no acceden al
  admin Django.

### Riesgos abiertos
- Si el wizard de onboarding (Phase 4) permite editar specialties
  antes de crear users, hay que asegurar idempotencia: re-llamar
  `ensure_default_specialties(company)` no debe duplicar ni
  reescribir filas existentes (ya cumplido — usa `get_or_create`).
- La UI tenant para gestionar specialties está diferida. Mientras
  tanto, agregar un oficio nuevo requiere intervención
  PLATFORM_ADMIN. Aceptable para los 3 pilotos actuales.

## Referencias

- [accounts/models.py](../../accounts/models.py) — modelo `Specialty`.
- [accounts/specialties.py](../../accounts/specialties.py) — helper de seed.
- [accounts/migrations/0009_specialty_per_company_schema.py](../../accounts/migrations/0009_specialty_per_company_schema.py)
- [accounts/migrations/0010_specialty_per_company_data.py](../../accounts/migrations/0010_specialty_per_company_data.py)
- [accounts/migrations/0011_specialty_per_company_finalize.py](../../accounts/migrations/0011_specialty_per_company_finalize.py)
- Seeds: [core/management/commands/seed_chancado_demo.py](../../core/management/commands/seed_chancado_demo.py),
  [seed_sanitaria_demo.py](../../core/management/commands/seed_sanitaria_demo.py),
  [seed_airport_demo.py](../../core/management/commands/seed_airport_demo.py).

# SMOKE-PHASE-1 — Fundaciones del refactor

> Manual de smoke test para validar que la rama
> `refactor/phase-1-foundations` cumple los objetivos antes de mergear
> a `main`.
>
> **Tiempo estimado:** 25–30 minutos.
> **Criterio de aprobación:** todas las pruebas pasan + cero errores
> en consola del browser.

---

## Setup previo

```bash
# 1) Migraciones aplicadas
python manage.py migrate

# 2) Seeds + grants extra de E2E
python manage.py seed_phase1_e2e --reset

# 3) Backend en :8000
python manage.py runserver 8000

# 4) Frontend en :5173 (dev) o :4173 (preview)
cd frontend
npm run dev   # o: npm run build && npm run preview
```

Tres tenants demo disponibles tras el seed:

| Tenant | Code | Profile             | Password       |
|--------|------|---------------------|----------------|
| MDN    | MDN  | MINING_CRUSHING     | `DemoLocal2026!`|
| AUS    | AUS  | WATER_UTILITY       | `DemoLocal2026!`    |
| CCP    | CCP  | FACILITY_MANAGEMENT | `DemoLocal2026!`    |

---

## Prueba 1 — Sidebar combinado para SUPERVISOR + grant PLANNER

**Objetivo:** validar Bloque 1.B (multi-rol con UserRoleMembership).

1. Login con `supervisor.hvac.ccp` / `DemoLocal2026!`.
2. En el sidebar deberían aparecer simultáneamente:
   - "Procedimientos", "Planes", "Planificación", "Taxonomía fallas",
     "Inventario", "Reportes", "Modos de falla", "Historial Checklist",
     "Paradas" — items que ya ve un SUPERVISOR.
   - **"Cuadrillas"** — item exclusivo de PLANNER+ (visible solo
     porque tiene un grant PLANNER activo).
3. Login con `supervisor.elec.ccp` / `DemoLocal2026!` (sin grants).
4. **"Cuadrillas" NO aparece** en el sidebar.

**OK si:** ambos comportamientos se cumplen.
**FAIL si:** "Cuadrillas" aparece para `supervisor.elec.ccp`, o no
aparece para `supervisor.hvac.ccp` → reportar como regresión de 1.B.

> **NOTA — colisión de vista per-rol (known issue):** cuando un
> usuario con grants navega a un item con colisión de ruta (hoy:
> `/dashboard` y `/planning`), prevalece la vista del rol primario,
> no la del rol que el grant le habilita. Comportamiento conocido
> y aceptado para Phase 1; se resuelve en Phase 3 con un
> role-switcher dedicado en el header. Workaround temporal:
> navegar directamente a la URL del rol no-primario cuando exista
> ruta hermana (ej. desktop vs mobile). Detalle completo en
> [docs/known-issues/PHASE-1-ROLE-COLLISION.md](../known-issues/PHASE-1-ROLE-COLLISION.md);
> spec de la solución en
> [docs/design/ROLE-SWITCHER-SPEC.md](../design/ROLE-SWITCHER-SPEC.md).

---

## Prueba 2 — Tenant FACILITY_MANAGEMENT — banner + módulos

**Objetivo:** validar Bloque 1.C (industry profile facility).

1. Login con `superintendente.ccp` / `DemoLocal2026!`.
2. En `/dashboard`:
   - El **banner industria** muestra:
     - Icono `apartment`.
     - Título "Gestión de Instalaciones".
     - Subtítulo con vocabulario facility ("chillers, ascensores,
       sistema CI, generadores").
     - 4 KPI cards (MTBF, MTTR, % no programado, # equipos) con
       targets típicos del sector (`> 2.000 h`, `< 2 h`, `< 10%`).
3. En el sidebar:
   - **"Paradas" (Shutdowns) SÍ aparece** — facility con mantenciones
     anuales tipo shutdown.
   - **"Lubricación" NO aparece** — diferida a checklist, no es
     módulo formal.
4. Cambiar idioma a English: el banner pasa a "Facility Management".
   Cambiar a Português: "Gestão de Instalações".

**OK si:** todos los puntos se cumplen.
**FAIL si:** banner ausente o con keys de mining/water; módulos
inconsistentes con `industryProfiles.ts`.

---

## Prueba 3 — UserRoleMembership con vencimiento

**Objetivo:** validar el campo `valid_until` y la propagación a
`effective_roles`.

1. Login con `superintendente.ccp` / `DemoLocal2026!`.
2. Ir a Django admin (`/admin/`) → Accounts → User role memberships.
3. Crear un grant nuevo: `tecnico1.ccp` con role `SUPERVISOR`,
   `valid_from` = hoy, `valid_until` = mañana.
4. Logout. Login con `tecnico1.ccp` / `DemoLocal2026!`.
5. **Hoy:** el sidebar muestra ítems exclusivos de SUPERVISOR
   (Procedimientos, Planes, Reportes, etc.).
6. (Manual / opcional) Cambiar la fecha del sistema a 2 días futuros
   o editar el grant para forzar `valid_until = ayer`.
7. Login otra vez con `tecnico1.ccp`.
8. **Mañana ya no:** el sidebar vuelve al set de TECHNICIAN.

**OK si:** el `valid_until` filtra el grant sin necesidad de revocar
manualmente.

---

## Prueba 4 — Aislamiento cross-tenant de predictive trends

**Objetivo:** validar Bloque 1.A.1 (HasCompanyAccess + guard explícito
en `predictive_trends_view`).

```bash
# 1) Login como CCP y guardar token
TOKEN_CCP=$(curl -s -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"superintendente.ccp","password":"DemoLocal2026!"}' \
  | jq -r .access)

# 2) Login como MDN y obtener un equipment ID de su tenant
TOKEN_MDN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"carlos.munoz","password":"DemoLocal2026!"}' \
  | jq -r .access)

EQ_MDN=$(curl -s -H "Authorization: Bearer $TOKEN_MDN" \
  "http://localhost:8000/api/v1/equipment/?page_size=1" \
  | jq -r '.results[0].id')

# 3) CCP intenta leer trends de un equipo de MDN → debe ser 404
curl -s -o /dev/null -w "Cross-tenant trends: %{http_code}\n" \
  -H "Authorization: Bearer $TOKEN_CCP" \
  "http://localhost:8000/api/v1/predictive/trends/?equipment=$EQ_MDN"
```

**OK si:** la última línea imprime `Cross-tenant trends: 404`.
**FAIL si:** 200 (datos leakeados), 403 (semántica errónea — no es
"forbidden", el equipo no existe para ese tenant), o 500.

---

## Prueba 5 — `unique_together (scope, code)` en multi-tenant

**Objetivo:** validar Bloque 1.A.3 (5 modelos con `code` unique
globalmente migrados a per-tenant) + el comportamiento equivalente
para `Equipment.code` (sin DB-level constraint pero validado en
serializer per-tenant).

El test usa `CHP-001`, que el seed crea simultáneamente en MDN
**y** en ANDINA — dos tenants reales con el mismo code. Si CCP
también puede crearlo, queda demostrado que la unicidad es
per-tenant.

```python
# python manage.py shell
from assets.models import Equipment
from core.models import Company

# Pre-condición: CHP-001 ya existe en MDN y ANDINA
print('Antes:')
for c in ['MDN', 'ANDINA', 'CCP']:
    n = Equipment.objects.filter(
        code='CHP-001', area__division__company__code=c,
    ).count()
    print(f'  {c}: {n}')

# Crear CHP-001 en CCP
ccp = Company.objects.get(code='CCP')
ccp_area = ccp.divisions.first().areas.first()
new_eq = Equipment.objects.create(
    area=ccp_area, code='CHP-001',
    name='Test multi-tenant - CHP en CCP',
    criticality='MEDIUM',
)
print(f'\nOK: creado UUID={new_eq.id}')

# Pos-condición: 3 UUIDs distintos para el mismo code
print('\nDespués:')
for c in ['MDN', 'ANDINA', 'CCP']:
    for eq in Equipment.objects.filter(
        code='CHP-001', area__division__company__code=c,
    ):
        print(f'  {c}: {eq.id}')

# Cleanup
new_eq.delete()
print('\nCleanup: CHP-001 de CCP eliminado')
```

**OK si:** "Antes" muestra `MDN: 1, ANDINA: 1, CCP: 0` →
`create()` retorna sin error → "Después" muestra los 3 tenants
con UUIDs distintos.
**FAIL si:** `create()` levanta `IntegrityError` (regresión —
unique constraint global volvió a aparecer).

---

## Prueba 6 — Audit log captura cambios en `SapConfiguration`

**Objetivo:** validar Bloque 1.A.4 (`SapConfiguration` registrado en
audit log).

### Vía UI (más natural)

Requiere los admin registrations de `SapConfiguration` y `AuditLog`
(commit que cierra Phase 1; antes de eso, la pestaña no aparecía).

1. Login en `/admin/` como PLATFORM_ADMIN.
2. **Sap connector → Sap configurations** → click en la entry de AUS.
   Si no existe, crear una con `base_url='https://demo.sap.example.com/odata/'`,
   `enabled=False`. Guardar.
3. Editar la misma entry — togglear `enabled` o cambiar `sap_client`.
   Guardar.
4. **Core → Audit logs** → filtrar por `entity type = SapConfiguration`.
5. **Debe aparecer una entry** `UPDATE` con el diff y el usuario.

### Vía Django shell (alternativa rápida sin UI)

```python
# python manage.py shell
from sap_connector.models import SapConfiguration
from core.models import AuditLog, Company

aus = Company.objects.get(code='AUS')
config, _ = SapConfiguration.objects.get_or_create(
    company=aus,
    defaults={
        'enabled': False,
        'base_url': 'https://demo.sap.example.com/odata/',
    },
)

before = AuditLog.objects.filter(entity_type='SapConfiguration').count()
config.enabled = not config.enabled
config.save()
after = AuditLog.objects.filter(entity_type='SapConfiguration').count()

print(f'Delta de audit entries: +{after - before}')
last = AuditLog.objects.filter(
    entity_type='SapConfiguration',
).order_by('-created_at').first()
if last:
    print(f'  action: {last.action}')
    print(f'  user: {last.user}')
    print(f'  changes: {last.changes}')
```

**OK si:** Delta = +1 con action `UPDATE` y `changes` mostrando
el diff de `enabled`.
**FAIL si:** Delta = 0 → el `register_audit_model(SapConfiguration)`
de 1.A.4 no quedó enganchado en `sap_connector/apps.py`.

---

## Prueba 7 — CI E2E verde

**Objetivo:** validar Bloque 1.D (testing infrastructure).

1. Push de la rama a GitHub: `git push origin refactor/phase-1-foundations`.
2. Esperar al workflow `E2E` corriendo en chromium (~5–8 min).
3. Verificar:
   - El job pasa con `7 passed` en chromium.
   - El artifact `playwright-report` está disponible.
4. Adicional (local, opcional, ~2 min):
   ```bash
   python manage.py seed_phase1_e2e
   # Ya con backend en :8000 y vite preview en :4173:
   cd frontend
   E2E_BASE_URL=http://127.0.0.1:4173 \
     npx playwright test --project=chromium tests/e2e/phase-1/
   ```

**OK si:** local: `7 passed`. CI: `e2e` job en verde.
**FAIL si:** cualquier spec falla — investigar contra
[playwright-report HTML](../../frontend/playwright-report/index.html).

---

## Cierre del smoke

- [ ] Prueba 1 ✅ Multi-rol funcional
- [ ] Prueba 2 ✅ FACILITY_MANAGEMENT con banner + módulos correctos
- [ ] Prueba 3 ✅ UserRoleMembership con `valid_until`
- [ ] Prueba 4 ✅ Aislamiento cross-tenant en predictive
- [ ] Prueba 5 ✅ `unique_together (scope, code)` permite mismo code en tenants distintos
- [ ] Prueba 6 ✅ Audit log captura SapConfiguration
- [ ] Prueba 7 ✅ CI E2E verde + local 7/7

Ningún error en consola del browser durante los flujos de UI.

Si las 7 pruebas pasan, Phase 1 está lista para merge a `main`.
Próximo paso: abrir nueva sesión con
[PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md](../PHASE-PROMPTS/PROMPT-PHASE-2-PROCEDURE-MEASUREMENT.md).

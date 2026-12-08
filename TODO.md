# TODO — Sentinel CMMS (deuda técnica + hardening post-ANDINA)

> **Cómo usar este documento:**
> 1. Copia el bloque "Prompt para nueva sesión" (más abajo) como mensaje inicial en una nueva sesión de Claude Code.
> 2. Cada tarea está auto-contenida con archivo, contexto, acción y criterio de cierre.
> 3. Marca el checkbox `[x]` y agrega `<commit-hash>` + `YYYY-MM-DD` cuando cierres una tarea.
> 4. Pueden ejecutarse en cualquier orden y atravesar varias sesiones — el documento es el estado.
>
> **Contexto:** las 9 etapas funcionales (Etapas 0..9 backend/frontend + Etapas A..E del upgrade pre-pilot) están cerradas. Onboarding ANDINA V1..V5 verde end-to-end al 2026-04-25. **Etapa SAN** (perfil sanitaria + tenant Aguas del Valle Demo) cerrada al 2026-04-29 — ver sección al final. Lo que queda aquí es **deuda técnica preventiva** descubierta durante la sesión de cierre del onboarding + tests meta para bloquear regresiones.
>
> **Última actualización:** 2026-04-29.

---

## Prompt para nueva sesión

```
Estoy trabajando en Sentinel CMMS (Django 5 + DRF + Vue 3 + Quasar 2). En la
raíz del repo hay un TODO.md con tareas pendientes de hardening + deuda
técnica, agrupadas en 4 secciones (backend, frontend, demo automation, infra).

Antes de codear:
1. Lee TODO.md completo para ver qué está marcado [x] y qué falta.
2. Lee tu memoria persistente (feedback_sentinel_cmms_conventions y
   project_sentinel_cmms) — ya contiene las convenciones del repo
   (rutas /api/v1/auth/*, multi-tenant scoping, register_audit_model en
   AppConfig.ready(), `npm run typecheck` no `npm run lint`, fail-fast con
   expectToastPositive en demo-onboarding, etc.).
3. Propón qué tarea o grupo de tareas vas a tomar y un plan de alto nivel.
   Espera mi OK antes de implementar.

Reglas:
- Una tarea = un commit (o pocos commits relacionados). NO mezclar áreas.
- Tests: cada cambio backend mantiene los 5 escenarios mínimos del repo
  (happy / permiso denegado / aislamiento multi-tenant / validación / audit).
- `python manage.py test <app> --keepdb` debe quedar en verde.
- `cd frontend && npm run typecheck && npm test` debe quedar en verde.
- Migraciones aditivas. Si una tarea exige migración, usar el patrón
  `printf "1\n\n" | python manage.py makemigrations <app> --name <desc>`.
- Al cerrar una tarea: marcar [x] en TODO.md + agregar commit-hash + fecha.
- Si descubres deuda nueva durante el trabajo: agregarla como tarea nueva
  al final de la sección que corresponda (no parchear in-place).
- Si una entrada del LOG-DEBUG quedó RESUELTA por un commit posterior pero
  sin marcarse, marcarla en el mismo commit que cierra la tarea relacionada.

Reporta al final del trabajo: qué tareas cerraste, hash de commits, salida
de tests.
```

---

## Estado global

| # | Sección | Tarea | Prioridad | Estado | Commit |
|---|---|---|---|---|---|
| 1.1 | Backend | Auditar `code unique=True` global en 7 modelos multi-tenant | 🔴 high | [ ] | |
| 1.2 | Backend | Test meta: bloquear `code unique=True` en multi-tenant | 🔴 high | [ ] | |
| 1.3 | Backend | Test meta: serializers write cubren `required` del modelo | 🟠 medium | [ ] | |
| 1.4 | Backend | Test meta: serializers exponen `is_active` | 🟠 medium | [ ] | |
| 1.5 | Backend | Management command `seed_predictive_techniques` | 🟠 medium | [ ] | |
| 1.6 | Backend | Management command `seed_demo_taxonomy` (FailureCode/Cause/Remedy) | 🟠 medium | [ ] | |
| 1.7 | Backend | Fix admin companies filter `?code=` ignorado | 🟡 low | [ ] | |
| 2.1 | Frontend | Migrar `ROLE_OPTIONS` a `{label, value}` traducidos | 🟡 low | [ ] | |
| 2.2 | Frontend | Marcar `Aplicación` required en form Lubricant | 🟡 low | [ ] | |
| 2.3 | Frontend | Form de MP exponer `location_description` | 🟡 low | [ ] | |
| 2.4 | Frontend | Ocultar FAB Asistente IA cuando hay dialog/form activo | 🟠 medium | [ ] | |
| 2.5 | Frontend | Escapar `@` en strings i18n + lint regex en CI | 🟡 low | [ ] | |
| 3.1 | Demo | `data-testid` en forms de admin/settings para Playwright | 🟡 low | [ ] | |
| 3.2 | Demo | preflight onboarding auto-detecta puerto Vite | 🟡 low | [ ] | |
| 3.3 | Demo | Documentar convención fail-fast con `expectToastPositive` | 🟡 low | [ ] | |
| 4.1 | Infra | Reemplazar LocMemCache por Redis en dev | 🟠 medium | [x] | a definir · 2026-04-29 |
| 5.1 | Mantenimiento | Auditar LOG-DEBUG: marcar workarounds resueltos en commits posteriores | 🟡 low | [ ] | |

**Sugerencia de orden de ejecución:** 1.1 → 1.2 (relacionadas) → 1.3 → 1.4 (tests meta juntos) → 4.1 (desbloquea iteración local más rápida) → 1.5 + 1.6 (seeds) → 2.x (frontend polish, agrupable en un commit) → 3.x (demo, agrupable) → 1.7 + 5.1 (cleanup).

---

## 1. Backend hardening

### 1.1 Auditar `code unique=True` global en 7 modelos multi-tenant — 🔴 high

**Contexto:** durante V1..V5 del onboarding ANDINA encontramos el anti-patrón "code unique=True global" en `Equipment.code` (commit c724b97), `Equipment.qr_code` (mismo) y `MeasurementPoint.code` (commit 398d292). Los 3 rompían el aislamiento multi-tenant: con `seed_chancado_demo` poblado en MDN, los 16 codes que pedía ANDINA ya existían → 16/16 conflicts.

Auditoría preventiva con grep encontró 7 ocurrencias más:

```
maintenance/models.py:83        code = CharField(unique=True)
lubrication/models.py:68        code = CharField(unique=True)  # LubricationPoint
lubrication/models.py:96        code = CharField(unique=True)  # LubricationRoute
core/models.py:30               code = CharField(unique=True)  # ojo: Company SÍ es global
shutdowns/models.py:46          code = CharField(unique=True)
predictive/models.py:43         code = CharField(unique=True)  # PredictiveTechnique (ya validado per-tenant en serializer; modelo sigue mal)
predictive/models.py:234        code = CharField(unique=True)  # ScadaSourceSystem o similar
```

**Acción:** para cada uno:
1. Verificar si es multi-tenant (FK directa o indirecta a `Company`).
2. Si lo es: quitar `unique=True` del field + agregar validación per-tenant en el serializer write (helper estilo `_exists_in_company` de `EquipmentWriteSerializer`).
3. Migración aditiva.
4. Tests: happy + colisión cross-tenant (debe pasar) + colisión same-tenant (debe fallar 400).

**Excepciones esperadas:** `Company.code` debe seguir siendo unique global (es el tenant identifier). Cualquier catálogo realmente global (`UnitOfMeasure` ya es así) puede mantener `unique=True`.

**Beneficio:** elimina la categoría completa de bugs cross-tenant silenciosos que vuelven en cada onboarding nuevo.

**Estado:** [ ]

**Commit sugerido:** `fix(multi-tenant): scope <model>.code uniqueness per-company across <N> models`

---

### 1.2 Test meta: bloquear `code unique=True` en multi-tenant — 🔴 high

**Contexto:** complemento de 1.1. En vez de re-encontrar el anti-patrón cuando un cliente pega contra él, captarlo en CI.

**Acción:** crear `core/tests/test_meta_conventions.py` con:

```python
def test_no_global_unique_code_on_multitenant_models(self):
    """Cada modelo con FK directa o indirecta a Company NO debe tener
    fields unique=True (excepto id). Si necesita unicidad debe usar
    UniqueConstraint con company en condition o validar en serializer.
    """
    from django.apps import apps
    for model in apps.get_models():
        if not _is_multitenant(model):
            continue
        for field in model._meta.get_fields():
            if not hasattr(field, 'unique'):
                continue
            if field.primary_key or not field.unique:
                continue
            if (model, field.name) in MULTITENANT_UNIQUE_ALLOWLIST:
                continue
            self.fail(
                f"{model.__name__}.{field.name} es unique=True global pero el "
                f"modelo es multi-tenant. Quitar `unique=True` y validar "
                f"per-tenant en el serializer."
            )
```

`_is_multitenant(model)` recorre el grafo de FKs buscando `core.Company` (en cualquier nivel). Mantener un `MULTITENANT_UNIQUE_ALLOWLIST` chico para excepciones documentadas.

**Bloquea:** depende de 1.1 (limpieza primero, después candado).

**Estado:** [ ]

**Commit sugerido:** `test(core): meta-test bloquea unique=True global en modelos multi-tenant`

---

### 1.3 Test meta: serializers write cubren `required` del modelo — 🟠 medium

**Contexto:** `MeasurementPoint.location_description` era required en el modelo pero `EquipmentPredictiveTab.vue` no lo exponía. El backend serializer SÍ lo incluía en `Meta.fields`, pero el form Vue no proveía input → MPs no se podían crear desde la UI. Mismo gap con `LubricantCatalog.application` (form sin asterisco required).

Este test no captura el lado Vue (eso requiere otro nivel de validación), pero captura el lado backend: que el serializer write incluya todos los `required` del modelo.

**Acción:** en `core/tests/test_meta_conventions.py`:

```python
def test_write_serializer_covers_required_model_fields(self):
    for serializer_cls in _all_write_serializers():
        model = serializer_cls.Meta.model
        declared = set(serializer_cls.Meta.fields) | set(getattr(serializer_cls.Meta, 'read_only_fields', []))
        for field in model._meta.fields:
            if not field.editable or field.has_default() or field.blank or field.null:
                continue
            if field.name in declared:
                continue
            self.fail(f"{serializer_cls.__name__} omite required field '{field.name}' de {model.__name__}")
```

`_all_write_serializers()` itera subclasses de `serializers.ModelSerializer` cuyo nombre termina en `WriteSerializer` o `CreateSerializer`/`UpdateSerializer` (convención del repo).

**Estado:** [ ]

**Commit sugerido:** `test(core): meta-test write serializers cubren required del modelo`

---

### 1.4 Test meta: serializers exponen `is_active` — 🟠 medium

**Contexto:** durante V1 del onboarding ANDINA se descubrió que `UserListSerializer` omitía `is_active` en sus `fields`, rompiendo el pool de técnicos en `/crew` (bug blocker). Auditoría manual encontró 2 serializers más con el mismo anti-patrón (`UserDetailSerializer`, `EquipmentListSerializer`). Fixes en commits `6a59fff` + `0f8cb48`.

El patrón es frágil: cualquier `ModelSerializer` nuevo cuyo modelo tenga `is_active` puede olvidarlo en `fields` y crear el mismo bug silencioso.

**Acción:** en `core/tests/test_meta_conventions.py`:

```python
def test_list_serializers_expose_is_active(self):
    for serializer_cls in _all_read_serializers():
        model = serializer_cls.Meta.model
        if not any(f.name == 'is_active' for f in model._meta.fields):
            continue
        if getattr(serializer_cls, '_skip_is_active_audit', False):
            continue
        fields = serializer_cls.Meta.fields
        if fields == '__all__':
            continue
        self.assertIn('is_active', fields,
            f"{serializer_cls.__name__} omite is_active aunque {model.__name__} lo declara")
```

Decorar serializers que deliberadamente lo omitan con `_skip_is_active_audit = True`.

**Estado:** [ ]

**Commit sugerido:** `test(core): meta-test serializers list exponen is_active`

---

### 1.5 Management command `seed_predictive_techniques` — 🟠 medium

**Contexto:** `PredictiveTechnique` es un catálogo per-tenant que NO tiene seed automático. Sin él, los `MeasurementPoint` no pueden setear FK technique. El demo lo workaround-ea con `flowPredictiveTechniques` que crea las 4 técnicas (VIB/TERM/OIL/ULT) vía UI, pero un cliente real que onboardea sin Playwright se queda sin técnicas.

**Acción:** crear `predictive/management/commands/seed_predictive_techniques.py`:

```python
class Command(BaseCommand):
    help = 'Seed las 4 técnicas predictivas estándar (VIB, TERM, OIL, ULT) para un tenant.'

    def add_arguments(self, parser):
        parser.add_argument('--company', required=True, help='Code de la company')

    def handle(self, *args, **options):
        # Idempotente: skip si ya existe la técnica con ese code en el tenant.
```

Las 4 técnicas estándar:
- `VIB` — Análisis de vibraciones (ISO 10816-3)
- `TERM` — Termografía (ASTM E1934)
- `OIL` — Análisis de aceite (ISO 4406)
- `ULT` — Ultrasonido estructural

Invocarlo desde:
- `reset_demo_andina_tenant` (o cualquier seed de tenant demo).
- Documentación de onboarding manual ("crear tenant → seed_predictive_techniques --company X").

**Estado:** [ ]

**Commit sugerido:** `feat(predictive): seed_predictive_techniques management command`

---

### 1.6 Management command `seed_demo_taxonomy` — 🟠 medium

**Contexto:** `v5-tech-daily.ts` solo abre OTs y las inicia, no las cierra, porque el dialog de "Completar OT" pide `failure_code`/`cause_code`/`remedy_code` obligatorios (Etapa A upgrade). Sin estos códigos en el tenant, no hay forma de cerrar OTs correctivas, ni desde UI ni desde Playwright. Bug ABIERTO en LOG-DEBUG 2026-04-22.

**Acción:** crear `maintenance/management/commands/seed_demo_taxonomy.py` con un set mínimo viable (3 de cada) basado en ISO 14224 que cubra el storyline del demo:

- FailureCode: `FM-LUB-01` (Sobrecalentamiento aceite), `FM-VIB-01` (Vibración excesiva), `FM-WEAR-01` (Desgaste manto/cóncavos)
- CauseCode: `CA-LUB-01` (Filtro saturado), `CA-VIB-01` (Desbalance), `CA-WEAR-01` (Desgaste normal)
- RemedyCode: `RM-LUB-01` (Cambio filtro + análisis), `RM-VIB-01` (Balanceo), `RM-WEAR-01` (Cambio revestimiento)

Idempotente. Per-tenant. Invocar desde `reset_demo_andina_tenant` y `seed_chancado_demo`.

**Bonus (opcional, otro commit):** una vez sembrados los códigos, extender `v5-tech-daily.ts` para que cierre al menos una OT con clasificación. Permite grabar V6: "supervisor revisa cierre semanal con Pareto de modos de falla".

**Estado:** [ ]

**Commit sugerido:** `feat(maintenance): seed_demo_taxonomy management command (ISO 14224 mini-set)`

---

### 1.7 Fix admin companies filter `?code=` ignorado — 🟡 low

**Contexto:** LOG-DEBUG 2026-04-22 — `GET /api/v1/admin/companies/?code=ANDINA` ignora el filtro y devuelve todas las companies. El demo lo workaround-ea trayendo todas y filtrando en cliente. Trivial pero queda raro.

**Acción:** en `core/admin_views.py` (CompaniesAdminViewSet o similar), agregar `filterset_class` o `filter_backends = [DjangoFilterBackend]` con `filterset_fields = ['code', 'industry', 'industry_profile']`. Asegurar que `django-filter` está en `INSTALLED_APPS`.

Test: `GET /api/v1/admin/companies/?code=MDN` devuelve solo MDN.

**Estado:** [ ]

**Commit sugerido:** `fix(admin): companies endpoint respeta ?code= filter`

---

## 2. Frontend UX/UI polish

> **Nota:** las 5 tareas de esta sección son pequeñas y se pueden agrupar en un solo commit `fix(frontend): UX polish post-ANDINA onboarding` si se hacen en una misma sesión.

### 2.1 Migrar `ROLE_OPTIONS` a `{label, value}` traducidos — 🟡 low

**Archivo:** [frontend/src/pages/team/TeamManagementPage.vue:26-32](frontend/src/pages/team/TeamManagementPage.vue#L26-L32)

**Contexto:** hoy `ROLE_OPTIONS` es `UserRole[]` crudo (`['SUPERINTENDENT', 'PLANNER', 'SUPERVISOR', 'TECHNICIAN', 'VIEWER']`). El `q-select` renderiza estos enum strings como labels visibles en inglés/técnico. Cualquier futuro test Playwright o integración externa sufre la disambiguación (ya pasó: commit f727825).

**Acción:**
- Convertir `ROLE_OPTIONS` en `[{ label: t('roles.SUPERVISOR'), value: 'SUPERVISOR' }, ...]`.
- Agregar claves `roles.<ROLE>` en `i18n/es.json`, `en.json`, `pt.json`.
- Asegurar `emit-value` + `map-options` en el `q-select`.
- Agregar `data-testid="team-role-select"`.

**Estado:** [ ]

---

### 2.2 Marcar `Aplicación` required en form Lubricant — 🟡 low

**Archivo:** `frontend/src/pages/lubrication/LubricantCatalogPage.vue` (o el dialog inline).

**Contexto:** `LubricantCatalog.application` es `CharField` required en backend pero el form Vue no lo marca con `*` ni tiene `:rules="[required]"`. Cualquier usuario que llena el form sin "Aplicación" recibe 400 silente.

**Acción:**
- Label `"Aplicación *"` en lugar de `"Aplicación"`.
- `:rules="[(v: string) => !!v || 'Requerido']"` al `<q-input>`.

**Estado:** [ ]

---

### 2.3 Form de MP exponer `location_description` — 🟡 low

**Archivo:** `frontend/src/pages/equipment/EquipmentPredictiveTab.vue` (dialog de MP).

**Contexto:** `MeasurementPoint.location_description` ahora es opcional en backend (default `''`), pero la idea original era que el técnico describa dónde se toma la medición ("oído lateral motor reductor"). Útil para UX del técnico en campo.

**Acción:** agregar:
```html
<q-input v-model="form.location_description" label="Ubicación / descripción" type="textarea" outlined dense />
```

**Estado:** [ ]

---

### 2.4 Ocultar FAB Asistente IA cuando hay dialog/form activo — 🟠 medium

**Archivo:** `frontend/src/components/ai/AiAgentFab.vue` (o equivalente).

**Contexto:** el FAB `.q-btn--fab.ai-fab` tiene `position:fixed` bottom-right en CADA página. Coincide con el área del botón "Guardar" del card form, interceptando los clicks. El demo lo oculta temporalmente con `display:none` antes del click forzado, pero un usuario humano también pierde área de click útil.

**Acción:** en el componente del FAB, watch a un `pinia store` o event bus que dispare cuando hay un `<q-dialog>` activo o un `<q-form>` en página con `dirty`. Esconder el FAB en esos casos.

Implementación sugerida: store `useUiOverlayStore` con `dialogStack: number` y `formActive: boolean`. Los wrapping dialogs/forms emiten al montarse/desmontarse. El FAB está oculto si `dialogStack > 0 || formActive`.

**Estado:** [ ]

---

### 2.5 Escapar `@` en strings i18n + lint regex en CI — 🟡 low

**Contexto:** keys del bundle i18n con `@` no escapado disparan errores de compilation de vue-i18n:
```
Message compilation error: Invalid linked format
1  |  Viscosidad @40°C
   |              ^
```
Visibles en consola del browser. No bloquea pero ensucia y vue-i18n puede colgar la interpolación en algunos paths.

**Acción:**
1. `git grep -nE '"[^"]*@[^"]*"' frontend/src/i18n/*.json` para listar las keys afectadas.
2. Reemplazar por `\\@` (escape de vue-i18n) o cambiar el texto a `"a 40°C"` / `"40 °C"`.
3. Agregar check en CI (script en `package.json` o step en GitHub Actions): `! grep -nE '"[^"]*[^\\]@[^"]*"' frontend/src/i18n/*.json` debe retornar exit 0 con 0 matches.

**Estado:** [ ]

---

## 3. Demo automation hardening

### 3.1 `data-testid` en forms de admin/settings para Playwright — 🟡 low

**Contexto:** durante V1 del onboarding, el form de SCADA sources requirió adivinar labels por el string i18n (`'Puerto entrada'` vs `'Puerto de entrada'` — fallaba sin error explícito por el `.catch(() => {})` envolvente). Agregar `data-testid` a los inputs elimina la fragilidad del matching por label.

Solo se hizo para los inputs de turno en `ShiftListPage` (`data-testid="shift-start-time"` / `"shift-end-time"`). El resto de los forms del demo siguen dependiendo de labels.

**Acción:** auditar `demo-automation/scripts/onboarding/*.ts` y para cada label que use `fillLabeled` o `humanSelectOption`, agregar un `data-testid` correspondiente en el componente Vue. Convención: `data-testid="<pagina>-<campo>"` (ej: `team-role`, `scada-source-code`, `equipment-criticality`). En paralelo, actualizar el script para preferir el testid sobre el label.

**Estado:** [ ]

---

### 3.2 preflight onboarding auto-detecta puerto Vite — 🟡 low

**Archivo:** `demo-automation/scripts/onboarding/preflight.ts`.

**Contexto:** el default rígido de `SENTINEL_URL=http://localhost:5173` causa un login 404 cuando Vite sube al 5174 (otro proceso ocupa 5173). Workaround actual: setear `SENTINEL_URL` manualmente.

**Acción:** probar 5173, 5174, 5175 en orden hasta encontrar uno que responda HTML con `<title>Sentinel CMMS` (o el meta tag del proyecto). Loguear el puerto detectado y setear `config.baseUrl` en runtime.

**Estado:** [ ]

---

### 3.3 Documentar convención fail-fast con `expectToastPositive` — 🟡 low

**Archivo:** `demo-automation/README.md` o `demo-automation/scripts/onboarding/README.md`.

**Contexto:** durante V1..V5 reemplazamos decenas de `await waitForToast(...).catch(() => {})` por `expectToastPositive` (helper). El patrón viejo silenciaba 400s del backend; el nuevo lanza con el texto del toast negativo.

**Acción:** agregar sección "Convenciones" al README:

```
Después de cada `clickButton('Guardar')` que persiste un recurso,
usar `await expectToastPositive(page)` en lugar de
`await waitForToast(page, 'any').catch(() => {})`. El catch silencia
errores 400 del backend y los recursos no se persisten sin que nada
en el log lo evidencie.
```

Bonus: lint script en `demo-automation/package.json` que falle si encuentra `waitForToast(...).catch(() => {})` en `scripts/onboarding/`.

**Estado:** [ ]

---

## 4. Infra dev

### 4.1 Reemplazar LocMemCache por Redis en dev — 🟠 medium ✅ 2026-04-29

**Archivo:** `sentinel_cmms/settings.py` (bloque `CACHES`).

**Contexto:** LOG-DEBUG 2026-04-21 — el `AuthBurstThrottle` queda colgado ~45 min en LocMemCache porque `cache.clear()` desde `manage.py shell` no afecta al `runserver` (cada proceso tiene su propia instancia de memoria). Resultado: si hiteas el rate limit durante una sesión de Playwright, hay que reiniciar el runserver para destrabarlo.

**Implementación final:** opt-in por env var, no se fuerza Redis al dev.
- Si `REDIS_URL` está seteado en `.env` → `RedisCache` apuntando a esa URL.
- Si no → fallback a `LocMemCache` (default histórico, no rompe a quienes no tengan Redis).
- Convención: DB 0 = Celery broker/result, DB 1 = Django cache (separa para que `redis-cli -n 1 FLUSHDB` no toque colas Celery).
- `.env.example` documenta el patrón con `docker run --name sentinel-redis -p 6379:6379 -d redis:7-alpine`.

**Cómo destrabar throttle ahora con Redis:**
```bash
redis-cli -n 1 FLUSHDB
```

**Estado:** [x] commit a definir · 2026-04-29

---

## 5. Mantenimiento de bitácora

### 5.1 Auditar LOG-DEBUG: marcar workarounds resueltos en commits posteriores — 🟡 low

**Archivo:** [docs/LOG-DEBUG.md](docs/LOG-DEBUG.md).

**Contexto:** algunas entradas marcadas WORKAROUND ya tienen un fix definitivo en commits posteriores que no quedó marcado en la entrada original. Por ejemplo, `q-time mask` (línea 71) y `q-dialog backdrop` (línea 114) tienen entradas posteriores marcando RESUELTO 2026-04-25 (líneas 285 y 314), pero las entradas viejas siguen como WORKAROUND.

**Acción:** revisar las entradas WORKAROUND/ABIERTO de LOG-DEBUG y para cada una verificar:
1. Si hay entrada posterior marcando RESUELTO con commit, copiar el `RESUELTO <hash>` a la entrada original (mantener append-only: no borrar la línea WORKAROUND, agregar línea "**Estado:** RESUELTO <hash> (ver entrada YYYY-MM-DD más abajo)").
2. Si no, validar manualmente con `git log --all --grep <slug>` si hay un fix que se nos escapó.

Entradas a revisar:
- 2026-04-22 q-time mask (línea 29) — probablemente RESUELTO 2026-04-25 a870a42 (ver línea 285)
- 2026-04-22 q-dialog backdrop (línea 75) — probablemente RESUELTO 2026-04-25 (ver línea 314)
- 2026-04-22 Vite puerto 5173 (línea 118) — relacionado con tarea 3.2
- 2026-04-22 admin companies ?code= (línea 150) — relacionado con tarea 1.7
- 2026-04-21 Auth throttle LocMemCache (línea 175) — relacionado con tarea 4.1
- 2026-04-22 SU-04 captura (línea 213) — depende de 4.1
- 2026-04-22 Playwright "Editar" selector (línea 234)

**Beneficio:** la bitácora deja de mostrar bugs como activos cuando ya están cerrados. Sirve mejor para auditoría del estado real del sistema.

**Estado:** [ ]

**Commit sugerido:** `docs(debug): marcar workarounds resueltos en commits posteriores`

---

## Convenciones del repo (recordatorio)

Estas convenciones están en tu memoria persistente (`feedback_sentinel_cmms_conventions`). Reléelas si necesitas refresco; aquí solo lo crítico para no equivocarse:

- **Multi-tenant:** `get_queryset()` filtra por `company_id`. `perform_create` inyecta `company`. Serializer no expone `company` como escribible. `validate_<fk>()` rechaza FKs cross-company.
- **Audit:** registrar el modelo en `AppConfig.ready()` con `core.audit.register_audit_model(Model)`. NO tocar `core.audit.install_audit_signals`. Para cambios semánticos: `core.audit.log_change(instance, action, changes=...)`.
- **Tests backend:** los 5 mínimos por endpoint nuevo (happy / permiso denegado / aislamiento multi-tenant / validación / audit).
- **Migraciones con `auto_now_add`/`auto_now` sobre tabla con datos:** `printf "1\n\n" | python manage.py makemigrations <app> --name <desc>`.
- **Tests:** `python manage.py test <app> --keepdb` (la DB de test persiste en Postgres/Windows; `--keepdb` evita re-crearla).
- **Frontend:** estructura `api/<res>.ts` → `stores/<res>.ts` → `pages/<res>/<Name>Page.vue`. Patrón tabla+dialog: `AreasAdmin.vue`. Linter: `npm run typecheck` (NO existe `npm run lint`).
- **i18n:** keys en los 3 locales (`es.json`, `en.json`, `pt.json`). Nunca hardcodear strings del sidebar.
- **Demo automation:** después de `clickButton('Guardar')` usar SIEMPRE `expectToastPositive`. Nunca `waitForToast(...).catch(() => {})`.

---

## Bitácoras vivas (referencia, no editar desde aquí)

- [docs/LOG-DEBUG.md](docs/LOG-DEBUG.md) — bugs encontrados in the wild (append-only). Si descubres un bug nuevo durante una tarea, agrega entrada al final del archivo siguiendo el formato.
- Si descubres deuda técnica nueva (no urgente, no bug activo): agregarla como tarea nueva al final de la sección que corresponda **en este TODO.md**.

---

## Cierre

Cuando todas las tareas estén `[x]`:
1. Ejecutar `python manage.py test --keepdb` y `cd frontend && npm run typecheck && npm test` — todo verde.
2. Ejecutar el onboarding completo `cd demo-automation && npm run onboarding` con backend reset. Validar que sigue verde end-to-end.
3. Borrar este `TODO.md` o renombrarlo a `docs/_archive/TODO-2026-04-29-cerrado.md` con resumen de cambios al inicio.
4. Crear nuevo TODO solo si surge un nuevo eje de trabajo (no acumular ítems sueltos).

---

## Etapa SAN — Perfil sanitaria + tenant Aguas del Valle Demo ✅ 2026-04-29

Etapa atómica fuera del backlog de hardening. Ver spec completa en `docs/INSTRUCCIONES-PERFIL-SANITARIA.md`.

- [x] Backend: enum `Company.IndustryProfile.WATER_UTILITY` + `Industry.WATER_SANITATION` + migración aditiva `0007_add_water_utility_profile`.
- [x] Backend: `maintenance/ai_service.py` system prompt extendido con normativa chilena (NCh 409, DS N°90, DS N°50, SISS), equipos PTAP/PTAR, KPIs y fallas típicas.
- [x] Backend: `accounts/serializers.UserDetailSerializer` expone `company_industry_profile` para que el frontend filtre módulos sin un fetch extra.
- [x] Frontend: `frontend/src/config/industryProfiles.ts` mapping por profile + `isModuleEnabled()`. Para `WATER_UTILITY` oculta `lubrication` y `shutdowns`.
- [x] Frontend: `MainLayout.vue` filtra `TENANT_NAV` por `module` según `industry_profile` del usuario.
- [x] Frontend: `WaterUtilityDashboardSection.vue` con cards continuidad / ANRS / NCh 409 / RIL DS 90 / eficiencia energética / calidad por localidad / SISS reporting (datos placeholder coherentes con seed).
- [x] Frontend: `TenantWizardPage.vue` expone "Sanitaria — Agua Potable + Alcantarillado" como `WATER_UTILITY` y "Agua y Saneamiento" como industry.
- [x] Frontend: i18n `industry.WATER_UTILITY` + `water_utility.*` en es/en/pt.
- [x] Seed: `seed_sanitaria_demo` — tenant APA, 4 Divisions (Coyhaique, Puerto Aysén, Cochrane, Chile Chico), 12 Areas (PTAP+PTAR+RED por localidad), 112 Equipment, 16 Users, 24 MaintenancePlans, 25 SparePart, 4 Warehouses, ~50 SCADA readings, 5 Alerts (storyline cavitación bomba COY-101 + vibración soplador PAY-401 + filtro COY-501 + dosificador COC-601 + sello CCH-201).
- [x] Tests: 6 nuevos verdes (3 enum/profile + 2 system prompt + 1 smoke seed). Suites completas `core` + `maintenance` 79/79 verdes. Frontend 101/101 + typecheck OK.

**Lubricación NO se siembra** y queda **oculta** del sidebar para `WATER_UTILITY` (los lubricantes van como SparePart consumible). **Paradas Programadas tampoco se siembran** y también quedan ocultas — las paradas cortas se modelan como WO correctivas EMERGENCY. Decisión documentada en `docs/INSTRUCCIONES-PERFIL-SANITARIA.md` §1.

**Login post-deploy:** `superintendente.apa` / `DemoLocal2026!`.

**Commit:** `feat(water_utility): industry profile + tenant Aguas del Valle Demo seed` — pendiente al momento de escribir esta entrada.

**Pendientes derivados (NO bloqueantes):**
- Cálculo real de KPIs sanitarios (continuidad, ANRS, NCh 409, RIL DS 90, kWh/m³). Hoy son placeholders consistentes con seed. Etapa siguiente.
- Onboarding Playwright APA (versión sanitaria de V1..V5). Etapa siguiente.
- Reportería SISS automatizada (XML mensual). Etapa grande aparte si el cliente lo pide.
- Modelado de redes de distribución (presiones, caudales por sector, fugas). Hoy solo EBP/VRP/ESM como Equipment puntual.

---

## Etapa PLAN — Vista de planificación operacional (transversal a todos los industry_profile)

Feature transversal — disponible para todos los `industry_profile`. Spec completa en `docs/INSTRUCCIONES-PLANIFICACION-CALENDARIO.md`. Se entrega en 3 sub-etapas (A, B, C); cada sub-etapa se descompone en mini-commits ordenados general→particular.

### Sub-A — Lectura, asignación manual y proposals básico ✅ 2026-04-30

- [x] **A1** Modelos PlanningProposal + Notification + AutomationToken/AutomationWebhook + audit + admin — commit `de2e7db`
- [x] **A2** Endpoints lectura: calendar, availability, assignable-tasks (+ `IsSupervisorOrAbove`) — commit `e1d385e`
- [x] **A3** PATCH /planning/work-orders/<id>/schedule/ con permisos supervisor + If-Match + notifications WO_ASSIGNED/RESCHEDULED — commit `93ae829`
- [x] **A4** Proposals/ (list/create/apply/reject) + notifications/ (list/mark_read) + cron expirar (Celery beat) + routing same-/cross-division — commit `cce7576`
- [x] **A5** Frontend api/planning + api/notifications + Pinia stores + 11 tests Vitest — commit `ac57a56`
- [x] **A6** Frontend desktop PlanningPage + 8 componentes (grid + drawers + dialogs + tray) — commit `ecb1e32`
- [x] **A7** Frontend mobile MyDayPage read-only (agenda diaria + bottom-sheet info) — commit `2b8423b`
- [x] **A8** i18n (`nav.planning` en es/en/pt) + sidebar TENANT_NAV + router (rutas `/planning` y `/planning/m` + redirect mobile + restricción TECHNICIAN solo mobile) + ADMIN_BLOCKED_ROUTES — commit pendiente

**Tests:** ✅ 181 backend (maintenance+accounts+core+notifications) · ✅ 115 frontend Vitest · ✅ typecheck.

**Smoke cross-tenant cross-rol — pendiente de ejecutar manualmente:**
- `superintendente.apa / DemoLocal2026!` (sanitaria APA): sidebar muestra "Planificación", abre `/planning`, navega tabs Personas/Cuadrillas, week ±, click en bloque OT abre dialog de asignación, abrir AvailabilityFinder, abrir tray de propuestas (vacío al inicio).
- `superintendente.mdn` (minería): sidebar **también** muestra el item — confirma transversalidad cross-`industry_profile`.
- `supervisor.coyhaique@apa`: ve y puede operar dentro de COY. PATCH a OT de otra división → 403.
- `tecnico.apa` en desktop: redirect automático a `/planning/m` (mobile Mi día). Ve solo sus propias OTs.
- `viewer.apa`: NO ve sidebar item, redirect a dashboard si entra por URL.
- `platform.admin`: redirect a `/admin` (planning está en ADMIN_BLOCKED_ROUTES).

### Sub-B — Interactividad: drag-drop, bulk, mobile actions, push (próxima sesión)

- [ ] B1 bulk-reschedule + UserPushSubscription — backend
- [ ] B2 push delivery (pywebpush) — backend
- [ ] B3 drag-drop + resize desktop (vuedraggable) — frontend
- [ ] B4 BulkReassignDialog + QuickCommand Ctrl+K — frontend
- [ ] B5 mobile bottom sheets de acciones + vista Equipo — frontend
  - **Pedido del usuario (smoke Sub-A 2026-04-30):** incluir un bottom sheet "OT correctiva de emergencia" que reuse el patrón del QuickCreateWorkOrderDialog del desktop (creado en fix post-A6) pero con campos ultra-mínimos (equipo, qué falla en 1 línea, prioridad CRITICAL fija) para que un supervisor en cancha cree y asigne en <30s sin escribir mucho.
- [ ] B6 mobile vista Disponibles (F1) + push PWA — frontend

### Sub-C — Automation: AI assistant + n8n hooks (sesión posterior)

- [ ] C1 endpoints /automation/* con AutomationToken auth
- [ ] C2 webhook outbound + signal handlers
- [ ] C3 ai_service.py extension (system prompt + parser de proposals)
- [ ] C4 frontend aiEngine.ts intents planning
- [ ] C5 docs/AUTOMATION-API.md + ejemplo n8n + smoke end-to-end

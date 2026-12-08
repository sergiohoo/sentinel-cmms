# PROMPT-PHASE-4-MEMORY-NOTIFICATIONS — Sentinel CMMS Refactor

> **Para Claude Code.** Phase 4. 52-72 horas en 6 bloques. Phase 1, 2,
> 3 deben estar mergeadas a main.
>
> **Sesión nueva, contexto limpio.**

---

## Contexto

Phase 4 cierra la capa de comunicación e inteligencia del sistema:
push notifications con PWA, nuevos triggers de notificación,
preferencias por usuario, watchdog SCADA, sistema de memoria con
signals lightweight, UserCertification.

**Antes de hacer cualquier cosa:**
1. Verificar main con Phase 1, 2, 3 mergeadas.
2. Leer `docs/REFACTORING-PLAN.md` sección 8 entera — Bloques
   4.A/4.B/4.C cubren push notifications PWA, triggers nuevos y
   NotificationPreference; 4.E el sistema de memoria
   (signals lightweight); 4.F UserCertification.
3. Revisar los snapshots de phases previas en
   `docs/phase-snapshots/` para no romper lo construido.

Crear rama: `refactor/phase-4-memory-notifications`.

## Autonomía

Mismas reglas. Ver Phase 1.

---

## Bloques

### Bloque 4.A — Push notifications PWA
**Esfuerzo: 18-28h**

#### Tareas

1. **Modelo `UserPushSubscription`:**
   ```python
   class UserPushSubscription(models.Model):
       user = ForeignKey(User, on_delete=CASCADE,
                         related_name='push_subscriptions')
       endpoint = URLField(max_length=500, unique=True)
       p256dh_key = CharField(max_length=200)
       auth_key = CharField(max_length=100)
       user_agent = CharField(max_length=300, blank=True)
       device_label = CharField(max_length=100, blank=True)
       created_at = DateTimeField(auto_now_add=True)
       last_used_at = DateTimeField(null=True, blank=True)
       is_active = BooleanField(default=True)
   ```

2. **Dependencia `pywebpush`** en `requirements.txt`.

3. **VAPID keys** generadas y configurables vía env:
   - `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`,
     `VAPID_CLAIMS_EMAIL`.
   - Comando `python manage.py generate_vapid_keys` para setup.
   - **NO commitear las keys al repo.** Documentar en
     `.env.example`.

4. **Service worker push handler** en
   `frontend/src/service-worker/push-handler.ts`:
   ```typescript
   self.addEventListener('push', (event) => {
     const data = event.data?.json();
     event.waitUntil(
       self.registration.showNotification(data.title, {
         body: data.body,
         icon: '/icons/icon-192.png',
         badge: '/icons/badge-72.png',
         data: { url: data.url, kind: data.kind },
         requireInteraction: data.kind === 'CRITICAL',
         actions: data.actions || [],
       })
     );
   });

   self.addEventListener('notificationclick', (event) => {
     event.notification.close();
     event.waitUntil(
       clients.openWindow(event.notification.data.url)
     );
   });
   ```

5. **Endpoints:**
   - `POST /api/v1/push/subscribe/` — body
     `{endpoint, p256dh, auth, device_label?}`.
   - `POST /api/v1/push/unsubscribe/` — body
     `{endpoint}`.
   - `GET /api/v1/push/vapid-public-key/` — para frontend.

6. **Celery task `deliver_push_notification(notification_id)`**:
   - Lee Notification + recipient.
   - Para cada UserPushSubscription activa del recipient,
     envía via pywebpush.
   - Si recibe error 410 Gone → marca subscription como
     is_active=False.
   - Logging detallado para troubleshooting.

7. **Signal post_save de Notification**: si tiene recipient con
   subscriptions activas, encola task. NO bloquea la creación de
   la Notification.

8. **Opt-in automático en primer login** (decisión 9):
   - Composable `usePushOptIn()`:
     - En primer login post-Phase 4, si `Notification.permission ==
       'default'`, mostrar dialog de priming explicando los
       beneficios.
     - Tras "Aceptar" → llamar `Notification.requestPermission()`.
     - Si granted → suscribir automáticamente con VAPID.
   - Bandera `user.push_priming_shown_at` para no re-prompt.

#### Tests

- Backend unit: pywebpush mock → verifica payload correcto.
- Backend integration: crear Notification → task encolada → mock
  delivery → subscription updated.
- E2E: primer login → dialog de priming → granted → endpoint
  /push/subscribe/ called.
- E2E: notification creada → service worker recibe push (con
  mock).

#### Mini-commits

```
feat(push): 4.A.1 — modelo UserPushSubscription
feat(push): 4.A.2 — pywebpush dependency + VAPID setup
feat(push): 4.A.3 — endpoints subscribe/unsubscribe
feat(push): 4.A.4 — Celery task deliver_push_notification
feat(push): 4.A.5 — signal post_save + delivery
feat(push): 4.A.6 — service worker push-handler
feat(push): 4.A.7 — opt-in priming en primer login
feat(push): 4.A.8 — E2E tests
```

### Bloque 4.B — Nuevos triggers de notificación
**Esfuerzo: 8-14h**

#### Tareas

1. **Extender `Notification.kind`** con nuevos valores:
   - `PREDICTIVE_THRESHOLD` — cruce de threshold en
     MeasurementSeries.
   - `SCADA_ALARM` — alarma SCADA disparada.
   - `SAP_SYNC_FAILED` — SapSyncRun.status=FAILED.
   - `OIL_ANALYSIS_ALERT` — OilAnalysisSample con alert/critical.
   - `SHUTDOWN_PHASE_DELAY` — fase de shutdown atrasada (para
     uso futuro cuando se complete shutdown UI).
   - `CERTIFICATION_EXPIRING` — UserCertification próxima a
     vencer (Bloque 4.F).

2. **Wire en services correspondientes:**
   - En `services.evaluate_measurement` → si action=NOTIFY o
     action triggea acción que requiere notificación, crear
     Notification con kind=PREDICTIVE_THRESHOLD.
   - En `services.create_scada_alert` → crear Notification
     kind=SCADA_ALARM.
   - En `sap_connector.views.sap_run_sync_view` → on FAILED,
     crear Notification kind=SAP_SYNC_FAILED a roles
     PLATFORM_ADMIN.
   - En `lubrication.services` (oil analysis) → on alert/critical,
     crear Notification kind=OIL_ANALYSIS_ALERT.

3. **Routing de recipients:**
   - PREDICTIVE_THRESHOLD / SCADA_ALARM: SUPERVISOR de la división
     del equipo afectado.
   - SAP_SYNC_FAILED: PLATFORM_ADMIN del tenant.
   - OIL_ANALYSIS_ALERT: SUPERVISOR de la división + lubricación
     specialty.
   - CERTIFICATION_EXPIRING: el user mismo + SUPERVISOR.

4. **i18n** de los nuevos kinds en `notifications/i18n/*.json`.

#### Tests

- Por cada kind nuevo: test que el trigger crea Notification con
  recipients correctos.
- Test de routing: SCADA_ALARM enviado al SUPERVISOR de la
  división correcta (no a otros).

#### Mini-commits

```
feat(notif): 4.B.1 — extender Notification.kind enum
feat(notif): 4.B.2 — wire PREDICTIVE_THRESHOLD + SCADA_ALARM
feat(notif): 4.B.3 — wire SAP_SYNC_FAILED + OIL_ANALYSIS_ALERT
feat(notif): 4.B.4 — routing helpers + i18n
```

### Bloque 4.C — NotificationPreference per user
**Esfuerzo: 6-10h**

#### Tareas

1. **Modelo `NotificationPreference`:**
   ```python
   class NotificationPreference(models.Model):
       user = ForeignKey(User, on_delete=CASCADE,
                         related_name='notification_prefs')
       kind = CharField(choices=NotificationKind.choices,
                        max_length=50)
       push_enabled = BooleanField(default=True)
       inapp_enabled = BooleanField(default=True)
       email_enabled = BooleanField(default=False)

       class Meta:
           unique_together = ('user', 'kind')
   ```

2. **Defaults razonables**: para roles SUPERVISOR todos los kinds
   `push_enabled=True`. Para TECHNICIAN solo
   `WO_ASSIGNED + WO_PRIORITY_CHANGE`.

3. **Helper `should_send_notification(user, kind, channel)`** que
   consulta la preference y devuelve bool.

4. **UI `frontend/src/pages/settings/NotificationsPage.vue`:**
   - Tabla con filas por kind, columnas Push / In-app / Email.
   - Toggle por celda.
   - Botón "Reset to defaults".
   - Sección "Probar notificación" que envía una notification de
     test al usuario.

5. **Wire en delivery**: la Celery task de Bloque 4.A consulta
   preferences antes de enviar push.

#### Tests

- Crear preference con push_enabled=False → notification creada
  no se envía push.
- UI: toggle off + toggle on → estado persiste tras reload.

#### Mini-commits

```
feat(notif-pref): 4.C.1 — modelo NotificationPreference
feat(notif-pref): 4.C.2 — should_send_notification helper
feat(notif-pref): 4.C.3 — wire en push delivery
feat(notif-pref): 4.C.4 — UI NotificationsPage
```

### Bloque 4.D — Watchdog SCADA tag stopped reporting
**Esfuerzo: 4-6h**

#### Tareas

1. **Celery beat task `check_scada_tag_liveness`** que corre cada
   5 minutos:
   ```python
   @shared_task
   def check_scada_tag_liveness():
       for tag in ScadaTag.objects.filter(is_active=True):
           expected_interval = tag.expected_polling_seconds * 2
           last = MeasurementSeries.objects.filter(
               source='SCADA',
               equipment=tag.equipment,
           ).order_by('-timestamp').first()
           if last and (now - last.timestamp).seconds > expected_interval:
               create_alert_and_notification(tag, last.timestamp)
   ```

2. **Campo `expected_polling_seconds`** en ScadaTag (default 60).

3. **Notification `SCADA_TAG_STALE`** kind nuevo.

4. **Auto-resolve**: cuando vuelven a entrar lecturas, la Alert
   asociada al tag se cierra automáticamente.

#### Tests

- `test_watchdog_creates_alert_when_tag_stale`.
- `test_watchdog_does_not_alert_when_tag_disabled`.
- `test_alert_auto_resolves_when_readings_resume`.

#### Mini-commits

```
feat(scada-watchdog): 4.D.1 — campo expected_polling_seconds
feat(scada-watchdog): 4.D.2 — Celery task + Alert creation
feat(scada-watchdog): 4.D.3 — auto-resolve cuando vuelven lecturas
```

### Bloque 4.E — Sistema de memoria
**Esfuerzo: 12-18h**

Tres signals lightweight que dan al sistema "memoria" sin ser un
sistema de ML completo.

#### Tareas

1. **Signal 1: ComponentFailureMode counter** (ya implementado en
   Phase 2, Bloque 2.C). Verificar que funciona.

2. **Signal 2: Procedure execution duration tracking.**
   - Agregar a `WorkOrder`: campo `actual_duration_minutes` que se
     persiste al cerrar.
   - Tabla `ProcedureDurationStat(procedure, equipment_type,
     median_duration, p90_duration, sample_count)` populada por
     Celery batch nightly.
   - En UI de creación de OT: cuando seleccionás procedure +
     equipment type, sugerir duración basada en median.

3. **Signal 3: Last assignees tracking.**
   - Agregar a `WorkOrder`: signal post_save que actualiza
     `LastAssigneesMemory(procedure, equipment, assignees: ArrayField,
     updated_at)`.
   - Mantener últimos 5 assignees por (procedure, equipment).
   - En dropdown de "Asignar técnico" en OT, sortear por: (a)
     técnicos en lista de últimos 5, (b) técnicos disponibles
     hoy, (c) resto.

#### Tests

- `test_procedure_duration_stats_computed_nightly`.
- `test_last_assignees_updated_on_close`.
- E2E: crear OT → dropdown sugiere primero técnicos previos.

#### Mini-commits

```
feat(memory): 4.E.1 — actual_duration_minutes + ProcedureDurationStat
feat(memory): 4.E.2 — Celery nightly compute stats
feat(memory): 4.E.3 — LastAssigneesMemory + signal
feat(memory): 4.E.4 — UI sortear dropdown por memoria
```

### Bloque 4.F — UserCertification
**Esfuerzo: 4-6h**

#### Tareas

1. **Modelo `UserCertification`:**
   ```python
   class UserCertification(models.Model):
       user = ForeignKey(User, on_delete=CASCADE,
                         related_name='certifications')
       certification_type = CharField(choices=CertType.choices,
                                       max_length=50)
       issued_at = DateField()
       expires_at = DateField()
       issuing_body = CharField(max_length=200)
       file = FileField(upload_to='certifications/', blank=True)
       notes = TextField(blank=True)
   ```
   CertType examples: `ELECTRICAL_LOW_VOLTAGE`, `ELECTRICAL_HIGH_VOLTAGE`,
   `CONFINED_SPACES`, `WORKING_AT_HEIGHT`, `LIFTING_OPERATOR`,
   `WELDING`, `LOCK_OUT_TAG_OUT`.

2. **Notification automática** 30 días antes de expirar (Celery
   beat daily). Kind: `CERTIFICATION_EXPIRING`.

3. **UI `frontend/src/pages/users/CertificationsPage.vue`:**
   - Lista de certificaciones del user.
   - Botón "Agregar certificación" con upload de archivo.
   - Indicador visual: verde > 90 días, amarillo 30-90, rojo
     < 30, gris vencido.

#### Tests

- `test_certification_expiring_notification_30_days_before`.
- E2E: agregar certificación con upload de archivo.

#### Mini-commits

```
feat(cert): 4.F.1 — modelo UserCertification
feat(cert): 4.F.2 — notification 30 días antes
feat(cert): 4.F.3 — UI CertificationsPage
```

---

## Cierre de Phase 4

### Tests

```bash
python manage.py test --keepdb --settings=sentinel_cmms.settings_test
cd frontend && npm run test && npm run typecheck
cd frontend && npx playwright test tests/e2e/phase-4/
```

**Nota:** usar siempre `--settings=sentinel_cmms.settings_test`
para correr tests sin Redis ni Celery (ver `docs/TESTING.md`).

### Smoke `docs/smoke/SMOKE-PHASE-4.md`

10-12 pruebas. Las críticas:

1. Primer login post-Phase 4 → dialog de priming push → aceptar
   → subscription creada.
2. Cruce de threshold predictivo en lectura → push notification
   recibido en device.
3. SCADA tag deja de reportar 5 min → alert creada → push enviado.
4. Apagar push para SCADA_ALARM en preferences → cruce SCADA →
   in-app notification creada pero NO push.
5. Crear OT con procedure que tiene historial → duración sugerida
   basada en median.
6. Crear OT sobre equipment con assignees previos → dropdown ordena
   con previos primero.
7. Agregar UserCertification con expires_at = +25 días → al día
   siguiente notification CERTIFICATION_EXPIRING.

### ADRs

- ADR-010 Push notification opt-in flow
- ADR-011 Sistema de memoria: signals lightweight

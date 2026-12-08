# Análisis de Seguridad — Sentinel CMMS (Minerva)

> **Alcance**: análisis de las protecciones actuales del backend Django + frontend Vue/Quasar, evaluación del estándar alcanzado y recomendaciones de mejora.
>
> **Conclusión rápida**: el sistema tiene una base de seguridad **sólida y alineada con las buenas prácticas de Django/DRF**, con algunas áreas puntuales de mejora (almacenamiento de tokens en el frontend, cobertura de rate-limiting, cifrado de credenciales SAP). No se detectan vulnerabilidades críticas en la configuración auditada.

---

## 1. Resumen ejecutivo

| Capa | Estado | Comentario |
|---|---|---|
| Autenticación | ✅ Buena | JWT (SimpleJWT) con rotación y blacklist |
| Autorización | ✅ Buena | Sistema multi-tenant con permisos por compañía/división y roles |
| Headers HTTP | ✅ Excelente | HSTS, XFO=DENY, nosniff, referrer-policy, SSL redirect en prod |
| Protección CSRF | ✅ Correcta | Middleware habilitado, cookies HttpOnly, SameSite=Lax |
| Validación de input | ✅ Correcta | DRF serializers + django-filter |
| Rate limiting | ⚠️ Parcial | DRF throttling básico global, falta por endpoint sensible |
| Gestión de secretos | ✅ Correcta | `.env` + variables de entorno, Fernet para SAP |
| Auditoría | ✅ Buena | `AuditLog` con middleware de contexto |
| Dependencias | ✅ Buena | Versiones modernas de Django 5, DRF, SimpleJWT |
| **Almacenamiento de tokens en frontend** | ⚠️ **Mejorable** | `localStorage` expone los JWT a XSS |
| Cifrado en reposo (BD) | ⚠️ Depende del despliegue | Delegado al motor PostgreSQL del hosting |

Veredicto global: **nivel OWASP ASVS Level 1 cumplido** en lo observable en el código, con elementos de Level 2 (rotación de tokens, auditoría, encryption de credenciales externas).

---

## 2. Autenticación

### 2.1 Mecanismo — JWT (djangorestframework-simplejwt)

Configuración en [sentinel_cmms/settings.py:229-235](sentinel_cmms/settings.py#L229-L235):

```python
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=8),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}
```

**Protecciones activas:**
- ✅ Rotación de refresh token en cada uso (`ROTATE_REFRESH_TOKENS`).
- ✅ Blacklist tras rotación (`BLACKLIST_AFTER_ROTATION`) → token comprometido queda invalidado.
- ✅ App `rest_framework_simplejwt.token_blacklist` habilitada.
- ✅ Firma con `SECRET_KEY` (HS256 por defecto).
- ✅ Lifetime de access token moderado (8 h — razonable para una app de campo offline-first).

**Observaciones:**
- ⚠️ El access lifetime de **8 horas** es relativamente alto; se justifica por el caso de uso (técnico de terreno trabajando un turno completo sin red). Aceptable dado el escenario.

### 2.2 Validación de contraseñas

[settings.py:161-166](sentinel_cmms/settings.py#L161-L166) — los 4 validadores estándar de Django activos:
- `UserAttributeSimilarityValidator`
- `MinimumLengthValidator` (por defecto 8 caracteres)
- `CommonPasswordValidator`
- `NumericPasswordValidator`

✅ **Hashing**: Django usa PBKDF2-SHA256 por defecto (160 000 iteraciones en Django 5), aceptable para el estándar.

### 2.3 Modelo de usuario personalizado

[accounts/models.py:29-59](accounts/models.py#L29-L59) — `accounts.User` hereda de `AbstractUser` con UUID como PK, evitando enumeración secuencial de usuarios.

---

## 3. Autorización — Multi-tenant

### 3.1 Aislamiento por compañía/división

Todo el modelo operativo cuelga de `Company → Division → Area → Equipment`. Las permission classes custom en [core/permissions.py](core/permissions.py) implementan:

- **`IsPlatformAdmin`** — restringe endpoints bootstrap a superusers / rol `PLATFORM_ADMIN`.
- **`IsPlatformAdminOrHasCompany`** — permite admin global O usuarios con compañía asignada.
- **`HasCompanyAccess`** — verifica compañía **y** división a nivel de objeto (`has_object_permission`), recorriendo FKs (equipment → area → division → company) para extraer el scope del objeto.

✅ **Esto previene IDOR (Insecure Direct Object Reference)** cuando el serializer devuelve un objeto cross-tenant: la permission class lo rechaza aunque el UUID sea adivinado.

### 3.2 Roles aplicativos

`accounts.User.Role` → `PLATFORM_ADMIN / SUPERINTENDENT / SUPERVISOR / TECHNICIAN / PLANNER / VIEWER`. La lógica se aplica en las views + permission classes.

### 3.3 Autenticación por defecto

[settings.py:199-205](sentinel_cmms/settings.py#L199-L205) — **DRF requiere autenticación por defecto**:

```python
'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',)
```

✅ Cada endpoint nuevo es privado por defecto — hay que **optar activamente** por hacerlo público. Esta es la configuración segura.

---

## 4. Headers de seguridad HTTP

[settings.py:262-286](sentinel_cmms/settings.py#L262-L286):

| Header | Valor | Protege contra |
|---|---|---|
| `SECURE_CONTENT_TYPE_NOSNIFF` | `True` | MIME sniffing |
| `X_FRAME_OPTIONS` | `DENY` | Clickjacking |
| `SECURE_REFERRER_POLICY` | `strict-origin-when-cross-origin` | Referrer leak |
| `SECURE_PROXY_SSL_HEADER` | `X-Forwarded-Proto=https` | Detección HTTPS tras proxy |
| `SECURE_SSL_REDIRECT` | `True` (prod) | Downgrade a HTTP |
| `SECURE_HSTS_SECONDS` | `31536000` (1 año) | Downgrade SSL / SSL stripping |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | `True` | HSTS en subdominios |
| `SECURE_HSTS_PRELOAD` | `True` | Inclusión en lista HSTS preload |
| `SESSION_COOKIE_HTTPONLY` | `True` | Robo de cookies vía XSS |
| `CSRF_COOKIE_HTTPONLY` | `True` | Lectura de CSRF token vía JS |
| `SESSION_COOKIE_SECURE` | `True` (prod) | Cookies solo vía HTTPS |
| `CSRF_COOKIE_SECURE` | `True` (prod) | Cookies solo vía HTTPS |
| `SESSION_COOKIE_SAMESITE` | `Lax` | CSRF cross-site |
| `CSRF_COOKIE_SAMESITE` | `Lax` | CSRF cross-site |

✅ **Configuración ejemplar**: cumple con las recomendaciones del proyecto OWASP Secure Headers.

### Sugerencia menor
- Considerar añadir un **Content-Security-Policy** (CSP) vía `django-csp` para mitigar XSS en los templates del admin y en el SPA. Actualmente no está configurado.

---

## 5. Protección CSRF y CORS

### 5.1 CSRF

- Middleware `CsrfViewMiddleware` activo ([settings.py:104](sentinel_cmms/settings.py#L104)).
- Las peticiones API vía JWT **no son vulnerables a CSRF** porque el token va en el header `Authorization: Bearer ...`, que el navegador no envía automáticamente en cross-site (a diferencia de las cookies de sesión).
- `CSRF_TRUSTED_ORIGINS` configurado desde env.

### 5.2 CORS

[settings.py:252-260](sentinel_cmms/settings.py#L252-L260):

```python
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', 'http://localhost:5173,...')
CORS_ALLOW_CREDENTIALS = True
```

✅ Whitelist explícita (no usa `CORS_ALLOW_ALL_ORIGINS`). Se configura por entorno.

⚠️ **Verificar en despliegue**: `CORS_ALLOWED_ORIGINS` debe apuntar **solo al dominio del frontend productivo**, nunca contener wildcards.

---

## 6. Rate limiting / Throttling

[settings.py:214-223](sentinel_cmms/settings.py#L214-L223):

```python
'DEFAULT_THROTTLE_RATES': {
    'anon': '120/hour',
    'user': '1000/hour',
    'auth': '10/hour',          # login endpoints
    'auth_user': '30/hour',
}
```

✅ Throttles diferenciados para anónimos, usuarios autenticados y endpoints de autenticación.

### Mejoras sugeridas
- **Throttle específico para `/api/v1/token/refresh/`** para limitar abuso en caso de refresh token filtrado.
- **Throttle específico para endpoints de escritura de alto impacto** (`work-orders/*/transition`, subida de archivos).
- Considerar **`django-ratelimit`** o un WAF (Cloudflare, AWS WAF) frente al servicio para protección DDoS — DRF throttling es por proceso y no sustituye una capa de borde.

---

## 7. Gestión de secretos

### 7.1 Variables de entorno

[settings.py:16-32](sentinel_cmms/settings.py#L16-L32) — loader propio de `.env` (sin dependencias externas). `.env` está en `.gitignore` (según el commit reciente `014d018`).

- ✅ `SECRET_KEY` viene de env; en dev se genera aleatoria en memoria.
- ✅ En producción, **se exige explícitamente** `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DB_*` (el settings lanza `ImproperlyConfigured` si faltan — [settings.py:53-59](sentinel_cmms/settings.py#L53-L59)).
- ✅ `DEBUG=False` forzado en producción.

### 7.2 Credenciales SAP — cifrado Fernet

[sap_connector/models.py:14-36](sap_connector/models.py#L14-L36) — `SapConfiguration.password_encrypted` y `client_secret_encrypted` se almacenan cifrados con Fernet (AES-128 CBC + HMAC), usando `SAP_FERNET_KEY` del entorno ([settings.py:323](sentinel_cmms/settings.py#L323)).

✅ El campo tiene un `help_text='Never exposed in API responses.'` indicando que el serializer debe ocultarlo (verificar en el `SapConfigurationSerializer`).

### Sugerencias
- **Rotación documentada de `SAP_FERNET_KEY`**: no hay evidencia de re-cifrado si la clave rota; habría que implementar un comando de migración de cifrado.
- Considerar mover secretos a un **secret manager** real (AWS Secrets Manager, HashiCorp Vault, Doppler) en vez de `.env` cuando el despliegue crezca.

---

## 8. Auditoría

[core/models.py:91-121](core/models.py#L91-L121) — `AuditLog`:

- Registra acción (CREATE/UPDATE/DELETE), tipo de entidad, ID, cambios (JSON con diff), IP, usuario y compañía.
- Middleware `core.audit.AuditContextMiddleware` ([settings.py:108](sentinel_cmms/settings.py#L108)) inyecta el contexto de request (user + IP) en los signals de los modelos.
- Ordenado `-created_at` con índices en `entity_type`, `entity_id`, `created_at`.

✅ Provee trazabilidad forense para entidades críticas.

### Sugerencias
- Definir **política de retención** (p.ej. particionar por mes, archivar después de N meses) — la tabla puede crecer rápido.
- Considerar firmar o hashear las entradas en cadena (append-only log con hash del registro previo) si se requiere no-repudio fuerte para auditorías regulatorias.

---

## 9. Frontend — almacenamiento de tokens

### Situación actual — ⚠️ Mejorable

[frontend/src/api/client.ts:14-30](frontend/src/api/client.ts#L14-L30):

```ts
return localStorage.getItem(ACCESS_TOKEN_KEY)
localStorage.setItem(ACCESS_TOKEN_KEY, access)
```

Los JWT (access + refresh) se guardan en `localStorage`.

### Riesgo
`localStorage` **es accesible desde JavaScript**: si el frontend sufre una vulnerabilidad de XSS (dependencia comprometida, input del usuario renderizado sin escape, etc.), un atacante puede leer los tokens y exfiltrarlos. Las cookies `HttpOnly` no tienen ese problema.

### Mitigación actual
- Vue 3 + Quasar escapan el contenido interpolado por defecto.
- No se detecta uso de `v-html` con input no confiable en los archivos revisados.
- CSP no configurado (ver sección 4).

### Recomendación
Una de estas dos opciones, por orden de preferencia:
1. **Migrar a cookies HttpOnly + SameSite=Strict para el refresh token**, y mantener el access token en memoria (variable JS, no en storage). Es el patrón actual recomendado por OWASP para SPAs.
2. Si se mantiene `localStorage`, implementar **CSP estricta**, monitorear dependencias con `npm audit` / Dependabot, y considerar un `Subresource Integrity` en scripts externos.

### Nota sobre impersonation
[frontend/src/layouts/MainLayout.vue:58-69](frontend/src/layouts/MainLayout.vue#L58-L69) y [frontend/src/pages/admin/UsersAdmin.vue:162](frontend/src/pages/admin/UsersAdmin.vue#L162): el flujo de "impersonation" del admin guarda el access/refresh del admin en `sessionStorage` para restaurarlos tras salir de la suplantación. Funcionalmente correcto, pero hereda el mismo riesgo XSS. Habría que cubrirlo en la migración.

---

## 10. Validación de entrada

- **DRF Serializers** validan tipos, longitudes, choices y relaciones en todos los endpoints — protegen contra injection a nivel aplicación.
- **Django ORM** parametriza todas las consultas → **inmune a SQL injection** siempre que no se use `.raw()` / `.extra()` con input del usuario (no se detectó uso peligroso en el grep).
- **django-filter** para filtros URL — whitelists explícitas de campos filtrables.
- Subida de archivos: los uploads van a `media/` con rutas segmentadas (`equipment/photos/`, `checklists/responses/`, etc.). Django valida el nombre de archivo contra path traversal.

### Sugerencia
- Limitar **extensiones y tipos MIME** aceptados en `FileField`/`ImageField` (actualmente no hay validators explícitos). Un usuario autenticado podría subir un `.html` o un `.svg` con JS.
- Considerar un **antivirus scan** (ClamAV vía Celery) para documentos subidos al módulo de equipos/reportes de laboratorio.

---

## 11. Dependencias y cadena de suministro

Las versiones visibles en `.venv` (Django, DRF, SimpleJWT, drf-spectacular, corsheaders, storages) son las modernas y mantenidas.

### Sugerencias
- **Dependabot / Renovate** para automatizar actualizaciones de seguridad.
- **`pip-audit`** o **`safety`** en CI para detectar CVEs en `requirements.txt`.
- **`npm audit`** / **Snyk** en el frontend.
- Fijar versiones exactas en `requirements.txt` y usar lockfile (`pip-tools` o `poetry`).

---

## 12. Observabilidad y respuesta a incidentes

- ✅ **Sentry** integrado ([settings.py:307-318](sentinel_cmms/settings.py#L307-L318)) con `send_default_pii=False` — **buena práctica** (no envía emails/usuarios automáticamente).
- ✅ `traces_sample_rate=0.1` — impacto mínimo en costo/rendimiento.

### Sugerencias
- Configurar alertas sobre eventos de seguridad (logins fallidos repetidos, errores 401/403 masivos).
- Logs estructurados (JSON) para facilitar análisis en un SIEM.

---

## 13. Superficie de ataque — OpenAPI / Admin

[settings.py:61-62](sentinel_cmms/settings.py#L61-L62):

```python
ADMIN_URL = f"{str(env('DJANGO_ADMIN_URL', 'admin')).strip('/')}/"
EXPOSE_API_DOCS = DEBUG or env('EXPOSE_API_DOCS', False, cast=bool)
```

✅ **URL del admin configurable** → permite moverla fuera de `/admin/` en producción (security through obscurity, útil contra bots).
✅ **Docs OpenAPI deshabilitadas en producción** por defecto.

---

## 14. Offline-first / PWA — consideraciones específicas

El sistema está diseñado para trabajar offline (modelos `SyncQueue`, `SyncSnapshot`, flags `synced` en ejecuciones). Implicaciones:

### Riesgos
- **Datos sensibles almacenados en el cliente**: checklists con fotos, lecturas, códigos de falla, etc. quedan en IndexedDB/localStorage del dispositivo.
- Si el dispositivo se pierde, el atacante puede acceder a información operativa (no a credenciales del sistema, pero sí a datos del proceso).

### Recomendaciones
- **Cifrado del almacenamiento local** (p.ej. encriptar los payloads con una clave derivada del PIN del usuario o del biometric API).
- **Logout automático** tras inactividad prolongada (y limpieza del cache).
- **Política de MDM** si los dispositivos los provee la empresa.

---

## 15. Cumplimiento y estándares

El sistema cumple o está muy cerca de cumplir con:

| Estándar / Control | Estado |
|---|---|
| **OWASP Top 10 2021** — A01 Broken Access Control | ✅ Mitigado (permission classes multi-tenant) |
| — A02 Cryptographic Failures | ✅ HTTPS+HSTS, PBKDF2, Fernet para secretos externos |
| — A03 Injection | ✅ ORM + DRF serializers |
| — A04 Insecure Design | ✅ Por defecto seguro (IsAuthenticated, CSRF on) |
| — A05 Security Misconfiguration | ✅ Headers completos, DEBUG forzado a False |
| — A06 Vulnerable Components | ⚠️ Falta CI con pip-audit/npm audit |
| — A07 Auth failures | ✅ Rotación + blacklist de JWT, throttling de login |
| — A08 Data Integrity | ⚠️ Sin firma de audit log ni SRI en frontend |
| — A09 Logging & Monitoring | ✅ Sentry + AuditLog |
| — A10 SSRF | ⚠️ SAP base_url es URL controlada por admin — validar dominio |
| **OWASP ASVS** | Level 1 ✅, Level 2 parcial |

---

## 16. Prioridades de mejora (top 5)

Si hubiera que priorizar el esfuerzo de hardening, este sería el orden:

1. **[Alta] Migrar refresh token a cookie HttpOnly + SameSite=Strict**, access token en memoria. Reduce el impacto de cualquier XSS futuro.
2. **[Alta] Configurar Content-Security-Policy** en el frontend (via header o `<meta>`). Defensa en profundidad contra XSS.
3. **[Media] CI de dependencias**: `pip-audit` + `npm audit` como gating en PRs, más Dependabot.
4. **[Media] Validación de tipos MIME** en uploads (imágenes, PDFs, reportes de lab) y opcionalmente antivirus.
5. **[Media] Throttle específico** en `/token/refresh/` y endpoints de transición de estado de `WorkOrder` para frenar abuso.

Acciones menores pero recomendables:
- Política de retención del `AuditLog` y particionamiento.
- Validación de `SapConfiguration.base_url` contra una allowlist de dominios (anti-SSRF).
- Cifrado del almacenamiento offline del PWA.
- Documentar rotación de `SAP_FERNET_KEY` y `DJANGO_SECRET_KEY`.

---

## 17. Conclusión

Sentinel CMMS está construido sobre **Django + DRF configurados correctamente** y presenta una **postura de seguridad razonable para una aplicación industrial en etapa temprana**: autenticación moderna, multi-tenancy con aislamiento a nivel de objeto, headers HTTP completos, auditoría centralizada y gestión de secretos disciplinada. No se observan errores graves de configuración ni antipatrones peligrosos en el código revisado.

Las recomendaciones del punto 16 llevan el sistema del **nivel OWASP ASVS Level 1 consolidado** hacia un **Level 2 sólido**, adecuado para manejar datos operativos críticos de plantas mineras/industriales, y eventualmente acercarse a Level 3 si se integra cifrado en reposo y firma criptográfica del audit log para cumplimiento regulatorio estricto.

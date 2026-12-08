# Excepciones de seguridad — npm audit

Vulnerabilidades de `npm audit` que están aceptadas formalmente para
este proyecto. Si una vulnerabilidad está documentada acá, el script
`frontend/scripts/check-security.ps1` la considera triajeada y no
falla en CI por ella.

## Convención

1. Cualquier vulnerabilidad que `npm audit` reporte y NO esté listada
   en este archivo es bloqueante: hay que triajearla antes de seguir.
2. Triaje:
   - Identificar el GHSA / CVE de la vulnerabilidad raíz.
   - Evaluar si hay path real de explotación dado cómo se usa el
     paquete en este proyecto (¿se ejecuta en build o en runtime?
     ¿el input es controlado por nosotros o llega de afuera?).
   - Si hay fix disponible que no rompa el build, aplicarlo y cerrar.
   - Si no, documentar acá con racional explícito y condición de
     revisión accionable.
3. La condición de revisión tiene que ser concreta. "Revisar cuando
   salga un update" no sirve — algo verificable, ej. "cuando
   `vite-plugin-pwa` publique versión X.Y", "cuando aparezca CVE
   con CVSS >= 9.0 sobre el mismo paquete", etc.
4. Revisión trimestral de todas las excepciones vigentes.
5. Identificador estable: GHSA ID. El script busca esos IDs en este
   archivo (formato `GHSA-` + tres bloques de cuatro caracteres
   alfanuméricos minúsculos), así que cada excepción debe contener
   el GHSA literal del advisory (no parafraseado).

## Excepciones aceptadas

| GHSA | Paquete raíz | Severidad | Aceptado | Condición de revisión |
|------|--------------|-----------|----------|------------------------|
| GHSA-5c6j-r48x-rmvq | serialize-javascript | high (CVSS 8.1) | 2026-05-03 | `vite-plugin-pwa` publica versión con `workbox-build` actualizado a una que use `serialize-javascript >= 7.0.5`; o aparece nueva CVE que cambie el modelo de amenaza |
| GHSA-qj8w-gfj5-8c6v | serialize-javascript | moderate (CVSS 5.9) | 2026-05-03 | Idem (se resuelven en el mismo bump) |

Las 4 entradas que `npm audit` reporta (`vite-plugin-pwa`,
`workbox-build`, `@rollup/plugin-terser`, `serialize-javascript`)
son la misma vulnerabilidad raíz contada una vez por cada nodo de
la cadena transitiva.

---

### Detalle: serialize-javascript (GHSA-5c6j-r48x-rmvq, GHSA-qj8w-gfj5-8c6v)

**Cadena de dependencias:**

```
serialize-javascript  <=  @rollup/plugin-terser  <=  workbox-build  <=  vite-plugin-pwa (devDependency directa)
```

**Vulnerabilidades:**

- **GHSA-5c6j-r48x-rmvq** (high, CVSS 8.1) — Remote Code Execution
  via `RegExp.flags` y `Date.prototype.toISOString()` cuando se
  serializa input controlado por un atacante.
  https://github.com/advisories/GHSA-5c6j-r48x-rmvq
- **GHSA-qj8w-gfj5-8c6v** (moderate, CVSS 5.9) — CPU exhaustion DoS
  via crafted array-like objects.
  https://github.com/advisories/GHSA-qj8w-gfj5-8c6v

**Por qué se acepta:**

1. `workbox-build` usa `serialize-javascript` SOLO durante
   `npm run build`, para inlinear la configuración del service worker
   en el bundle generado.
2. El input que se serializa es la configuración estática de Vite y
   Quasar (controlada por nosotros y commiteada al repo). No existe
   un path donde input de un atacante llegue a
   `serialize-javascript` durante el build.
3. El service worker resultante NO expone `serialize-javascript` al
   runtime del browser. La librería sólo corre en build.
4. El "fix" automático que ofrece `npm audit fix --force` es bajar
   `vite-plugin-pwa` de 1.2 a 0.19.8 (más de un año atrás). Ese
   downgrade rompe el ecosistema actual (Vite 7, Workbox 7+) y nos
   deja sin features que necesitamos en Phase 4 (push notifications,
   estrategias de precache modernas). El costo de "arreglar" supera
   el riesgo aceptado.

**Condición que dispararía revisión:**

- `vite-plugin-pwa` publica una versión que actualice
  `workbox-build` → `@rollup/plugin-terser` → a una que use
  `serialize-javascript >= 7.0.5`. Seguir el repo:
  https://github.com/vite-pwa/vite-plugin-pwa/releases
- Aparece nueva CVE sobre `serialize-javascript` con CVSS >= 9.0,
  o que cambie el modelo de amenaza (p. ej. exploit que no requiera
  input externo).
- Re-evaluar igualmente en cada bump de `vite-plugin-pwa` y en cada
  revisión trimestral.

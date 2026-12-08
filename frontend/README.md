# Frontend — Sentinel CMMS

Frontend industrial en **Vue 3 + Quasar + Vite**, con soporte **offline-first**, cache local con `Dexie`, sincronización diferida y PWA para operación en terreno.

---

## Scripts disponibles

```bash
npm run dev
npm run test
npm run typecheck
npm run build
```

> Si `npm install` encuentra conflicto de peers, usar `npm install --legacy-peer-deps`.

---

## Desarrollo local

```bash
cd frontend
npm install --legacy-peer-deps
npm run dev
```

Por defecto, el frontend queda en `http://localhost:5173` y proxya `/api` hacia `http://localhost:8000`.

---

## Validación antes de merge o release

```bash
npm test
npm run typecheck
npm run build
```

Actualmente existe cobertura smoke para componentes críticos de sincronización y badges de estado.

---

## Relación con backend

- La base de la API se controla con `VITE_API_BASE_URL`
- El estado offline/sync vive principalmente en:
  - `src/stores/offline.ts`
  - `src/offline/syncEngine.ts`
  - `src/composables/useWorkOrder.ts`
  - `src/composables/useDashboardSync.ts`

Para la operación completa del sistema, revisar el `README.md` de la raíz y `docs/OPERATIONS.md`.

# Sentinel CMMS

Industrial maintenance management (CMMS) for mining, water utilities and facility management.
Offline-first PWA for technicians in the field, multi-tenant, with an AI assistant on top of your own maintenance data.

> **Status: pre-launch, not in production.** This is a portfolio project. All data in the repo and the demo seeds is fictional.
> Spanish documentation: [docs/es/README.md](docs/es/README.md).

*Built with AI-assisted development ([Claude Code](https://claude.com/claude-code)).*

## Screenshots

| Dashboard | Work order | Assistant |
|---|---|---|
| ![Dashboard](docs/manual-imagenes/S-02-landing-dashboard.png) | ![Work order](docs/manual-imagenes/S-26-wo-creada-listado.png) | ![AI assistant](docs/manual-imagenes/AI-01-asistente-ia.png) |

The assistant screenshot shows an answer from the local engine (`source: local`, no API key set) on the demo data. More screenshots live in [docs/manual-imagenes/](docs/manual-imagenes/).

## What it is

- **Assets & work orders**: equipment hierarchy, preventive/corrective/predictive plans, procedures with measurements, lubrication routes, shutdowns, inventory.
- **Multi-tenant, multi-industry**: company profiles (crushing plant, water utility, facility management) drive vocabulary, specialties, KPIs and seeds.
- **Offline-first**: Vue 3 + Quasar PWA with IndexedDB and delta sync (`?since=<cursor>`, tombstones for deletes).
- **Roles**: superintendent, planner, supervisor, technician, viewer — with a role switcher for users holding several roles.
- **Predictive & SCADA**: measurement points with alarm bands, OPC-UA/SCADA source configuration, alerts.
- **SAP connector** (OData client scaffolding) and Celery-driven notifications.

## AI assistant (Claude API)

The in-app assistant answers technicians' and superintendents' questions in natural language. It is designed to be useful *and* safe to trust:

- **Local / Claude routing.** Every message goes through `maintenance/ai_views.py`. Quick lookups and task actions ("my tasks", "start", "pause", "done", lubrication route, shutdowns) are handled by a fast deterministic engine with direct DB queries. Open questions, analysis, root-cause reasoning, report drafting and ISO references (`why`, `analysis`, `recommend`, long messages…) are routed to the Claude API. Responses carry a `source` (`claude` | `local` | `offline`) shown in the UI.
- **Context from real data.** For each Claude call the backend injects the user's role and company, their active work orders, unresolved alerts and recent corrective work orders (`_build_context` in `maintenance/ai_service.py`). The company's industry profile selects a specialised system prompt (mining crushing, water utility, facility management, …); there are tests covering the per-industry prompts.
- **No inventing data.** The system prompt forbids fabricating CMMS data: the model may only use the context it is given, and must say exactly what information is missing or point to the right screen instead of guessing. Safety first: hazardous conditions → stop the equipment and follow LOTO.
- **Usage limits.** A per-user hourly counter (`AI_RATE_LIMIT_PER_HOUR`, default 30) bounds cost. Past the limit the request silently falls back to the local engine.
- **Cache.** Identical questions from the same user are served from the Django cache for `AI_CACHE_TTL_SECONDS` (default 3600) without a new API call.
- **Fallback.** With no `ANTHROPIC_API_KEY`, when the limit is hit, or if the API errors, the local engine answers. In the browser, a pure-offline engine (regex + fuzzy search + synonym dictionary) keeps working with no connection.
- **Audit trail.** Claude interactions are logged to `AIFeedbackLog` for analytics.
- An on-prem alternative (Ollama + RAG) is described in [docs/OLLAMA-INTEGRACION.md](docs/OLLAMA-INTEGRACION.md).

Enable it by setting `ANTHROPIC_API_KEY` (optionally `AI_MODEL`) — see [.env.example](.env.example).

## Quick start (Docker)

```bash
cp .env.example .env            # optional: set ANTHROPIC_API_KEY, DEMO_PASSWORD
docker compose up --build -d

# Load demo data (fictional mining company) — password comes from DEMO_PASSWORD
docker compose exec backend python manage.py seed_chancado_demo
```

- Frontend: http://localhost
- API: http://localhost:8000 (OpenAPI docs enabled in dev)
- Demo login: `carlos.munoz` / the value of `DEMO_PASSWORD` (dev default: `DemoLocal2026!` — **development only**, always set your own on any reachable host).

Other seeds: `seed_sanitaria_demo` (water utility), `seed_airport_demo` (facility management).
Manual setup without Docker: see [START.md](START.md) (Spanish).

## Tests

```bash
python manage.py test maintenance accounts core notifications --keepdb --settings=sentinel_cmms.settings_test
cd frontend && npm ci && npm test
```

## Stack

- **Backend**: Django 5, Django REST Framework, drf-spectacular, SimpleJWT, Celery + Redis, PostgreSQL, Gunicorn
- **Frontend**: Vue 3, Quasar, Pinia, TypeScript, Vite, IndexedDB offline layer, Playwright (e2e)
- **AI**: Anthropic Claude API (`anthropic` SDK)
- **Infra**: Docker Compose, Nginx

## License

Source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE).

You may use, study, modify and share this code for noncommercial purposes. Commercial use requires a separate license from the author: contact [@sergiohoo](https://github.com/sergiohoo).

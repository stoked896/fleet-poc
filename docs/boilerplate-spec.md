# Fleet POC — Boilerplate Plan

## Context

Greenfield repo (`fleet-poc`, currently empty except `.git`/`.agents`). Goal: scaffold a working full-stack boilerplate for a POC that will later grow timeseries features (continuous aggregates via TimescaleDB).

Stack agreed with user:
- **Backend**: FastAPI, Python `uv` project, SQLAlchemy 2.0 ORM, Alembic migrations, TimescaleDB (Postgres) database. Tooling: `ty` (typecheck), `ruff` (lint + format).
- **Frontend**: TanStack Start (TypeScript), Tailwind, shadcn/ui, TanStack Query, `pnpm`. Tooling: Biome (lint + format).
- **API client**: auto-generated TS client from OpenAPI schema via `@hey-api/openapi-ts` + its TanStack Query plugin.
- **Infra**: Docker Compose running API + DB (TimescaleDB image).
- **Sample domain**: `Vehicle` entity (`id`, `model`, `created_at`, `updated_at`) with full CRUD end-to-end to prove the pipeline.

## Repository Structure

```
fleet-poc/
├── docker-compose.yml          # api + db (timescaledb)
├── Makefile                    # orchestration shortcuts (gen-client, migrate, dev, etc.)
├── README.md
├── .gitignore
├── .env.example                # shared env (DB url, ports)
├── docs/                       # specs kept in-repo for documentation
│   └── boilerplate-plan.md     # this plan (stack, structure, decisions)
│
├── apps/
│   ├── api/                    # FastAPI backend (uv project)
│   │   ├── pyproject.toml      # deps + ruff + ty config
│   │   ├── uv.lock
│   │   ├── Dockerfile
│   │   ├── alembic.ini
│   │   ├── .env.example
│   │   ├── openapi.json        # exported schema (codegen source for FE)
│   │   ├── migrations/         # alembic
│   │   │   ├── env.py
│   │   │   └── versions/
│   │   ├── scripts/
│   │   │   └── export_openapi.py   # dumps app.openapi() -> openapi.json
│   │   ├── src/app/
│   │   │   ├── main.py             # FastAPI app, router include, CORS
│   │   │   ├── settings.py         # pydantic-settings (DB url, env)
│   │   │   ├── deps.py             # shared/common deps (db session, etc.)
│   │   │   ├── database/           # shared — sibling of modules/
│   │   │   │   ├── base.py         # DeclarativeBase + timestamp mixin
│   │   │   │   └── session.py      # async engine + async_sessionmaker
│   │   │   ├── router.py           # aggregates each module's router under /api
│   │   │   └── modules/
│   │   │       ├── health/
│   │   │       │   └── routes.py   # GET /health
│   │   │       └── vehicles/       # self-contained domain module
│   │   │           ├── routes.py     # CRUD endpoints (APIRouter)
│   │   │           ├── models.py     # Vehicle ORM model
│   │   │           ├── schemas.py    # VehicleCreate / Update / Read
│   │   │           ├── deps.py       # module-specific deps
│   │   │           └── use_cases.py  # business logic / data access
│   │   └── tests/
│   │       └── test_vehicles.py
│   │
│   └── web/                    # TanStack Start frontend (pnpm)
│       ├── package.json
│       ├── pnpm-lock.yaml
│       ├── biome.json
│       ├── tsconfig.json
│       ├── vite.config.ts          # TanStack Start + Tailwind plugin
│       ├── app.config.ts           # (if needed by TanStack Start version)
│       ├── openapi-ts.config.ts    # codegen config -> reads ../api/openapi.json
│       ├── components.json          # shadcn config
│       ├── .env.example
│       └── src/
│           ├── router.tsx
│           ├── routes/
│           │   ├── __root.tsx
│           │   ├── index.tsx
│           │   └── vehicles.tsx     # list + create demo page
│           ├── client/              # GENERATED (gitignored) hey-api SDK + query options
│           ├── lib/
│           │   ├── query-client.ts  # TanStack Query client
│           │   └── api.ts           # hey-api client config (baseURL)
│           ├── components/ui/       # shadcn components
│           └── styles/
│               └── globals.css      # tailwind entry
```

## Implementation Steps

### 1. Root scaffolding
- `.gitignore` (python, node, env, generated client, `.venv`, `node_modules`).
- `.env.example` with `DATABASE_URL`, `POSTGRES_*`, ports, `VITE_API_URL`.
- `Makefile` targets: `up`, `down`, `migrate`, `revision`, `export-openapi`, `gen-client`, `api-dev`, `web-dev`, `lint`, `format`.
- `docs/boilerplate-plan.md`: copy of this spec, committed for in-repo documentation.

### 2. Backend (`apps/api`)
- `uv init` project, Python 3.13. Deps: `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`, `pydantic-settings`. Dev: `ty`, `ruff`, `pytest`, `pytest-asyncio`, `httpx`.
- `pyproject.toml`: configure `ruff` (line-length, select `E,F,I,UP,B`, format) and `ty` sections.
**Structure: domain-modular.** Each entity is a self-contained package under `src/app/modules/<entity>/` holding `routes.py`, `models.py`, `schemas.py`, `deps.py`, `use_cases.py`. Shared infra (`database/`, `settings.py`, common `deps.py`) lives at the same level as `modules/`.

- `settings.py`: `Settings(BaseSettings)` reading `DATABASE_URL`.
- `deps.py` (shared): `get_session` dependency + any cross-cutting deps.
- `database/session.py`: async engine + `async_sessionmaker`.
- `database/base.py`: `Base(DeclarativeBase)` + timestamp mixin (`created_at`, `updated_at` via `server_default=now()` / `onupdate`).
- `modules/vehicles/models.py`: `Vehicle` — `id` (UUID PK), `model: str`, `created_at`, `updated_at`.
- `modules/vehicles/schemas.py`: Pydantic `VehicleCreate`, `VehicleUpdate`, `VehicleRead` (`from_attributes`).
- `modules/vehicles/use_cases.py`: business logic / data access (list/get/create/update/delete).
- `modules/vehicles/deps.py`: module deps (e.g. `get_vehicle_or_404`).
- `modules/vehicles/routes.py`: `APIRouter` with CRUD endpoints + clean `operation_id`s (tidy generated client names).
- `modules/health/routes.py`: `GET /health`.
- `router.py`: aggregate each module's router; `main.py` includes it under `/api`.
- `main.py`: app factory, CORS for web origin.
- Alembic: async `env.py` wired to `Base.metadata`; initial migration creating `vehicles`. (TimescaleDB hypertable conversion deferred — Vehicle is relational; timeseries tables come later in the POC.)
- `scripts/export_openapi.py`: import app, write `app.openapi()` to `openapi.json`.
- `tests/test_vehicles.py`: smoke CRUD test against async client.

### 3. Frontend (`apps/web`)
- `pnpm` + TanStack Start scaffold (Vite-based). Add Tailwind (v4 via `@tailwindcss/vite`), TanStack Query, Biome.
- `biome.json`: lint + format rules (standard recommended set, tab/space + organize imports).
- shadcn init (`components.json`), add a couple components (button, table, input) for the demo page.
- `lib/api.ts`: configure hey-api client `baseURL` from `VITE_API_URL`.
- `lib/query-client.ts`: `QueryClient` + provider in `__root.tsx`.
- `openapi-ts.config.ts`: input `../api/openapi.json`, output `src/client`, plugins `@hey-api/client-fetch` + `@tanstack/react-query`.
- `routes/vehicles.tsx`: **list vehicles only** (generated TanStack Query options) using shadcn table. No create form/mutation. Proves read loop end-to-end. (BE keeps full CRUD; FE consumes list endpoint only.)

### 4. Docker Compose
- `db`: `timescale/timescaledb:latest-pg17` (Postgres 17 + Timescale). Env from `.env`, volume for persistence, healthcheck.
- `api`: built from `apps/api/Dockerfile` (uv-based image), depends_on db healthy, runs migrations then uvicorn, exposes port.
- Web left to run via `pnpm dev` locally (faster DX for POC); compose focuses on API + DB per request. Optional `web` service noted in README but not enabled by default.

### 5. Client generation flow
1. `make export-openapi` → runs `export_openapi.py` (uv) → writes `apps/api/openapi.json`.
2. `make gen-client` → runs `pnpm openapi-ts` in `apps/web` → regenerates `src/client`.
   Combined `make gen-client` can chain both. Generated dir gitignored; README documents regeneration after API changes.

## Verification

End-to-end check after scaffolding:
1. `make up` — TimescaleDB + API start; `docker compose ps` shows healthy; migration applied.
2. `curl localhost:8000/health` → `{"status":"ok"}`; `curl localhost:8000/docs` loads Swagger.
3. `curl -X POST localhost:8000/api/vehicles -d '{"model":"X"}'` creates; `GET` lists it.
4. `make export-openapi && make gen-client` — `apps/web/src/client` regenerates without errors.
5. `pnpm --dir apps/web dev` — open `/vehicles`, see vehicles listed via generated TanStack Query options (list only).
6. Quality gates: `make lint` (ruff + ty + biome) and `make format` run clean; `pytest` passes.

## Open / Deferred
- TimescaleDB hypertables + continuous aggregates: out of scope for boilerplate, but DB image chosen now so the extension is ready. Add a timeseries table (e.g. `vehicle_telemetry`) in a later migration.
- Auth: not included.

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Fleet management POC. Monorepo, two apps:

- `apps/api/` — FastAPI + SQLAlchemy 2.0 async + Alembic, managed with `uv` (Python 3.13).
- `apps/web/` — TanStack Start (React 19) + Tailwind v4 + shadcn/ui + TanStack Query, managed with `pnpm`.
- Database — TimescaleDB (Postgres 17). Hypertables/continuous aggregates deferred; extension in place for future timeseries work.

The web app talks to the API through a **typed TS client auto-generated from the API's OpenAPI schema**.

## Commands

All driven by the root `Makefile` (`make help` for full list). Run from repo root.

| Command | What |
| --- | --- |
| `make up` / `make down` | Start / stop docker stack (db + api) |
| `make migrate` | `alembic upgrade head` |
| `make revision m="msg"` | Autogenerate a migration |
| `make gen-client` | Re-export `apps/api/openapi.json` + regenerate TS client. **Run after any API surface change.** |
| `make api-dev` / `make web-dev` | Run a single app locally (reload) |
| `make lint` / `make format` / `make test` | Quality gates (both apps for lint/format; backend only for test) |
| `make install` | Install backend + frontend deps |

Backend lint = `ruff check` + `ty check`. Frontend lint = `tsc --noEmit` + `biome check`.

### Single test

```bash
cd apps/api && uv run pytest tests/test_vehicles.py::test_name
```

Tests run against in-memory SQLite (`aiosqlite`), not Postgres — `conftest.py` overrides `get_session` and creates tables via `Base.metadata.create_all` (no migrations in tests). `asyncio_mode = auto`; no `@pytest.mark.asyncio` needed.

## Backend architecture

Source under `apps/api/src/app/` (`pythonpath`/wheel package = `src`).

**Domain-modular layout** — code organized by entity, not by layer. Each entity lives in `modules/<entity>/` with the same file set:

- `models.py` — SQLAlchemy ORM model (inherits `Base`, usually `TimestampMixin` from `app.database.base`).
- `schemas.py` — Pydantic request/response models (`*Create`, `*Update`, `*Read`). `*Read` uses `from_attributes=True`.
- `use_cases.py` — business logic; plain async functions taking `AsyncSession`. No router/DI here.
- `routes.py` — thin FastAPI router; delegates to `use_cases`, maps ORM → `*Read` schema.

Wiring:
- `app.router.api_router` aggregates module routers, mounted under `/api` in `main.py`. Health router mounted at root (`/health`).
- Routes get a session via `SessionDep` (`app/deps.py`) = `Annotated[AsyncSession, Depends(get_session)]`.
- `get_session` (`app/database/session.py`) commits on success, rolls back on exception. Use cases call `session.flush()`, not commit.
- Errors: raise subclasses of `AppError` (`app/errors.py`, e.g. `NotFoundError`) carrying `status_code`/`detail`. A single exception handler in `main.py` maps them to JSON. Don't raise `HTTPException` directly.
- Settings via pydantic-settings (`app/settings.py`), loaded from `.env`.

**Adding an entity:** create `modules/<entity>/{models,schemas,use_cases,routes}.py`, include its router in `app/router.py`, import its models in `migrations/env.py` (so autogenerate sees them), then `make revision` + `make migrate`.

Each route sets an explicit `operation_id` (e.g. `listVehicles`) — these become the generated client's function names, so keep them stable and meaningful.

## Business domain

The system ingests raw per-vehicle telemetry, then **derives** higher-level state (live status, missions, maintenance, zone activity, anomalies) from the stream of readings. Ingestion is the only write path that comes from outside; everything else is computed.

### Ingestion & processing pipeline

1. `POST /api/telemetry` (`ingestTelemetry`) persists a raw `Telemetry` row and returns `202 Accepted` immediately. It enqueues one arq job per reading, carrying the full reading payload so the worker needs no DB read-back.
2. The worker runs `telemetry/processing.py::process_reading` in one transaction. It loads the vehicle's previous snapshot (`VehicleLatestState`), **diffs the new reading against it**, and emits anomalies, zone entry counts, and mission/maintenance transitions, then advances the snapshot.
3. Out-of-order guard: readings with `timestamp <= last_ts` are dropped (no replay/reordering in the POC — see [[telemetry-queue-durability]]).

Reading `timestamp`s are **epoch milliseconds**; derived business records (anomalies, missions, maintenance) are stamped with the equivalent UTC datetime via `app.timeutils.ms_to_dt`.

### Entities

- **vehicle** (`vehicles`) — the fleet unit. Thin: `id` + optional unique `external_id` (the customer/device-facing id). CRUD via `listVehicles`/`getVehicle`/`createVehicle`/`updateVehicle`/`deleteVehicle`. Everything else hangs off `vehicle_id`.

- **telemetry** (`telemetry`) — raw reading: `lat`/`lon`, `battery_pct`, `speed_mps`, `status` (`moving`/`idle`/`charging`/`faulted`), `error_codes`, optional `zone_entered`. Composite PK `(vehicle_id, timestamp)`. Becomes a TimescaleDB hypertable in the migration (partitioned by time + vehicle hash). Append-only, never updated.

- **vehicle_latest_state** (`vehicle_latest_state`) — one row per vehicle, upserted on every processed reading. Dual purpose: (a) serves the live-status query without scanning history, (b) is the "previous snapshot" the worker diffs against, and (c) holds `last_ts` as the processing cursor. Points at the current zone / active mission / active maintenance. Read via `listLatestStates` (sortable by `last_ts` or `external_id`) and `getFleetStatus` (counts per status). No write API — only the worker mutates it.

- **anomaly** (`anomalies`) — flagged condition detected during processing. Types and triggers (thresholds in `app/settings.py`):
  - `overspeed` — `speed_mps > max_speed_mps` (8.0)
  - `low_battery` — `battery_pct < min_battery_pct` (15)
  - `battery_drop` — battery falling faster than `max_battery_drop_pct_per_s` (2.0), computed from the delta vs. the previous snapshot
  - `error_code` — one per code present in the reading's `error_codes`
  
  Read-only API: `listAnomalies` filtered by `vehicle_id` / `start_ts` / `end_ts` / `limit`.

- **mission** (`missions`) — a run, opened when a vehicle starts `moving` and closed when it stops (`idle`/`charging`) → `completed`, or faults → `cancelled`. At most one `active` mission per vehicle (partial unique index). Derived only; no router.

- **maintenance** (`maintenance`) — opened when a vehicle enters `faulted`, closed when it recovers to any non-faulted status. At most one `active` record per vehicle (partial unique index). Opening a maintenance also cancels the active mission. Derived only; no router.

- **zone** (`zones`) — a named region with a historical `entry_count`. A reading's `zone_entered` field names the zone; the worker `get_or_create`s it and bumps `entry_count` only on a genuine transition (new zone ≠ current zone). Read via `listZones`.

State transitions driven by `status` changes (in `_handle_status`): `→faulted` cancels mission + opens maintenance; `faulted→` closes maintenance; `→moving` opens a mission; `→idle/charging` completes the active mission.

## Frontend architecture

Source under `apps/web/src/`. Import alias `@/` → `src/`.

- **File-based routing** (TanStack Router) in `src/routes/`. `routeTree.gen.ts` is generated (`tsr generate`) — don't edit.
- **Generated API client** in `src/client/` — fully generated by `@hey-api/openapi-ts`, **gitignored**, never hand-edit. Config in `openapi-ts.config.ts` reads `../api/openapi.json`. Runtime base URL set in `src/lib/api.ts` (`VITE_API_URL`).
- Data fetching uses the generated TanStack Query helpers, e.g. `import { listVehiclesOptions } from "@/client/@tanstack/react-query.gen"` then `useQuery(listVehiclesOptions())`. Routes preload via `loader` + `queryClient.ensureQueryData`.
- shadcn/ui components in `src/components/ui/`. Formatter/linter = Biome (not ESLint/Prettier).

## Workflow note

API and web are coupled through the OpenAPI schema. After changing API routes/schemas, run `make gen-client` before using new endpoints from the frontend, or the typed client will be stale.

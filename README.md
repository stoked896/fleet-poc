# Fleet POC

A fleet telemetry service: ingests per-vehicle telemetry, derives anomalies / zone-entry
counts / missions / maintenance from the stream, and serves live fleet state to a React
dashboard.

- **Backend** — FastAPI + SQLAlchemy 2.0 (async) + Alembic, managed with `uv` (Python 3.13). Domain-modular layout.
- **Database** — TimescaleDB (Postgres 17). `telemetry` is a hypertable; chosen for concurrent writes and timeseries access. See the ADR.
- **Processing** — arq + Redis worker derives state off the ingest path.
- **Frontend** — TanStack Start (React 19) + Tailwind + shadcn/ui + TanStack Query (`pnpm`).
- **API client** — typed TS client auto-generated from the OpenAPI schema (`@hey-api/openapi-ts`).

---

## 📄 For reviewers — start here

- **[`docs/ADR.md`](docs/ADR.md)** — Architecture Decision Record (1 page): the key
  decisions and why (raw-telemetry + worker derivation, Postgres/Timescale, the
  per-operation concurrency strategy), anomaly definitions, polling-vs-WebSocket,
  assumptions, scale plan, and what was deliberately left out.
- **[`docs/AI_INTERACTION_LOG.md`](docs/AI_INTERACTION_LOG.md)** — the AI interaction log:
  prompts issued, responses, the corrections/redirections I made, and a closing
  reflection.
- **Full agent sessions** — the complete, unedited Claude Code transcripts are committed
  at the repo root: `2026-06-14-002155-project-boilerplate-session.txt` (boilerplate) and
  `2026-06-14-101222-telemetry-implementation-agent-session.txt` (telemetry + endpoints +
  simulator). The AI log summarizes these.
- **Design specs** — the in-repo specs each piece of work was built from:
  [`docs/boilerplate-spec.md`](docs/boilerplate-spec.md) (scaffold),
  [`docs/telemetry-ingestion-spec.md`](docs/telemetry-ingestion-spec.md) (ingestion +
  derivation), and the live-dashboard
  [design spec](docs/superpowers/specs/2026-06-14-live-dashboard-design.md) +
  [plan](docs/superpowers/plans/2026-06-14-live-dashboard.md).
- **Backend architecture detail** — [`CLAUDE.md`](CLAUDE.md) documents the module layout,
  the ingestion/derivation pipeline, and the domain model end to end.

---

## Requirements

- **Docker + Docker Compose** — runs db + redis + api + worker (+ simulator). Enough on its own to evaluate the backend.
- For local frontend dev and quality gates: **`pnpm`**, **Node 20+**, **`uv`**.

---

## Run it

**One command runs the whole thing end to end:**

```bash
cp .env.example .env
make start
```

`make start` installs deps → starts db + redis + api + worker (api auto-migrates) →
generates the TS client → starts the simulator → runs the frontend in the foreground at
**http://localhost:3000** (the live dashboard) with **http://localhost:8000/docs** for the
API. `Ctrl+C` stops the frontend; `make down && make simulate-down` stops the rest.

To match the spec's 50-vehicle scenario, set `SIMULATOR_DEVICE_COUNT=50` in `.env` first.

The dashboard polls (TanStack Query `refetchInterval`) and shows the vehicles with current
status + battery, the most recent anomaly per vehicle, per-status fleet counts, and live
per-zone entry counts. (Polling rationale: see ADR.)

### Individual targets

Run any piece on its own (`make help` lists all):

| Command | What |
| --- | --- |
| `make up` / `make down` | Start / stop the backend stack (db + redis + api + worker). API auto-migrates on boot. |
| `make simulate` / `make simulate-down` | Start / stop the device simulator. |
| `make web-dev` | Run the frontend locally (http://localhost:3000). |
| `make gen-client` | Export OpenAPI + regenerate the typed TS client (run after any API change). |
| `make install` | Install backend + frontend deps. |
| `make migrate` | Apply Alembic migrations by hand (for local `make api-dev`). |
| `make api-dev` / `make worker-dev` | Run the API / arq worker locally. |
| `make test` | Backend pytest (in-memory SQLite — no Timescale/Redis needed). |
| `make lint` / `make format` | ruff + ty (backend) · tsc + biome (frontend). |

---

## API endpoints

| Method | Path | What |
| --- | --- | --- |
| `POST` | `/api/telemetry` | Ingest one reading → `202`; enqueues derivation. |
| `GET` | `/api/telemetry/latest` | Live state per vehicle (`?sort_by=last_ts\|external_id`). |
| `GET` | `/api/telemetry/fleet-status` | Per-status counts across the fleet + total. |
| `GET` | `/api/anomalies` | Recent anomalies; filter `vehicle_id`, `start_ts`, `end_ts` (epoch ms), `limit`. |
| `GET` | `/api/zones` | Zones with historical `entry_count`. |
| `GET/POST/PATCH/DELETE` | `/api/vehicles` | Vehicle CRUD. |
| `GET` | `/health` | Liveness. |

Full schema at `/docs`. Timestamps in telemetry are **epoch milliseconds**.

---

## Notes

- The typed frontend client (`apps/web/src/client/`) is **generated and gitignored** —
  run `make gen-client` after any API change.
- Known POC trade-off: a same-instant telemetry burst can be processed out of order by the
  worker; the stale-reading guard then skips that derivation. The raw row stays durable; a
  cursor/reconcile recovery is documented as deferred (see ADR §4 and `processing.py`).

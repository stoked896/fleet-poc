# AI Interaction Log

Tool: **Claude Code (Opus 4.8)**, two sessions on 2026-06-14. Full transcripts are in
the repo root (`2026-06-14-*-session.txt`). Below are the meaningful prompts, the
responses, and the corrections I made. The work was driven plan-first: I had the agent
brainstorm options and write a spec/plan, I reviewed and rejected/edited it, then it
implemented.

---

## Session 1 — Boilerplate scaffold

**Prompt:** "Build the POC boilerplate. FastAPI + uv backend (ty, ruff), Postgres +
SQLAlchemy + Alembic, docker-compose for api+db. Frontend: pnpm + TanStack Start +
Tailwind + shadcn + TanStack Query, Biome. Auto-generated TS client from the OpenAPI
schema. Propose a structure for me to review."

**Response (summary):** Asked clarifying questions (monorepo layout, which OpenAPI→TS
generator, sample domain). I answered: `apps/api` + `apps/web`, `@hey-api/openapi-ts`,
a `Vehicle` CRUD sample — and added that the DB image must be **TimescaleDB** because the
POC will later carry time-series with continuous aggregates. It produced a full plan
(domain-modular backend, generated-client flow, compose with Timescale).

**Correction I made:** It put a not-found fetch-and-raise (`get_vehicle_or_404`) in a
route **dependency**. I redirected: *all business logic belongs in the use-case layer;
`deps.py` must stay minimal.* It refactored to raise a **domain exception + central
handler** and made the use cases resolve entities internally.

---

## Session 2 — Telemetry ingestion + state derivation

**Prompt:** "Use the brainstorming skill. The API must ingest 1 Hz telemetry per vehicle
(gave the JSON shape). Store it in a TimescaleDB hypertable with continuous aggregates,
partitioned by time and vehicle_id. From the stream, derive: anomalies (battery dropping
too fast, overspeed…), zone entry counts, and mission status transitions. Make
last-status-per-device cheap to fetch for live status. Propose the best way to do state
comparison — I was thinking FastAPI background tasks, propose more options."

**Response (summary):** Brainstormed four execution models — (A) sync diff in the ingest
use-case, (B) FastAPI `BackgroundTasks`, (C) arq/Redis worker, (D) Timescale continuous
aggregates + scheduled check. It flagged (B) as risky (no durable previous-state, no
ordering, lost on crash) and recommended A+D, but surfaced the choice. It also caught a
real mismatch: the example uses `"v-12"` while the `Vehicle` PK is a UUID.

**Decisions / redirections I made during brainstorming:**
- Execution model → **arq + Redis worker** (not background tasks).
- `"v-12"` mismatch → add an `external_id` column; **auto-create** the vehicle on an
  unknown id.
- Derived-data tables → anomalies / zones / **zone_events** / missions / maintenance, and
  I defined the mission & maintenance lifecycle (moving→active, idle/charging→completed,
  fault→cancel mission + open maintenance atomically, recover→close maintenance).
- Ingest shape → single record. Anomaly set → overspeed / battery-drop / low-battery /
  error-codes. Continuous aggregate → per-vehicle 1-min rollup.

**Correction 1 — zone model.** I realized I was wrong about a requirement: there's no need
for a `zone_events` log or current-occupancy tracking — only the **historical** count of
entries matters. I had it **drop `ZoneEvent`** and instead add an `entry_count` field on
`Zone`, incremented by 1 on each entry, and stressed the increment must be **atomic**
because multiple vehicles can enter the same zone at the same instant. It implemented an
atomic `UPDATE … SET entry_count = entry_count + 1`.

**Correction 2 — a batch of five.** (a) Telemetry timestamps must be **epoch
milliseconds**, not a datetime. (b) Drop the `model` column from `Vehicle` (leftover from
the boilerplate; `external_id` replaces it). (c) `list_latest_states` must sort by
`last_ts` **and** by `external_id`. (d) `get_zone` must **raise** if the zone doesn't
exist, like the vehicle use-case. (e) The processing **job should receive the whole
reading payload** so the worker doesn't re-query telemetry. All applied.

**Prompt — missing endpoints:** "Add: (1) list recent anomalies, last 10, sorted by
timestamp, filterable by `vehicle_id` and time range `start_ts`/`end_ts`; (2) current
aggregate fleet status (per-status counts)."

**Response/decisions:** Filter anomalies by UUID and return both ids; `start_ts`/`end_ts`
in epoch ms; fleet-status returns an object **plus total**, lives at
`/telemetry/fleet-status` computed with `GROUP BY status` over `vehicle_latest_state`.
Implemented with tests; I approved.

**Prompt — simulator:** asked for a standalone Docker container that simulates vehicles
emitting telemetry, to exercise the system end-to-end under concurrent load.

---

## Reflection

- **Strong at scaffolding and breadth.** It stood up a coherent full-stack monorepo
  (modular FastAPI, Alembic, generated TS client, compose) fast, and its brainstorm of
  execution models was genuinely useful — it laid out trade-offs I'd otherwise have to
  research, and correctly warned me off FastAPI background tasks.
- **Strong at catching inconsistencies I introduced.** It flagged the `v-12` vs UUID
  mismatch on its own, and absorbed my mid-stream requirement changes (dropping
  `zone_events`, switching to epoch-ms) cleanly across models, migrations, and tests.
- **Weak on layering discipline without being told.** It put business logic (the 404
  raise) in a dependency; I had to enforce the use-case-layer boundary explicitly.
- **It over-builds when the spec is loose.** Its first cut modeled `zone_events` +
  occupancy when the requirement was just a counter — I had to cut scope back to an
  atomic `entry_count`. Left unchecked it adds plausible-but-unrequested complexity.
- **What I double-checked manually:** the concurrency primitives (atomic increment,
  the fault transaction atomicity, fleet-status under concurrent updates), that the
  Timescale-only DDL stayed in the migration (so SQLite tests still run), and the
  out-of-order drop trade-off (`processing.py:45`) — that one is a known, documented gap,
  not an oversight.

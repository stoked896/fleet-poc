# ADR — Fleet Telemetry Service

**Status:** Accepted · **Date:** 2026-06-14 · **Author:** stoked896

Backend: FastAPI + SQLAlchemy 2.0 (async) + Alembic, on TimescaleDB (Postgres 17),
with an arq/Redis worker. Frontend: TanStack Start (React 19) + TanStack Query,
consuming a typed client auto-generated from the API's OpenAPI schema.

---

## 1. Most important decisions

### 1.1 Telemetry is *raw*; all higher-level state is *derived* by a worker

The single external write path is `POST /api/telemetry`. The endpoint only persists
the raw reading and returns `202 Accepted`; it enqueues one **arq** job per reading
(carrying the full payload, so the worker needs no DB read-back). The worker loads the
vehicle's previous snapshot (`vehicle_latest_state`), **diffs the new reading against
it**, and from that single diff emits anomalies, zone-entry increments, and
mission/maintenance transitions, then advances the snapshot.

*Why:* it keeps ingestion cheap and able to absorb bursts (write + enqueue, nothing
heavy on the request path), and it concentrates every derivation rule in one
transactional function (`telemetry/processing.py`) that is trivially unit-testable in
isolation. I considered (A) doing the diff synchronously in the request, (B) FastAPI
`BackgroundTasks`, and (C) the arq worker. (B) was rejected — fire-and-forget loses the
"previous state" across restarts and gives no durability for stateful diffing. The
worker (C) decouples ingest latency from derivation and is the natural growth path.

This is also a comfortable fit for the data rate: at 1 Hz per vehicle (50 vehicles ≈ 50
jobs/s) the enqueue + diff path keeps up with ample headroom. The async-worker choice
here is about durability and clean separation, not throughput pressure at this frequency.

`vehicle_latest_state` (one upserted row per vehicle) does triple duty: it is the diff's
"previous", it serves live status in one cheap indexed query (never scanning history),
and its `last_ts` is the processing cursor.

### 1.2 TimescaleDB (Postgres) over SQLite

Telemetry is high-volume append-only time-series (50 vehicles × 1 Hz). I chose
**Postgres**, specifically the **TimescaleDB** image, and made `telemetry` a hypertable
partitioned by **time and `vehicle_id` (hash)**, plus a per-vehicle 1-minute continuous
aggregate for rate/trend rollups.

*Why Postgres over SQLite:* the spec demands correctness under **concurrent** writes
(burst ingestion, same-instant zone entries, atomic fault handling). Postgres gives real
row-level locking and MVCC; SQLite serializes writers with a single database-level lock,
which is the wrong model for "50 vehicles writing simultaneously". *Why Timescale:*
hypertable partitioning + continuous aggregates are purpose-built for this access pattern
(recent-window queries, per-vehicle rollups) and cost nothing to adopt now.
Trade-off accepted: heavier to run locally than a file. Mitigated with Docker Compose.

### 1.3 Concurrency strategy is pushed into the database, per operation

Rather than application-level locks, each concurrency-sensitive operation uses the
narrowest correct DB primitive:

- **Zone counter** — `UPDATE zones SET entry_count = entry_count + 1 WHERE id = …`.
  The read-modify-write happens atomically inside the DB under a row lock, so N vehicles
  entering the same zone in the same second each count exactly once. (I deliberately
  dropped an earlier `zone_events` audit-log design I made once we agreed it was overkill
  and only the *historical* entry count matters — counting rows is heavier than an atomic increment.)
- **Fault transition** — cancelling the active mission *and* opening a maintenance record
  happen in **one transaction**, so the two writes are all-or-nothing. A **partial unique
  index** enforces "at most one active mission / maintenance per vehicle" at the schema
  level, not just in code.
- **Fleet status** — `SELECT status, count(*) GROUP BY status` over
  `vehicle_latest_state`, read on an MVCC snapshot; consistent under concurrent upserts
  with no locking and no scan of the raw hypertable.

### Anomaly definition (justification)

An anomaly is a derived flag raised when a reading breaks a configurable rule
(thresholds in `settings`):

| Type | Rule | Why |
| --- | --- | --- |
| `overspeed` | `speed_mps > 8.0` | Safety limit for a warehouse robot. |
| `low_battery` | `battery_pct < 15` | Risk of stranding mid-aisle. |
| `battery_drop` | `Δbattery / Δt > 2.0 %/s` vs previous snapshot | Catches cell faults a static threshold misses — needs the diff. |
| `error_code` | any code present in `error_codes` | Device self-reported fault; one anomaly per code. |

These are instantaneous, per-reading rules — cheap to evaluate inside the existing diff,
and "real-time" in the sense that they are emitted as each reading is processed. Slower
trend anomalies are the job of the continuous aggregate, left as future work.

### Frontend: polling, not WebSockets (justification)

The dashboard polls the read endpoints with TanStack Query (`refetchInterval`). At
50 vehicles the payloads are tiny and a few-second refresh is well within the "live"
bar the spec asks for. Polling needs no stateful connection, no fan-out/broadcast
infrastructure, no reconnection logic, and composes directly with the generated
query client. WebSockets would add real-time push but also a connection lifecycle,
backpressure, and server-side fan-out — cost the POC's scale does not justify.
At significantly higher scale or sub-second latency needs, push (SSE/WebSocket) becomes
worthwhile.

---

## 2. Unclear requirements & assumptions

- **Missions were barely specified.** I assumed: a mission opens when a vehicle starts
  `moving`, completes when it stops (`idle`/`charging`), and is cancelled when it faults.
  At most one active mission per vehicle. This is the largest interpretive leap.
- **Maintenance lifecycle** is my definition: opened on entering `faulted`, closed on
  recovering to any non-faulted status.
- **Zone counter semantics** — assumed *historical total entries*, not current occupancy,
  and that the edge client populates `zone_entered` correctly on a genuine boundary cross
  (I only bump the count when the entered zone differs from the current one).
- **Timestamps** — assumed device epoch milliseconds as canonical time; derived records
  are stamped with the equivalent UTC datetime.
- **Vehicle identity** — the spec's `"v-12"` ids vs. a UUID PK: I added an `external_id`
  and auto-register an unknown device on first reading.
- **Ingest shape** — assumed single-record POST (not batch).

---

## 3. What changes at significant scale

"Significantly" = thousands of vehicles and/or sub-second telemetry, multi-tenant.

- **Device organization** — let users classify devices with tags/groups (e.g. by site or
  customer) so queries and dashboards scope to a fleet subset instead of all devices.
- **Ingestion** — replace the single-record POST + per-reading job with **batched
  ingestion** and a partitioned log (Kafka/Kinesis) keyed by `vehicle_id` to get
  per-vehicle ordering for free, removing the out-of-order drop. Scale the arq worker
  pool horizontally; shard by `vehicle_id` so each vehicle's readings process in order.
- **Processing correctness** — add the deferred **cursor/reconcile** sweep so dropped or
  out-of-order jobs are recovered from the durable raw table rather than lost.
- **Storage** — enable Timescale compression + retention policies on the hypertable;
  serve dashboards from continuous aggregates, not raw rows.
- **Live updates** — switch the dashboard from polling to push (SSE/WebSocket) once the
  fan-out cost is justified.
- **Read path** — cache fleet-status / zone-counts; add read replicas.

---

## 4. Deliberately left out

- **Authentication / authorization** — no auth on any endpoint, including ingest.
  Out of scope for a time-boxed POC; would gate ingest with device credentials in prod.
- **Pagination** — list endpoints return bounded results (e.g. anomalies default 10 / cap
  100) instead of cursor pagination.
- **Out-of-order / replay handling** — readings with `timestamp <= last_ts` are dropped
  rather than reordered (`telemetry/processing.py:45`). Under a same-instant burst, arq
  can process readings out of order and a derivation can be skipped; the **raw row is
  still durable**, so a later cursor/reconcile sweep can recover it. Accepted for the POC.
- **Trend/windowed anomalies** — the continuous aggregate exists but no rule consumes it
  yet; only instantaneous per-reading anomalies are emitted.
- **Zone occupancy / per-vehicle zone history** — only the historical entry count is kept.

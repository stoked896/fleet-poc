# Telemetry Ingestion + State Derivation

**Status:** Implemented & verified (2026-06-14).

## Context

The API must ingest per-vehicle telemetry at 1 Hz, store it durably for time-series
analysis, and derive higher-order state from it: anomalies, zone entry counts, missions,
and maintenance. Live status (battery, location, status) for many vehicles must be
fetchable in one cheap query — never by scanning the raw history.

Design decisions (from brainstorming):

- **Storage:** TimescaleDB hypertable `telemetry`, partitioned by time **and** `vehicle_id`
  (hash space dimension), plus a per-vehicle 1-minute **continuous aggregate**.
- **Live status:** a dedicated `vehicle_latest_state` table (one row/vehicle), upserted on
  every reading. Serves both the live-status API and the "previous state" for diffing.
- **Processing:** **arq + Redis** async worker. API writes the raw row and enqueues a job;
  the worker does all state comparison and derivation. The worker drops readings whose
  `timestamp <= last_ts` (out-of-order / replay guard).
  POC trade-off: under concurrent/out-of-order job delivery a reading's derivation can be
  skipped — raw data is still durable, and a cursor/reconcile sweep can be added later to
  recover. Accepted for now.
- **Vehicles:** add `external_id` (e.g. `"v-12"`); auto-create a vehicle on first unknown id.
- **Ingest:** single-record `POST`; reading `timestamp` is epoch milliseconds (the device's
  canonical time), stored as bigint. Derived business records (anomalies/missions/maintenance)
  are stamped with the equivalent UTC datetime.
- **Zones:** seeded at API startup from a hardcoded `ZONE_NAMES` constant, created if absent.

## Architecture / data flow

```
device --POST /api/telemetry--> [API]
                                  1. resolve/create vehicle by external_id
                                  2. INSERT telemetry row
                                  3. enqueue arq job(whole reading payload)
                                  4. 202 Accepted
                                         |
                                    [Redis]
                                         |
                                 [arq worker] process_reading:
                                  - load vehicle_latest_state (prev)
                                  - if reading.ts <= prev.last_ts: skip (stale)
                                  - detect anomalies          -> anomalies
                                  - zone change               -> zones.entry_count += 1
                                  - status transition         -> missions / maintenance
                                  - upsert vehicle_latest_state
```

## Database schema

Models are **plain SQLAlchemy** (so SQLite tests via `create_all` work). Timescale-only DDL
(`create_hypertable`, `add_dimension`, continuous aggregate, policies) lives **only in the
migration** via `op.execute`. Enum values are lowercase.

- **`telemetry`** (hypertable) — `vehicle_id` (FK→vehicles.id), `timestamp` (**bigint epoch
  milliseconds**), `lat`, `lon`, `battery_pct` (int), `speed_mps` (float), `status`
  (`vehicle_status`: moving/idle/charging/faulted), `error_codes` (JSON), `zone_entered`
  (str|null). Composite PK `(vehicle_id, timestamp)`. Integer-time hypertable:
  `create_hypertable('telemetry', by_range('timestamp', 604800000))` +
  `add_dimension('telemetry', by_hash('vehicle_id', 4))` + `set_integer_now_func` (a
  `telemetry_now_ms()` returning epoch ms) so the continuous-aggregate policy works.
- **`vehicle_latest_state`** — PK `vehicle_id`. `last_ts` (epoch ms), `lat`, `lon`,
  `battery_pct`, `speed_mps`, `status`, `current_zone_id` (FK→zones, null), `active_mission_id`,
  `active_maintenance_id`. Upserted each reading; indexed on `current_zone_id`.
- **`vehicles`** — `id` (UUID), `external_id` (unique, the device id "v-12"), timestamps.
  (No `model` column.)
- **`anomalies`** — `id`, `vehicle_id`, `type` (`anomaly_type`: overspeed/battery_drop/
  low_battery/error_code), `timestamp`, `detail` (JSON).
- **`zones`** — `id`, `name` (unique), `entry_count` (int, default 0). Seeded from `ZONE_NAMES`.
  `entry_count` is the total historical entries, incremented atomically on each genuine entry
  (no current-occupancy / per-vehicle tracking).
- **`missions`** — `id`, `vehicle_id`, `status` (`mission_status`: active/completed/cancelled),
  `started_at`, `ended_at`. Partial unique index → at most one `active` per vehicle.
- **`maintenance`** — `id`, `vehicle_id`, `active` (bool), `opened_at`, `closed_at`. Partial
  unique index → at most one `active=true` per vehicle.

## Derivation rules (worker)

**Anomalies** (thresholds in `settings`, defaults shown):
- `speed_mps > max_speed_mps` (8) → `overspeed`
- `(prev.battery_pct - battery_pct) / dt > max_battery_drop_pct_per_s` (2) → `battery_drop`
- `battery_pct < min_battery_pct` (15) → `low_battery`
- non-empty `error_codes` → one `error_code` anomaly per code

**Zones:** `zone_entered = name` and differs from `current_zone_id` → atomic
`zones.entry_count += 1` (row-level `UPDATE ... SET entry_count = entry_count + 1`, correct
under concurrent same-instant entries); update `current_zone_id`. `zone_entered = null` or same
zone → no change.

**Missions / maintenance (status transitions, atomic in one transaction):**
- leaving `faulted` (any non-faulted status): close the active maintenance record.
- → `faulted`: cancel the active mission **and** open a maintenance record (atomic).
- → `moving`: create an `active` mission.
- → `idle`/`charging`: complete the active mission.
- Single-active enforced by partial unique indexes; worker also guards explicitly.

## Continuous aggregate

`telemetry_1min` materialized view: `time_bucket(60000, timestamp)` (60000 ms = 1 min, integer
time) per `vehicle_id` → `avg/min battery_pct`, `avg/max speed_mps`, `count(*)`, with a refresh
policy (offsets in ms).

## Files (as built)

New modules (follow `modules/vehicles/` shape):
- `modules/telemetry/` — `models.py` (`Telemetry`, `VehicleLatestState`, `VehicleStatus`),
  `schemas.py` (`TelemetryCreate`, `IngestAck`, `LatestStateRead`, `LatestStateSort`),
  `use_cases.py` (`ingest`, `list_latest_states(sort_by)` — joins `vehicles` for `external_id`),
  `routes.py` (`ingestTelemetry` → 202; `listLatestStates?sort_by=last_ts|external_id`;
  `getFleetStatus` → `GET /api/telemetry/fleet-status`, per-status counts + total from
  `vehicle_latest_state`, all 4 statuses zero-filled),
  `processing.py` (`ReadingData` dataclass + diff engine; the worker passes the whole reading so
  no telemetry re-query).
- `app/timeutils.py` — `ms_to_dt` / `dt_to_ms` (shared by processing + anomalies).
- `modules/anomalies/` — models + `schemas.py` (`AnomalyRead`), `use_cases.py`
  (`list_anomalies` — vehicle + epoch-ms range filters, newest-first, default limit 10/cap 100,
  joins `vehicles` for `external_id`), `routes.py` (`listAnomalies` → `GET /api/anomalies`).
- `modules/missions/`, `modules/maintenance/` (models only),
  `modules/zones/` (`Zone` with `entry_count`, `seed_zones`/`get_or_create_zone`/`increment_entry_count`/`list_zones` + `listZones`).

Wiring / infra:
- `modules/vehicles/` — add `external_id` (unique) + `get_or_create_by_external_id`.
- `app/worker.py` — arq `WorkerSettings` + `process_reading_job` → `telemetry.processing`.
- `app/queue.py` — arq pool helper + `ArqDep` (None when no Redis, so tests skip enqueue).
- `app/models.py` — imports every ORM model so any entrypoint (worker, Alembic) resolves FKs.
- `app/settings.py` — `redis_url` + anomaly thresholds.
- `app/router.py` — include telemetry + zones routers; import `app.models`.
- `app/main.py` — lifespan: seed zones, open/close arq pool.
- `migrations/env.py` — import `app.models`; online migrations run in **AUTOCOMMIT** (Timescale
  hypertable + continuous-aggregate DDL cannot run in a transaction block).
- `migrations/versions/a1b2c3d4e5f6_*.py` — tables + enums, hypertable, `add_dimension`,
  partial unique indexes, continuous aggregate + refresh policy.
- `docker-compose.yml` — `redis` + `worker` services; api/worker get `REDIS_URL`.
- `pyproject.toml` — add `arq`. `Makefile` — `worker-dev` target.

## Testing (SQLite, no Timescale)

- `tests/test_telemetry.py` — ingest auto-creates a vehicle by `external_id`, returns 202,
  reuses the vehicle on repeat; `latest`/`zones` endpoints respond.
- `tests/test_processing.py` — calls `processing.process_reading` directly: each anomaly type,
  zone entry_count increment (incl. multiple vehicles, atomic), mission create/complete, fault → mission cancelled + maintenance
  opened, recover → maintenance closed, stale reading skipped.
- Worker/Timescale/arq not exercised in tests; the worker is a thin wrapper over `process_reading`.

## End-to-end verification (done)

1. `make up`, `make migrate`.
2. `psql`: `telemetry` is a 2-dimension hypertable (time + `vehicle_id`); `telemetry_1min` exists.
3. POST `v-12`-style readings ~1.2 s apart: moving→faulted, zone change, fast battery drop.
4. Confirmed: `overspeed` + `battery_drop` + `error_code` anomalies; mission `cancelled`;
   maintenance `active`; `zones.entry_count` (two vehicles into one zone = 2, repeats not recounted); `GET /api/telemetry/latest` live
   state; continuous aggregate (avg 76 / min 68 / max_speed 9.5 / 3 samples).
5. `make gen-client` refreshed the TS client (`ingestTelemetry`, `listLatestStates`, `listZones`).

Note: a same-instant burst can be processed out of order by arq; the stale guard then drops the
earlier readings' derivation. Real 1 Hz spacing avoids this. See the deferred cursor/reconcile
design for a durable fix.

## Deferred (out of scope)

- Cursor/reconcile recovery for dropped/out-of-order jobs, batch ingest, compression/retention
  policies, dashboards, fleet-wide aggregates, auth on ingest.

# Live Fleet Dashboard — Design

Date: 2026-06-14
App: `apps/web` (TanStack Start + React 19 + Tailwind v4 + shadcn/ui + TanStack Query)

## Goal

A live dashboard on the web app's home route showing fleet state derived from
telemetry. Two tabs:

- **Fleet** (default): fleet status summary + device list + recent anomalies.
- **Zones**: zone list with entry counts.

Per-device drill-in via a right-side drawer (Sheet) showing vehicle info and its
latest anomalies.

## Requirements

1. Device list with current status, battery pct, and an icon when the device has
   an open active maintenance.
2. Recent anomalies across all vehicles.
3. Each device row has an icon that opens a panel with that vehicle's info and
   its latest anomalies.
4. Fleet status summary: device counts per status (uses `getFleetStatus`).
5. A tab to switch to a zones list showing entry counts.

## Decisions (from brainstorming)

- **Liveness:** poll every **1s** via `refetchInterval: 1000` per query.
- **Routing:** replace `/` (index) — dashboard is the home page.
- **Detail UI:** right-side drawer (shadcn `Sheet`).
- **Layout:** Fleet tab stacks summary + devices + recent anomalies; Zones is a
  separate tab.
- **No tests** (POC).

## Backend

No API changes. All five operations already exist in the generated client:

| Need | Generated client op | Notes |
| --- | --- | --- |
| Fleet summary counts | `getFleetStatus` | `{moving,idle,charging,faulted,total}` |
| Device rows | `listLatestStates` | `LatestStateRead[]`; sort_by `last_ts`\|`external_id` |
| Recent anomalies (all) | `listAnomalies` | `query: { limit }` |
| Per-vehicle anomalies | `listAnomalies` | `query: { vehicle_id, limit }` |
| Zones | `listZones` | `{ id, name, entry_count }` |

Relevant response shapes:

- `LatestStateRead`: `vehicle_id`, `external_id`, `last_ts`, `lat`, `lon`,
  `battery_pct`, `speed_mps`, `status`, `current_zone_id`, `active_mission_id`,
  `active_maintenance_id`.
- `AnomalyRead`: `id`, `vehicle_id`, `external_id`, `type`, `timestamp` (epoch
  ms), `detail` (dict|null).
- Status enum values: `moving` | `idle` | `charging` | `faulted`.

`make gen-client` is **not** required — client already covers these.

## Data layer (TanStack Query)

Use generated `*Options` helpers from `@/client/@tanstack/react-query.gen`.

| Query | Options call | refetchInterval | enabled |
| --- | --- | --- | --- |
| Fleet summary | `getFleetStatusOptions()` | 1000 | always |
| Devices | `listLatestStatesOptions({ query: { sort_by: "external_id" } })` | 1000 | always |
| Recent anomalies | `listAnomaliesOptions({ query: { limit: 20 } })` | 1000 | always |
| Zones | `listZonesOptions()` | 1000 | Zones tab active |
| Vehicle anomalies | `listAnomaliesOptions({ query: { vehicle_id, limit: 20 } })` | 1000 | drawer open |

Per query-best-practices:

- `qk-*`: query keys come from generated helpers (already array-structured and
  include the `query` params) — do not hand-roll keys.
- `enabled` gates the lazy queries (Zones tab, drawer) so they don't poll while
  unmounted/closed — keeps the 1s cadence cheap.
- `refetchInterval` is set by spreading the generated options and overriding,
  e.g. `useQuery({ ...getFleetStatusOptions(), refetchInterval: 1000 })`.
- Route `loader` warms the always-on Fleet queries via
  `context.queryClient.ensureQueryData(...)` for the three Fleet-tab options, so
  first paint is not a spinner. Lazy queries are not preloaded.

Note on cadence: 1s polling is aggressive but acceptable for a POC. The lazy
`enabled` gating ensures only the visible tab's queries poll.

## Components

New dir `src/components/dashboard/`:

- `FleetSummary.tsx` — reads `getFleetStatus`; renders total + four per-status
  cards (Card + Badge). Status→color map shared (see below).
- `DeviceTable.tsx` — reads `listLatestStates`; columns: external_id (mono),
  status (Badge), battery_pct, maintenance icon (`Wrench` from lucide, shown
  only when `active_maintenance_id != null`), and a details icon button
  (`PanelRightOpen`/`Info`) that calls `onSelect(vehicle_id)`. Empty + loading
  states.
- `AnomaliesList.tsx` — reusable list of `AnomalyRead[]` passed as a prop, so it
  serves both the recent-all list (Fleet tab) and the per-vehicle list (drawer).
  Renders type Badge, external_id, formatted timestamp, optional detail summary.
- `VehicleDetailSheet.tsx` — shadcn `Sheet`, controlled by
  `open`/`onOpenChange`. Props: the selected `LatestStateRead` row (for header
  info: external_id, status, battery, zone/mission/maintenance ids) and the
  `vehicle_id`. Runs the per-vehicle `listAnomalies` query (enabled while open)
  and renders it via `AnomaliesList`.
- `ZonesTable.tsx` — reads `listZones`; columns name + entry_count, sorted by
  entry_count desc.

Shared helpers:

- `src/lib/format.ts` — `formatTs(ms: number)` → `new Date(ms).toLocaleString()`.
- `src/lib/status.ts` — `STATUS_VARIANT` map keyed on status string → Badge
  variant/className; small helper for status label/color reuse across
  FleetSummary, DeviceTable, VehicleDetailSheet.

## Route composition

`src/routes/index.tsx` rewritten:

- `Route` with `loader` warming the three Fleet queries.
- Component holds:
  - `tab` state (`"fleet" | "zones"`) via shadcn `Tabs` (controlled, so we know
    when Zones is active to gate `listZones`).
  - `selected` state (`LatestStateRead | null`) for the drawer; set by
    `DeviceTable` row icon, cleared on Sheet close.
- Fleet tab content: `<FleetSummary />`, `<DeviceTable onSelect={...} />`,
  `<AnomaliesList items={recentAnomalies} />`.
- Zones tab content: `<ZonesTable />`.
- `<VehicleDetailSheet open={!!selected} row={selected} ... />` rendered once at
  route level.

## shadcn/ui components to add

Only `table.tsx` exists. Add via shadcn CLI (style new-york, base zinc already
configured): `tabs`, `sheet`, `badge`, `card`, `button`. lucide-react,
class-variance-authority, clsx, tailwind-merge already installed; `cn` exists.

## Error / loading / empty states

- Each table/list: `isLoading` → "Loading…", `isError` → red error line, empty
  data → muted "No … yet." (match existing `vehicles.tsx` style).
- Drawer: while per-vehicle anomalies load, show loading line; empty → "No
  anomalies."

## Out of scope

- No map / lat-lon visualization (POC; data shown as raw numbers in drawer).
- No mission/maintenance detail fetch — drawer shows the ids/flags from the
  latest-state row only.
- No realtime transport (WebSocket/SSE) — polling only.
- No tests.

## Verification

- `make lint` (tsc --noEmit + biome) passes.
- Manual: `make up` + `make web-dev`, confirm tabs, live updating counts/rows,
  maintenance icon, drawer with per-vehicle anomalies, zones list.

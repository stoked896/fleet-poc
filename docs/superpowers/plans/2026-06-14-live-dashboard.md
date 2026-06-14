# Live Fleet Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a live polling dashboard at the web app home route showing fleet status summary, device list, recent anomalies, a per-vehicle detail drawer, and a zones tab.

**Architecture:** Rewrite `apps/web/src/routes/index.tsx` as a two-tab dashboard (Fleet / Zones). Data via generated TanStack Query `*Options` helpers with `refetchInterval: 1000`; lazy queries (Zones tab, detail drawer) gated by `enabled`. Presentational components in `src/components/dashboard/`, shared helpers in `src/lib/`.

**Tech Stack:** TanStack Start (React 19), TanStack Query, Tailwind v4, shadcn/ui (new-york, zinc), lucide-react. Package manager: pnpm. No backend changes; generated client already covers all endpoints.

---

## Notes for the implementer

- **No tests** — this is a POC frontend with no test infra. "Verify" = type-check + lint, not unit tests.
- **Verification command** (run from repo root):
  ```bash
  cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src
  ```
  Expected: no type errors, biome reports no errors (it may auto-suggest formatting — run `pnpm exec biome check --write src` to apply, then re-check).
- **Import alias:** existing routes use `@/` (e.g. `@/client/...`, `@/components/ui/table`). Use `@/` in new app code. shadcn-CLI-generated `ui/` files may use `#/` — leave them as the CLI writes them (both `#/` and `@/` map to `src/`).
- **Generated client location:** `@/client/@tanstack/react-query.gen` exports the `*Options` helpers; types come from `@/client` (or `@/client/types.gen`). Confirm exact export names by opening the generated file if unsure — it is gitignored but present after `make install`/`make gen-client`.
- **Do NOT run `make gen-client`** — no API surface changed.
- **Timestamps are epoch milliseconds.**

## File structure

| File | Responsibility |
| --- | --- |
| `apps/web/src/components/ui/{tabs,sheet,badge,card,button}.tsx` | shadcn primitives (CLI-generated) |
| `apps/web/src/lib/format.ts` | `formatTs(ms)` timestamp formatter |
| `apps/web/src/lib/status.ts` | status → Badge variant/label map |
| `apps/web/src/components/dashboard/FleetSummary.tsx` | fleet status counts |
| `apps/web/src/components/dashboard/DeviceTable.tsx` | device rows + maintenance icon + details button |
| `apps/web/src/components/dashboard/AnomaliesList.tsx` | reusable anomaly list (takes items prop) |
| `apps/web/src/components/dashboard/VehicleDetailSheet.tsx` | right drawer: vehicle info + its anomalies |
| `apps/web/src/components/dashboard/ZonesTable.tsx` | zones + entry counts |
| `apps/web/src/routes/index.tsx` | dashboard route: tabs, loader, drawer state, composition |

---

## Task 1: Add shadcn primitives

**Files:**
- Create: `apps/web/src/components/ui/tabs.tsx`, `sheet.tsx`, `badge.tsx`, `card.tsx`, `button.tsx` (CLI-generated)

- [ ] **Step 1: Run the shadcn add command**

```bash
cd apps/web && pnpm dlx shadcn@latest add tabs sheet badge card button
```
Expected: five files created under `src/components/ui/`. If the CLI prompts to overwrite `components.json` or existing files, decline overwriting `components.json`.

- [ ] **Step 2: Verify the files exist and type-check**

```bash
cd apps/web && ls src/components/ui && pnpm exec tsc --noEmit
```
Expected: `badge.tsx button.tsx card.tsx sheet.tsx table.tsx tabs.tsx` present; no type errors. (`sheet` pulls in `@radix-ui/react-dialog`; `tabs` pulls in `@radix-ui/react-tabs` — the CLI installs them. If a peer dep is missing, run `pnpm install`.)

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/components/ui apps/web/package.json apps/web/pnpm-lock.yaml
git commit -m "feat(web): add shadcn tabs/sheet/badge/card/button primitives"
```

---

## Task 2: Shared helpers (format + status)

**Files:**
- Create: `apps/web/src/lib/format.ts`
- Create: `apps/web/src/lib/status.ts`

- [ ] **Step 1: Write `format.ts`**

```ts
/** Format an epoch-millisecond timestamp for display. */
export function formatTs(ms: number): string {
	return new Date(ms).toLocaleString();
}
```

- [ ] **Step 2: Write `status.ts`**

The four telemetry statuses and their Badge styling. `VehicleStatus` is the
generated enum-like type; we key on its string values.

```ts
export const VEHICLE_STATUSES = ["moving", "idle", "charging", "faulted"] as const;

export type VehicleStatusValue = (typeof VEHICLE_STATUSES)[number];

/** Tailwind classes for a status badge, keyed by status value. */
export const STATUS_BADGE_CLASS: Record<VehicleStatusValue, string> = {
	moving: "bg-green-100 text-green-800 border-green-200",
	idle: "bg-zinc-100 text-zinc-700 border-zinc-200",
	charging: "bg-blue-100 text-blue-800 border-blue-200",
	faulted: "bg-red-100 text-red-800 border-red-200",
};

/** Human label for a status. */
export function statusLabel(status: string): string {
	return status.charAt(0).toUpperCase() + status.slice(1);
}
```

- [ ] **Step 3: Verify**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src/lib
```
Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add apps/web/src/lib/format.ts apps/web/src/lib/status.ts
git commit -m "feat(web): add timestamp + status display helpers"
```

---

## Task 3: FleetSummary component

**Files:**
- Create: `apps/web/src/components/dashboard/FleetSummary.tsx`

- [ ] **Step 1: Write `FleetSummary.tsx`**

Polls `getFleetStatus` every 1s. Renders total + one card per status.

```tsx
import { useQuery } from "@tanstack/react-query";

import { getFleetStatusOptions } from "@/client/@tanstack/react-query.gen";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { STATUS_BADGE_CLASS, VEHICLE_STATUSES, statusLabel } from "@/lib/status";
import { cn } from "@/lib/utils";

export function FleetSummary() {
	const { data, isLoading, isError } = useQuery({
		...getFleetStatusOptions(),
		refetchInterval: 1000,
	});

	if (isLoading) return <p>Loading fleet status…</p>;
	if (isError || !data)
		return <p className="text-red-500">Failed to load fleet status.</p>;

	return (
		<div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
			<Card>
				<CardHeader className="pb-2">
					<CardTitle className="text-sm font-medium text-muted-foreground">
						Total
					</CardTitle>
				</CardHeader>
				<CardContent className="text-2xl font-bold">{data.total}</CardContent>
			</Card>
			{VEHICLE_STATUSES.map((status) => (
				<Card key={status}>
					<CardHeader className="pb-2">
						<CardTitle
							className={cn(
								"inline-block rounded border px-2 py-0.5 text-xs font-medium",
								STATUS_BADGE_CLASS[status],
							)}
						>
							{statusLabel(status)}
						</CardTitle>
					</CardHeader>
					<CardContent className="text-2xl font-bold">
						{data[status]}
					</CardContent>
				</Card>
			))}
		</div>
	);
}
```

- [ ] **Step 2: Verify**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src/components/dashboard
```
Expected: no errors. (If `getFleetStatusOptions` import path errors, open `src/client/@tanstack/react-query.gen.ts` and confirm the export name.)

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/components/dashboard/FleetSummary.tsx
git commit -m "feat(web): add FleetSummary component"
```

---

## Task 4: AnomaliesList component (reusable)

**Files:**
- Create: `apps/web/src/components/dashboard/AnomaliesList.tsx`

Presentational only — receives anomalies + loading/error/empty flags as props so
it serves both the all-vehicle list and the per-vehicle drawer list.

- [ ] **Step 1: Write `AnomaliesList.tsx`**

```tsx
import type { AnomalyRead } from "@/client";
import { Badge } from "@/components/ui/badge";
import { formatTs } from "@/lib/format";

interface AnomaliesListProps {
	items: AnomalyRead[] | undefined;
	isLoading: boolean;
	isError: boolean;
	/** Hide the per-row vehicle id (e.g. inside a single-vehicle drawer). */
	hideVehicle?: boolean;
}

export function AnomaliesList({
	items,
	isLoading,
	isError,
	hideVehicle,
}: AnomaliesListProps) {
	if (isLoading) return <p>Loading anomalies…</p>;
	if (isError) return <p className="text-red-500">Failed to load anomalies.</p>;
	if (!items || items.length === 0)
		return <p className="text-muted-foreground">No anomalies.</p>;

	return (
		<ul className="divide-y">
			{items.map((a) => (
				<li key={a.id} className="flex items-center gap-3 py-2 text-sm">
					<Badge variant="outline">{a.type}</Badge>
					{!hideVehicle && (
						<span className="font-mono text-xs">
							{a.external_id ?? a.vehicle_id}
						</span>
					)}
					<span className="ml-auto text-muted-foreground">
						{formatTs(a.timestamp)}
					</span>
				</li>
			))}
		</ul>
	);
}
```

- [ ] **Step 2: Verify**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src/components/dashboard
```
Expected: no errors. (If `AnomalyRead` is not exported from `@/client`, import it from `@/client/types.gen` — confirm in the generated file.)

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/components/dashboard/AnomaliesList.tsx
git commit -m "feat(web): add reusable AnomaliesList component"
```

---

## Task 5: DeviceTable component

**Files:**
- Create: `apps/web/src/components/dashboard/DeviceTable.tsx`

Polls `listLatestStates` (sorted by external_id). Each row shows status badge,
battery, a `Wrench` icon when maintenance is active, and a details button that
calls `onSelect(row)`.

- [ ] **Step 1: Write `DeviceTable.tsx`**

```tsx
import { useQuery } from "@tanstack/react-query";
import { PanelRightOpen, Wrench } from "lucide-react";

import type { LatestStateRead } from "@/client";
import { listLatestStatesOptions } from "@/client/@tanstack/react-query.gen";
import { Button } from "@/components/ui/button";
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from "@/components/ui/table";
import { STATUS_BADGE_CLASS, statusLabel } from "@/lib/status";
import { cn } from "@/lib/utils";

interface DeviceTableProps {
	onSelect: (row: LatestStateRead) => void;
}

export function DeviceTable({ onSelect }: DeviceTableProps) {
	const { data, isLoading, isError } = useQuery({
		...listLatestStatesOptions({ query: { sort_by: "external_id" } }),
		refetchInterval: 1000,
	});

	if (isLoading) return <p>Loading devices…</p>;
	if (isError) return <p className="text-red-500">Failed to load devices.</p>;

	return (
		<Table>
			<TableHeader>
				<TableRow>
					<TableHead>Device</TableHead>
					<TableHead>Status</TableHead>
					<TableHead>Battery</TableHead>
					<TableHead>Maint.</TableHead>
					<TableHead className="w-10" />
				</TableRow>
			</TableHeader>
			<TableBody>
				{!data || data.length === 0 ? (
					<TableRow>
						<TableCell colSpan={5} className="text-muted-foreground">
							No devices yet.
						</TableCell>
					</TableRow>
				) : (
					data.map((row) => (
						<TableRow key={row.vehicle_id}>
							<TableCell className="font-mono text-xs">
								{row.external_id ?? row.vehicle_id}
							</TableCell>
							<TableCell>
								<span
									className={cn(
										"inline-block rounded border px-2 py-0.5 text-xs font-medium",
										STATUS_BADGE_CLASS[
											row.status as keyof typeof STATUS_BADGE_CLASS
										],
									)}
								>
									{statusLabel(row.status)}
								</span>
							</TableCell>
							<TableCell>{row.battery_pct}%</TableCell>
							<TableCell>
								{row.active_maintenance_id ? (
									<Wrench
										className="h-4 w-4 text-red-600"
										aria-label="Active maintenance"
									/>
								) : null}
							</TableCell>
							<TableCell>
								<Button
									variant="ghost"
									size="icon"
									aria-label="View device details"
									onClick={() => onSelect(row)}
								>
									<PanelRightOpen className="h-4 w-4" />
								</Button>
							</TableCell>
						</TableRow>
					))
				)}
			</TableBody>
		</Table>
	);
}
```

- [ ] **Step 2: Verify**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src/components/dashboard
```
Expected: no errors. (`status` is a string-enum type from the generated client; the `as keyof typeof STATUS_BADGE_CLASS` cast keys the class map. If the generated `sort_by` param rejects the literal `"external_id"`, import and use the generated `LatestStateSort` enum value instead.)

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/components/dashboard/DeviceTable.tsx
git commit -m "feat(web): add DeviceTable with maintenance icon + details button"
```

---

## Task 6: VehicleDetailSheet component

**Files:**
- Create: `apps/web/src/components/dashboard/VehicleDetailSheet.tsx`

Controlled Sheet. Shows the selected row's info and polls that vehicle's
anomalies (enabled only while open). Reuses `AnomaliesList`.

- [ ] **Step 1: Write `VehicleDetailSheet.tsx`**

```tsx
import { useQuery } from "@tanstack/react-query";

import type { LatestStateRead } from "@/client";
import { listAnomaliesOptions } from "@/client/@tanstack/react-query.gen";
import {
	Sheet,
	SheetContent,
	SheetHeader,
	SheetTitle,
} from "@/components/ui/sheet";
import { formatTs } from "@/lib/format";
import { statusLabel } from "@/lib/status";
import { AnomaliesList } from "./AnomaliesList";

interface VehicleDetailSheetProps {
	row: LatestStateRead | null;
	onOpenChange: (open: boolean) => void;
}

export function VehicleDetailSheet({ row, onOpenChange }: VehicleDetailSheetProps) {
	const open = row !== null;
	const { data, isLoading, isError } = useQuery({
		...listAnomaliesOptions({
			query: { vehicle_id: row?.vehicle_id ?? "", limit: 20 },
		}),
		refetchInterval: 1000,
		enabled: open,
	});

	return (
		<Sheet open={open} onOpenChange={onOpenChange}>
			<SheetContent className="w-[400px] overflow-y-auto sm:max-w-md">
				<SheetHeader>
					<SheetTitle className="font-mono">
						{row?.external_id ?? row?.vehicle_id ?? "Vehicle"}
					</SheetTitle>
				</SheetHeader>
				{row && (
					<div className="space-y-4 px-4">
						<dl className="grid grid-cols-2 gap-2 text-sm">
							<dt className="text-muted-foreground">Status</dt>
							<dd>{statusLabel(row.status)}</dd>
							<dt className="text-muted-foreground">Battery</dt>
							<dd>{row.battery_pct}%</dd>
							<dt className="text-muted-foreground">Speed</dt>
							<dd>{row.speed_mps} m/s</dd>
							<dt className="text-muted-foreground">Position</dt>
							<dd>
								{row.lat.toFixed(4)}, {row.lon.toFixed(4)}
							</dd>
							<dt className="text-muted-foreground">Last seen</dt>
							<dd>{formatTs(row.last_ts)}</dd>
							<dt className="text-muted-foreground">Maintenance</dt>
							<dd>{row.active_maintenance_id ? "Active" : "—"}</dd>
							<dt className="text-muted-foreground">Mission</dt>
							<dd>{row.active_mission_id ? "Active" : "—"}</dd>
						</dl>
						<div>
							<h3 className="mb-2 text-sm font-semibold">Latest anomalies</h3>
							<AnomaliesList
								items={data}
								isLoading={isLoading}
								isError={isError}
								hideVehicle
							/>
						</div>
					</div>
				)}
			</SheetContent>
		</Sheet>
	);
}
```

- [ ] **Step 2: Verify**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src/components/dashboard
```
Expected: no errors. (The empty-string `vehicle_id` fallback is never sent because `enabled` is false while `row` is null. If the generated query type requires a `uuid` brand rather than a plain string, pass `row?.vehicle_id` and guard with a non-null assertion inside an `open &&` — but plain string should satisfy it.)

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/components/dashboard/VehicleDetailSheet.tsx
git commit -m "feat(web): add VehicleDetailSheet drawer"
```

---

## Task 7: ZonesTable component

**Files:**
- Create: `apps/web/src/components/dashboard/ZonesTable.tsx`

Polls `listZones` but only when mounted (it is mounted only on the Zones tab).
Sort by entry_count desc.

- [ ] **Step 1: Write `ZonesTable.tsx`**

```tsx
import { useQuery } from "@tanstack/react-query";

import { listZonesOptions } from "@/client/@tanstack/react-query.gen";
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from "@/components/ui/table";

export function ZonesTable() {
	const { data, isLoading, isError } = useQuery({
		...listZonesOptions(),
		refetchInterval: 1000,
	});

	if (isLoading) return <p>Loading zones…</p>;
	if (isError) return <p className="text-red-500">Failed to load zones.</p>;

	const zones = [...(data ?? [])].sort((a, b) => b.entry_count - a.entry_count);

	return (
		<Table>
			<TableHeader>
				<TableRow>
					<TableHead>Zone</TableHead>
					<TableHead>Entry count</TableHead>
				</TableRow>
			</TableHeader>
			<TableBody>
				{zones.length === 0 ? (
					<TableRow>
						<TableCell colSpan={2} className="text-muted-foreground">
							No zones yet.
						</TableCell>
					</TableRow>
				) : (
					zones.map((zone) => (
						<TableRow key={zone.id}>
							<TableCell className="font-medium">{zone.name}</TableCell>
							<TableCell>{zone.entry_count}</TableCell>
						</TableRow>
					))
				)}
			</TableBody>
		</Table>
	);
}
```

- [ ] **Step 2: Verify**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src/components/dashboard
```
Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/components/dashboard/ZonesTable.tsx
git commit -m "feat(web): add ZonesTable component"
```

---

## Task 8: Dashboard route (compose everything)

**Files:**
- Modify (rewrite): `apps/web/src/routes/index.tsx`

Tabs (Fleet/Zones) + loader warming the three always-on Fleet queries + drawer
state. The recent-anomalies query lives here and is passed into `AnomaliesList`.
Zones content is only mounted when the Zones tab is selected (so `ZonesTable`
only polls when visible).

- [ ] **Step 1: Rewrite `index.tsx`**

```tsx
import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import type { LatestStateRead } from "@/client";
import {
	getFleetStatusOptions,
	listAnomaliesOptions,
	listLatestStatesOptions,
} from "@/client/@tanstack/react-query.gen";
import { AnomaliesList } from "@/components/dashboard/AnomaliesList";
import { DeviceTable } from "@/components/dashboard/DeviceTable";
import { FleetSummary } from "@/components/dashboard/FleetSummary";
import { VehicleDetailSheet } from "@/components/dashboard/VehicleDetailSheet";
import { ZonesTable } from "@/components/dashboard/ZonesTable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export const Route = createFileRoute("/")({
	component: Dashboard,
	loader: ({ context }) =>
		Promise.all([
			context.queryClient.ensureQueryData(getFleetStatusOptions()),
			context.queryClient.ensureQueryData(
				listLatestStatesOptions({ query: { sort_by: "external_id" } }),
			),
			context.queryClient.ensureQueryData(
				listAnomaliesOptions({ query: { limit: 20 } }),
			),
		]),
});

function Dashboard() {
	const [selected, setSelected] = useState<LatestStateRead | null>(null);

	const {
		data: anomalies,
		isLoading: anomaliesLoading,
		isError: anomaliesError,
	} = useQuery({
		...listAnomaliesOptions({ query: { limit: 20 } }),
		refetchInterval: 1000,
	});

	return (
		<div className="space-y-8 p-8">
			<h1 className="text-3xl font-bold">Fleet Dashboard</h1>

			<Tabs defaultValue="fleet">
				<TabsList>
					<TabsTrigger value="fleet">Fleet</TabsTrigger>
					<TabsTrigger value="zones">Zones</TabsTrigger>
				</TabsList>

				<TabsContent value="fleet" className="space-y-8">
					<FleetSummary />

					<section>
						<h2 className="mb-3 text-xl font-semibold">Devices</h2>
						<DeviceTable onSelect={setSelected} />
					</section>

					<section>
						<h2 className="mb-3 text-xl font-semibold">Recent anomalies</h2>
						<AnomaliesList
							items={anomalies}
							isLoading={anomaliesLoading}
							isError={anomaliesError}
						/>
					</section>
				</TabsContent>

				<TabsContent value="zones">
					<h2 className="mb-3 text-xl font-semibold">Zones</h2>
					<ZonesTable />
				</TabsContent>
			</Tabs>

			<VehicleDetailSheet
				row={selected}
				onOpenChange={(open) => {
					if (!open) setSelected(null);
				}}
			/>
		</div>
	);
}
```

- [ ] **Step 2: Verify full type-check + lint**

```bash
cd apps/web && pnpm exec tsc --noEmit && pnpm exec biome check src
```
Expected: no errors. Run `pnpm exec biome check --write src` first if biome reports fixable formatting, then re-check.

- [ ] **Step 3: Commit**

```bash
git add apps/web/src/routes/index.tsx
git commit -m "feat(web): live fleet dashboard with tabs + detail drawer"
```

---

## Task 9: Manual verification

**Files:** none (manual smoke test).

- [ ] **Step 1: Start the stack + web dev server**

```bash
make up        # db + api
make web-dev   # vite on :3000
```

- [ ] **Step 2: Seed some telemetry** (so the dashboard has data)

Post a few readings via `POST /api/telemetry` (varying status/battery and at
least one `faulted` to open maintenance, and a `zone_entered`). Example:

```bash
curl -s -X POST http://localhost:8000/api/telemetry \
  -H 'content-type: application/json' \
  -d '{"vehicle_id":"v-1","timestamp":'$(($(date +%s)*1000))',"lat":1.0,"lon":2.0,"battery_pct":12,"speed_mps":9.5,"status":"faulted","error_codes":["E1"],"zone_entered":"depot"}'
```
(Overspeed >8.0 + low battery <15 + error code + faulted → should produce anomalies, a maintenance record, and a zone entry.)

- [ ] **Step 3: Open the dashboard and confirm**

Visit `http://localhost:3000`. Confirm:
- Fleet summary cards show counts that match seeded data and update live.
- Device table lists the device with status badge + battery; the wrench icon
  shows for the faulted/maintenance vehicle.
- Recent anomalies section lists the generated anomalies.
- Clicking the details icon opens the right drawer with vehicle info + its
  anomalies.
- The Zones tab lists `depot` with its entry count.
- Counts/rows update roughly every second as you POST more telemetry.

- [ ] **Step 4: Final lint gate**

```bash
make lint
```
Expected: passes for both apps (backend unchanged).

---

## Self-review notes

- **Spec coverage:** device list w/ status+battery+maintenance icon → Task 5; recent anomalies → Task 4 + Task 8; per-vehicle drawer → Task 6; fleet status summary → Task 3; zones tab → Task 7 + Task 8; 1s polling → `refetchInterval` in Tasks 3/5/6/7/8; replace index → Task 8; side drawer → Task 6; lazy zones/drawer queries → Zones mounted only on tab (Task 8), drawer `enabled` (Task 6). All covered.
- **Type consistency:** `LatestStateRead`/`AnomalyRead` imported from `@/client` throughout; `onSelect(row: LatestStateRead)` in Task 5 matches `setSelected` / `VehicleDetailSheet` `row` prop in Tasks 6/8; `STATUS_BADGE_CLASS`/`statusLabel`/`VEHICLE_STATUSES` from Task 2 used consistently in Tasks 3/5/6; `formatTs` from Task 2 used in Tasks 4/6.
- **Generated-name caveat:** `getFleetStatusOptions`, `listLatestStatesOptions`, `listAnomaliesOptions`, `listZonesOptions` follow the `<operationId>Options` convention from `@hey-api`. If any import errors, open `src/client/@tanstack/react-query.gen.ts` to confirm exact names — the operationIds (`getFleetStatus`, `listLatestStates`, `listAnomalies`, `listZones`) are stable per the API routes.

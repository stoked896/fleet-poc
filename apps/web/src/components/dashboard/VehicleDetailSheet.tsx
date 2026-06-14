import { useQuery } from "@tanstack/react-query";

import {
	listAnomaliesOptions,
	listLatestStatesOptions,
} from "@/client/@tanstack/react-query.gen";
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
	vehicleId: string | null;
	onOpenChange: (open: boolean) => void;
}

export function VehicleDetailSheet({
	vehicleId,
	onOpenChange,
}: VehicleDetailSheetProps) {
	const open = vehicleId !== null;

	// Live device row from the shared latest-states cache (same query key as
	// DeviceTable), so the drawer keeps updating while open.
	const { data: states } = useQuery({
		...listLatestStatesOptions({ query: { sort_by: "external_id" } }),
		refetchInterval: 1000,
		enabled: open,
	});
	const row = states?.find((s) => s.vehicle_id === vehicleId) ?? null;

	const { data, isLoading, isError } = useQuery({
		...listAnomaliesOptions({
			query: { vehicle_id: vehicleId ?? "", limit: 20 },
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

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

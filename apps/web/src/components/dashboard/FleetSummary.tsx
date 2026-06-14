import { useQuery } from "@tanstack/react-query";

import { getFleetStatusOptions } from "@/client/@tanstack/react-query.gen";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
	STATUS_BADGE_CLASS,
	statusLabel,
	VEHICLE_STATUSES,
} from "@/lib/status";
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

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

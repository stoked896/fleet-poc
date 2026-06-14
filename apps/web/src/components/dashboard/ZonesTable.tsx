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

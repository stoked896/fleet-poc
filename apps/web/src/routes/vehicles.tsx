import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";

import { listVehiclesOptions } from "@/client/@tanstack/react-query.gen";
import {
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
} from "@/components/ui/table";

export const Route = createFileRoute("/vehicles")({
	component: VehiclesPage,
	loader: ({ context }) =>
		context.queryClient.ensureQueryData(listVehiclesOptions()),
});

function VehiclesPage() {
	const {
		data: vehicles,
		isLoading,
		isError,
	} = useQuery(listVehiclesOptions());

	return (
		<div className="p-8">
			<h1 className="mb-6 text-3xl font-bold">Vehicles</h1>

			{isLoading && <p>Loading…</p>}
			{isError && <p className="text-red-500">Failed to load vehicles.</p>}

			{vehicles && (
				<Table>
					<TableHeader>
						<TableRow>
							<TableHead>External ID</TableHead>
							<TableHead>ID</TableHead>
							<TableHead>Created</TableHead>
						</TableRow>
					</TableHeader>
					<TableBody>
						{vehicles.length === 0 ? (
							<TableRow>
								<TableCell colSpan={3} className="text-muted-foreground">
									No vehicles yet.
								</TableCell>
							</TableRow>
						) : (
							vehicles.map((vehicle) => (
								<TableRow key={vehicle.id}>
									<TableCell className="font-medium">
										{vehicle.external_id}
									</TableCell>
									<TableCell className="font-mono text-xs">
										{vehicle.id}
									</TableCell>
									<TableCell>
										{new Date(vehicle.created_at).toLocaleString()}
									</TableCell>
								</TableRow>
							))
						)}
					</TableBody>
				</Table>
			)}
		</div>
	);
}

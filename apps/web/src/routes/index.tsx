import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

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
	const [selected, setSelected] = useState<string | null>(null);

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
						<DeviceTable onSelect={(row) => setSelected(row.vehicle_id)} />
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
				vehicleId={selected}
				onOpenChange={(open) => {
					if (!open) setSelected(null);
				}}
			/>
		</div>
	);
}

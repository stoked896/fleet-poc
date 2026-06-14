import { createFileRoute, Link } from "@tanstack/react-router";

export const Route = createFileRoute("/")({ component: Home });

function Home() {
	return (
		<div className="p-8">
			<h1 className="text-4xl font-bold">Fleet POC</h1>
			<p className="mt-4 text-lg">
				<Link to="/vehicles" className="text-blue-600 underline">
					View vehicles
				</Link>
			</p>
		</div>
	);
}

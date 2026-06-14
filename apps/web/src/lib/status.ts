export const VEHICLE_STATUSES = [
	"moving",
	"idle",
	"charging",
	"faulted",
] as const;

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

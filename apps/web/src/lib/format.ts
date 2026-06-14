/** Format an epoch-millisecond timestamp for display. */
export function formatTs(ms: number): string {
	return new Date(ms).toLocaleString();
}

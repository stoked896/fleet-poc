import type { CreateClientConfig } from "@/client/client.gen";

/**
 * Runtime config for the generated API client.
 * Referenced from openapi-ts.config.ts via `runtimeConfigPath`.
 */
export const createClientConfig: CreateClientConfig = (config) => ({
	...config,
	baseUrl: import.meta.env.VITE_API_URL ?? "http://localhost:8000",
});

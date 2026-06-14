import { defineConfig } from '@hey-api/openapi-ts'

export default defineConfig({
  input: '../api/openapi.json',
  output: {
    // Generated client is biome-ignored (src/client/**) and gitignored, so skip
    // post-processing — running Biome on it errors with "no files processed".
    path: 'src/client',
  },
  plugins: [
    { name: '@hey-api/client-fetch', runtimeConfigPath: './src/lib/api.ts' },
    '@tanstack/react-query',
  ],
})

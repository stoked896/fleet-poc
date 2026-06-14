import { defineConfig } from '@hey-api/openapi-ts'

export default defineConfig({
  input: '../api/openapi.json',
  output: {
    path: 'src/client',
    postProcess: ['biome:format'],
  },
  plugins: [
    { name: '@hey-api/client-fetch', runtimeConfigPath: './src/lib/api.ts' },
    '@tanstack/react-query',
  ],
})

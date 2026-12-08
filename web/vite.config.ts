import { defineConfig } from 'vitest/config';

export default defineConfig({
  base: '/hanoi-rain-lakehouse/',
  build: {
    target: 'es2022',
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          if (id.includes('node_modules/maplibre-gl')) return 'maplibre';
          if (id.includes('node_modules/h3-js')) return 'h3';
          return undefined;
        },
      },
    },
  },
  test: {
    include: ['test/**/*.test.ts'],
    exclude: ['test/dist.test.ts'],
    environment: 'node',
  },
});

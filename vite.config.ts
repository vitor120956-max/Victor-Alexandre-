import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const apiProxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
  },
};

export default defineConfig({
  worker: { format: 'es' },
  build: { target: 'esnext' },
  resolve: {
    alias: [{
      find: /^onnxruntime-web$/,
      replacement: fileURLToPath(new URL('./src/lib/onnxRuntimeRemoto.ts', import.meta.url)),
    }],
  },
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    allowedHosts: true,
    proxy: apiProxy,
  },
  preview: {
    host: '0.0.0.0',
    allowedHosts: true,
    proxy: apiProxy,
  },
});

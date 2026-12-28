import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const apiProxy = {
  '/api': {
    target: process.env.JARVIS_API_PROXY ?? 'http://127.0.0.1:8000',
  },
};

export default defineConfig({
  worker: { format: 'es' },
  optimizeDeps: { esbuildOptions: { target: 'esnext' } },
  build: {
    target: 'esnext',
    // 0.105.66 — o agente de diagnóstico da voz e seus hooks saem do chunk
    // principal, que já estava no limite. Sem isto, o módulo empurra o
    // bundle do PC acima de 500 KB e o build de produção falha.
    rollupOptions: {
      output: {
        manualChunks: {
          'voz-diagnostico': [
            './src/lib/vozAgenteDiagnostico.ts',
            './src/hooks/useAgenteDiagnostico.ts',
          ],
        },
      },
    },
  },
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

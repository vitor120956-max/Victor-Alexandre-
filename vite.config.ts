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
    rollupOptions: {
      output: {
        // vozAndroid (Android bridge) e o agente de diagnóstico da voz saem
        // do chunk principal, que já está no limite de 500 KB. Sem isso, o
        // bundle do PC ultrapassa o limite e o build de produção falha.
        manualChunks(id) {
          if (/[\\/]src[\\/]lib[\\/]vozAndroid\.ts$/.test(id)) return 'vozAndroid';
          if (/[\\/]src[\\/]lib[\\/]vozAgenteDiagnostico\.ts$/.test(id)) return 'voz-diagnostico';
          if (/[\\/]src[\\/]hooks[\\/]useAgenteDiagnostico\.ts$/.test(id)) return 'voz-diagnostico';
          return undefined;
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

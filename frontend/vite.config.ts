import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { loadEnv } from 'vite';
import { defineConfig } from 'vitest/config';
import { securityHeaders } from './headers';

export default defineConfig(({ mode }) => {
  const headers = securityHeaders(loadEnv(mode, '..', 'VITE_'));
  return {
    plugins: [
      react(),
      tailwindcss(),
      {
        name: 'headers-file',
        apply: 'build',
        generateBundle() {
          const lines = Object.entries(headers).map(([name, value]) => `  ${name}: ${value}`);
          this.emitFile({ type: 'asset', fileName: '_headers', source: `/*\n${lines.join('\n')}\n` });
        },
      },
    ],
    envDir: '..',
    preview: { headers },
    test: {
      environment: 'jsdom',
      include: ['src/**/*.test.{ts,tsx}'],
      env: {
        VITE_API_URL: 'http://api.test',
        VITE_SUPABASE_URL: 'http://supabase.test',
        VITE_SUPABASE_PUBLISHABLE_KEY: 'test-key',
      },
    },
  };
});

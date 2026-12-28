/** One Vercel project, one address: the dashboard, and the API with its model behind /api. Built by deploy.yml, checked in ci.yml. */
import { securityHeaders } from './frontend/headers';

const security = Object.entries(securityHeaders(process.env as Record<string, string>)).map(([key, value]) => ({ key, value }));

export const config = {
  regions: ['bom1'], // Mumbai, like the Supabase project. deploy.yml repeats it, because the built package does not carry it.
  git: { deploymentEnabled: false }, // only deploy.yml releases, after the tests
  crons: [{ path: '/api/upkeep', schedule: '30 20 * * *' }], // 02:00 in India; the free plan allows one run a day
  services: {
    web: {
      root: 'frontend/',
      framework: 'vite',
      headers: [{ source: '/(.*)', headers: security }],
      rewrites: [{ source: '/(.*)', destination: '/index.html' }],
    },
    api: {
      root: 'backend/',
      framework: 'fastapi',
      entrypoint: 'app.main:app',
      functions: { 'app/main.py': { maxDuration: 300, excludeFiles: 'tests/**' } },
    },
  },
  rewrites: [
    { source: '/(api/.*|health|ready)', destination: { service: 'api' } },
    { source: '/(.*)', destination: { service: 'web' } },
  ],
};

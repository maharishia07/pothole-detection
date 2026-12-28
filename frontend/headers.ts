/** Security headers of the dashboard: used by `vite preview` (so CI tests them) and by vercel.ts. */
export function securityHeaders(env: Record<string, string>): Record<string, string> {
  // On Vercel the API has the dashboard's own address
  const api = env.VITE_API_URL ? new URL(env.VITE_API_URL).origin : "'self'";
  const supabase = new URL(env.VITE_SUPABASE_URL || 'http://localhost:54321').origin;
  const turnstile = 'https://challenges.cloudflare.com';
  const policy = {
    'default-src': "'none'",
    'script-src': `'self' ${turnstile}`,
    // Map pins and charts set inline styles; scripts stay strict.
    'style-src': "'self' 'unsafe-inline'",
    'font-src': "'self'",
    'img-src': `'self' data: blob: https://tile.openstreetmap.org ${supabase}${env.VITE_API_URL ? ` ${api}` : ''}`,
    'media-src': 'blob:', // the Report page takes pictures from a chosen video
    'connect-src': `${api} ${supabase} ${supabase.replace(/^http/, 'ws')}`,
    'frame-src': turnstile,
    'form-action': "'self'",
    'base-uri': "'none'",
    'frame-ancestors': "'none'",
  };
  return {
    'Content-Security-Policy': Object.entries(policy).map(([k, v]) => `${k} ${v}`).join('; '),
    'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
    'X-Content-Type-Options': 'nosniff',
    // The map tile server refuses requests that do not say which site they come from.
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=(self)',
  };
}

/** Security headers of the dashboard: used by `vite preview` (so CI tests them) and written to dist/_headers for the host. */
export function securityHeaders(env: Record<string, string>): Record<string, string> {
  const api = new URL(env.VITE_API_URL || 'http://localhost:8000').origin;
  const supabase = new URL(env.VITE_SUPABASE_URL || 'http://localhost:54321').origin;
  const turnstile = 'https://challenges.cloudflare.com';
  const policy = {
    'default-src': "'none'",
    'script-src': `'self' ${turnstile}`,
    // Map pins and charts set inline styles; scripts stay strict.
    'style-src': "'self' 'unsafe-inline'",
    'font-src': "'self'",
    'img-src': `'self' data: blob: https://tile.openstreetmap.org ${supabase} ${api}`,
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
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
  };
}

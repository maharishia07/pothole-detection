import { createClient } from '@supabase/supabase-js';

/** Empty on Vercel, where the API has the same address as this page. */
const API = (import.meta.env.VITE_API_URL as string) || location.origin;

/** Browser-safe key only. It is used for the session and live updates; data comes from our API. */
export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL as string,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string,
);

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type Query = Record<string, string | number | string[] | null | undefined>;

export async function api<T>(
  path: string,
  options: { method?: string; query?: Query; body?: unknown; form?: FormData } = {},
): Promise<T> {
  const url = new URL(path, API);
  for (const [key, value] of Object.entries(options.query ?? {}))
    for (const v of Array.isArray(value) ? value : [value])
      if (v !== null && v !== undefined && v !== '') url.searchParams.append(key, String(v));

  const { data } = await supabase.auth.getSession(); // refreshes an expired token
  const headers: Record<string, string> = {};
  if (data.session) headers.Authorization = `Bearer ${data.session.access_token}`;
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';

  let answer: Response;
  try {
    answer = await fetch(url, {
      method: options.method ?? 'GET',
      headers,
      body: options.form ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
    });
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.');
  }
  if (answer.status === 204) return undefined as T;
  const json = await answer.json().catch(() => null);
  if (!answer.ok) {
    if (answer.status === 401 && data.session) await supabase.auth.signOut({ scope: 'local' });
    const detail = json?.detail;
    throw new ApiError(
      answer.status,
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail) && detail[0]?.msg
          ? String(detail[0].msg)
          : 'Something went wrong. Try again.',
    );
  }
  return json as T;
}

interface Tokens {
  session: { access_token: string; refresh_token: string } | null;
}

export async function signIn(email: string, password: string, captcha: string | null): Promise<void> {
  const { session } = await api<Tokens>('/api/auth/login', { method: 'POST', body: { email, password, captcha_token: captcha } });
  await keep(session);
}

/** False when the person must first open the link in their e-mail. New accounts never have staff access. */
export async function signUp(name: string, email: string, password: string, captcha: string | null): Promise<boolean> {
  const { session } = await api<Tokens>('/api/auth/register', {
    method: 'POST',
    body: { name, email, password, captcha_token: captcha },
  });
  if (session) await keep(session);
  return session !== null;
}

async function keep(session: Tokens['session']): Promise<void> {
  if (!session) throw new ApiError(401, 'Could not sign in.');
  const { error } = await supabase.auth.setSession(session);
  if (error) throw new ApiError(401, 'Could not sign in.');
}

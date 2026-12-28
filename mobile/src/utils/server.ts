import { createClient, isAuthRetryableFetchError } from '@supabase/supabase-js';
import { File } from 'expo-file-system';
import * as SecureStore from 'expo-secure-store';
import type { Draft } from './drafts';
import type { QueuedFrame } from './queue';
import { HttpError, type Report, type Server } from './sync';

const API = process.env.EXPO_PUBLIC_API_URL ?? '';

/** Holds the session only, in the phone's encrypted storage. The key is the public one; data goes through our API. */
export const supabase = createClient(
  process.env.EXPO_PUBLIC_SUPABASE_URL ?? '',
  process.env.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? '',
  {
    auth: {
      detectSessionInUrl: false,
      autoRefreshToken: false, // getSession() refreshes when needed, also after the app slept
      storage: {
        getItem: (key) => SecureStore.getItemAsync(key),
        setItem: (key, value) => SecureStore.setItemAsync(key, value),
        removeItem: (key) => SecureStore.deleteItemAsync(key),
      },
    },
  },
);

async function request<T>(path: string, init: { method: string; body?: string | FormData; json?: boolean }, timeoutMs = 20_000): Promise<T> {
  const { data, error } = await supabase.auth.getSession(); // refreshes an expired token
  if (error && isAuthRetryableFetchError(error)) throw new HttpError(0, 'No connection to the server');
  const headers: Record<string, string> = {};
  if (data.session) headers.Authorization = `Bearer ${data.session.access_token}`;
  if (init.json) headers['Content-Type'] = 'application/json';
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), timeoutMs);
  try {
    let answer: Response;
    try {
      answer = await fetch(API + path, { method: init.method, headers, body: init.body, signal: stop.signal });
    } catch {
      throw new HttpError(0, 'No connection to the server');
    }
    const json = await answer.json().catch(() => null);
    if (answer.ok) return json as T;
    const detail = json?.detail;
    const message = typeof detail === 'string' ? detail : (detail?.[0]?.msg ?? 'The server had a problem');
    throw new HttpError(answer.status, message, Number(answer.headers.get('Retry-After')) || 0);
  } finally {
    clearTimeout(timer);
  }
}

export const get = <T>(path: string) => request<T>(path, { method: 'GET' });
export const post = <T>(path: string, body: unknown) => request<T>(path, { method: 'POST', body: JSON.stringify(body), json: true });

export const server: Server = {
  post,
  sendFrames(sessionId, frames) {
    const form = new FormData();
    form.append('session_id', sessionId);
    form.append('frames', JSON.stringify(frames.map(info)));
    for (const frame of frames) {
      const photo = new File(frame.photo);
      if (!photo.exists) throw new HttpError(422, 'The picture is no longer on this phone.');
      form.append('images', photo, `${frame.id}.jpg`);
    }
    return request('/api/detections/batch', { method: 'POST', body: form }, 90_000);
  },
};

/** Only a draft with a place can be sent; the place is the one saved with the picture. */
export async function sendReport(draft: Draft, anyway: boolean): Promise<{ status: 'reported' | 'no_pothole'; reports: Report[] }> {
  if (!draft.place) throw new Error('This picture has no location yet.');
  const form = new FormData();
  form.append('report_id', draft.id);
  form.append('latitude', String(draft.place.latitude));
  form.append('longitude', String(draft.place.longitude));
  form.append('gps_accuracy', String(draft.place.accuracy));
  form.append('located_at', draft.place.at);
  form.append('send_anyway', String(anyway));
  form.append('sent_from', 'phone-app');
  for (const [n, uri] of draft.pictures.entries()) {
    const photo = new File(uri);
    if (!photo.exists) throw new Error('The picture is no longer on this phone.');
    form.append('images', photo, `${n}.jpg`);
  }
  return request('/api/reports', { method: 'POST', body: form }, 90_000);
}

const info = (f: QueuedFrame) => ({
  client_frame_id: f.id,
  captured_at: f.captured_at,
  latitude: f.latitude,
  longitude: f.longitude,
  gps_accuracy: f.gps_accuracy,
  gps_fixed_at: f.gps_fixed_at,
});

const USER = 'user-id';

/**
 * Who is signed in, or null. Kept apart from the session, because a session cannot be refreshed offline:
 * a driver out of coverage for hours must still be able to record.
 */
export function watchUser(tell: (userId: string | null) => void): () => void {
  tell(SecureStore.getItem(USER));
  const { data } = supabase.auth.onAuthStateChange((event, session) => {
    if (event === 'SIGNED_OUT') void SecureStore.deleteItemAsync(USER).then(() => tell(null));
    else if (event === 'SIGNED_IN' && session) {
      SecureStore.setItem(USER, session.user.id);
      tell(session.user.id);
    }
  });
  return () => data.subscription.unsubscribe();
}

export const signOut = () => supabase.auth.signOut({ scope: 'local' });

interface Tokens {
  session: { access_token: string; refresh_token: string } | null;
}

export async function signIn(email: string, password: string, captcha: string | null) {
  await keep(await post<Tokens>('/api/auth/login', { email, password, captcha_token: captcha }));
}

/** False when the person must first confirm their e-mail address. */
export async function register(name: string, email: string, password: string, captcha: string | null): Promise<boolean> {
  const tokens = await post<Tokens>('/api/auth/register', { name, email, password, captcha_token: captcha });
  if (!tokens.session) return false;
  await keep(tokens);
  return true;
}

async function keep({ session }: Tokens) {
  const { error } = session ? await supabase.auth.setSession(session) : { error: true };
  if (error) throw new HttpError(401, 'Could not sign in.');
}

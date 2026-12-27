import { useEffect, useRef, useState, type FormEvent } from 'react';
import { signIn } from '../services/api';

const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined;

interface Turnstile {
  render(box: HTMLElement, options: object): string;
  reset(id: string): void;
  remove(id: string): void;
}
const turnstile = () => (window as unknown as { turnstile?: Turnstile }).turnstile;

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const widget = useRef<string | null>(null);

  // Cloudflare Turnstile keeps bots out. It appears only when a site key is configured.
  useEffect(() => {
    if (!SITE_KEY) return;
    const show = () => {
      if (box.current && !widget.current)
        widget.current = turnstile()!.render(box.current, { sitekey: SITE_KEY, callback: setCaptcha, 'expired-callback': () => setCaptcha(null) });
    };
    const script = document.createElement('script');
    script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
    script.onload = show;
    script.onerror = () => setError('The robot check could not load. Turn off any blocker and reload.');
    document.head.append(script);
    return () => {
      if (widget.current) turnstile()?.remove(widget.current);
      widget.current = null;
      script.remove();
    };
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password, captcha);
    } catch (e) {
      setError((e as Error).message);
      setCaptcha(null);
      if (widget.current) turnstile()?.reset(widget.current); // each check works once
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center bg-asphalt p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-lg border-t-8 border-lane bg-white p-6">
        <h1 className="text-2xl font-extrabold">Road Desk</h1>
        <p className="mt-1 mb-5 text-sm text-quiet">Road damage complaints for municipal teams.</p>
        <label className="mb-4 block text-sm font-semibold">
          E-mail
          <input type="email" required autoComplete="username" className="field mt-1" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="mb-4 block text-sm font-semibold">
          Password
          <input type="password" required autoComplete="current-password" className="field mt-1" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <div ref={box} />
        {error && (
          <p role="alert" className="mb-4 text-sm font-semibold text-high">
            {error}
          </p>
        )}
        <button className="btn btn-main w-full" disabled={busy || (!!SITE_KEY && !captcha)}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </main>
  );
}

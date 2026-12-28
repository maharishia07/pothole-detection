import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { signIn, signUp } from '../services/api';

const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined;

interface Turnstile {
  render(box: HTMLElement, options: object): string;
  reset(id: string): void;
  remove(id: string): void;
}
const turnstile = () => (window as unknown as { turnstile?: Turnstile }).turnstile;

/** Sign in, and at /signup create an account. One page, so the e-mail and the robot check stay when switching. */
export default function Login() {
  const creating = useLocation().pathname === '/signup';
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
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
    if (creating && password.length < 10) return setError('Use at least 10 characters for the password.');
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (!creating) await signIn(email.trim(), password, captcha);
      else if (!(await signUp(name.trim(), email.trim(), password, captcha))) {
        setPassword('');
        setNotice('Almost done. Open the link in the e-mail we sent you, then sign in.');
        void navigate('/');
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCaptcha(null);
      if (widget.current) turnstile()?.reset(widget.current); // each check works once
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center bg-asphalt p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-lg border-t-8 border-lane bg-white p-6">
        <h1 className="text-2xl font-extrabold">Road Desk</h1>
        <p className="mt-1 mb-5 text-sm text-quiet">Road damage complaints for municipal teams.</p>
        <h2 className="mb-3 font-bold">{creating ? 'Create an account' : 'Sign in'}</h2>
        {notice && (
          <p role="status" className="mb-4 text-sm font-semibold">
            {notice}
          </p>
        )}
        {creating && (
          <label className="mb-4 block text-sm font-semibold">
            Name
            <input required pattern=".*\S.*" title="Enter your name" maxLength={120} autoComplete="name" className="field mt-1" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
        )}
        <label className="mb-4 block text-sm font-semibold">
          E-mail
          <input type="email" required maxLength={254} autoComplete="username" className="field mt-1" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="mb-4 block text-sm font-semibold">
          Password
          <input
            type="password"
            required
            maxLength={72}
            autoComplete={creating ? 'new-password' : 'current-password'}
            aria-describedby={creating ? 'password-rule' : undefined}
            className="field mt-1"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {creating && (
          <p id="password-rule" className="-mt-2 mb-4 text-sm text-quiet">
            At least 10 characters.
          </p>
        )}
        <div ref={box} />
        {error && (
          <p role="alert" className="mb-4 text-sm font-semibold text-high">
            {error}
          </p>
        )}
        <button className="btn btn-main w-full" disabled={busy || (!!SITE_KEY && !captcha)}>
          {creating ? (busy ? 'Creating…' : 'Create account') : busy ? 'Signing in…' : 'Sign in'}
        </button>
        <p className="mt-4 text-center text-sm">
          {creating ? 'Already have an account? ' : 'New here? '}
          <Link
            to={creating ? '/' : '/signup'}
            className="font-semibold underline"
            onClick={() => {
              setError(null);
              setNotice(null);
            }}
          >
            {creating ? 'Sign in' : 'Create an account'}
          </Link>
        </p>
      </form>
    </main>
  );
}

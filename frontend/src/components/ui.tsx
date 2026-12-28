import type { UseQueryResult } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { markerStyle, severityLabel, statusLabel } from '../services/format';
import type { Severity, Status } from '../types';

export function SeverityTag({ severity }: { severity: Severity }) {
  const { color, ink } = markerStyle(severity, 'pending');
  return (
    <span className="rounded px-2 py-0.5 text-xs font-bold whitespace-nowrap" style={{ background: color, color: ink }}>
      {severityLabel[severity]}
    </span>
  );
}

/** Only while nobody has decided: once an official verifies or rejects it, the model's doubt no longer matters. */
export const isDoubtful = (c: { doubt: string | null; status: Status }) => Boolean(c.doubt) && (c.status === 'pending' || c.status === 'reopened');

export function DoubtTag() {
  return <span className="rounded border border-ink px-2 py-0.5 text-xs font-bold whitespace-nowrap">Doubtful</span>;
}

const DOT: Record<Status, string> = {
  pending: 'bg-lane',
  verified: 'bg-action',
  assigned: 'bg-action',
  in_progress: 'bg-medium',
  resolved: 'bg-done',
  rejected: 'bg-quiet',
  reopened: 'bg-high',
};
export function StatusTag({ status }: { status: Status }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap">
      <span aria-hidden className={`size-2.5 rounded-full ${DOT[status]}`} />
      {statusLabel[status]}
    </span>
  );
}

/** Loading, failure and data in one place, so no page shows zeros while it is still loading. */
export function Loaded<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (query.isError)
    return (
      <div role="alert" className="p-6 text-sm">
        <p className="font-semibold">{query.error.message}</p>
        <button className="btn mt-3" onClick={() => void query.refetch()}>
          Try again
        </button>
      </div>
    );
  return (
    <p role="status" className="p-6 text-sm text-quiet">
      Loading…
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="p-6 text-sm text-quiet">{children}</p>;
}

export function Photo({ src, alt }: { src: string | null; alt: string }) {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [src]);
  return src && !failed ? (
    <a href={src} target="_blank" rel="noreferrer">
      <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} className="aspect-video w-full rounded-md bg-concrete object-contain" />
    </a>
  ) : (
    <div className="grid aspect-video w-full place-items-center rounded-md bg-concrete text-sm text-quiet">Photo not available</div>
  );
}

export function Dialog({ title, open, onClose, children }: { title: string; open: boolean; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !ref.current?.open) ref.current?.showModal();
    if (!open) ref.current?.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-label={title} className="m-auto w-[min(28rem,92vw)] rounded-lg p-5 backdrop:bg-ink/50">
      <h2 className="mb-3 text-lg font-bold">{title}</h2>
      {open && children}
    </dialog>
  );
}

type Say = (message: string, kind?: 'ok' | 'error') => void;
const ToastContext = createContext<Say>(() => {});
export const useToast = () => useContext(ToastContext);

export function Toasts({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; message: string; kind: string }[]>([]);
  const say = useCallback<Say>((message, kind = 'ok') => {
    const id = Date.now() + Math.random();
    setItems((old) => [...old.slice(-2), { id, message, kind }]);
    setTimeout(() => setItems((old) => old.filter((i) => i.id !== id)), kind === 'error' ? 8000 : 4000);
  }, []);
  return (
    <ToastContext value={say}>
      {children}
      <div aria-live="polite" className="fixed right-4 bottom-4 z-[2000] grid max-w-[90vw] gap-2">
        {items.map((i) => (
          <p key={i.id} className={`rounded-md px-4 py-3 text-sm font-medium text-white shadow-lg ${i.kind === 'error' ? 'bg-high' : 'bg-asphalt'}`}>
            {i.message}
          </p>
        ))}
      </div>
    </ToastContext>
  );
}

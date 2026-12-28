import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { Link } from 'react-router';
import { Dialog } from '../components/ui';
import { api } from '../services/api';
import { videoPictures, whereAmI } from '../services/capture';
import { draftsOf, removeDraft, saveDraft, type Draft } from '../services/drafts';
import { when } from '../services/format';
import { shrink } from '../services/photo';
import type { ReportAnswer } from '../types';

const OLD_MS = 10 * 60_000;
const WAYS: [string, string, 'environment' | undefined][] = [
  ['Take a photo', 'image/*', 'environment'],
  ['Record a video', 'video/*', 'environment'],
  ['Choose a file', 'image/*,video/*', undefined],
];

/**
 * The way to report without the phone app: one photo, or a short video of one pothole. The location is saved when
 * the picture is taken, so the report can be sent later from anywhere.
 */
export default function Report({ userId, staff }: { userId: string; staff: boolean }) {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [locate, setLocate] = useState<string | null>(null); // the draft that was just taken
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [kept, setKept] = useState(true);
  const [sent, setSent] = useState<ReportAnswer['reports']>([]);

  useEffect(() => {
    draftsOf(userId).then(
      (saved) => setDrafts((now) => [...now, ...saved.filter((s) => !now.some((n) => n.id === s.id))]),
      () => setKept(false),
    );
  }, [userId]);

  async function keep(draft: Draft) {
    setDrafts((now) => (now.some((d) => d.id === draft.id) ? now.map((d) => (d.id === draft.id ? draft : d)) : [draft, ...now]));
    await saveDraft(draft).then(
      () => setKept(true),
      () => setKept(false),
    );
  }

  async function drop(id: string) {
    setDrafts((now) => now.filter((d) => d.id !== id));
    await removeDraft(id).catch(() => {}); // never stored, then
  }

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ''; // so the same file can be chosen again
    if (!file) return;
    setError(null);
    setSent([]);
    setReading(true);
    try {
      const fresh = Date.now() - file.lastModified <= OLD_MS;
      const pictures = file.type.startsWith('video/') ? await videoPictures(file) : [await shrink(file)];
      const id = crypto.randomUUID();
      if (fresh) setLocate(id);
      await keep({ id, user: userId, pictures, added: Date.now(), place: null });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setReading(false);
    }
  }

  return (
    <div className="mx-auto grid w-full max-w-lg content-start gap-4 p-4">
      <h1 className="text-2xl font-extrabold">Report a pothole</h1>
      <p className="text-sm">Stand at the pothole and let it fill most of the picture. Your location is saved with it, so you can send the report later.</p>
      <div className="flex flex-wrap gap-2">
        {WAYS.map(([name, accept, capture]) => (
          <label key={name} className={`btn focus-within:outline-2 ${reading ? 'pointer-events-none opacity-50' : ''}`}>
            {name}
            <input type="file" className="sr-only" accept={accept} capture={capture} disabled={reading} onChange={(e) => void choose(e)} />
          </label>
        ))}
      </div>
      {reading && (
        <p role="status" className="text-sm text-quiet">
          Reading the file…
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm font-semibold text-high">
          {error}
        </p>
      )}
      {sent.map((r) => (
        <p key={r.complaint_id} role="status" className="panel p-4 text-sm">
          {r.is_new ? 'Reported as ' : 'Already known. Your picture was added to '}
          {staff ? (
            <Link className="font-bold text-action underline" to={`/complaints/${r.complaint_id}`}>
              {r.complaint_number}
            </Link>
          ) : (
            <strong>{r.complaint_number}</strong>
          )}
          .
        </p>
      ))}
      {drafts.length > 0 && !kept && (
        <p role="alert" className="text-sm font-semibold text-high">
          This browser cannot keep reports. Send them before you leave this page.
        </p>
      )}
      {drafts.map((d) => (
        <DraftCard
          key={d.id}
          draft={d}
          justTaken={d.id === locate}
          onChange={keep}
          onDelete={() => void drop(d.id)}
          onSent={(reports) => {
            setSent(reports);
            void drop(d.id);
          }}
        />
      ))}
    </div>
  );
}

interface CardProps {
  draft: Draft;
  justTaken: boolean;
  onChange: (draft: Draft) => Promise<void>;
  onDelete: () => void;
  onSent: (reports: ReportAnswer['reports']) => void;
}

function DraftCard({ draft, justTaken, onChange, onDelete, onSent }: CardProps) {
  const { place, pictures } = draft;
  const [preview, setPreview] = useState<string>();
  const [step, setStep] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [here, setHere] = useState(false);
  const [unrecognised, setUnrecognised] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const started = useRef(false);

  useEffect(() => {
    const url = URL.createObjectURL(pictures[0]!);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [pictures]);

  async function locate() {
    setError(null);
    setStep('Stay here. Saving your location…');
    try {
      await onChange({ ...draft, place: await whereAmI() });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStep(null);
    }
  }

  useEffect(() => {
    if (!justTaken || place || started.current) return;
    started.current = true;
    void locate();
  });

  async function send(anyway: boolean) {
    if (!place) return;
    setError(null);
    setStep('Looking for the pothole…');
    const form = new FormData();
    form.set('report_id', draft.id);
    form.set('latitude', String(place.latitude));
    form.set('longitude', String(place.longitude));
    form.set('gps_accuracy', String(place.accuracy));
    form.set('located_at', place.at);
    form.set('send_anyway', String(anyway));
    pictures.forEach((p, i) => form.append('images', p, `${i}.jpg`));
    try {
      const answer = await api<ReportAnswer>('/api/reports', { method: 'POST', form });
      if (answer.status === 'reported') return onSent(answer.reports);
      setUnrecognised(true);
    } catch (e) {
      setError((e as Error).message);
    }
    setStep(null);
  }

  const busy = step !== null;
  return (
    <section aria-label="Report not sent yet" className="panel grid gap-3 p-4">
      <img src={preview} alt="What will be sent" className="max-h-80 w-full rounded-md bg-concrete object-contain" />
      {pictures.length > 1 && <p className="text-sm text-quiet">{pictures.length} pictures from the video will be checked.</p>}
      {place && (
        <p className="text-sm">
          Location saved {when(place.at)}, accurate to {Math.round(place.accuracy)} m. Send it now or later.
        </p>
      )}
      {!place && !busy && (
        <>
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={here} onChange={(e) => setHere(e.target.checked)} />
            This picture has no location yet. I am standing at this pothole now.
          </label>
          <button className="btn" disabled={!here} onClick={() => void locate()}>
            Save my location
          </button>
        </>
      )}
      {step && (
        <p role="status" className="text-sm text-quiet">
          {step}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm font-semibold text-high">
          {error}
        </p>
      )}
      {unrecognised && (
        <p role="status" className="text-sm font-semibold">
          No pothole was recognised. Try a closer picture, or send it for a person to check.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {place && (
          <button className={`btn ${unrecognised ? '' : 'btn-main'}`} disabled={busy} onClick={() => void send(unrecognised)}>
            {unrecognised ? 'Send to staff anyway' : 'Send report'}
          </button>
        )}
        <button className="btn" disabled={busy} onClick={() => setDeleting(true)}>
          Delete
        </button>
      </div>
      <Dialog title="Delete this report?" open={deleting} onClose={() => setDeleting(false)}>
        <p className="mb-4 text-sm">It was not sent. This cannot be undone.</p>
        <button className="btn" onClick={onDelete}>
          Delete report
        </button>
      </Dialog>
    </section>
  );
}

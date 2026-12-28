import { useEffect, useState, type ChangeEvent } from 'react';
import { Link } from 'react-router';
import { api } from '../services/api';
import { videoPictures, whereAmI } from '../services/capture';
import { shrink } from '../services/photo';
import type { ReportAnswer } from '../types';

const OLD_MS = 10 * 60_000;
const WAYS: [string, string, 'environment' | undefined][] = [
  ['Take a photo', 'image/*', 'environment'],
  ['Record a video', 'video/*', 'environment'],
  ['Choose a file', 'image/*,video/*', undefined],
];

/** The way to report without the phone app: one photo, or a short video of one pothole. */
export default function Report({ staff }: { staff: boolean }) {
  const [pictures, setPictures] = useState<Blob[]>([]);
  const [preview, setPreview] = useState<string | null>(null);
  const [old, setOld] = useState(false);
  const [here, setHere] = useState(false);
  const [id, setId] = useState('');
  const [step, setStep] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<ReportAnswer | null>(null);

  useEffect(() => {
    if (!pictures[0]) return setPreview(null);
    const url = URL.createObjectURL(pictures[0]);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [pictures]);

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ''; // so the same file can be chosen again
    if (!file) return;
    setPictures([]);
    setAnswer(null);
    setError(null);
    setHere(false);
    setOld(Date.now() - file.lastModified > OLD_MS);
    setId(crypto.randomUUID());
    setStep('Reading the file…');
    try {
      setPictures(file.type.startsWith('video/') ? await videoPictures(file) : [await shrink(file)]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStep(null);
    }
  }

  async function send(anyway: boolean) {
    setError(null);
    try {
      setStep('Finding your location…');
      const { latitude, longitude, accuracy } = await whereAmI();
      setStep('Looking for the pothole…');
      const form = new FormData();
      form.set('report_id', id);
      form.set('latitude', String(latitude));
      form.set('longitude', String(longitude));
      form.set('gps_accuracy', String(accuracy));
      form.set('send_anyway', String(anyway));
      pictures.forEach((p, i) => form.append('images', p, `${i}.jpg`));
      const result = await api<ReportAnswer>('/api/reports', { method: 'POST', form });
      setAnswer(result);
      if (result.status === 'reported') setPictures([]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setStep(null);
    }
  }

  return (
    <div className="mx-auto grid w-full max-w-lg content-start gap-4 p-4">
      <h1 className="text-2xl font-extrabold">Report a pothole</h1>
      <p className="text-sm">Stand at the pothole and let it fill most of the picture. Your location now is saved with the report.</p>
      <div className="flex flex-wrap gap-2">
        {WAYS.map(([name, accept, capture]) => (
          <label key={name} className={`btn focus-within:outline-2 ${step ? 'pointer-events-none opacity-50' : ''}`}>
            {name}
            <input type="file" className="sr-only" accept={accept} capture={capture} disabled={step !== null} onChange={(e) => void choose(e)} />
          </label>
        ))}
      </div>

      {preview && (
        <section aria-label="Your picture" className="panel grid gap-3 p-4">
          <img src={preview} alt="What will be sent" className="max-h-96 w-full rounded-md bg-concrete object-contain" />
          {pictures.length > 1 && <p className="text-sm text-quiet">{pictures.length} pictures from the video will be checked.</p>}
          {old && (
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={here} onChange={(e) => setHere(e.target.checked)} />
              This file is not new. I am standing at this pothole now.
            </label>
          )}
          {answer?.status === 'no_pothole' ? (
            <>
              <p role="status" className="text-sm font-semibold">
                No pothole was recognised. Try a closer picture, or send it for a person to check.
              </p>
              <button className="btn" disabled={step !== null} onClick={() => void send(true)}>
                Send to staff anyway
              </button>
            </>
          ) : (
            <button className="btn btn-main" disabled={step !== null || (old && !here)} onClick={() => void send(false)}>
              Send report
            </button>
          )}
        </section>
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
      {answer?.reports.map((r) => (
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
    </div>
  );
}

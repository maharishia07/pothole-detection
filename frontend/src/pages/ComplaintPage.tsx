import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { lazy, Suspense, useMemo, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useParams } from 'react-router';
import { useDepartments } from '../components/FilterBar';
import { Dialog, DoubtTag, Empty, isDoubtful, Loaded, Photo, SeverityTag, StatusTag, useToast } from '../components/ui';
import { api, ApiError } from '../services/api';
import { coordinates, percent, place, severityLabel, statusLabel, when } from '../services/format';
import { shrink } from '../services/photo';
import { SEVERITIES, type ComplaintDetail, type HistoryItem, type Me, type Severity, type Status, type Verification } from '../types';

const RoadMap = lazy(() => import('../maps/RoadMap'));

export default function ComplaintPage({ me }: { me: Me }) {
  const { id = '' } = useParams();
  const query = useQuery({ queryKey: ['complaints', id], queryFn: () => api<ComplaintDetail>(`/api/complaints/${id}`) });
  return (
    <div className="mx-auto w-full max-w-7xl p-4">
      <Link to="/complaints" className="text-sm font-semibold text-action underline underline-offset-2">
        All complaints
      </Link>
      <Loaded query={query}>{(c) => <Detail c={c} manager={me.role === 'super_admin' || me.role === 'municipal_authority'} />}</Loaded>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="panel p-4">
      <h2 className="mb-3 font-bold">{title}</h2>
      {children}
    </section>
  );
}

function Detail({ c, manager }: { c: ComplaintDetail; manager: boolean }) {
  const history = useQuery({
    queryKey: ['complaints', c.id, 'history', c.updated_at],
    queryFn: () => api<{ items: HistoryItem[] }>(`/api/complaints/${c.id}/history`),
  });
  const { id, complaint_number, latitude, longitude, severity, status } = c;
  const points = useMemo(
    () => [{ id, complaint_number, latitude, longitude, severity, status }],
    [id, complaint_number, latitude, longitude, severity, status],
  );
  return (
    <>
      <header className="my-3 flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-extrabold">{c.complaint_number}</h1>
        <SeverityTag severity={c.severity} />
        <StatusTag status={c.status} />
        {isDoubtful(c) && <DoubtTag />}
      </header>
      {isDoubtful(c) && (
        <p className="panel mb-4 p-4 text-sm">This may not be a pothole. {c.doubt === 'not recognised' ? 'A person sent it, but the models saw none.' : `A second model thinks it is ${c.doubt}.`} Check the photo before verifying.</p>
      )}
      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <div className="grid content-start gap-4">
          <Section title="Evidence">
            <div className="grid gap-3 sm:grid-cols-2">
              <figure>
                <Photo src={c.annotated_image_url} alt="Photo with the detected pothole marked" />
                <figcaption className="mt-1 text-sm text-quiet">{c.doubt === 'not recognised' ? 'The model marked nothing' : 'Marked by the model'}</figcaption>
              </figure>
              <figure>
                <Photo src={c.image_url} alt="Original photo of the road" />
                <figcaption className="mt-1 text-sm text-quiet">Original</figcaption>
              </figure>
            </div>
          </Section>
          <Section title="Location">
            <div className="grid gap-4 sm:grid-cols-2">
              <dl className="grid content-start gap-2 text-sm">
                <Line name="Address" value={c.address ?? place(c)} />
                <Line name="Road" value={c.road_name} />
                <Line name="Landmark" value={c.landmark} />
                <Line name="Area" value={c.area} />
                <Line name="City" value={c.city} />
                <Line name="Coordinates" value={`${coordinates(c)} (accurate to ${c.gps_accuracy.toFixed(0)} m)`} />
              </dl>
              <Suspense fallback={<Empty>Loading the map…</Empty>}>
                <RoadMap points={points} className="h-64" />
              </Suspense>
            </div>
          </Section>
          <Repair c={c} manager={manager} />
          <Section title={`Detections (seen on ${c.detection_count} ${c.detection_count === 1 ? 'pass' : 'separate passes'})`}>
            {c.detections.length ? (
              <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {c.detections.map((d) => (
                  <li key={d.id} className="text-xs text-quiet">
                    <Photo src={d.image_url} alt={`Detection on ${when(d.detected_at)}`} />
                    <span className="mt-1 block">{when(d.detected_at)}</span>
                    {percent(d.confidence)} confident, GPS ±{d.gps_accuracy.toFixed(0)} m
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-quiet">Reported by hand, so there are no camera detections.</p>
            )}
          </Section>
        </div>
        <div className="grid content-start gap-4">
          <Actions key={c.id} c={c} manager={manager} />
          <Section title="Severity">
            <p className="mb-2 text-sm">
              {c.severity_source === 'manual' ? 'Set by an official.' : 'Estimated from the picture. It is not a measurement of depth or size.'}
            </p>
            <ul className="list-disc pl-5 text-sm text-quiet">
              {c.severity_reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </Section>
          <Section title="Timeline">
            <Loaded query={history}>
              {({ items }) => (
                <ol className="border-l-2 border-line">
                  {items.map((h) => (
                    <li key={h.id} className="relative pb-4 pl-4 text-sm last:pb-0">
                      <span aria-hidden className="absolute top-1.5 -left-[5px] size-2 rounded-full bg-action" />
                      <strong className="block">{describe(h)}</strong>
                      {h.remarks && <p>{h.remarks}</p>}
                      <span className="block text-xs text-quiet">
                        {when(h.created_at)}, {h.updated_by_name || 'Unnamed user'}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </Loaded>
          </Section>
        </div>
      </div>
    </>
  );
}

function describe(h: HistoryItem): string {
  if (h.event_type === 'remark') return 'Remark';
  if (h.event_type === 'assignment') return `Assigned to ${h.new_status}`;
  if (h.event_type === 'severity') return `Severity set to ${severityLabel[h.new_status as Severity]}`;
  return h.previous_status ? `${statusLabel[h.previous_status as Status]} to ${statusLabel[h.new_status as Status]}` : 'Reported';
}

const Line = ({ name, value }: { name: string; value: string | null }) =>
  value ? (
    <div>
      <dt className="text-quiet">{name}</dt>
      <dd>{value}</dd>
    </div>
  ) : null;

type Change = { status?: Status; severity?: Severity; assigned_department_id?: string; remarks?: string };

function Actions({ c, manager }: { c: ComplaintDetail; manager: boolean }) {
  const client = useQueryClient();
  const say = useToast();
  const departments = useDepartments();
  const [asking, setAsking] = useState<Status | null>(null);
  const [remark, setRemark] = useState('');
  const change = useMutation({
    // expected_updated_at lets the server refuse a change made on an outdated view.
    mutationFn: (body: Change) =>
      api<ComplaintDetail>(`/api/complaints/${c.id}`, { method: 'PATCH', body: { ...body, expected_updated_at: c.updated_at } }),
    onSuccess: (fresh) => {
      client.setQueryData(['complaints', c.id], fresh);
      setAsking(null);
      setRemark('');
      say('Saved.');
    },
    onError: (e) => {
      setAsking(null);
      say(e.message, 'error');
      if (e instanceof ApiError && e.status === 409) void client.invalidateQueries({ queryKey: ['complaints', c.id] });
    },
  });
  const needsDepartment = (s: Status) => (s === 'assigned' || s === 'in_progress') && !c.assigned_department_id;

  function submitStatus(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const remarks = String(new FormData(event.currentTarget).get('remarks') ?? '').trim();
    change.mutate({ status: asking!, ...(remarks && { remarks }) });
  }

  return (
    <Section title="Manage">
      <div className="grid gap-4">
        {manager && (
          <>
            <label className="text-sm font-semibold">
              Department
              <select
                className="field mt-1"
                disabled={change.isPending}
                value={c.assigned_department_id ?? ''}
                onChange={(e) => change.mutate({ assigned_department_id: e.target.value })}
              >
                <option value="" disabled>
                  {departments.data?.items.length === 0 ? 'No departments exist yet' : 'Choose a department'}
                </option>
                {departments.data?.items.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.department_name}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm font-semibold">
              Correct the severity
              <select className="field mt-1" disabled={change.isPending} value={c.severity} onChange={(e) => change.mutate({ severity: e.target.value as Severity })}>
                {SEVERITIES.map((s) => (
                  <option key={s} value={s}>
                    {severityLabel[s]}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <div>
          <p className="mb-1 text-sm font-semibold">Change status to</p>
          <div className="flex flex-wrap gap-2">
            {c.allowed_statuses.map((s) => (
              <button key={s} className="btn" disabled={change.isPending || needsDepartment(s)} onClick={() => setAsking(s)}>
                {statusLabel[s]}
              </button>
            ))}
          </div>
          {c.allowed_statuses.some(needsDepartment) && <p className="mt-1 text-xs text-quiet">Choose a department before assigning.</p>}
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (remark.trim()) change.mutate({ remarks: remark.trim() });
          }}
        >
          <label className="text-sm font-semibold">
            Internal remark
            <textarea className="field mt-1" rows={2} maxLength={2000} value={remark} onChange={(e) => setRemark(e.target.value)} />
          </label>
          <button className="btn mt-2" disabled={change.isPending || !remark.trim()}>
            Add remark
          </button>
        </form>
      </div>
      <Dialog title={asking ? `Change to ${statusLabel[asking]}?` : ''} open={asking !== null} onClose={() => setAsking(null)}>
        <form onSubmit={submitStatus}>
          <label className="text-sm font-semibold">
            {asking === 'rejected' ? 'Reason (required)' : 'Remark (optional)'}
            <textarea name="remarks" className="field mt-1" rows={3} maxLength={2000} required={asking === 'rejected'} />
          </label>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" className="btn" onClick={() => setAsking(null)}>
              Cancel
            </button>
            <button className="btn btn-main" disabled={change.isPending}>
              {asking && `Change to ${statusLabel[asking]}`}
            </button>
          </div>
        </form>
      </Dialog>
    </Section>
  );
}

const OPINION: Record<Verification['verification_result'], string> = {
  pothole_visible: 'A pothole is still visible',
  not_visible: 'No pothole visible. A person must confirm the repair',
  inconclusive: 'Unclear. A person must decide',
};

function Repair({ c, manager }: { c: ComplaintDetail; manager: boolean }) {
  const client = useQueryClient();
  const say = useToast();
  const refresh = () => client.invalidateQueries({ queryKey: ['complaints', c.id] });
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.set('complaint_id', c.id);
      form.set('image', await shrink(file), 'repair.jpg');
      return api('/api/verification/upload', { method: 'POST', form });
    },
    onSuccess: () => {
      say('Photo checked.');
      void refresh();
    },
    onError: (e) => say(e.message, 'error'),
  });
  const review = useMutation({
    mutationFn: (v: { id: string; decision: string }) => api(`/api/verification/${v.id}/review`, { method: 'POST', body: { decision: v.decision } }),
    onSuccess: () => {
      say('Review saved.');
      void refresh();
    },
    onError: (e) => say(e.message, 'error'),
  });
  return (
    <Section title="Repair check">
      {c.status === 'resolved' ? (
        <label className="mb-4 block text-sm font-semibold">
          Photo after the repair
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="field mt-1"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload.mutate(file);
              e.target.value = '';
            }}
          />
          <span className="font-normal text-quiet">{upload.isPending ? 'Checking the photo…' : 'Take it from the same spot as the original, in good light.'}</span>
        </label>
      ) : (
        c.verifications.length === 0 && <p className="text-sm text-quiet">Mark the complaint as resolved, then add a photo of the repair here.</p>
      )}
      <ul className="grid gap-4">
        {c.verifications.map((v) => (
          <li key={v.id} className="grid gap-3 border-t border-line pt-4 sm:grid-cols-2">
            <Photo src={v.uploaded_image_url} alt="Road after the repair" />
            <div className="text-sm">
              <strong>{OPINION[v.verification_result]}.</strong>
              <ul className="my-1 list-disc pl-5 text-quiet">
                {v.details.problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
              <p className="text-xs text-quiet">{when(v.created_at)}</p>
              {v.review_decision ? (
                <p className="mt-2 font-semibold">
                  {v.review_decision === 'confirmed_repaired' ? 'Repair confirmed' : 'Not repaired'} by {v.reviewer_name || 'an official'}
                </p>
              ) : manager ? (
                <div className="mt-2 flex flex-wrap gap-2">
                  <button className="btn" disabled={review.isPending} onClick={() => review.mutate({ id: v.id, decision: 'confirmed_repaired' })}>
                    Confirm repair
                  </button>
                  <button className="btn" disabled={review.isPending} onClick={() => review.mutate({ id: v.id, decision: 'not_repaired' })}>
                    Not repaired, reopen
                  </button>
                </div>
              ) : (
                <p className="mt-2 text-quiet">Waiting for an authority to review.</p>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}

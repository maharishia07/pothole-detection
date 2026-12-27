import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router';
import { Empty, Loaded, Photo, SeverityTag, StatusTag } from '../components/ui';
import RoadMap from '../maps/RoadMap';
import { api } from '../services/api';
import { ago, duration, place, statusLabel, timezone } from '../services/format';
import type { Complaint, MapPoint, Overview as Numbers, Page, Status } from '../types';

const OPEN: Status[] = ['pending', 'verified', 'assigned', 'in_progress', 'reopened'];
const STAGES: Status[] = ['pending', 'verified', 'assigned', 'in_progress', 'resolved'];

export default function Overview() {
  const numbers = useQuery({ queryKey: ['analytics', 'overview'], queryFn: () => api<Numbers>('/api/analytics/overview', { query: { timezone } }) });
  const feed = useQuery({
    queryKey: ['complaints', 'feed'],
    queryFn: () => api<Page<Complaint>>('/api/complaints', { query: { sort: 'newest', limit: 12 } }),
  });
  const open = useQuery({
    queryKey: ['complaints', 'map', 'open'],
    queryFn: () => api<{ items: MapPoint[] }>('/api/complaints/map', { query: { status: OPEN } }),
  });
  const go = useNavigate();
  return (
    <div className="mx-auto grid w-full max-w-7xl gap-5 p-4 lg:grid-cols-[1fr_24rem]">
      <div className="grid content-start gap-5">
        <h1 className="text-2xl font-extrabold">Overview</h1>
        <Loaded query={numbers}>
          {(n) => (
            <>
              <section aria-label="Where complaints stand" className="panel overflow-hidden">
                <div className="grid grid-cols-2 sm:grid-cols-5">
                  {STAGES.map((s) => (
                    <Link key={s} to={`/complaints?status=${s}`} className="border-b border-line p-4 hover:bg-concrete sm:border-r sm:border-b-0 sm:last:border-r-0">
                      <span className="block text-3xl font-extrabold">{n[s as keyof Numbers]}</span>
                      <span className="text-sm text-quiet">{statusLabel[s]}</span>
                    </Link>
                  ))}
                </div>
              </section>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">
                <Fact name="Total reported" value={n.total} />
                <Fact name="New today" value={n.new_today} />
                <Fact name="High severity, still open" value={n.high_severity_open} alarm={n.high_severity_open > 0} />
                <Fact name="Reopened" value={n.reopened} alarm={n.reopened > 0} />
                <Fact name="Average time to resolve" value={duration(n.average_resolution_hours)} />
                <Fact name="Resolution rate" value={n.resolution_rate === null ? '–' : `${Number(n.resolution_rate)}%`} />
              </dl>
            </>
          )}
        </Loaded>
        <section aria-label="Open complaints" className="panel overflow-hidden">
          <h2 className="p-4 font-bold">Open complaints</h2>
          <Loaded query={open}>{(d) => <RoadMap points={d.items} onSelect={(id) => void go(`/complaints/${id}`)} className="h-[26rem]" />}</Loaded>
        </section>
      </div>
      <section aria-labelledby="feed" className="panel self-start">
        <h2 id="feed" className="border-b border-line p-4 font-bold">
          Latest reports
        </h2>
        <Loaded query={feed}>
          {(page) =>
            page.items.length ? (
              <ul>
                {page.items.map((c) => (
                  <li key={c.id} className="border-b border-line last:border-0">
                    <Link to={`/complaints/${c.id}`} className="grid grid-cols-[6rem_1fr] gap-3 p-3 hover:bg-concrete">
                      <span className="pointer-events-none">
                        <Photo src={c.annotated_image_url} alt="" />
                      </span>
                      <span className="min-w-0 text-sm">
                        <span className="flex items-center justify-between gap-2">
                          <strong>{c.complaint_number}</strong>
                          <SeverityTag severity={c.severity} />
                        </span>
                        <span className="block truncate text-quiet">{place(c)}</span>
                        <span className="flex justify-between text-quiet">
                          <StatusTag status={c.status} /> {ago(c.created_at)}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>No complaints yet. They appear here as soon as a phone confirms a pothole.</Empty>
            )
          }
        </Loaded>
      </section>
    </div>
  );
}

function Fact({ name, value, alarm }: { name: string; value: string | number; alarm?: boolean }) {
  return (
    <div className={`border-l-4 pl-3 ${alarm ? 'border-high' : 'border-line'}`}>
      <dt className="text-sm text-quiet">{name}</dt>
      <dd className="text-xl font-bold">{value}</dd>
    </div>
  );
}

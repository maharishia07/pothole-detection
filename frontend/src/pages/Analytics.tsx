import { keepPreviousData, useQuery } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { FilterBar } from '../components/FilterBar';
import { Empty, Loaded } from '../components/ui';
import { useFilters } from '../hooks/useFilters';
import { api } from '../services/api';
import { ago, COLORS, duration, severityLabel, timezone } from '../services/format';
import type { Hotspots, PlaceRow, Severity } from '../types';

type Trend = { items: { start: string; reported: number; resolved: number }[] };

export default function Analytics() {
  const filters = useFilters();
  const useNumbers = <T,>(name: string, extra: Record<string, string | number> = {}) =>
    useQuery({
      queryKey: ['analytics', name, filters.query, extra],
      queryFn: () => api<T>(`/api/analytics/${name}`, { query: { ...filters.query, ...extra, timezone } }),
      placeholderData: keepPreviousData,
    });
  const daily = useNumbers<Trend>('trends', { interval: 'day', periods: 30 });
  const monthly = useNumbers<Trend>('trends', { interval: 'month', periods: 12 });
  const severity = useNumbers<{ items: { severity: Severity; total: number; open: number }[] }>('severity');
  const places = useNumbers<{ areas: PlaceRow[]; roads: PlaceRow[]; departments: PlaceRow[] }>('areas');
  const hotspots = useNumbers<Hotspots>('hotspots');

  return (
    <div className="mx-auto grid w-full max-w-7xl content-start gap-4 p-4">
      <h1 className="text-2xl font-extrabold">Analytics</h1>
      <FilterBar filters={filters} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Last 30 days">
          <Loaded query={daily}>{(d) => <TrendChart data={d} month={false} />}</Loaded>
        </Panel>
        <Panel title="Last 12 months">
          <Loaded query={monthly}>{(d) => <TrendChart data={d} month />}</Loaded>
        </Panel>
        <Panel title="Severity">
          <Loaded query={severity}>
            {({ items }) =>
              items.length ? (
                <Chart>
                  <BarChart data={items.map((i) => ({ ...i, name: severityLabel[i.severity] }))} layout="vertical">
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis type="category" dataKey="name" width={70} />
                    <Tooltip />
                    <Bar dataKey="total" name="Complaints" label={{ position: 'insideLeft', fill: '#1b2225', fontWeight: 700 }}>
                      {items.map((i) => (
                        <Cell key={i.severity} fill={COLORS[i.severity]} />
                      ))}
                    </Bar>
                  </BarChart>
                </Chart>
              ) : (
                <Empty>No complaints match.</Empty>
              )
            }
          </Loaded>
        </Panel>
        <Panel title="Hotspots">
          <Loaded query={hotspots}>
            {({ clusters }) => (
              <Table
                empty="No place has three or more complaints close together."
                head={['Place', 'Complaints', 'High', 'Open', 'Reopened', 'Last seen']}
                rows={clusters.map((h) => [
                  [h.road_name, h.area].filter(Boolean).join(', ') || `${h.latitude.toFixed(4)}, ${h.longitude.toFixed(4)}`,
                  h.complaints,
                  h.high,
                  h.open,
                  h.reopened,
                  ago(h.last_seen),
                ])}
              />
            )}
          </Loaded>
        </Panel>
        <Panel title="Areas">
          <Loaded query={places}>{(p) => <Places rows={p.areas} name={(r) => [r.area, r.city].filter(Boolean).join(', ') || 'Address unknown'} />}</Loaded>
        </Panel>
        <Panel title="Most affected roads">
          <Loaded query={places}>{(p) => <Places rows={p.roads} name={(r) => [r.road_name, r.area].filter(Boolean).join(', ')} />}</Loaded>
        </Panel>
        <Panel title="Departments">
          <Loaded query={places}>
            {(p) => (
              <Table
                empty="No complaint has been assigned yet."
                head={['Department', 'Assigned', 'Open', 'Resolved', 'Reopened', 'Average repair']}
                rows={p.departments.map((r) => [r.department_name ?? '', r.total, r.open, r.resolved ?? 0, r.reopened, duration(r.average_resolution_hours)])}
              />
            )}
          </Loaded>
        </Panel>
      </div>
    </div>
  );
}

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="panel min-w-0 p-4">
    <h2 className="mb-3 font-bold">{title}</h2>
    {children}
  </section>
);
const Chart = ({ children }: { children: React.ReactElement }) => (
  <ResponsiveContainer width="100%" height={240}>
    {children}
  </ResponsiveContainer>
);

function TrendChart({ data, month }: { data: Trend; month: boolean }) {
  const format = new Intl.DateTimeFormat(undefined, month ? { month: 'short', year: '2-digit' } : { day: 'numeric', month: 'short' });
  const label = (day: unknown) => format.format(new Date(`${String(day)}T00:00:00`));
  return (
    <Chart>
      <LineChart data={data.items}>
        <CartesianGrid stroke="#d3d8d5" vertical={false} />
        <XAxis dataKey="start" tickFormatter={label} minTickGap={24} />
        <YAxis allowDecimals={false} width={32} />
        <Tooltip labelFormatter={label} />
        <Legend />
        <Line dataKey="reported" name="Reported" stroke={COLORS.high} strokeWidth={2} dot={false} />
        <Line dataKey="resolved" name="Resolved" stroke={COLORS.resolved} strokeWidth={2} strokeDasharray="6 3" dot={false} />
      </LineChart>
    </Chart>
  );
}

const Places = ({ rows, name }: { rows: PlaceRow[]; name: (row: PlaceRow) => string }) => (
  <Table
    empty="No complaints with a known address yet."
    head={['Place', 'Complaints', 'High', 'Open', 'Sightings', 'Average repair']}
    rows={rows.map((r) => [name(r), r.total, r.high, r.open, r.sightings, duration(r.average_resolution_hours)])}
  />
);

function Table({ head, rows, empty }: { head: string[]; rows: (string | number)[][]; empty: string }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <div className="max-h-72 overflow-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-white text-quiet">
          <tr>
            {head.map((h, i) => (
              <th key={h} scope="col" className={`px-2 py-1 font-semibold ${i ? 'text-right' : 'text-left'}`}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r} className="border-t border-line">
              {row.map((cell, i) => (
                <td key={i} className={`px-2 py-1.5 ${i ? 'text-right' : ''}`}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

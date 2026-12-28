import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { FilterBar } from '../components/FilterBar';
import { DoubtTag, Empty, isDoubtful, Loaded, SeverityTag, StatusTag } from '../components/ui';
import { useFilters } from '../hooks/useFilters';
import { api } from '../services/api';
import { place, when } from '../services/format';
import type { Complaint, Page } from '../types';

const SIZE = 25;
const SORTS = { newest: 'Newest first', oldest: 'Oldest first', severity: 'Most severe first', last_seen: 'Last seen first' };

export default function Complaints() {
  const filters = useFilters();
  const page = Math.max(1, Math.floor(Number(filters.get('page')) || 1));
  const sort = filters.get('sort') ?? 'newest';
  const query = useQuery({
    queryKey: ['complaints', 'list', filters.query, sort, page],
    queryFn: () => api<Page<Complaint>>('/api/complaints', { query: { ...filters.query, sort, limit: SIZE, offset: (page - 1) * SIZE } }),
    placeholderData: keepPreviousData,
  });
  return (
    <div className="mx-auto grid w-full max-w-7xl content-start gap-4 p-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-extrabold">Complaints</h1>
        <label className="text-xs font-semibold text-quiet">
          Sort
          <select className="field mt-1 text-ink" value={sort} onChange={(e) => filters.set('sort', e.target.value)}>
            {Object.entries(SORTS).map(([value, name]) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <FilterBar filters={filters} search />
      <section className="panel" aria-busy={query.isPlaceholderData}>
        <Loaded query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-line text-quiet">
                      <tr>
                        {['Complaint', 'Severity', 'Status', 'Place', 'Department', 'Seen', 'Reported'].map((h) => (
                          <th key={h} scope="col" className="px-3 py-2 font-semibold">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((c) => (
                        <tr key={c.id} className="border-b border-line last:border-0 hover:bg-concrete">
                          <th scope="row" className="px-3 py-3 whitespace-nowrap">
                            <Link className="font-bold text-action underline underline-offset-2" to={`/complaints/${c.id}`}>
                              {c.complaint_number}
                            </Link>
                          </th>
                          <td className="px-3">
                            <SeverityTag severity={c.severity} />
                          </td>
                          <td className="px-3">
                            <span className="flex items-center gap-2">
                              <StatusTag status={c.status} />
                              {isDoubtful(c) && <DoubtTag />}
                            </span>
                          </td>
                          <td className="min-w-48 px-3">{place(c)}</td>
                          <td className="px-3">{c.department_name ?? <span className="text-quiet">Not assigned</span>}</td>
                          <td className="px-3 whitespace-nowrap">{c.detection_count}×</td>
                          <td className="px-3 whitespace-nowrap">{when(c.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <nav aria-label="Pages" className="flex items-center justify-between border-t border-line p-3 text-sm">
                  <button className="btn" disabled={page === 1} onClick={() => filters.set('page', String(page - 1))}>
                    Previous
                  </button>
                  <span>
                    {(page - 1) * SIZE + 1}–{(page - 1) * SIZE + items.length} of {total}
                  </span>
                  <button className="btn" disabled={page * SIZE >= total} onClick={() => filters.set('page', String(page + 1))}>
                    Next
                  </button>
                </nav>
              </>
            ) : (
              <Empty>{filters.active || page > 1 ? 'No complaints match these filters.' : 'No complaints yet.'}</Empty>
            )
          }
        </Loaded>
      </section>
    </div>
  );
}

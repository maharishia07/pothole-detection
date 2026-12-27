import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import type { useFilters } from '../hooks/useFilters';
import { api } from '../services/api';
import { severityLabel, statusLabel, timezone } from '../services/format';
import { SEVERITIES, STATUSES, type Department, type PlaceRow } from '../types';

export const useDepartments = () =>
  useQuery({ queryKey: ['departments'], queryFn: () => api<{ items: Department[] }>('/api/departments'), staleTime: 300_000 });

export function FilterBar({ filters, search = false }: { filters: ReturnType<typeof useFilters>; search?: boolean }) {
  const departments = useDepartments();
  const areas = useQuery({
    queryKey: ['analytics', 'areas', 'names'],
    queryFn: () => api<{ areas: PlaceRow[] }>('/api/analytics/areas', { query: { timezone } }),
  });
  const names = [...new Set(areas.data?.areas.map((a) => a.area).filter((a): a is string => !!a))].sort();

  const [text, setText] = useState(filters.get('search') ?? '');
  const { set } = filters;
  const current = filters.get('search') ?? '';
  useEffect(() => {
    if (text === current) return;
    const timer = setTimeout(() => set('search', text.trim()), 300);
    return () => clearTimeout(timer);
  });

  const select = (key: string, label: string, options: [string, string][]) => (
    <label className="text-xs font-semibold text-quiet">
      {label}
      <select className="field mt-1 text-ink" value={filters.get(key) ?? ''} onChange={(e) => set(key, e.target.value)}>
        <option value="">All</option>
        {options.map(([value, name]) => (
          <option key={value} value={value}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
  const day = (key: string, label: string) => (
    <label className="text-xs font-semibold text-quiet">
      {label}
      <input type="date" className="field mt-1 text-ink" value={filters.get(key) ?? ''} onChange={(e) => set(key, e.target.value)} />
    </label>
  );

  return (
    <div className="grid grid-cols-2 items-end gap-3 sm:grid-cols-3 lg:grid-cols-[repeat(auto-fit,minmax(8rem,1fr))]">
      {search && (
        <label className="col-span-2 text-xs font-semibold text-quiet sm:col-span-1">
          Complaint ID
          <input type="search" className="field mt-1 text-ink" placeholder="PTH-2026-…" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
      )}
      {select('severity', 'Severity', SEVERITIES.map((s) => [s, severityLabel[s]]))}
      {select('status', 'Status', STATUSES.map((s) => [s, statusLabel[s]]))}
      {select('area', 'Area', names.map((n) => [n, n]))}
      {select('department', 'Department', departments.data?.items.map((d) => [d.id, d.department_name]) ?? [])}
      {day('from', 'From')}
      {day('to', 'To')}
      {filters.active && (
        <button
          className="btn"
          onClick={() => {
            setText('');
            filters.clear();
          }}
        >
          Clear filters
        </button>
      )}
    </div>
  );
}

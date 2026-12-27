import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link } from 'react-router';
import { FilterBar } from '../components/FilterBar';
import { Loaded, Photo, SeverityTag, StatusTag } from '../components/ui';
import { useFilters } from '../hooks/useFilters';
import RoadMap from '../maps/RoadMap';
import { api } from '../services/api';
import { coordinates, percent, place, timezone, when } from '../services/format';
import type { ComplaintDetail, Hotspots, MapPoint } from '../types';

export default function MapPage() {
  const filters = useFilters();
  const [selected, setSelected] = useState<string | null>(null);
  const [showHeat, setShowHeat] = useState(false);
  const points = useQuery({
    queryKey: ['complaints', 'map', filters.query],
    queryFn: () => api<{ items: MapPoint[]; truncated: boolean }>('/api/complaints/map', { query: filters.query }),
    placeholderData: keepPreviousData,
  });
  const heat = useQuery({
    queryKey: ['analytics', 'hotspots', filters.query],
    queryFn: () => api<Hotspots>('/api/analytics/hotspots', { query: { ...filters.query, timezone } }),
    enabled: showHeat,
  });
  return (
    <div className="flex flex-1 flex-col">
      <h1 className="sr-only">Map</h1>
      <div className="border-b border-line bg-white p-3">
        <FilterBar filters={filters} />
        <div className="mt-2 flex flex-wrap items-center gap-4 text-sm">
          <label className="flex items-center gap-2 font-semibold">
            <input type="checkbox" checked={showHeat} onChange={(e) => setShowHeat(e.target.checked)} /> Heatmap
          </label>
          <span className="text-quiet">
            {points.data ? `${points.data.items.length} complaints shown` : ''}
            {points.data?.truncated && ' (the newest 5,000; narrow the filters to see the rest)'}
          </span>
          {points.isError && (
            <span role="alert" className="font-semibold text-high">
              {points.error.message}
            </span>
          )}
        </div>
      </div>
      <div className="relative min-h-[55dvh] flex-1">
        <div className="absolute inset-0">
          <RoadMap points={points.data?.items ?? NONE} heat={showHeat ? heat.data?.points : null} onSelect={setSelected} />
        </div>
        {selected && <Card key={selected} id={selected} onClose={() => setSelected(null)} />}
      </div>
    </div>
  );
}
const NONE: MapPoint[] = [];

function Card({ id, onClose }: { id: string; onClose: () => void }) {
  const query = useQuery({ queryKey: ['complaints', id], queryFn: () => api<ComplaintDetail>(`/api/complaints/${id}`) });
  return (
    <aside aria-label="Selected complaint" className="panel absolute inset-x-3 bottom-3 z-10 max-h-[80%] overflow-y-auto p-4 shadow-xl sm:inset-x-auto sm:top-3 sm:right-3 sm:bottom-auto sm:w-80">
      <button className="btn absolute top-3 right-3" onClick={onClose}>
        Close
      </button>
      <Loaded query={query}>
        {(c) => (
          <div className="grid gap-3 text-sm">
            <h2 className="pr-20 text-lg font-bold">{c.complaint_number}</h2>
            <Photo src={c.annotated_image_url} alt={`Pothole of complaint ${c.complaint_number}`} />
            <div className="flex items-center gap-3">
              <SeverityTag severity={c.severity} /> <StatusTag status={c.status} />
            </div>
            <p>{place(c)}</p>
            <p className="text-quiet">
              {coordinates(c)}
              <br />
              Detected {when(c.first_detected_at)}
              <br />
              Model confidence {percent(c.confidence)}
            </p>
            <Link className="btn btn-main" to={`/complaints/${c.id}`}>
              Open complaint
            </Link>
          </div>
        )}
      </Loaded>
    </aside>
  );
}

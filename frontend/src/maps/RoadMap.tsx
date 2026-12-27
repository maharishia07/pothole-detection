import * as L from 'leaflet';
import { HeatLayer } from 'leaflet.heat';
import { MarkerClusterGroup } from 'leaflet.markercluster';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef } from 'react';
import { markerStyle, severityLabel, statusLabel } from '../services/format';
import type { Hotspots, MapPoint } from '../types';

/** The plugins run on Leaflet 1.9, but their types are written for version 2. */
const asLayer = (layer: unknown) => layer as L.Layer;

interface Props {
  points: MapPoint[];
  heat?: Hotspots['points'] | null;
  onSelect?: (id: string) => void;
  className?: string;
}

export default function RoadMap({ points, heat, onSelect, className = 'h-full' }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map>(null);
  const markers = useRef<MarkerClusterGroup>(null);
  const touched = useRef(false);
  const select = useRef(onSelect);
  select.current = onSelect;

  useEffect(() => {
    const m = L.map(box.current!, { center: [20.6, 78.9], zoom: 5 });
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(m);
    const group = new MarkerClusterGroup({
      maxClusterRadius: 45,
      clusterLabel: (c) => `${c.getChildCount()} complaints, zoom in`,
      iconCreateFunction: (c) => L.divIcon({ html: String(c.getChildCount()), className: 'cluster', iconSize: [38, 38] }),
    });
    m.addLayer(asLayer(group));
    map.current = m;
    markers.current = group;
    const stopFollowing = () => void (touched.current = true);
    for (const event of ['pointerdown', 'wheel', 'keydown']) box.current!.addEventListener(event, stopFollowing, { passive: true });
    const resize = new ResizeObserver(() => m.invalidateSize());
    resize.observe(box.current!);
    return () => {
      resize.disconnect();
      m.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const group = markers.current;
    if (!group || !map.current) return;
    group.clearLayers();
    group.addLayers(
      points.map((p) => {
        const { color, ink, letter } = markerStyle(p.severity, p.status);
        // Only fixed text goes into this HTML; nothing a person typed.
        const icon = L.divIcon({
          className: '',
          iconSize: [28, 28],
          iconAnchor: [14, 32],
          html: `<div class="pin" style="width:28px;height:28px;background:${color};color:${ink}"><span>${letter}</span></div>`,
        });
        const label = `${p.complaint_number}: ${severityLabel[p.severity]} severity, ${statusLabel[p.status]}`;
        return (
          L.marker([p.latitude, p.longitude], { icon, title: label })
            // Without this a screen reader hears only the letter on the pin.
            .on('add', (e) => (e.target as L.Marker).getElement()?.setAttribute('aria-label', label))
            .on('click', () => select.current?.(p.id))
        );
      }),
    );
    // Follow new pins until someone uses the map; then live updates must not pull it away from where they look.
    if (points.length && !touched.current) {
      map.current.fitBounds(L.latLngBounds(points.map((p) => [p.latitude, p.longitude])), { padding: [40, 40], maxZoom: 17 });
    }
  }, [points]);

  useEffect(() => {
    if (!heat?.length || !map.current) return;
    const layer = new HeatLayer(
      heat.map((p): [number, number, number] => [p.latitude, p.longitude, Number(p.weight)]),
      { radius: 28, blur: 20, minOpacity: 0.35 },
    );
    const m = map.current;
    m.addLayer(asLayer(layer));
    return () => void m.removeLayer(asLayer(layer));
  }, [heat]);

  return <div ref={box} role="application" aria-label="Map of road damage complaints" className={`isolate z-0 w-full ${className}`} />;
}

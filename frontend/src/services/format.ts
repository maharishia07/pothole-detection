import type { Complaint, Severity, Status } from '../types';

export const statusLabel: Record<Status, string> = {
  pending: 'Pending',
  verified: 'Verified',
  assigned: 'Assigned',
  in_progress: 'In progress',
  resolved: 'Resolved',
  rejected: 'Rejected',
  reopened: 'Reopened',
};
export const severityLabel: Record<Severity, string> = { high: 'High', medium: 'Medium', low: 'Low' };

export const COLORS = { high: '#b3261e', medium: '#c2570c', low: '#f2b705', resolved: '#24704a', rejected: '#7b868b' };

/** Colour and letter: the letter keeps the meaning for people who cannot tell the colours apart. */
export function markerStyle(severity: Severity, status: Status): { color: string; ink: string; letter: string } {
  if (status === 'resolved') return { color: COLORS.resolved, ink: '#fff', letter: '✓' };
  if (status === 'rejected') return { color: COLORS.rejected, ink: '#fff', letter: '×' };
  return { color: COLORS[severity], ink: severity === 'low' ? '#1b2225' : '#fff', letter: severity[0]!.toUpperCase() };
}

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
export const when = (iso: string) => dateTime.format(new Date(iso));

export function ago(iso: string, now = Date.now()): string {
  const minutes = Math.round((now - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} h ago`;
  return `${Math.floor(minutes / 1440)} d ago`;
}

export const percent = (share: number) => `${Math.round(share * 100)}%`;
export const coordinates = (c: { latitude: number; longitude: number }) => `${c.latitude.toFixed(6)}, ${c.longitude.toFixed(6)}`;

export function place(c: Complaint): string {
  if (c.address) return [c.road_name, c.area, c.city].filter(Boolean).join(', ') || c.address;
  return c.geocode_status === 'pending' ? 'Looking up the address…' : 'Address not available';
}

export function duration(hours: number | string | null): string {
  if (hours === null) return '–';
  const h = Number(hours);
  return h < 48 ? `${h.toFixed(1)} h` : `${(h / 24).toFixed(1)} days`;
}

/** The server compares instants; a day picked here means that day on the viewer's clock. */
export const dayStart = (day: string | null) => (day ? new Date(`${day}T00:00:00`).toISOString() : null);
export function dayEnd(day: string | null): string | null {
  if (!day) return null;
  const date = new Date(`${day}T00:00:00`);
  date.setDate(date.getDate() + 1);
  return date.toISOString();
}
export const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;

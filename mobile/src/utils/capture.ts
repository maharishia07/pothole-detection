/** Decides whether a picture may be taken now, and which GPS position belongs to it. */
import type { SourceType } from './queue';

export interface Fix {
  latitude: number;
  longitude: number;
  accuracy: number;
  at: number; // ms, when the position was measured
  speed: number | null; // m/s
  mocked: boolean;
}

// The server enforces the same two limits; checking here saves taking pictures it must refuse.
export const MAX_ACCURACY_M = 30;
export const MAX_FIX_AGE_MS = 5_000;
/** Pictures kept on the phone before it stops taking more. About 600 MB. */
export const MAX_WAITING = 4_000;

/** The position measured closest in time to the picture, before or after it. */
export function fixFor(fixes: Fix[], at: number): Fix | null {
  let best: Fix | null = null;
  for (const fix of fixes) if (!best || Math.abs(fix.at - at) < Math.abs(best.at - at)) best = fix;
  return best && Math.abs(best.at - at) <= MAX_FIX_AGE_MS ? best : null;
}

/** Why no picture can be taken right now, in words for the driver, or null. */
export function blockedBy(fix: Fix | null, waiting: number): string | null {
  if (waiting >= MAX_WAITING) return 'The phone is holding too many pictures. Connect to the internet to send them.';
  if (!fix) return 'Waiting for GPS. Go outdoors if this takes long.';
  if (fix.mocked) return 'A fake location app is on. Turn it off to report.';
  if (fix.accuracy > MAX_ACCURACY_M) return `GPS is weak (${Math.round(fix.accuracy)} m). Waiting for a better position.`;
  return null;
}

export const PARKED = 'Standing still. Pictures start again when the vehicle moves.';

/** A parked vehicle would send the same road again and again. On foot, people do stand still to show a pothole. */
export function isParked(source: SourceType, fix: Fix, last: Fix | null): boolean {
  if (source !== 'vehicle' || !last) return false;
  return (fix.speed ?? 0) < 1 && metresBetween(fix, last) < 3;
}

export function metresBetween(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }): number {
  const rad = Math.PI / 180;
  const x = (b.longitude - a.longitude) * rad * Math.cos(((a.latitude + b.latitude) / 2) * rad);
  return Math.hypot(x, (b.latitude - a.latitude) * rad) * 6_371_000;
}

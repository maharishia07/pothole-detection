/** Pictures from a video, and where the person stands. */
import type { Place } from './drafts';

export const MAX_ACCURACY_M = 30; // the server refuses anything less exact
const PICTURES = 6;
const SIDE = 1280;

function once(video: HTMLVideoElement, event: string): Promise<void> {
  return new Promise((done, fail) => {
    const timer = setTimeout(() => fail(new Error('slow')), 20_000);
    const end = (finish: () => void) => () => {
      clearTimeout(timer);
      finish();
    };
    video.addEventListener(event, end(done), { once: true });
    video.addEventListener('error', end(() => fail(new Error('unreadable'))), { once: true });
  });
}

/** Evenly spread pictures. The video itself never leaves the phone, so its size does not matter. */
export async function videoPictures(file: File): Promise<Blob[]> {
  const video = document.createElement('video');
  const url = URL.createObjectURL(file);
  const seek = async (seconds: number) => {
    const arrived = once(video, 'seeked');
    video.currentTime = seconds;
    await arrived;
  };
  try {
    video.muted = true;
    video.playsInline = true;
    video.preload = 'auto';
    const ready = once(video, 'loadeddata');
    video.src = url;
    video.load();
    await ready;
    // Some recorders leave the length out; jumping past the end reveals it.
    if (!Number.isFinite(video.duration)) await seek(1e9);
    const length = Number.isFinite(video.duration) ? video.duration : video.currentTime;

    const scale = Math.min(1, SIDE / Math.max(video.videoWidth, video.videoHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const pictures: Blob[] = [];
    for (let i = 0; i < PICTURES; i++) {
      await seek((length * (i + 0.5)) / PICTURES);
      canvas.getContext('2d')!.drawImage(video, 0, 0, canvas.width, canvas.height);
      const picture = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.8));
      if (picture) pictures.push(picture);
    }
    if (!pictures.length) throw new Error('empty');
    return pictures;
  } catch {
    throw new Error('This browser cannot read the video. Take a photo instead.');
  } finally {
    video.removeAttribute('src');
    video.load();
    URL.revokeObjectURL(url);
  }
}

/** Waits up to 20 seconds for a position that is exact enough. */
export function whereAmI(): Promise<Place> {
  return new Promise((done, fail) => {
    if (!navigator.geolocation) return fail(new Error('This browser cannot tell your location.'));
    let best = Infinity;
    const stop = () => {
      clearTimeout(timer);
      navigator.geolocation.clearWatch(watch);
    };
    const timer = setTimeout(() => {
      stop();
      fail(
        new Error(
          best < Infinity
            ? `Your location is only accurate to ${Math.round(best)} m; ${MAX_ACCURACY_M} m is needed. Use a phone outdoors and try again.`
            : 'Your location was not found. Turn on location and try again.',
        ),
      );
    }, 20_000);
    const watch = navigator.geolocation.watchPosition(
      ({ coords }) => {
        best = Math.min(best, coords.accuracy);
        if (coords.accuracy > MAX_ACCURACY_M) return;
        stop();
        const { latitude, longitude, accuracy } = coords; // copied, because a browser object cannot be stored
        done({ latitude, longitude, accuracy, at: new Date().toISOString() });
      },
      (problem) => {
        if (problem.code !== problem.PERMISSION_DENIED) return; // it may still find one
        stop();
        fail(new Error('Allow this site to use your location, then try again.'));
      },
      { enableHighAccuracy: true, maximumAge: 0 },
    );
  });
}

/** Turns a photo or a video into small pictures on disk, and finds where the phone is. */
import { randomUUID } from 'expo-crypto';
import { Directory, File, Paths } from 'expo-file-system';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import type { ImagePickerAsset } from 'expo-image-picker';
import * as Location from 'expo-location';
import * as SQLite from 'expo-sqlite';
import { createVideoPlayer, type VideoPlayer } from 'expo-video';
import { MAX_ACCURACY_M } from './capture';
import { Drafts, type Draft, type Place } from './drafts';

const PICTURES = 6; // from one video, the most the server takes
const LOCATE_MS = 30_000;
const folder = new Directory(Paths.document, 'reports');
export const drafts = new Drafts(SQLite.openDatabaseSync('reports.db'));

export const opened = (async () => {
  if (!folder.exists) folder.create();
  await drafts.open();
  // Left over from a crash between saving a picture and noting it.
  const known = new Set(await drafts.pictures());
  for (const file of folder.list()) if (!known.has(file.uri)) file.delete();
})();

export async function addDraft(userId: string, asset: ImagePickerAsset): Promise<Draft> {
  await opened;
  const pictures = asset.type === 'video' ? await fromVideo(asset.uri) : [await small(asset.uri, asset.width, asset.height, 1600)];
  const draft: Draft = { id: randomUUID(), user_id: userId, pictures, added_at: new Date().toISOString(), place: null };
  await drafts.add(draft);
  return draft;
}

export async function removeDraft(draft: Draft): Promise<void> {
  await drafts.remove(draft.id);
  for (const uri of draft.pictures) {
    const file = new File(uri);
    if (file.exists) file.delete();
  }
}

type Source = Parameters<typeof ImageManipulator.manipulate>[0];

async function small(source: Source, width: number, height: number, side: number): Promise<string> {
  const work = ImageManipulator.manipulate(source);
  if (Math.max(width, height) > side) work.resize(width > height ? { width: side } : { height: side });
  const made = await (await work.renderAsync()).saveAsync({ compress: 0.7, format: SaveFormat.JPEG });
  const file = new File(folder, `${randomUUID()}.jpg`);
  await new File(made.uri).move(file);
  return file.uri;
}

/** Evenly spread pictures. The video itself is never sent, so its size does not matter. */
async function fromVideo(uri: string): Promise<string[]> {
  const player = createVideoPlayer(uri);
  try {
    await ready(player);
    const times = Array.from({ length: PICTURES }, (_, i) => (player.duration * (i + 0.5)) / PICTURES);
    const pictures: string[] = [];
    for (const shot of await player.generateThumbnailsAsync(times, { maxWidth: 1280, maxHeight: 1280 })) {
      pictures.push(await small(shot, shot.width, shot.height, 1280));
    }
    if (!pictures.length) throw new Error('empty');
    return pictures;
  } catch (error) {
    console.warn(error);
    throw new Error('This video could not be read. Take a photo instead.');
  } finally {
    player.release();
  }
}

function ready(player: VideoPlayer): Promise<void> {
  return new Promise((done, fail) => {
    const end = (finish: () => void) => {
      clearTimeout(timer);
      listener.remove();
      finish();
    };
    const timer = setTimeout(() => end(() => fail(new Error('the video did not load'))), 20_000);
    const listener = player.addListener('statusChange', ({ status, error }) => {
      if (status === 'readyToPlay') end(done);
      if (status === 'error') end(() => fail(new Error(error?.message ?? 'unreadable video')));
    });
    if (player.status === 'readyToPlay') end(done);
  });
}

/** Waits for a position that is exact enough, measured now. */
export function whereAmI(): Promise<Place> {
  return new Promise((done, fail) => {
    let watch: Location.LocationSubscription | undefined;
    let over = false;
    let best = Infinity;
    const end = (finish: () => void) => {
      if (over) return;
      over = true;
      clearTimeout(timer);
      watch?.remove();
      finish();
    };
    const began = Date.now();
    const timer = setTimeout(
      () =>
        end(() =>
          fail(
            new Error(
              best < Infinity
                ? `Your location is only accurate to ${Math.round(best)} m; ${MAX_ACCURACY_M} m is needed. Go outdoors and try again.`
                : 'Your location was not found. Go outdoors and try again.',
            ),
          ),
        ),
      LOCATE_MS,
    );
    Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 500, distanceInterval: 0 }, ({ coords, timestamp, mocked }) => {
      if (mocked) return end(() => fail(new Error('A fake location app is on. Turn it off to report.')));
      if (timestamp < began - 5_000) return; // remembered from before
      best = Math.min(best, coords.accuracy ?? Infinity);
      if (coords.accuracy === null || coords.accuracy > MAX_ACCURACY_M) return;
      const place = { latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy, at: new Date().toISOString() };
      end(() => done(place));
    }).then(
      (w) => (over ? w.remove() : (watch = w)),
      () => end(() => fail(new Error('Turn on location on this phone.'))),
    );
  });
}

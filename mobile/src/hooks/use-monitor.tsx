/** Recording and sending, shared by the screens. Sending goes on while any screen is open, recording or not. */
import type { CameraView } from 'expo-camera';
import { randomUUID } from 'expo-crypto';
import { Directory, File, Paths } from 'expo-file-system';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import * as Location from 'expo-location';
import * as Network from 'expo-network';
import * as SecureStore from 'expo-secure-store';
import * as SQLite from 'expo-sqlite';
import { createContext, use, useCallback, useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from 'react';
import { AppState } from 'react-native';
import { blockedBy, fixFor, isParked, PARKED, type Fix } from '../utils/capture';
import { Queue, type QueuedFrame, type RejectedFrame, type SourceType } from '../utils/queue';
import { server } from '../utils/server';
import { syncQueue, type Detection, type FrameResult, type Report } from '../utils/sync';

const PICTURE_EVERY_MS = 1_000;
const GPS_AGAIN_MS = 3_000;
const photos = new Directory(Paths.document, 'frames');
const queue = new Queue(SQLite.openDatabaseSync('queue.db'));
const opened = (async () => {
  if (!photos.exists) photos.create();
  await queue.open();
  await queue.endForgottenSessions();
  // A crash between saving a photo and queueing it leaves a file with no place or time. It cannot be reported.
  const known = new Set(await queue.photos());
  for (const file of photos.list()) if (!known.has(file.uri)) file.delete();
})();

export interface Seen {
  photo: string;
  detections: Detection[];
  report: Report | null;
  note: string | null;
}

interface Monitor {
  userId: string;
  /** Keeps GPS on while the recording screen is open, so the first picture need not wait for it. Nothing is saved. */
  setReady(open: boolean): void;
  recording: SourceType | null;
  start(source: SourceType): Promise<void>;
  stop(): Promise<void>;
  /** Why no pictures are being taken although recording is on. */
  blocked: string | null;
  fix: Fix | null;
  taken: number;
  reported: number;
  waiting: number;
  problem: string | null;
  signedOut: boolean;
  seen: Seen | null;
  rejected: RejectedFrame[];
  dismiss(frame: RejectedFrame): Promise<void>;
}

const Context = createContext<Monitor | null>(null);
export const useMonitor = () => use(Context)!;
/** The camera view lives on the recording screen; the recorder above all screens takes the pictures. */
export const CameraContext = createContext<RefObject<CameraView | null> | null>(null);

export function MonitorProvider({ userId, camera, children }: { userId: string; camera: RefObject<CameraView | null>; children: ReactNode }) {
  const [recording, setRecording] = useState<SourceType | null>(null);
  const [ready, setReady] = useState(false);
  const [blocked, setBlocked] = useState<string | null>(null);
  const [fix, setFix] = useState<Fix | null>(null);
  const [taken, setTaken] = useState(0);
  const [reported, setReported] = useState(0);
  const [waiting, setWaiting] = useState(0);
  const [problem, setProblem] = useState<string | null>(null);
  const [signedOut, setSignedOut] = useState(false);
  const [seen, setSeen] = useState<Seen | null>(null);
  const [rejected, setRejected] = useState<RejectedFrame[]>([]);
  const session = useRef<string | null>(null);
  const shown = useRef<string | null>(null);
  const waitingNow = useRef(0);

  const count = useCallback(async () => {
    waitingNow.current = await queue.waiting(userId);
    setWaiting(waitingNow.current);
    setRejected(await queue.rejected(userId));
  }, [userId]);

  // ---- sending ----
  const busy = useRef(false);
  const failures = useRef(0);
  const again = useRef<ReturnType<typeof setTimeout>>(undefined);
  const send = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    clearTimeout(again.current);
    try {
      await opened;
      const outcome = await syncQueue(
        queue,
        server,
        userId,
        {
          onResult: (frame, result) => {
            failures.current = 0;
            setProblem(null);
            setReported((n) => n + result.reports.length);
            if (result.detections.length) {
              forget(shown.current);
              shown.current = frame.photo; // kept for the screen, deleted when the next one replaces it
              setSeen({ photo: frame.photo, detections: result.detections, report: result.reports[0] ?? null, note: noteOn(result) });
            }
            void count();
          },
          onDone: (frame) => frame.photo !== shown.current && forget(frame.photo),
        },
        failures.current,
      );
      setSignedOut(outcome.state === 'signed_out');
      if (outcome.state === 'done') failures.current = 0;
      setProblem(outcome.state === 'done' ? null : outcome.message);
      if (outcome.state === 'retry') {
        failures.current++;
        again.current = setTimeout(() => void send(), outcome.afterMs);
      }
    } catch (error) {
      // A fault on the phone itself. The frames are still on disk; try again rather than stop for good.
      console.error(error);
      setProblem('Could not send. Trying again.');
      again.current = setTimeout(() => void send(), 30_000);
    } finally {
      busy.current = false;
      await count();
    }
  }, [userId, count]);

  useEffect(() => {
    void send();
    const network = Network.addNetworkStateListener((state) => {
      if (state.isInternetReachable) void send();
    });
    const app = AppState.addEventListener('change', (state) => {
      if (state === 'active') void send();
    });
    return () => {
      clearTimeout(again.current);
      network.remove();
      app.remove();
    };
  }, [send]);

  // ---- recording ----
  const fixes = useRef<Fix[]>([]);
  const gpsProblem = useRef<string | null>(null);
  const listening = ready || !!recording;
  useEffect(() => {
    if (!listening) return;
    let again: ReturnType<typeof setTimeout> | undefined;
    let watch: Location.LocationSubscription | undefined;
    let over = false;
    const failed = (problem: string) => {
      if (over) return;
      gpsProblem.current = problem;
      watch?.remove();
      watch = undefined;
      clearTimeout(again);
      again = setTimeout(() => listen(false), GPS_AGAIN_MS); // the person may turn location on meanwhile
    };
    // Android asks to turn location on. Once is enough: a repeated question would only annoy.
    const listen = (ask: boolean) => {
      watch?.remove();
      Location.watchPositionAsync(
        { accuracy: Location.Accuracy.BestForNavigation, timeInterval: 500, distanceInterval: 0, mayShowUserSettingsDialog: ask },
        ({ coords, timestamp, mocked }) => {
          const next: Fix = {
            latitude: coords.latitude,
            longitude: coords.longitude,
            accuracy: coords.accuracy ?? Infinity,
            at: timestamp,
            speed: coords.speed,
            mocked: mocked ?? false,
          };
          gpsProblem.current = null;
          fixes.current = [...fixes.current.slice(-19), next];
          setFix(next);
        },
        (reason) => failed(`GPS problem: ${reason}`),
      ).then(
        (w) => (over ? w.remove() : (watch = w)),
        () => failed('Turn on location on this phone.'),
      );
    };
    listen(true);
    return () => {
      over = true;
      clearTimeout(again);
      watch?.remove();
      gpsProblem.current = null;
      fixes.current = [];
      setFix(null);
    };
  }, [listening]);

  useEffect(() => {
    if (!recording) return;
    let over = false;
    let last: Fix | null = null;
    const tick = async () => {
      const began = Date.now();
      try {
        const now = fixFor(fixes.current, began);
        const reason = blockedBy(now, waitingNow.current);
        const parked = !!now && isParked(recording, now, last);
        setBlocked((!now && gpsProblem.current) || reason || (parked ? PARKED : null));
        if (AppState.currentState === 'active' && camera.current && now && !reason && !parked) {
          const picture = await camera.current.takePictureAsync({ quality: 0.8, shutterSound: false });
          // By now a position measured nearer to the shutter may have arrived.
          const at = fixFor(fixes.current, began) ?? now;
          if (!over && session.current && picture?.uri) {
            await save(session.current, await shrink(picture), began, at);
            last = at;
            setTaken((n) => n + 1);
            waitingNow.current++;
            setWaiting(waitingNow.current);
            void send();
          } else if (picture?.uri) forget(picture.uri);
        }
      } catch (error) {
        console.warn(error);
        if (!over) setBlocked('The camera or storage is not ready. Trying again.');
      }
      if (!over) timer = setTimeout(tick, Math.max(100, PICTURE_EVERY_MS - (Date.now() - began)));
    };
    let timer = setTimeout(tick, 0);
    return () => {
      over = true;
      clearTimeout(timer);
    };
  }, [recording, camera, send]);

  const start = useCallback(
    async (source: SourceType) => {
      await opened;
      const id = randomUUID();
      await queue.startSession({
        id,
        user_id: userId,
        source_type: source,
        device_identifier: await deviceId(),
        started_at: new Date().toISOString(),
        ended_at: null,
      });
      session.current = id;
      setTaken(0);
      setReported(0);
      setBlocked(null); // the first look, right after this, says what is missing
      setRecording(source);
    },
    [userId],
  );

  const stop = useCallback(async () => {
    const id = session.current;
    session.current = null;
    setRecording(null);
    setBlocked(null);
    if (id) await queue.endSession(id, new Date().toISOString());
    void send();
  }, [send]);

  const dismiss = useCallback(
    async (frame: RejectedFrame) => {
      await queue.remove(frame.id);
      forget(frame.photo);
      await count();
    },
    [count],
  );

  const value = useMemo(
    () => ({ userId, setReady, recording, start, stop, blocked, fix, taken, reported, waiting, problem, signedOut, seen, rejected, dismiss }),
    [userId, recording, start, stop, blocked, fix, taken, reported, waiting, problem, signedOut, seen, rejected, dismiss],
  );
  return <Context value={value}>{children}</Context>;
}

/** The photo goes to permanent storage first; the queue never points at a file that is not there. */
/** The server keeps 1600 pixels at most, and refuses requests above 4.5 MB. A smaller picture also saves mobile data. */
async function shrink({ uri, width, height }: { uri: string; width: number; height: number }): Promise<string> {
  const work = ImageManipulator.manipulate(uri);
  if (Math.max(width, height) > 1600) work.resize(width > height ? { width: 1600 } : { height: 1600 });
  const small = await (await work.renderAsync()).saveAsync({ compress: 0.6, format: SaveFormat.JPEG });
  forget(uri);
  return small.uri;
}

async function save(sessionId: string, uri: string, at: number, fix: Fix) {
  const id = randomUUID();
  const photo = new File(photos, `${id}.jpg`);
  await new File(uri).move(photo);
  const frame: QueuedFrame = {
    id,
    session_id: sessionId,
    captured_at: new Date(at).toISOString(),
    latitude: fix.latitude,
    longitude: fix.longitude,
    gps_accuracy: fix.accuracy,
    gps_fixed_at: new Date(fix.at).toISOString(),
    photo: photo.uri,
  };
  await queue.addFrame(frame);
}

function forget(uri: string | null) {
  if (!uri) return;
  try {
    const file = new File(uri);
    if (file.exists) file.delete();
  } catch (error) {
    console.warn(error);
  }
}

function noteOn(result: FrameResult): string | null {
  if (result.status === 'candidate') return 'Checking with the next picture';
  return result.message;
}

/** A random name for this installation. It is not the phone's serial number and says nothing about its owner. */
async function deviceId(): Promise<string> {
  const known = await SecureStore.getItemAsync('device-id');
  if (known) return known;
  const id = randomUUID();
  await SecureStore.setItemAsync('device-id', id);
  return id;
}

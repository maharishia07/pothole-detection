/** The offline queue against a real SQLite database, with a server that fails in every way we know of. */
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { blockedBy, fixFor, isParked, MAX_WAITING, type Fix } from './capture.ts';
import { Drafts } from './drafts.ts';
import { Queue, type Db, type QueuedFrame } from './queue.ts';
import { HttpError, syncQueue, type Server } from './sync.ts';

function database(): Db {
  const db = new DatabaseSync(':memory:');
  return {
    execAsync: async (sql) => db.exec(sql),
    runAsync: async (sql, params) => db.prepare(sql).run(...params),
    // Node's rows have no prototype; the phone's are plain objects
    getAllAsync: async <T>(sql: string, params: (string | number | null)[]) => db.prepare(sql).all(...params).map((row) => ({ ...row })) as T[],
    getFirstAsync: async <T>(sql: string, params: (string | number | null)[]) => (db.prepare(sql).get(...params) as T) ?? null,
  };
}

const T0 = Date.parse('2026-12-27T05:00:00.000Z');
const frame = (n: number, session = 's1'): QueuedFrame => ({
  id: `${session}-f${n}`, session_id: session, captured_at: new Date(T0 + n * 1000).toISOString(), latitude: 13.0067 + n / 1e5,
  longitude: 80.2574, gps_accuracy: 6, gps_fixed_at: new Date(T0 + n * 1000 - 200).toISOString(), photo: `file:///${session}-${n}.jpg`,
});
const session = (id: string, user = 'u1', at = 0) => ({
  id, user_id: user, source_type: 'vehicle' as const, device_identifier: 'd', started_at: new Date(T0 + at).toISOString(), ended_at: null,
});

let queue: Queue;
let calls: { path: string; body: any }[];
let got: QueuedFrame[];
let done: string[];
const events = { onDone: (f: QueuedFrame) => void done.push(f.id) };
const fine = { status: 'no_pothole' as const, message: null, detections: [], reports: [] };

const online = (change: Partial<Server> = {}): Server => ({
  post: async (path, body) => (calls.push({ path, body }), undefined as never),
  sendFrames: async (_, frames) => {
    got.push(...frames);
    return { results: frames.map((f) => ({ client_frame_id: f.id, ok: true as const, result: fine })) };
  },
  ...change,
});
const fails = (status: number, retryAfter = 0) => async (): Promise<never> => {
  throw new HttpError(status, `error ${status}`, retryAfter);
};

beforeEach(async () => {
  queue = new Queue(database());
  await queue.open();
  [calls, got, done] = [[], [], []];
});

test('a drive recorded offline is sent later with its own times and places, oldest first', async () => {
  await queue.startSession(session('s1'));
  for (const n of [3, 1, 2, 9, 8, 7, 6, 5, 4]) await queue.addFrame(frame(n));
  await queue.endSession('s1', '2026-12-27T05:01:00.000Z');

  const outcome = await syncQueue(queue, online({ post: fails(0) }), 'u1', events, 3);
  assert.deepEqual(outcome, { state: 'retry', afterMs: 16_000, message: 'error 0' });
  assert.equal(await queue.waiting('u1'), 9);

  assert.equal((await syncQueue(queue, online(), 'u1', events)).state, 'done');
  assert.deepEqual(got, [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => frame(n)));
  assert.deepEqual(calls.map((c) => c.path), ['/api/sessions/start', '/api/sessions/stop']);
  assert.equal(calls[0]!.body.started_at, '2026-12-27T05:00:00.000Z');
  assert.equal(calls[1]!.body.ended_at, '2026-12-27T05:01:00.000Z');
  assert.equal(done.length, 9);
  assert.equal(await queue.waiting('u1'), 0);
});

test('a connection lost half way keeps exactly the unanswered pictures', async () => {
  await queue.startSession(session('s1'));
  for (let n = 1; n <= 8; n++) await queue.addFrame(frame(n));
  let sent = 0;
  const flaky = online({ sendFrames: (id, frames) => (sent++ ? fails(0)() : online().sendFrames(id, frames)) });
  assert.equal((await syncQueue(queue, flaky, 'u1', events)).state, 'retry');
  assert.equal(await queue.waiting('u1'), 2);
  await syncQueue(queue, online(), 'u1', events);
  assert.equal(new Set(got.map((f) => f.id)).size, 8);
  assert.equal(calls.filter((c) => c.path.endsWith('start')).length, 1);
});

test('a refused picture is kept with its reason and does not block the others', async () => {
  await queue.startSession(session('s1'));
  for (const n of [1, 2, 3]) await queue.addFrame(frame(n));
  const server = online({
    sendFrames: async (_, frames) => ({
      results: frames.map((f) =>
        f.id === 's1-f2' ? { client_frame_id: f.id, ok: false as const, status: 422, error: 'Too old.' } : { client_frame_id: f.id, ok: true as const, result: fine },
      ),
    }),
  });
  await syncQueue(queue, server, 'u1', events);
  assert.deepEqual(done, ['s1-f1', 's1-f3']);
  assert.deepEqual((await queue.rejected('u1')).map((f) => [f.id, f.reason]), [['s1-f2', 'Too old.']]);
  assert.equal(await queue.waiting('u1'), 0);
});

test('one picture that spoils a whole request is found and set aside', async () => {
  await queue.startSession(session('s1'));
  for (const n of [1, 2, 3]) await queue.addFrame(frame(n));
  const server = online({
    sendFrames: (id, frames) => (frames.some((f) => f.id === 's1-f2') ? fails(413)() : online().sendFrames(id, frames)),
  });
  await syncQueue(queue, server, 'u1', events);
  assert.deepEqual(got.map((f) => f.id), ['s1-f1', 's1-f3']);
  assert.equal((await queue.rejected('u1')).length, 1);
});

test('server trouble, rate limits and a lost sign-in never drop a picture', async () => {
  await queue.startSession(session('s1'));
  await queue.addFrame(frame(1));
  assert.deepEqual(await syncQueue(queue, online({ sendFrames: fails(429, 42) }), 'u1', events), { state: 'retry', afterMs: 42_000, message: 'error 429' });
  assert.equal((await syncQueue(queue, online({ sendFrames: fails(503) }), 'u1', events, 20) as any).afterMs, 60_000);
  assert.equal((await syncQueue(queue, online({ sendFrames: fails(401) }), 'u1', events)).state, 'signed_out');
  assert.equal((await syncQueue(queue, online({ sendFrames: async () => ({ results: [] }) }), 'u1', events)).state, 'retry');
  assert.equal(await queue.waiting('u1'), 1);
});

test('a session the server will not take ends as visible refusals, not as an endless loop', async () => {
  await queue.startSession(session('s1'));
  await queue.addFrame(frame(1));
  assert.equal((await syncQueue(queue, online({ post: fails(422) }), 'u1', events)).state, 'done');
  assert.equal((await queue.rejected('u1')).length, 1);
});

test('pictures of one person are never sent under the name of another', async () => {
  await queue.startSession(session('s1', 'u1'));
  await queue.addFrame(frame(1));
  await syncQueue(queue, online(), 'u2', events);
  assert.equal(got.length, 0);
  assert.equal(await queue.waiting('u1'), 1);
});

test('after a crash the open session ends at its last picture', async () => {
  await queue.startSession(session('s1'));
  await queue.addFrame(frame(4));
  await queue.endForgottenSessions();
  await syncQueue(queue, online(), 'u1', events);
  assert.equal(calls.at(-1)!.body.ended_at, frame(4).captured_at);
});

const fix = (change: Partial<Fix> = {}): Fix => ({ latitude: 13, longitude: 80, accuracy: 5, at: T0, speed: 0, mocked: false, ...change });

test('a picture gets the position measured closest to it, or none', () => {
  const fixes = [fix({ at: T0 }), fix({ at: T0 + 900 }), fix({ at: T0 + 2000 })];
  assert.equal(fixFor(fixes, T0 + 1000)!.at, T0 + 900);
  assert.equal(fixFor(fixes, T0 + 8000), null);
  assert.equal(fixFor([], T0), null);
});

test('no picture without a trustworthy position or room to keep it', () => {
  assert.equal(blockedBy(fix(), 0), null);
  assert.match(blockedBy(null, 0)!, /Waiting for GPS/);
  assert.match(blockedBy(fix({ accuracy: 80 }), 0)!, /weak \(80 m\)/);
  assert.match(blockedBy(fix({ mocked: true }), 0)!, /fake location/);
  assert.match(blockedBy(fix(), MAX_WAITING)!, /too many pictures/);
});

test('a parked vehicle stops taking pictures; a person standing still does not', () => {
  assert.equal(isParked('vehicle', fix(), fix()), true);
  assert.equal(isParked('smartphone', fix(), fix()), false);
  assert.equal(isParked('vehicle', fix({ speed: 8 }), fix()), false);
  assert.equal(isParked('vehicle', fix({ latitude: 13.0001 }), fix()), false);
});

test('a photo keeps its first place until it is sent, and only its owner sees it', async () => {
  const drafts = new Drafts(database());
  await drafts.open();
  const draft = (id: string, user_id: string, at: number) => ({ id, user_id, pictures: [`${id}-1`, `${id}-2`], added_at: new Date(at).toISOString(), place: null });
  await drafts.add(draft('a', 'u1', T0));
  await drafts.add(draft('b', 'u1', T0 + 1));
  await drafts.add(draft('c', 'u2', T0));
  const there = { latitude: 13, longitude: 80, accuracy: 8, at: new Date(T0).toISOString() };
  await drafts.locate('a', there);
  await drafts.locate('a', { ...there, latitude: 14 });
  const mine = await drafts.of('u1');
  assert.deepEqual(mine.map((d) => [d.id, d.place]), [['b', null], ['a', there]]);
  await drafts.remove('b');
  assert.deepEqual((await drafts.pictures()).sort(), ['a-1', 'a-2', 'c-1', 'c-2']);
});

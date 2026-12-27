/** Sends the queue to the server. A frame leaves the phone's disk only after the server has answered for it. */
import type { Queue, QueuedFrame } from './queue';

export interface Detection {
  box: [number, number, number, number];
  confidence: number;
  label: string;
}

export interface Report {
  complaint_id: string;
  complaint_number: string;
  severity: 'low' | 'medium' | 'high';
  is_new: boolean;
}

export interface FrameResult {
  status: 'no_pothole' | 'candidate' | 'reported' | 'duplicate_frame' | 'location_rejected';
  message: string | null;
  detections: Detection[];
  reports: Report[];
}

type BatchAnswer = {
  results: ({ client_frame_id: string } & ({ ok: true; result: FrameResult } | { ok: false; status: number; error: string }))[];
};

export class HttpError extends Error {
  status: number; // 0 = the server could not be reached
  retryAfter: number; // seconds
  constructor(status: number, message: string, retryAfter = 0) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

export interface Server {
  post<T>(path: string, body: unknown): Promise<T>;
  sendFrames(sessionId: string, frames: QueuedFrame[]): Promise<BatchAnswer>;
}

export interface SyncEvents {
  onResult?(frame: QueuedFrame, result: FrameResult): void;
  /** The frame is gone from the queue: its photo may be deleted. */
  onDone(frame: QueuedFrame): void;
}

export type SyncOutcome =
  | { state: 'done' }
  | { state: 'retry'; afterMs: number; message: string }
  | { state: 'signed_out'; message: string };

const BATCH = 6;
/** These say "this request is wrong", so sending the same thing again cannot help. */
const HOPELESS = new Set([400, 404, 409, 413, 415, 422]);

export async function syncQueue(queue: Queue, server: Server, userId: string, events: SyncEvents, failures = 0): Promise<SyncOutcome> {
  let size = BATCH;
  try {
    for (;;) {
      const session = await queue.nextSession(userId);
      if (!session) return { state: 'done' };

      if (!session.start_sent) {
        const { id, source_type, device_identifier, started_at } = session;
        try {
          await server.post('/api/sessions/start', { id, source_type, device_identifier, started_at });
        } catch (error) {
          if (!isHopeless(error)) throw error;
          // The server will never take this session (for example, too old). Say so on each of its frames.
          for (const frame of await queue.nextFrames(id, 1_000_000)) await queue.reject(frame.id, error.message);
          await queue.endSession(id, started_at);
          await queue.markEndSent(id);
        }
        await queue.markStartSent(id);
        continue;
      }

      const frames = await queue.nextFrames(session.id, size);
      if (!frames.length) {
        try {
          await server.post('/api/sessions/stop', { id: session.id, ended_at: session.ended_at });
        } catch (error) {
          if (!isHopeless(error)) throw error; // nothing of value is left in it; do not get stuck here
        }
        await queue.markEndSent(session.id);
        continue;
      }

      let answer: BatchAnswer;
      try {
        answer = await server.sendFrames(session.id, frames);
      } catch (error) {
        if (!isHopeless(error)) throw error;
        // One bad frame can spoil a whole request: send them one by one to find it.
        if (frames.length > 1) size = 1;
        else await queue.reject(frames[0]!.id, error.message);
        continue;
      }

      const byId = new Map(answer.results.map((r) => [r.client_frame_id, r]));
      let settled = 0;
      for (const frame of frames) {
        const result = byId.get(frame.id);
        if (!result) continue; // not answered, so still ours to send
        if (result.ok) {
          await queue.remove(frame.id);
          events.onResult?.(frame, result.result);
          events.onDone(frame);
        } else if (HOPELESS.has(result.status)) {
          await queue.reject(frame.id, result.error);
        } else continue;
        settled++;
      }
      if (!settled) throw new HttpError(500, 'The server did not process the pictures.');
      failures = 0;
    }
  } catch (error) {
    if (!(error instanceof HttpError)) throw error;
    if (error.status === 401 || error.status === 403) return { state: 'signed_out', message: error.message };
    const wait = error.retryAfter ? error.retryAfter * 1000 : Math.min(60_000, 2_000 * 2 ** failures);
    return { state: 'retry', afterMs: wait, message: error.message };
  }
}

const isHopeless = (error: unknown): error is HttpError => error instanceof HttpError && HOPELESS.has(error.status);

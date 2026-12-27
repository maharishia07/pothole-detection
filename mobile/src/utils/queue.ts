/**
 * Every camera frame waits here, on disk, until the server has answered for it. Online or offline, it is
 * the same path, so there is no second way for a report to get lost. Nothing in this file touches a phone API.
 */

export type SourceType = 'smartphone' | 'vehicle';

export interface Db {
  execAsync(sql: string): Promise<void>;
  runAsync(sql: string, params: (string | number | null)[]): Promise<unknown>;
  getAllAsync<T>(sql: string, params: (string | number | null)[]): Promise<T[]>;
  getFirstAsync<T>(sql: string, params: (string | number | null)[]): Promise<T | null>;
}

export interface Session {
  id: string;
  user_id: string;
  source_type: SourceType;
  device_identifier: string;
  started_at: string;
  ended_at: string | null;
}

export interface QueuedFrame {
  id: string;
  session_id: string;
  captured_at: string;
  latitude: number;
  longitude: number;
  gps_accuracy: number;
  gps_fixed_at: string;
  photo: string;
}

export interface RejectedFrame {
  id: string;
  captured_at: string;
  photo: string;
  reason: string;
}

const SCHEMA = `
pragma journal_mode = wal;
create table if not exists sessions (
  id text primary key, user_id text not null, source_type text not null, device_identifier text not null,
  started_at text not null, last_frame_at text, ended_at text, start_sent integer not null default 0, end_sent integer not null default 0
);
create table if not exists frames (
  id text primary key, session_id text not null references sessions (id), captured_at text not null,
  latitude real not null, longitude real not null, gps_accuracy real not null, gps_fixed_at text not null,
  photo text not null, reason text
);
create index if not exists frames_order on frames (session_id, captured_at);
`;

/** `reason` is set when the server refused a frame for good. Such frames stay until the person has seen them. */
export class Queue {
  private db: Db;
  constructor(db: Db) {
    this.db = db;
  }

  open = () => this.db.execAsync(SCHEMA);

  startSession(s: Session) {
    return this.db.runAsync(
      'insert into sessions (id, user_id, source_type, device_identifier, started_at) values (?, ?, ?, ?, ?)',
      [s.id, s.user_id, s.source_type, s.device_identifier, s.started_at],
    );
  }

  endSession(id: string, at: string) {
    return this.db.runAsync('update sessions set ended_at = coalesce(ended_at, ?) where id = ?', [at, id]);
  }

  /** After a crash or a dead battery: a session still open ended with its last frame. */
  endForgottenSessions() {
    return this.db.runAsync('update sessions set ended_at = coalesce(last_frame_at, started_at) where ended_at is null', []);
  }

  async addFrame(f: QueuedFrame) {
    await this.db.runAsync('update sessions set last_frame_at = ? where id = ?', [f.captured_at, f.session_id]);
    await this.db.runAsync(
      `insert into frames (id, session_id, captured_at, latitude, longitude, gps_accuracy, gps_fixed_at, photo)
       values (?, ?, ?, ?, ?, ?, ?, ?)`,
      [f.id, f.session_id, f.captured_at, f.latitude, f.longitude, f.gps_accuracy, f.gps_fixed_at, f.photo],
    );
  }

  /** The oldest session of this person that still has something to send. */
  nextSession(userId: string) {
    return this.db.getFirstAsync<Session & { start_sent: number; end_sent: number }>(
      `select * from sessions s where user_id = ? and (start_sent = 0 or (ended_at is not null and end_sent = 0)
         or exists (select 1 from frames where session_id = s.id and reason is null))
       order by started_at limit 1`,
      [userId],
    );
  }

  /** Oldest first: a pothole is confirmed by the order in which it was seen. */
  nextFrames(sessionId: string, limit: number) {
    return this.db.getAllAsync<QueuedFrame>(
      `select id, session_id, captured_at, latitude, longitude, gps_accuracy, gps_fixed_at, photo from frames
       where session_id = ? and reason is null order by captured_at limit ?`,
      [sessionId, limit],
    );
  }

  markStartSent = (id: string) => this.db.runAsync('update sessions set start_sent = 1 where id = ?', [id]);
  markEndSent = (id: string) => this.db.runAsync('update sessions set end_sent = 1 where id = ?', [id]);
  remove = (frameId: string) => this.db.runAsync('delete from frames where id = ?', [frameId]);
  reject = (frameId: string, reason: string) =>
    this.db.runAsync('update frames set reason = ? where id = ?', [reason, frameId]);

  async photos(): Promise<string[]> {
    return (await this.db.getAllAsync<{ photo: string }>('select photo from frames', [])).map((f) => f.photo);
  }

  async waiting(userId: string): Promise<number> {
    const row = await this.db.getFirstAsync<{ n: number }>(
      `select count(*) as n from frames f join sessions s on s.id = f.session_id where s.user_id = ? and f.reason is null`,
      [userId],
    );
    return row?.n ?? 0;
  }

  rejected(userId: string) {
    return this.db.getAllAsync<RejectedFrame>(
      `select f.id, f.captured_at, f.photo, f.reason from frames f join sessions s on s.id = f.session_id
       where s.user_id = ? and f.reason is not null order by f.captured_at desc`,
      [userId],
    );
  }
}

/** Photos and videos taken on purpose, waiting on this phone until the person sends them. Nothing here touches a phone API. */
import type { Db } from './queue';

export interface Place {
  latitude: number;
  longitude: number;
  accuracy: number;
  at: string; // when it was measured
}

export interface Draft {
  id: string; // also the report's id, so sending twice makes one report
  user_id: string;
  pictures: string[];
  added_at: string;
  place: Place | null;
}

type Row = Omit<Draft, 'pictures' | 'place'> & { pictures: string; place: string | null };

export class Drafts {
  private db: Db;
  constructor(db: Db) {
    this.db = db;
  }

  open() {
    return this.db.execAsync(`pragma journal_mode = wal;
      create table if not exists drafts (id text primary key, user_id text not null, pictures text not null, added_at text not null, place text);`);
  }

  add(d: Draft) {
    return this.db.runAsync('insert into drafts (id, user_id, pictures, added_at, place) values (?, ?, ?, ?, ?)', [
      d.id,
      d.user_id,
      JSON.stringify(d.pictures),
      d.added_at,
      d.place && JSON.stringify(d.place),
    ]);
  }

  /** The first place stays: it belongs to the picture, not to where the phone is now. */
  locate(id: string, place: Place) {
    return this.db.runAsync('update drafts set place = ? where id = ? and place is null', [JSON.stringify(place), id]);
  }

  remove(id: string) {
    return this.db.runAsync('delete from drafts where id = ?', [id]);
  }

  async of(userId: string): Promise<Draft[]> {
    return (await this.db.getAllAsync<Row>('select * from drafts where user_id = ? order by added_at desc', [userId])).map(read);
  }

  async pictures(): Promise<string[]> {
    return (await this.db.getAllAsync<Row>('select * from drafts', [])).flatMap((row) => read(row).pictures);
  }
}

const read = (row: Row): Draft => ({ ...row, pictures: JSON.parse(row.pictures), place: row.place ? JSON.parse(row.place) : null });

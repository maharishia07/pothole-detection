/** Reports that wait on this phone until they are sent. Each belongs to one account. */

export interface Place {
  latitude: number;
  longitude: number;
  accuracy: number;
  at: string; // when it was measured
}

export interface Draft {
  id: string; // also the report's id, so sending twice makes one report
  user: string;
  pictures: Blob[];
  added: number;
  place: Place | null;
}

function open(): Promise<IDBDatabase> {
  return new Promise((done, fail) => {
    const request = indexedDB.open('reports', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('drafts', { keyPath: 'id' });
    request.onsuccess = () => done(request.result);
    request.onerror = () => fail(request.error);
  });
}

async function run<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open();
  try {
    return await new Promise((done, fail) => {
      const transaction = db.transaction('drafts', mode);
      const request = work(transaction.objectStore('drafts'));
      // Not on the request's success: only a completed transaction is on disk.
      transaction.oncomplete = () => done(request.result);
      transaction.onerror = transaction.onabort = () => fail(transaction.error);
    });
  } finally {
    db.close();
  }
}

export const saveDraft = (draft: Draft) => run('readwrite', (store) => store.put(draft));
export const removeDraft = (id: string) => run('readwrite', (store) => store.delete(id));
export async function draftsOf(user: string): Promise<Draft[]> {
  const all = await run<Draft[]>('readonly', (store) => store.getAll());
  return all.filter((d) => d.user === user).sort((a, b) => b.added - a.added);
}

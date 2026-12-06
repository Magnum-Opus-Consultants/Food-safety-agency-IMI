// The phone's local store: one IndexedDB key-value table. Every touch is written here at once.
// What is kept (and nothing else): the sign-in token and device number, the PIN's salted hash, the set-up and form,
// the open days with their values (kept per person, key daysBy; the flat key 'days' is only read once, from an older phone), and the outbox.
// PICKLIST (batch A part 2): staffList, the FSA people of the signed-in person's abattoir(s): id, name and role only, marked with whose it is.
// Fix batch 7 (P2-1): whose work is marked by the person id, never the login name; ownerSalt is this phone's own random salt for the
// fingerprint a login name kept by the older phone code was turned into (lib/phone/days.mjs). That fingerprint is a stop-gap against
// casual viewing only, NOT protection against someone holding the phone (the salt is stored here too; ID numbers can be tried one by one).
const DB = 'imi-phone', STORE = 'kv';

function open() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE);
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}

export async function get(key) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const r = db.transaction(STORE, 'readonly').objectStore(STORE).get(key);
    r.onsuccess = () => resolve(r.result === undefined ? null : r.result);
    r.onerror = () => reject(r.error);
  });
}

export async function put(key, value) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, 'readwrite');
    t.objectStore(STORE).put(value, key);
    t.oncomplete = () => resolve();
    t.onerror = () => reject(t.error);
  });
}

// Several keys in ONE transaction (Codex round 1, finding 6): either every key is written or none is. A local change and its outbox
// message are saved with this, so a page that closes or crashes in the middle can never leave an answer with no message waiting
// to send it, or a message for an answer the phone does not hold. Rejects if the transaction fails or is aborted.
export async function putMany(entries) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, 'readwrite');
    t.oncomplete = () => resolve();
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error || new Error('the save was aborted'));
    try {
      const st = t.objectStore(STORE);
      for (const [k, v] of Object.entries(entries)) st.put(v, k);
    } catch (e) { try { t.abort(); } catch { /* already finished */ } reject(e); }
  });
}

// Fix batch 8 (P3-1, Fable re-check 23 Nov 2026): read a key and, if it is not there, write `make()` under it, in ONE transaction: two tabs
// opening the page at once get the SAME value (IndexedDB runs the two transactions one after the other). Used for ownerSalt.
export async function getOrPut(key, make) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, 'readwrite');
    const st = t.objectStore(STORE);
    let value;
    const r = st.get(key);
    r.onsuccess = () => {
      if (r.result === undefined) { value = make(); st.put(value, key); } else value = r.result;
    };
    t.oncomplete = () => resolve(value);
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error || new Error('the save was aborted'));
  });
}

export async function del(key) {
  const db = await open();
  return new Promise((resolve) => {
    const t = db.transaction(STORE, 'readwrite');
    t.objectStore(STORE).delete(key);
    t.oncomplete = () => resolve();
  });
}

// The page's sign-out (28 Nov 2026: the web inspector page on shared abattoir computers): several keys deleted in ONE transaction, so the
// pass, the PIN and the person's own data go together or not at all. Rejects if the transaction fails or is aborted.
export async function delMany(keys) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const t = db.transaction(STORE, 'readwrite');
    t.oncomplete = () => resolve();
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error || new Error('the delete was aborted'));
    try {
      const st = t.objectStore(STORE);
      for (const k of keys) st.delete(k);
    } catch (e) { try { t.abort(); } catch { /* already finished */ } reject(e); }
  });
}

// What the phone keeps (a description: nothing is cleared from this list). Fix batch 8 (P3-7): forms (form v2) and ownerSalt added. The PIN
// lock-out deletes only auth, pin and staffList; the work, the forms and the salt stay (the salt is needed to claim work again). The sign-out
// (28 Nov 2026) deletes auth, pin, pinFails, setup and staffList, and keeps the same things as the lock-out.
// Production (29 Nov 2026): prodDefs, the production definition(s) by species group (GET production/definition), kept like the forms:
// the sign-out and the lock-out leave it (it holds no person's data).
export const KEPT_KEYS = ['auth', 'pin', 'setup', 'form', 'forms', 'days', 'daysBy', 'outbox', 'pinFails', 'staffList', 'ownerSalt', 'prodDefs'];

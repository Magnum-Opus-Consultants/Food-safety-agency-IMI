// The phone's cached days, kept PER PERSON (Codex round 1, finding 1, 13 Nov 2026). On a shared phone the days, answers and decisions
// of the person who worked before must never be shown to the next person who signs in; and a person sees only the days of the
// abattoirs in the scope of the current sign-in. The earlier person's work (and their unsent messages, which carry their owner key
// in the outbox) stays on the phone, apart, until that person signs in again. Pure logic: no storage, no network.
//
// WHOSE work (fix batch 7, P2-1, Fable 23 Nov 2026): the owner key is 'p:<person_id>' (the server sends the id; it no longer sends the
// login name, which may be the person's ID number). The phone code before this kept the LOGIN NAME as the key; such a key is turned
// into a salted fingerprint 'h:<32 hex>' when the page opens (legacyOwners, legacyKey, applyOwnerMap), and the person claims it back
// under his person id when he signs in again (the page fingerprints what he typed, normalised as the server does). Until a key is
// turned, ownerOf still reads the older sign-in's login name, so nothing unsent is ever cut off from its sender.
//
// HONESTLY (fix batch 8, P3-5, Fable re-check 23 Nov 2026): the fingerprint is a STOP-GAP against casual viewing (a colleague looking at
// the screen or at the phone's stored data). It is NOT protection against someone who holds the phone: the salt is kept right next to
// it, and ID numbers are few enough (about 10^8 likely ones, the reviewer's estimate) to try them all. Making it real would need a slow
// hash (PBKDF2 or similar) or keeping no trace of the old login name at all; neither is built.
export const UNCLAIMED = '(unclaimed)';

export const PERSON_PREFIX = 'p:';
export const HASHED_PREFIX = 'h:';

// The owner key of a sign-in: the person id; else the fingerprint the older sign-in was given; else (not migrated yet) its login name.
export function ownerOf(auth) {
  const p = auth && auth.person;
  if (!p) return null;
  if (typeof p.person_id === 'string' && p.person_id) return PERSON_PREFIX + p.person_id;
  if (typeof p.owner === 'string' && p.owner) return p.owner;
  return (typeof p.login_name === 'string' && p.login_name) || null;
}

// Fix batch 8 (P2-A): signed in = a pass AND an owner key. A sign-in the OLDER phone page kept (no login_name from the server, so no key)
// is not one: the page shows the sign-in form instead of working (and sending) with no owner.
export const signedIn = (auth) => !!(auth && auth.token && ownerOf(auth));

// What another person on this phone may be shown of a sign-in: the display name, else the hint (last 4 digits of an ID number).
export const ownerLabel = (auth) => (auth && auth.person && (auth.person.display_name || auth.person.login_hint)) || null;

// The same rule as the server's people.ids.mask_login: a name with 6 or more digits anywhere shows only its last 4 digits.
export function maskLogin(login) {
  const s = String(login || '');
  const digits = s.replace(/\D/g, '');
  return digits.length >= 6 ? '...' + digits.slice(-4) : s;
}

// The same rule as the server's people.ids.normalise_login: trimmed, small letters; an all-digit name typed with spaces or dashes
// loses them ("8001 0150-0908 7" is the ID number).
export function normaliseLogin(typed) {
  const s = String(typed || '').trim().toLowerCase();
  const compact = s.replace(/[\s-]/g, '');
  return /^\d+$/.test(compact) ? compact : s;
}

const isLegacy = (k) => typeof k === 'string' && k !== '' && k !== UNCLAIMED && !k.startsWith(PERSON_PREFIX) && !k.startsWith(HASHED_PREFIX);

// Every login name the older phone code kept as an owner (sign-in, day partitions, outbox, refused and held messages, staff list).
export function legacyOwners(state) {
  const out = new Set();
  const { auth, daysBy, outbox, staffList, setup } = state || {};
  // fix batch 8 (P3-2): the older server's set-up copy kept on the phone also held the person's login name
  if (setup && setup.person && isLegacy(setup.person.login_name)) out.add(setup.person.login_name);
  if (auth && auth.person && !auth.person.person_id && !auth.person.owner && isLegacy(auth.person.login_name)) out.add(auth.person.login_name);
  for (const k of Object.keys(daysBy || {})) if (isLegacy(k)) out.add(k);
  const ob = outbox || {};
  for (const x of ob.items || []) if (x && isLegacy(x.owner)) out.add(x.owner);
  for (const n of [...(ob.needs || []), ...(ob.held || [])]) if (n && n.message && isLegacy(n.message.owner)) out.add(n.message.owner);
  if (staffList && isLegacy(staffList.login)) out.add(staffList.login);
  return Array.from(out);
}

// The fingerprint a login name is kept under: SHA-256 of the phone's own random salt and the name (small letters). `hash` is the
// page's SHA-256 (hex); the tests give Node's.
export async function legacyKey(salt, login, hash) {
  return HASHED_PREFIX + (await hash(`${salt}\n${String(login || '').toLowerCase()}`)).slice(0, 32);
}

// Re-keys owners: map = { old key: { key: new key, label } }. Returns NEW objects { auth, daysBy, outbox, staffList, changed }; the
// inputs are not changed. Days of an old key are merged into the new key's (nothing overwritten); messages keep everything but the owner.
export function applyOwnerMap(state, map) {
  const { auth, daysBy, outbox, staffList, setup } = state || {};
  let changed = false;
  const to = (k) => (typeof k === 'string' && Object.prototype.hasOwnProperty.call(map, k) ? map[k] : null);
  const days = {};
  for (const [k, v] of Object.entries(daysBy || {})) {
    const t = to(k);
    if (t) { days[t.key] = { ...(days[t.key] || {}), ...(v || {}) }; changed = true; }
    else days[k] = { ...(v || {}), ...(days[k] || {}) };
  }
  const reown = (msg) => {
    const t = msg && to(msg.owner);
    if (!t) return msg;
    changed = true;
    return { ...msg, owner: t.key, ...(t.label ? { ownerLabel: t.label } : {}) };
  };
  const ob = outbox || {};
  const nextOb = { ...ob, items: (ob.items || []).map(reown), needs: (ob.needs || []).map((n) => (n && n.message ? { ...n, message: reown(n.message) } : n)),
                   held: (ob.held || []).map((n) => (n && n.message ? { ...n, message: reown(n.message) } : n)) };
  let sl = staffList || null;
  if (sl && to(sl.login)) { sl = { ...sl, login: to(sl.login).key }; changed = true; }
  let a = auth || null;
  if (a && a.person && a.person.login_name !== undefined) {
    const { login_name: login, ...person } = a.person;
    const t = to(login);
    a = { ...a, person: { ...person, ...(t && !person.person_id ? { owner: t.key } : {}), login_hint: person.login_hint || maskLogin(login) } };
    changed = true;
  }
  let su = setup || null;
  if (su && su.person && su.person.login_name !== undefined) {         // fix batch 8 (P3-2): the set-up copy loses the login name too
    const { login_name: login, ...person } = su.person;
    su = { ...su, person: { ...person, login_hint: person.login_hint || maskLogin(login) } };
    changed = true;
  }
  return { auth: a, daysBy: days, outbox: nextOb, staffList: sl, setup: su, changed };
}

// Fix batch 8 (P3-4): what a sign-in claims. `auth.claim` is the fingerprint of the login name he typed (kept in the sign-in until the claim
// is SAVED, so a failed save is tried again on the next opening); `typed` is the bare typed name, used only in the same opening (for work
// the older code kept whose change-over was never saved). Nothing is claimed with no owner.
export function claimMap(auth, typed = null) {
  const me = ownerOf(auth);
  if (!me) return {};
  const t = { key: me, label: ownerLabel(auth) };
  const map = {};
  if (auth && typeof auth.claim === 'string' && auth.claim) map[auth.claim] = t;
  if (typed) map[typed] = t;
  return map;
}

// all: { [owner key]: { [record id]: day } }
export const partitionFor = (all, login) => (login && all && all[login]) || {};

export const withPartition = (all, login, days) => ({ ...(all || {}), [login]: days });

const inScope = (day, abattoirIds) => Array.isArray(abattoirIds) && abattoirIds.includes(day.abattoir_id);

// Only the days of abattoirs this sign-in may work at.
export function visibleDays(days, abattoirIds) {
  const out = {};
  for (const [rid, d] of Object.entries(days || {})) if (inScope(d, abattoirIds)) out[rid] = d;
  return out;
}

// What the person sees was edited: put it back with their own days that are out of today's scope left exactly as they were.
export function mergeVisible(partition, visibleNew, abattoirIds) {
  const out = {};
  for (const [rid, d] of Object.entries(partition || {})) if (!inScope(d, abattoirIds)) out[rid] = d;
  return { ...out, ...visibleNew };
}

// Days saved by the earlier phone code (one flat list, no owner) go to the person who was signed in then; with nobody known they go
// under a name no one can have, so nobody is shown them (they are kept, never deleted).
export function migrateLegacy(legacyDays, owner) {
  return { [owner || UNCLAIMED]: legacyDays || {} };
}

export const identityChanged = (prevOwner, nextOwner) => (prevOwner || null) !== (nextOwner || null);

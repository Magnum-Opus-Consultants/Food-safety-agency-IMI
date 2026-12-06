// Batch A part 2, PICKLIST (Louis, 17 Nov 2026: "yes"): the FSA people of the inspector's abattoir on the phone's Raise screen.
// Pure functions, tested in tests-repo/phone-staff-picklist.test.js.
// The list comes from GET phone/fsa-people (id, display name and role ONLY) at sign-in and with the sync, and is kept on the phone FOR THE
// PERSON WHO SIGNED IN (another person on the same phone never sees it). Missing or older than STAFF_LIST_STALE_DAYS: the phone falls
// back to the typed role or name (not linked to a person) and says so. The server never refuses the raise for the person named: a person
// no longer on the list when the message arrives is stored and flagged (backend/ledger/car.py, "recipient_not_on_list").

export const STAFF_LIST_STALE_DAYS = 7;       // SAFE SETTING (assumption, to confirm): an older list is not offered
export const STAFF_LIST_REFRESH_MS = 60 * 60 * 1000;    // with signal, the phone asks again after an hour

const DAY_MS = 86400000;

// What is kept of the server's answer: per abattoir, id, name and role, nothing else. A refused or malformed answer is not kept.
export function staffCacheFrom(body, login, nowMs) {
  if (!body || typeof body !== 'object' || !body.abattoirs || typeof body.abattoirs !== 'object' || Array.isArray(body.abattoirs)) return null;
  const abattoirs = {};
  for (const [ab, rows] of Object.entries(body.abattoirs)) {
    if (!Array.isArray(rows)) return null;
    abattoirs[ab] = rows.filter((r) => r && typeof r.person_id === 'string' && typeof r.display_name === 'string')
      .map((r) => ({ person_id: r.person_id, display_name: r.display_name, role: typeof r.role === 'string' ? r.role : '' }));
  }
  return { login, person_id: typeof body.person_id === 'string' ? body.person_id : null, kept_at: nowMs, abattoirs };
}

export function staffNeedsRefresh(cache, login, nowMs) {
  return !cache || cache.login !== login || !(nowMs - cache.kept_at < STAFF_LIST_REFRESH_MS);
}

// What the Raise screen offers: state 'ok' (people to pick), 'empty' (nobody else on the list), 'missing' or 'stale' (typed name only).
export function staffChoices(cache, login, abattoirId, nowMs) {
  if (!cache || cache.login !== login || !cache.abattoirs || !Array.isArray(cache.abattoirs[abattoirId])) return { state: 'missing', people: [] };
  if (nowMs - cache.kept_at > STAFF_LIST_STALE_DAYS * DAY_MS) return { state: 'stale', people: [], kept_at: cache.kept_at };
  const people = cache.abattoirs[abattoirId].filter((p) => p.person_id !== cache.person_id);   // never the raiser himself
  return { state: people.length ? 'ok' : 'empty', people, kept_at: cache.kept_at };
}

// Picking a person links the CAR to him or her and drops the typed name (the name is not sent as free text). '' = no person.
export function pickPerson(d, personId) {
  if (personId) return { ...d, recipient_person_id: personId, recipient: '' };
  const { recipient_person_id: _gone, ...rest } = d;
  return rest;
}

export function roleWords(role) {
  return String(role || '').split(', ').map((r) => (r === 'veterinarian' ? 'vet' : r)).join(', ');
}

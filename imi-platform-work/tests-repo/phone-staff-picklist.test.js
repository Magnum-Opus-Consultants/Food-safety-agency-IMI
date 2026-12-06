// Batch A part 2, PICKLIST (Louis, 17 Nov 2026: "yes"): the phone keeps the FSA people of the inspector's abattoir, per person, for
// the Raise screen. Missing or stale: the typed name, and the screen says so. Invented names and ids only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { STAFF_LIST_STALE_DAYS, staffCacheFrom, staffChoices, staffNeedsRefresh, pickPerson } from '../frontend/lib/phone/staff.mjs';
import { raisePayload } from '../frontend/lib/phone/car.mjs';

const AB = 'aaaaaaaa-0000-4000-8000-000000000001';
const ME = 'bbbbbbbb-0000-4000-8000-000000000001';
const P2 = 'bbbbbbbb-0000-4000-8000-000000000002';
const V1 = 'bbbbbbbb-0000-4000-8000-000000000003';
const T0 = Date.parse('2027-01-04T06:00:00Z');
const body = { person_id: ME, fetched_at: '2027-01-04T06:00:00+00:00',
  abattoirs: { [AB]: [{ person_id: P2, display_name: 'Inspector Two (invented)', role: 'inspector' },
                      { person_id: V1, display_name: 'Vet One (invented)', role: 'veterinarian' },
                      { person_id: ME, display_name: 'Me (invented)', role: 'inspector' }] } };

test('the list is kept for the person who signed in, and only shown to that person', () => {
  const c = staffCacheFrom(body, 'insp1', T0);
  assert.equal(c.login, 'insp1');
  assert.equal(staffChoices(c, 'insp1', AB, T0).state, 'ok');
  assert.equal(staffChoices(c, 'insp2', AB, T0).state, 'missing');        // another person on the same phone never sees it
  assert.deepEqual(staffChoices(c, 'insp2', AB, T0).people, []);
});

test('the raiser is never offered himself', () => {
  const ch = staffChoices(staffCacheFrom(body, 'insp1', T0), 'insp1', AB, T0);
  assert.deepEqual(ch.people.map((p) => p.person_id), [P2, V1]);
});

test('a missing list or another abattoir: missing (typed name only)', () => {
  assert.equal(staffChoices(null, 'insp1', AB, T0).state, 'missing');
  assert.equal(staffChoices(staffCacheFrom(body, 'insp1', T0), 'insp1', 'other-abattoir', T0).state, 'missing');
});

test(`a list older than ${STAFF_LIST_STALE_DAYS} days is stale: typed name only`, () => {
  const c = staffCacheFrom(body, 'insp1', T0);
  const day = 86400000;
  assert.equal(staffChoices(c, 'insp1', AB, T0 + STAFF_LIST_STALE_DAYS * day).state, 'ok');
  const st = staffChoices(c, 'insp1', AB, T0 + STAFF_LIST_STALE_DAYS * day + 1);
  assert.equal(st.state, 'stale');
  assert.deepEqual(st.people, []);
});

test('an abattoir with nobody else on the list says so', () => {
  const c = staffCacheFrom({ ...body, abattoirs: { [AB]: [] } }, 'insp1', T0);
  assert.equal(staffChoices(c, 'insp1', AB, T0).state, 'empty');
});

test('the phone asks again after an hour, at once when it has nothing or the person changed', () => {
  const c = staffCacheFrom(body, 'insp1', T0);
  assert.equal(staffNeedsRefresh(c, 'insp1', T0 + 59 * 60000), false);
  assert.equal(staffNeedsRefresh(c, 'insp1', T0 + 61 * 60000), true);
  assert.equal(staffNeedsRefresh(c, 'insp2', T0), true);
  assert.equal(staffNeedsRefresh(null, 'insp1', T0), true);
});

test('a refused or malformed answer is not kept', () => {
  assert.equal(staffCacheFrom(null, 'insp1', T0), null);
  assert.equal(staffCacheFrom({ abattoirs: 'x' }, 'insp1', T0), null);
  const bad = staffCacheFrom({ ...body, abattoirs: { [AB]: [{ person_id: P2, display_name: 'X', role: 'inspector', email: 'x@y.invalid' }] } }, 'insp1', T0);
  assert.deepEqual(Object.keys(bad.abattoirs[AB][0]).sort(), ['display_name', 'person_id', 'role']);     // nothing else is kept
});

test('picking a person links the CAR (recipient_person_id) and drops the typed name; picking none keeps the typed name', () => {
  const d0 = { level: 'Minor', area: 'Other', category: 'Other', description: 'x', recipient_type: 'fsa_staff', recipient: 'Line inspector' };
  const p = raisePayload(pickPerson(d0, P2));
  assert.equal(p.recipient_person_id, P2);
  assert.equal(p.recipient, undefined);
  const q = raisePayload(pickPerson(pickPerson(d0, P2), ''));
  assert.equal(q.recipient_person_id, undefined);
  const r = raisePayload({ ...pickPerson(d0, P2), recipient_type: 'supplier' });
  assert.equal(r.recipient_person_id, undefined);                          // a person is sent only for an FSA-staff recipient
});

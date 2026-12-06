// Fix batch 8, P3-2 (Fable re-check of fix batch 7, 23 Nov 2026): the older server's copy of the set-up kept on the phone (key `setup`,
// person.login_name) still held the full login name; the change-over strips it in the same save. Written BEFORE the change.
// Invented data only; the ID number is a well-known sample number.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Outbox } from '../frontend/lib/phone/outbox.mjs';
import { applyOwnerMap, legacyOwners } from '../frontend/lib/phone/days.mjs';

const ID_NO = '8001015009087';

test('P3-2: the kept set-up copy loses the login name in the same change-over', () => {
  const setup = { person: { person_id: null, login_name: ID_NO, login_hint: '...9087', display_name: 'Thandi Nkosi (invented)' }, abattoirs: [{ abattoir_id: 'ab' }] };
  const state = { setup, daysBy: {}, outbox: new Outbox().toJSON() };
  assert.deepEqual(legacyOwners(state), [ID_NO], 'a login name in the set-up copy is found');
  const st = applyOwnerMap(state, { [ID_NO]: { key: 'h:x', label: '...9087' } });
  assert.equal('login_name' in st.setup.person, false);
  assert.equal(st.setup.person.login_hint, '...9087');
  assert.equal(st.setup.abattoirs.length, 1, 'the rest of the set-up is kept');
  assert.ok(!JSON.stringify(st.setup).includes(ID_NO));
  assert.equal(setup.person.login_name, ID_NO, 'the input is not changed');
});


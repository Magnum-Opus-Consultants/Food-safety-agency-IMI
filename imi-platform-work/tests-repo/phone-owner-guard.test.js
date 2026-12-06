// Fix batch 8, P2-A (Fable re-check of fix batch 7, 23 Nov 2026): a sign-in kept on the phone with NO owner key (what the OLDER phone page
// stores when it signs in against a server that no longer sends login_name) must count as NOT signed in, and nothing may be sent or added
// while the owner is empty. Before, "no owner" meant "everything on this phone is mine": the previous inspector's unsent work went out
// under the new person. Written BEFORE the change (failed on 57b1500). Invented data only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import { Outbox } from '../frontend/lib/phone/outbox.mjs';
import { sendableBatch, withMessage } from '../frontend/lib/phone/commit.mjs';
import { ownerOf, signedIn } from '../frontend/lib/phone/days.mjs';

const ref = (v) => ({ current: v });
const m = () => ({ message_id: webcrypto.randomUUID(), type: 'entry.set', record_id: 'R1', entered_at: '2027-01-04T05:00:00Z', payload: {} });

test('a kept sign-in with no owner key is not a sign-in', () => {
  const olderPage = { token: 't', device_id: 'd', person: { display_name: 'Inspector C (invented)' } };    // login_name: undefined, dropped
  assert.equal(ownerOf(olderPage), null);
  assert.equal(signedIn(olderPage), false);
  assert.equal(signedIn({ token: 't', person: { person_id: 'id-1' } }), true);
  assert.equal(signedIn({ person: { person_id: 'id-1' } }), false, 'no pass: not signed in');
  assert.equal(signedIn({ token: 't', person: { owner: 'h:abc' } }), true);
  assert.equal(signedIn(null), false);
});

test('with no owner nothing is sendable: not an earlier person\'s work, not work kept with no owner', () => {
  const ob = new Outbox();
  ob.add(m(), 'p:aaaa');             // the earlier inspector's unsent message
  ob.add(m());                       // a message with no owner at all
  const ctx = { obRef: ref(ob), saveRef: ref(null) };
  assert.deepEqual(sendableBatch(ctx, null), []);
  assert.deepEqual(sendableBatch(ctx, undefined), []);
  assert.deepEqual(sendableBatch(ctx, ''), []);
  assert.equal(sendableBatch(ctx, 'p:aaaa').length, 2, 'his own sign-in still sends his work (and the ownerless one, as before)');
});

test('with no owner no message is added', () => {
  const ob = new Outbox();
  const r = withMessage(ob, m(), null);
  assert.equal(r.item, null);
  assert.equal(r.o.items.length, 0);
  assert.equal(withMessage(ob, m(), 'p:aaaa').o.items.length, 1);
});

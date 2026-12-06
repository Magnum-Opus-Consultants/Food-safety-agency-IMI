// Fix batch 8, P3-4 (Fable re-check of fix batch 7, 23 Nov 2026): a claim save that failed was not checked. It must leave the old data
// untouched, show the red save line, and be tried again on the next opening (the claim is kept in the sign-in as a fingerprint until it
// is saved). Written BEFORE the change. Invented data only; the ID number is a well-known sample number.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash, webcrypto } from 'node:crypto';
import { Outbox, nextBatch } from '../frontend/lib/phone/outbox.mjs';
import { commitChange } from '../frontend/lib/phone/commit.mjs';
import { applyOwnerMap, claimMap, legacyKey } from '../frontend/lib/phone/days.mjs';

const ID_NO = '8001015009087';
const sha = async (s) => createHash('sha256').update(s).digest('hex');
const ref = (v) => ({ current: v });
const m = (owner) => ({ message_id: webcrypto.randomUUID(), type: 'entry.set', record_id: 'R1', entered_at: '2027-01-04T05:00:00Z', payload: {}, owner });

test('P3-4: the claim map comes from the fingerprint kept in the sign-in (so a failed claim can be tried again later)', async () => {
  const hk = await legacyKey('salt-1', ID_NO, sha);
  const auth = { token: 't', person: { person_id: 'A', display_name: 'Thandi Nkosi (invented)' }, claim: hk };
  assert.deepEqual(claimMap(auth), { [hk]: { key: 'p:A', label: 'Thandi Nkosi (invented)' } });
  assert.deepEqual(Object.keys(claimMap(auth, 'typed-raw')).sort(), [hk, 'typed-raw'].sort());
  assert.deepEqual(claimMap({ token: 't', person: { person_id: 'A' } }), {}, 'nothing to claim');
  assert.deepEqual(claimMap({ token: 't', person: {} }, 'x'), {}, 'no owner: nothing is claimed');
});

test('P3-4: a claim whose save fails leaves the old data, shows the red line, and keeps the claim for next time', async () => {
  const ob = new Outbox(); ob.items.push(m('h:old'));
  const daysBy = { 'h:old': { R1: { rid: 'R1' } } };
  const errors = [];
  let fail = true; const writes = [];
  const ctx = { obRef: ref(ob), daysRef: ref({}), allDaysRef: ref(daysBy), ownerRef: ref('p:A'), abIdsRef: ref([]),
                putMany: async (w) => { if (fail) throw new Error('the save was aborted'); writes.push(w); },
                setOb: () => {}, setDays: () => {}, setSaveError: (v) => errors.push(v) };
  const auth = { token: 't', person: { person_id: 'A', display_name: 'T' }, claim: 'h:old' };
  const change = () => {
    const st = applyOwnerMap({ daysBy: ctx.allDaysRef.current, outbox: ctx.obRef.current.toJSON() }, claimMap(auth));
    const { claim, ...done } = auth;
    return { outbox: Outbox.fromJSON(st.outbox), allDays: st.daysBy, extra: { auth: done } };
  };
  assert.equal(await commitChange(ctx, change), false);
  assert.equal(ctx.allDaysRef.current, daysBy, 'the old days are untouched in memory');
  assert.equal(ctx.obRef.current.items[0].owner, 'h:old', 'the old outbox is untouched in memory');
  assert.deepEqual(errors, [true], 'the red save line is shown');
  fail = false;
  assert.equal(await commitChange(ctx, change), true, 'tried again (next opening): saved');
  assert.equal(writes.length, 1);
  assert.equal('claim' in writes[0].auth, false, 'the claim leaves the sign-in only with the claimed data, in the same save');
  assert.ok(writes[0].daysBy['p:A'] && !writes[0].daysBy['h:old']);
  assert.equal(nextBatch(Outbox.fromJSON(writes[0].outbox), undefined, 'p:A').length, 1);
});

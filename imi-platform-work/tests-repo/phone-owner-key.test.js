// Fix batch 7, P2-1 (Fable read-only review, 23 Nov 2026): on a shared phone a colleague's full login name (an ID number) was shown in
// the red "waiting from another sign-in" line and kept in clear in the phone's store (outbox owner, day partitions, sign-in, staff list).
// The phone now keys its work on the person's id ('p:<person_id>'); a login name kept by the older phone code is turned into a salted
// fingerprint ('h:...') when the page opens, and claimed back by that person when he signs in again. Nothing unsent is lost.
// Invented data only: the ID number is a well-known sample number. Written BEFORE the change (failed on 5f4b548: no such functions).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash, webcrypto } from 'node:crypto';
import { Outbox, nextBatch, statusLines, wire } from '../frontend/lib/phone/outbox.mjs';
import { applyOwnerMap, legacyKey, legacyOwners, maskLogin, normaliseLogin, ownerLabel, ownerOf, partitionFor } from '../frontend/lib/phone/days.mjs';

const ID_NO = '8001015009087';            // invented (sample number)
const A = 'aaaaaaaa-0000-4000-8000-00000000000a';
const C = 'cccccccc-0000-4000-8000-00000000000c';
const sha = async (s) => createHash('sha256').update(s).digest('hex');
const m = (rid) => ({ message_id: webcrypto.randomUUID(), type: 'entry.set', record_id: rid, entered_at: '2027-01-04T05:00:00Z', payload: {} });
// no run of 6 or more digits once the message ids (uuids) and the fingerprints (hex, which can hold digit runs by chance) are taken out
const noId = (x) => { const t = JSON.stringify(x); return !t.includes(ID_NO) && !/\d{6,}/.test(t.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, '').replace(/h:[0-9a-f]{32}/g, '')); };

test('the owner is the person id, never the login name; the label is the display name or the hint', () => {
  const auth = { token: 't', person: { person_id: A, display_name: 'Thandi Nkosi (invented)', login_hint: '...9087' } };
  assert.equal(ownerOf(auth), 'p:' + A);
  assert.equal(ownerLabel(auth), 'Thandi Nkosi (invented)');
  assert.equal(ownerLabel({ person: { person_id: A, login_hint: '...9087' } }), '...9087');
  assert.equal(ownerOf(null), null);
  // an older sign-in kept on the phone (login name, no person id): still the same owner as its own unsent work until it is migrated
  assert.equal(ownerOf({ person: { login_name: 'insp1' } }), 'insp1');
  assert.equal(ownerOf({ person: { owner: 'h:abc' } }), 'h:abc');
});

test('the "waiting from another sign-in" line shows the other person\'s name, never his login name or ID number', () => {
  const ob = new Outbox();
  ob.add(m('R1'), 'p:' + A, 'Thandi Nkosi (invented)');
  ob.add(m('R1'), 'p:' + A, 'Thandi Nkosi (invented)');
  const mine = ob.add(m('R2'), 'p:' + C, 'Inspector C (invented)');
  const lines = statusLines(ob, 'p:' + C);
  assert.equal(lines.waiting, '1 waiting to send.');
  assert.match(lines.others, /^2 waiting from another sign-in \(Thandi Nkosi \(invented\)\): NOT sent/);
  assert.ok(!lines.others.includes(A), 'not the person id either');
  assert.deepEqual(nextBatch(ob, undefined, 'p:' + C).map((x) => x.message_id), [mine.message_id]);
  const w = wire(mine);
  assert.equal('owner' in w || 'ownerLabel' in w, false, 'the owner and its label are the phone\'s own notes, never sent');
});

test('an ID number kept as an owner by the older phone code is shown only as its last 4 digits', () => {
  const ob = new Outbox();
  ob.add(m('R1'), ID_NO);                  // older phone code: owner = login name, no label
  const lines = statusLines(ob, 'p:' + C);
  assert.ok(lines.others.includes('...9087'));
  assert.ok(noId(lines.others), 'no run of the ID number in the line');
  assert.equal(maskLogin(ID_NO), '...9087');
  assert.equal(maskLogin('8001 0150 0908 7'), '...9087');
  assert.equal(maskLogin('insp1'), 'insp1');
});

test('what the person types is normalised as the server does: spaces and dashes in an all-digit name go', () => {
  assert.equal(normaliseLogin(' 8001 0150-0908 7 '), ID_NO);
  assert.equal(normaliseLogin(' Insp1 '), 'insp1');
  assert.equal(normaliseLogin('j-dube'), 'j-dube');          // not all digits: the dash stays
});

function olderPhone() {
  // what the phone code before this fix kept: the login name in the sign-in, as the outbox owner (also inside a refused message
  // and a held one), as the day partition key and as the staff list's owner
  const ob = new Outbox();
  const u1 = ob.add(m('R1'), ID_NO);
  const u2 = ob.add(m('R1'), 'insp3');
  ob.needs.push({ message: { ...m('R1'), owner: ID_NO }, reason_code: 'malformed', sentence: 'x' });
  ob.held.push({ message: { ...m('R1'), owner: ID_NO }, received_at: '2027-01-04T07:00:00Z' });
  return {
    state: {
      auth: { token: 'tok', device_id: 'dev', person: { display_name: 'Thandi Nkosi (invented)', login_name: ID_NO } },
      daysBy: { [ID_NO]: { R1: { rid: 'R1', abattoir_id: 'ab' } }, insp3: { R3: { rid: 'R3', abattoir_id: 'ab' } }, '(unclaimed)': { R9: {} } },
      outbox: ob.toJSON(),
      staffList: { login: ID_NO, person_id: null, kept_at: 1, abattoirs: {} },
    },
    u1, u2,
  };
}

async function migrate(state, salt) {
  const map = {};
  for (const l of legacyOwners(state)) map[l] = { key: await legacyKey(salt, l, sha), label: maskLogin(l) };
  return applyOwnerMap(state, map);
}

test('opening the page on a phone with the older code\'s data: no login name is left, and nothing unsent is lost', async () => {
  const { state, u1, u2 } = olderPhone();
  assert.deepEqual(legacyOwners(state).sort(), [ID_NO, 'insp3'].sort());
  const st = await migrate(state, 'salt-1');
  assert.ok(noId(st), 'no run of the ID number anywhere in what is kept');
  const owners = [...st.outbox.items.map((x) => x.owner), ...st.outbox.needs.map((n) => n.message.owner), ...st.outbox.held.map((n) => n.message.owner)];
  assert.ok(!Object.keys(st.daysBy).includes('insp3') && !owners.includes('insp3') && owners.every((o) => /^h:[0-9a-f]{32}$/.test(o)),
            'no login name kept as a key or an owner (an ordinary login name may stay only as the label shown)');
  assert.equal(st.outbox.items.length, 2, 'both unsent messages are still there');
  assert.equal(st.outbox.needs.length, 1);
  assert.equal(st.outbox.held.length, 1);
  assert.equal(Object.keys(st.daysBy).length, 3, 'every partition kept (the unclaimed one untouched)');
  assert.ok(st.daysBy['(unclaimed)']);
  // the person still signed in on the phone keeps working: his owner is the fingerprint, and his work goes out with his sign-in
  const me = ownerOf(st.auth);
  assert.match(me, /^h:[0-9a-f]{32}$/);
  assert.equal(st.auth.person.login_hint, '...9087');
  assert.equal(st.auth.token, 'tok');
  const ob = Outbox.fromJSON(st.outbox);
  assert.deepEqual(nextBatch(ob, undefined, me).map((x) => x.message_id), [u1.message_id]);
  assert.equal(Object.keys(partitionFor(st.daysBy, me))[0], 'R1');
  assert.equal(st.staffList.login, me);
  // the other person's work is labelled without his login name
  assert.match(statusLines(ob, me).others, /1 waiting from another sign-in \(insp3\)/);
  assert.equal(nextBatch(ob, undefined, me).some((x) => x.message_id === u2.message_id), false);
  assert.deepEqual(legacyOwners(st), [], 'a second opening has nothing left to change');
});

test('the person signs in again: his fingerprinted work is claimed under his person id, the other person\'s stays apart', async () => {
  const { state, u1 } = olderPhone();
  const st = await migrate(state, 'salt-1');
  const typed = '8001 0150 0908 7';                         // typed with spaces this time: the same person
  const hk = await legacyKey('salt-1', normaliseLogin(typed), sha);
  const claimed = applyOwnerMap({ daysBy: st.daysBy, outbox: st.outbox }, { [hk]: { key: 'p:' + A, label: 'Thandi Nkosi (invented)' } });
  const ob = Outbox.fromJSON(claimed.outbox);
  assert.deepEqual(nextBatch(ob, undefined, 'p:' + A).map((x) => x.message_id), [u1.message_id]);
  assert.equal(Object.keys(partitionFor(claimed.daysBy, 'p:' + A))[0], 'R1');
  assert.equal(claimed.daysBy[hk], undefined);
  assert.equal(Object.keys(claimed.daysBy).length, 3);
  // a wrong name (another person's typing) claims nothing
  const other = await legacyKey('salt-1', normaliseLogin('insp9'), sha);
  const none = applyOwnerMap({ daysBy: st.daysBy, outbox: st.outbox }, { [other]: { key: 'p:' + C, label: 'x' } });
  assert.equal(none.changed, false);
  assert.deepEqual(nextBatch(Outbox.fromJSON(none.outbox), undefined, 'p:' + C), []);
});

test('a claim merges into the days the person already has under his person id (nothing overwritten)', () => {
  const daysBy = { 'h:x': { R1: { rid: 'R1' } }, ['p:' + A]: { R2: { rid: 'R2' } } };
  const r = applyOwnerMap({ daysBy, outbox: new Outbox().toJSON() }, { 'h:x': { key: 'p:' + A, label: 'T' } });
  assert.deepEqual(Object.keys(r.daysBy['p:' + A]).sort(), ['R1', 'R2']);
  assert.equal(daysBy['h:x'].R1.rid, 'R1', 'the input is not changed');
});

test('the fingerprint depends on the phone\'s own salt and is not the bare hash of the ID number', async () => {
  const k1 = await legacyKey('salt-1', ID_NO, sha);
  const k2 = await legacyKey('salt-2', ID_NO, sha);
  assert.notEqual(k1, k2);
  assert.ok(!k1.includes((await sha(ID_NO)).slice(0, 32)));
  assert.equal(await legacyKey('salt-1', ID_NO.toUpperCase(), sha), k1);
});

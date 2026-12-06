// Codex round 1, finding 4 (13 Nov 2026): the phone builds the decision, the instruction, the holds and the resolution state it shows
// from the SERVER's latest picture, with its own not-yet-answered actions on top. Before, it used only its own local lists, so after
// another inspector recorded NOT (and a Critical) the phone went on showing "Done: Slaughter MAY commence" and Production open.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { deriveMorning } from '../frontend/lib/phone/view.mjs';

const may = (id, extra = {}) => ({ verdict: 'may', reasons: '', fh: 'F1', at: '2026-11-13T07:00:00+02:00', message_id: id, resolution: null, ...extra });
const serverNot = { decision_id: 'D2', decision_seq: 2, verdict: 'not', reasons: 'Sterilizer below 82', decided_at: '2026-11-13T07:05:00+02:00', message_id: 'mB', facts_hash: 'F1', resolution: null };
const hold = { hold_id: 'H1', nc_message_id: 'ncB', car_number: '261113-SF-001', area: 'Slaughter floor', description: 'Sterilizer 2 cold', opened_at: '2026-11-13T07:04:00+02:00' };
const snap = (over = {}) => ({ decision: null, open_holds: [], accepted_message_ids: [], last_chain_seq: 20, ...over });

test('the Codex case: A recorded MAY, B then recorded NOT and raised a Critical: after a refresh A shows NOT, the lock and the hold', () => {
  const day = { decisions: [may('mA')], ncs: [], server: snap({ decision: serverNot, open_holds: [hold], accepted_message_ids: ['mA', 'mB', 'ncB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.verdict, 'not');
  assert.equal(v.latest.fromServer, true);
  assert.equal(v.prodLocked, true);
  assert.equal(v.needsRes, true);
  assert.equal(v.holds.length, 1);
  assert.equal(v.holds[0].message_id, 'ncB', 'the hold carries the identifier that releases it');
  assert.equal(v.holds[0].hold_id, 'H1');
  assert.equal(v.holds[0].description, 'Sterilizer 2 cold');
});

test('a phone that just joined the day (no local actions) takes the server\'s decision and holds', () => {
  const day = { decisions: [], ncs: [], server: snap({ decision: serverNot, open_holds: [hold], accepted_message_ids: ['mB', 'ncB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.verdict, 'not');
  assert.equal(v.latest.reasons, 'Sterilizer below 82');
  assert.equal(v.holds.length, 1);
});

// Changed by Codex round 2, finding A: before, ANY waiting MAY was shown on top of the server's NOT (that was the defect). It is shown on
// top only when it was typed against that very NOT (its `over` note), after the NOT's resolution.
test('a decision made on this phone and not yet in the server\'s picture is shown on top of it (a MAY only over the stop it was made against)', () => {
  const resolved = { ...serverNot, resolution: { text: 'Refilled', resolved_by: 'A', resolved_at: '2026-11-13T07:12:00+02:00' } };
  const day = { decisions: [may('mNew', { over: 'mB' })], ncs: [], server: snap({ decision: resolved, accepted_message_ids: ['mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.message_id, 'mNew');
  assert.equal(v.latest.verdict, 'may');
});

test('an answered decision that the server\'s picture does not carry yet is still shown (no flicker between the answer and the next refresh)', () => {
  const day = { decisions: [may('mA')], ncs: [], server: snap({ decision: null, accepted_message_ids: [] }) };
  assert.equal(deriveMorning(day, 'F1').latest.message_id, 'mA');
});

test('once the server\'s picture carries it, the server\'s own copy is what is shown', () => {
  const sd = { ...serverNot, verdict: 'may', reasons: '', message_id: 'mA' };
  const day = { decisions: [may('mA')], ncs: [], server: snap({ decision: sd, accepted_message_ids: ['mA'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.fromServer, true);
  assert.equal(v.latest.verdict, 'may');
});

test('a decision the server refused is never shown', () => {
  const day = { decisions: [may('mX', { refused: 'needs_resolution' })], ncs: [], server: snap() };
  assert.equal(deriveMorning(day, 'F1').latest, null);
});

test('a resolution typed on this phone for the SERVER\'s NOT shows as pending, so the phone can go on to record MAY', () => {
  const mirror = { verdict: 'not', reasons: 'x', fh: 'F1', at: serverNot.decided_at, message_id: 'mB', mirror: true,
                   resolution: { text: 'Refilled', at: '2026-11-13T07:10:00+02:00', message_id: 'rLocal' } };
  const day = { decisions: [mirror], ncs: [], server: snap({ decision: serverNot, accepted_message_ids: ['mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.resolution.text, 'Refilled');
  assert.equal(v.needsRes, false);
  assert.equal(v.prodLocked, true, 'resolved is not enough: a new MAY is needed');
});

test('the server\'s own resolution is shown when it has one', () => {
  const sd = { ...serverNot, resolution: { text: 'Refilled by B', resolved_by: 'B', resolved_at: '2026-11-13T07:12:00+02:00' } };
  const v = deriveMorning({ decisions: [], ncs: [], server: snap({ decision: sd, accepted_message_ids: ['mB'] }) }, 'F1');
  assert.equal(v.needsRes, false);
  assert.equal(v.latest.resolution.text, 'Refilled by B');
});

test('a release typed on this phone for the SERVER\'s hold takes it off the list at once', () => {
  const mirror = { message_id: 'ncB', level: 'Critical', area: 'Slaughter floor', description: 'Sterilizer 2 cold', mirror: true,
                   released: { reason: 'Replaced', at: '2026-11-13T07:11:00+02:00', message_id: 'relLocal' } };
  const day = { decisions: [], ncs: [mirror], server: snap({ open_holds: [hold], accepted_message_ids: ['ncB'] }) };
  assert.equal(deriveMorning(day, 'F1').holds.length, 0);
});

test('a Critical raised on this phone and not yet in the server\'s picture is a hold; one that is in it is shown once, from the server', () => {
  const nc = { message_id: 'ncA', level: 'Critical', area: 'Stunning', description: 'Stunner down', released: null };
  const pending = deriveMorning({ decisions: [], ncs: [nc], server: snap() }, 'F1');
  assert.equal(pending.holds.length, 1);
  const inPicture = deriveMorning({ decisions: [], ncs: [nc], server: snap({ open_holds: [{ ...hold, nc_message_id: 'ncA' }], accepted_message_ids: ['ncA'] }) }, 'F1');
  assert.equal(inPicture.holds.length, 1);
  assert.equal(inPicture.holds[0].fromServer, true);
});

test('with no server picture yet (no signal since the day was opened) the phone\'s own record is what it shows, as before', () => {
  const day = { decisions: [may('mA', { verdict: 'not', reasons: 'x' })], ncs: [{ message_id: 'n1', level: 'Critical', released: null }], server: null };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.verdict, 'not');
  assert.equal(v.holds.length, 1);
  assert.equal(v.prodLocked, true);
});

test('a decision is out of date when its facts fingerprint is not the phone\'s own (server decisions carry theirs)', () => {
  const day = { decisions: [], ncs: [], server: snap({ decision: serverNot, accepted_message_ids: ['mB'] }) };
  assert.equal(deriveMorning(day, 'F1').stale, false);
  assert.equal(deriveMorning(day, 'F2').stale, true);
  assert.equal(deriveMorning(day, null).stale, false);
});

test('earlier decisions are listed before the latest one', () => {
  const day = { decisions: [may('m1', { at: '2026-11-13T06:00:00+02:00' })], ncs: [], server: snap({ decision: serverNot, accepted_message_ids: ['m1', 'mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.deepEqual(v.decisions.map((d) => d.verdict), ['may', 'not']);
});

// ---------- Codex round 2, finding A (14 Nov 2026): a pending MAY must never hide a freshly received server NOT ----------
test('Codex r2 A: A queues MAY offline, B records NOT, A\'s POST fails, the state GET returns B\'s NOT: the NOT is shown and Production is locked', () => {
  // A saw no decision when it typed MAY (over: null); the MAY never reached the server, so it is not in accepted_message_ids.
  const day = { decisions: [may('mA', { over: null })], ncs: [], server: snap({ decision: serverNot, accepted_message_ids: ['mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.verdict, 'not', 'the server\'s stop is what the phone shows');
  assert.equal(v.latest.message_id, 'mB');
  assert.equal(v.prodLocked, true);
  assert.equal(v.needsRes, true);
  assert.equal(v.waiting.length, 1, 'the MAY is still there, shown as waiting, not as done');
  assert.equal(v.waiting[0].message_id, 'mA');
  assert.ok(!v.decisions.some((d) => d.message_id === 'mA'), 'the waiting MAY is not listed as a recorded decision');
});

test('Codex r2 A: a pending MAY from an older phone (no "over" note) never hides the server\'s NOT', () => {
  const day = { decisions: [may('mOld')], ncs: [], server: snap({ decision: serverNot, accepted_message_ids: ['mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.message_id, 'mB');
  assert.equal(v.prodLocked, true);
});

test('Codex r2 A: a pending MAY made against an OLDER stop does not hide a NEWER server NOT', () => {
  const day = { decisions: [may('mA', { over: 'mOlderNot' })], ncs: [], server: snap({ decision: serverNot, accepted_message_ids: ['mB'] }) };
  assert.equal(deriveMorning(day, 'F1').latest.message_id, 'mB');
});

test('Codex r2 A: a pending MAY made against THIS server NOT (after its resolution) is shown on top, as before', () => {
  const sd = { ...serverNot, resolution: { text: 'Refilled', resolved_by: 'A', resolved_at: '2026-11-13T07:12:00+02:00' } };
  const day = { decisions: [may('mA', { over: 'mB' })], ncs: [], server: snap({ decision: sd, accepted_message_ids: ['mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.message_id, 'mA');
  assert.equal(v.prodLocked, false);
  assert.equal(v.waiting.length, 0);
});

test('Codex r2 A: a pending NOT is always shown on top of a server MAY (a stop goes first)', () => {
  const sd = { ...serverNot, verdict: 'may', reasons: '', message_id: 'mB' };
  const day = { decisions: [may('mA', { verdict: 'not', reasons: 'Floor dirty' })], ncs: [], server: snap({ decision: sd, accepted_message_ids: ['mB'] }) };
  const v = deriveMorning(day, 'F1');
  assert.equal(v.latest.message_id, 'mA');
  assert.equal(v.prodLocked, true);
});

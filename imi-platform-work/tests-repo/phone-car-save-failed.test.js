// Codex round 3 (19 Nov 2026), P1-2: when the phone's own store cannot save (enqueue() returns null: the outbox and the local change
// were rolled back), a CAR form must NOT close and must keep everything typed. These are the pure parts; the browser walk
// tests-browser/test_fix6_car_save_failed.py makes the store fail on a real phone page.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { carActions, saveThenClose } from '../frontend/lib/phone/car.mjs';

const fakeEnqueue = (result) => {
  const calls = [];
  const fn = async (type, payload, rid) => { calls.push({ type, payload, rid }); return result; };
  return { fn, calls };
};

test('every new CAR action returns what enqueue() returned: null when the phone could not save', async () => {
  const { fn, calls } = fakeEnqueue(null);
  const a = carActions(fn, 'day-1');
  assert.equal(await a.replyCar({ nc_id: 'n1', root_cause: 'Drain blocked (invented)', corrected_on: undefined }, 'r-car'), null);
  assert.equal(await a.checkCar({ nc_id: 'n1', effective: true }, null), null);
  assert.equal(await a.carStep('nc.receipt', { nc_id: 'n1', signed_on_paper: true }, 'r-car'), null);
  assert.equal(await a.carStep('nc.due_change', { nc_id: 'n1', due_on: '2027-01-11', reason: 'x' }), null);
  assert.equal(await a.issueCar({ record_id: 'r-old', nc_id: 'n1', signature_png: 'sig' }), null);
  assert.deepEqual(calls.map((c) => [c.type, c.rid]), [['nc.reply', 'r-car'], ['nc.check', 'day-1'], ['nc.receipt', 'r-car'], ['nc.due_change', 'day-1'], ['nc.issue', 'r-old']]);
  assert.equal('corrected_on' in calls[0].payload, false);          // nothing undefined is sent (as before)
  assert.equal('record_id' in calls[4].payload, false);             // the issue's record id is where it is sent, not in the payload
});

test('every new CAR action returns the saved message when the phone saved it', async () => {
  const msg = { message_id: 'm1' };
  const a = carActions(fakeEnqueue(msg).fn, 'day-1');
  for (const r of [await a.replyCar({}, 'r'), await a.checkCar({}, 'r'), await a.carStep('nc.receipt', {}, 'r'), await a.issueCar({ record_id: 'r' })]) assert.equal(r, msg);
});

test('a form closes only after a confirmed save; on failure it stays open, the busy state is cleared and it may be tried again', async () => {
  const busy = [];
  let closed = 0;
  const r1 = await saveThenClose(async () => null, () => { closed += 1; }, (b) => busy.push(b));
  assert.equal(r1, null);
  assert.equal(closed, 0, 'the form must not close when the save failed');
  assert.deepEqual(busy, [true, false]);
  const r2 = await saveThenClose(async () => ({ message_id: 'm2' }), () => { closed += 1; }, (b) => busy.push(b));
  assert.deepEqual(r2, { message_id: 'm2' });
  assert.equal(closed, 1);
  assert.deepEqual(busy, [true, false, true]);                    // on success the form closes; it is never "un-busied" first
});

test('a save that throws counts as a failed save: the form stays open and is not left busy', async () => {
  const busy = [];
  let closed = 0;
  const r = await saveThenClose(async () => { throw new Error('store broke'); }, () => { closed += 1; }, (b) => busy.push(b));
  assert.equal(r, null);
  assert.equal(closed, 0);
  assert.deepEqual(busy, [true, false]);
});

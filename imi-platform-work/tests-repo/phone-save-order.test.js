// Fable review of fix-codex-r2, P2-1 and P2-2 (14 Nov 2026): the timing of the phone's saves.
// P2-1: a sync running in a loop took its next batch from the outbox in MEMORY, which already held a message whose save on the phone was
//       still on its way. When that save then failed, the phone put the old answer back, but the server had the new one.
// P2-2: two saves at the same moment. The second was built on top of the first one's unsaved state, so (a) if only the first failed, the
//       second still wrote the first one's message and answer (and the red line was cleared again); (b) if both failed, the first one's
//       change stayed in memory (shown, and waiting to be sent) with nothing of it on the phone's disk.
// The fix (lib/phone/commit.mjs): saves run ONE AFTER THE OTHER, each change is built only when its turn comes (from the state the store
// has confirmed), and the sync sends only from the outbox the store has CONFIRMED (sendableBatch).
// This test drives the page's real save with a store whose writes are answered by hand (ok / fail), in the order the test chooses.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Outbox } from '../frontend/lib/phone/outbox.mjs';
import { commitChange, withMessage, sendableBatch } from '../frontend/lib/phone/commit.mjs';

const ref = (v) => ({ current: v });
const msg = (id, key, answer) => ({ message_id: id, type: 'entry.set', record_id: 'r1', form_version_id: 'f1', entered_at: '2026-11-14T07:00:00+02:00',
                                     base_chain_seq: 3, payload: { item_key: key, slot: 1, answer } });
const day0 = { r1: { rid: 'r1', abattoir_id: 'ab1', values: { 'pre.floor#1': { answer: 'yes' } }, decisions: [], ncs: [] } };
const tick = () => new Promise((r) => setTimeout(r, 0));

// A store whose writes wait until the test says ok() or fail() (in order of arrival).
function page() {
  const pending = [];
  const writes = [];
  const errors = [];
  const ctx = {
    obRef: ref(new Outbox()), daysRef: ref(day0), allDaysRef: ref({ alice: day0 }), ownerRef: ref('alice'), abIdsRef: ref(['ab1']), saveRef: ref(null),
    putMany: (w) => new Promise((resolve, reject) => pending.push({ w: JSON.parse(JSON.stringify(w)), resolve, reject })),
    setOb: () => {}, setDays: () => {}, setSaveError: (v) => errors.push(v),
  };
  const answer = async (ok) => {
    for (let i = 0; i < 20 && !pending.length; i += 1) await tick();         // wait until the next write has reached the store
    const p = pending.shift();
    assert.ok(p, 'a write reached the store');
    if (ok) { writes.push(p.w); p.resolve(); } else p.reject(new Error('the save was aborted'));
    await tick();
  };
  // the page's enqueue: the message and its local change are built when the save's turn comes, then saved together
  const enqueue = (m, key, answerValue) => commitChange(ctx, () => {
    const { o } = withMessage(ctx.obRef.current, m, 'alice');
    const days = { ...ctx.daysRef.current, r1: { ...ctx.daysRef.current.r1, values: { ...ctx.daysRef.current.r1.values, [key]: { answer: answerValue } } } };
    return { outbox: o, days };
  });
  return { ctx, writes, errors, enqueue, ok: () => answer(true), fail: () => answer(false), pending };
}

const ids = (batch) => batch.map((x) => x.message_id);

test('Fable P2-1: while the save of floor = No is on its way, the sync does not send it', async () => {
  const p = page();
  const saving = p.enqueue(msg('floor-no', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  await tick();
  assert.equal(p.ctx.obRef.current.items.length, 1, 'the screen already follows the tap');
  assert.deepEqual(ids(sendableBatch(p.ctx, 'alice')), [], 'the sync takes nothing that is not saved on the phone yet');
  await p.fail();
  assert.equal(await saving, false);
  assert.deepEqual(ids(sendableBatch(p.ctx, 'alice')), [], 'the failed answer is never sent');
  assert.deepEqual(p.ctx.daysRef.current.r1.values['pre.floor#1'], { answer: 'yes' }, 'the prior answer is shown');
});

test('Fable P2-1: once the save is confirmed, the sync sends it', async () => {
  const p = page();
  const saving = p.enqueue(msg('floor-no', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  await p.ok();
  assert.equal(await saving, true);
  assert.deepEqual(ids(sendableBatch(p.ctx, 'alice')), ['floor-no']);
});

test('Fable P2-2: two saves at the same moment, only the FIRST fails: nothing of the first is saved or sent, the second is', async () => {
  const p = page();
  const a = p.enqueue(msg('floor-no', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  const b = p.enqueue(msg('soap-yes', 'pre.soap', 'yes'), 'pre.soap#1', 'yes');
  await p.fail();
  await p.ok();
  assert.equal(await a, false, 'the first save says it failed');
  assert.equal(await b, true);
  assert.equal(p.writes.length, 1);
  assert.deepEqual(p.writes[0].outbox.items.map((x) => x.message_id), ['soap-yes'], 'the saved outbox holds only the second message');
  assert.deepEqual(p.writes[0].daysBy.alice.r1.values['pre.floor#1'], { answer: 'yes' }, 'the saved day holds the prior floor answer');
  assert.deepEqual(p.ctx.daysRef.current.r1.values['pre.floor#1'], { answer: 'yes' }, 'the screen holds the prior floor answer');
  assert.deepEqual(ids(sendableBatch(p.ctx, 'alice')), ['soap-yes'], 'the sync sends only the second');
  assert.equal(p.errors.at(-1), true, 'the red line about the failed save is NOT cleared by the second, later save');
});

test('Fable P2-2: two saves at the same moment, BOTH fail: nothing of either stays in memory, nothing is sent', async () => {
  const p = page();
  const a = p.enqueue(msg('floor-no', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  const b = p.enqueue(msg('soap-yes', 'pre.soap', 'yes'), 'pre.soap#1', 'yes');
  await p.fail();
  await p.fail();
  assert.equal(await a, false);
  assert.equal(await b, false);
  assert.equal(p.ctx.obRef.current.items.length, 0, 'no message is left in memory');
  assert.deepEqual(p.ctx.daysRef.current.r1.values, { 'pre.floor#1': { answer: 'yes' } }, 'the screen shows only what is saved');
  assert.deepEqual(ids(sendableBatch(p.ctx, 'alice')), []);
  assert.equal(p.errors.at(-1), true);
});

test('Fable P2-2: the second save is built only after the first has settled (one save at a time)', async () => {
  const p = page();
  p.enqueue(msg('floor-no', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  p.enqueue(msg('soap-yes', 'pre.soap', 'yes'), 'pre.soap#1', 'yes');
  for (let i = 0; i < 5; i += 1) await tick();
  assert.equal(p.pending.length, 1, 'only one write is on its way to the store');
  await p.ok();
  await p.ok();
  assert.deepEqual(p.writes[1].outbox.items.map((x) => x.message_id), ['floor-no', 'soap-yes']);
});

test('a good save with no failure before it clears the red line', async () => {
  const p = page();
  const a = p.enqueue(msg('floor-no', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  await p.ok();
  await a;
  assert.equal(p.errors.at(-1), false, 'a good save with no failure before it clears the line');
});

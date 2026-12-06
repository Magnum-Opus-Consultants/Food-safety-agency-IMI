// Codex round 2, finding C (14 Nov 2026): a failed local save must leave NOTHING of that change in the outbox.
// Before: Outbox.fromJSON() shared the original items array, and add() mutated it, so the "restored" outbox still held the failed
// message: it went out on the next sync, and the next successful save persisted it with the next answer.
// This runs the page's REAL save (lib/phone/commit.mjs, used by app/phone/page.js) and the page's real way of adding a message
// (withMessage), with a store that refuses the first write.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Outbox, nextBatch, applyResults } from '../frontend/lib/phone/outbox.mjs';
import { commitChange, withMessage } from '../frontend/lib/phone/commit.mjs';

const ref = (v) => ({ current: v });
const msg = (id, key, answer) => ({ message_id: id, type: 'entry.set', record_id: 'r1', form_version_id: 'f1', entered_at: '2026-11-14T07:00:00+02:00',
                                     base_chain_seq: 3, payload: { item_key: key, slot: 1, answer } });
const day0 = { r1: { rid: 'r1', abattoir_id: 'ab1', values: { 'pre.floor#1': { answer: 'yes' } }, decisions: [], ncs: [] } };

function page({ failFirst }) {
  const writes = [];
  let calls = 0;
  const ctx = {
    obRef: ref(new Outbox()), daysRef: ref(day0), allDaysRef: ref({ alice: day0 }), ownerRef: ref('alice'), abIdsRef: ref(['ab1']),
    putMany: async (w) => { calls += 1; if (failFirst && calls === 1) throw new Error('the save was aborted'); writes.push(JSON.parse(JSON.stringify(w))); },
    setOb: () => {}, setDays: () => {}, setSaveError: () => {},
  };
  // the page's enqueue: snapshot the outbox, add the message, save the message and its local change together
  const enqueue = async (m, key, answer) => {
    const { o } = withMessage(ctx.obRef.current, m, 'alice');
    const days = { ...ctx.daysRef.current, r1: { ...ctx.daysRef.current.r1, values: { ...ctx.daysRef.current.r1.values, [key]: { answer } } } };
    return commitChange(ctx, { outbox: o, days });
  };
  return { ctx, writes, enqueue };
}

test('Codex r2 C: saving floor = No fails; the outbox in memory holds nothing of it, and the prior answer is back', async () => {
  const p = page({ failFirst: true });
  const ok = await p.enqueue(msg('failed-floor', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  assert.equal(ok, false);
  assert.deepEqual(p.ctx.daysRef.current.r1.values['pre.floor#1'], { answer: 'yes' }, 'the prior answer is shown');
  assert.equal(p.ctx.obRef.current.items.length, 0, 'the failed message is not in the outbox');
  assert.equal(nextBatch(p.ctx.obRef.current, undefined, 'alice').length, 0, 'and so it can never be sent');
});

test('Codex r2 C: after the failed save, a successful save of another answer persists ONLY that answer\'s message', async () => {
  const p = page({ failFirst: true });
  await p.enqueue(msg('failed-floor', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  const ok = await p.enqueue(msg('soap-ok', 'pre.soap', 'yes'), 'pre.soap#1', 'yes');
  assert.equal(ok, true);
  assert.equal(p.writes.length, 1);
  assert.deepEqual(p.writes[0].outbox.items.map((x) => x.message_id), ['soap-ok'], 'the persisted outbox holds only the saved answer');
  assert.deepEqual(p.writes[0].daysBy.alice.r1.values['pre.floor#1'], { answer: 'yes' }, 'the persisted day holds the prior floor answer');
  assert.deepEqual(nextBatch(p.ctx.obRef.current, undefined, 'alice').map((x) => x.message_id), ['soap-ok'], 'the next sync sends only that');
});

test('Codex r2 C: an outbox snapshot is independent: changing the copy never changes the original (items, needs, held)', () => {
  const a = new Outbox();
  a.add(msg('m1', 'pre.floor', 'no'), 'alice');
  const b = Outbox.fromJSON(a.toJSON());
  b.add(msg('m2', 'pre.soap', 'yes'), 'alice');
  applyResults(b, [b.items[0]], { status: 200, body: { results: [{ message_id: 'm1', outcome: 'rejected', reason_code: 'bad_answer' }] } });
  b.held.push({ message: {}, received_at: 'x' });
  assert.deepEqual(a.items.map((x) => x.message_id), ['m1']);
  assert.equal(a.needs.length, 0);
  assert.equal(a.held.length, 0);
  const c = Outbox.fromJSON(b.toJSON());
  c.needs[0].notSent = 'changed';
  assert.notEqual(b.needs[0].notSent, 'changed', 'a needs-attention line is copied, not shared');
});

// Found by the real-browser walk (test_phone_page) after the snapshot fix above: once snapshots are independent, a sync that wrote back
// the outbox it took BEFORE its network call dropped every answer typed while the call was on its way (before, the shared array hid this).
// The sync now applies the server's answer to the outbox as it is AFTER the call (afterSync), so answers added meanwhile are kept.
test('Codex r2 C follow-up: an answer typed while a sync call is on its way is kept when the sync settles', async () => {
  const { afterSync } = await import('../frontend/lib/phone/commit.mjs');
  const p = page({ failFirst: false });
  await p.enqueue(msg('m1', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  const batch = nextBatch(Outbox.fromJSON(p.ctx.obRef.current.toJSON()), undefined, 'alice');      // the sync takes m1 and sends it
  await p.enqueue(msg('m2', 'pre.soap', 'yes'), 'pre.soap#1', 'yes');                            // typed while the call is on its way
  const { o, out } = afterSync(p.ctx.obRef.current, batch, { status: 200, body: { results: [{ message_id: 'm1', outcome: 'accepted' }] } });
  assert.equal(out.retry, false);
  await commitChange(p.ctx, { outbox: o });
  assert.deepEqual(p.ctx.obRef.current.items.map((x) => x.message_id), ['m2'], 'm1 is done; m2 is still waiting');
  assert.deepEqual(p.writes.at(-1).outbox.items.map((x) => x.message_id), ['m2']);
});

test('Codex r2 C follow-up: a sync with no answer keeps everything, including what was typed meanwhile', async () => {
  const { afterSync } = await import('../frontend/lib/phone/commit.mjs');
  const p = page({ failFirst: false });
  await p.enqueue(msg('m1', 'pre.floor', 'no'), 'pre.floor#1', 'no');
  const batch = nextBatch(p.ctx.obRef.current, undefined, 'alice');
  await p.enqueue(msg('m2', 'pre.soap', 'yes'), 'pre.soap#1', 'yes');
  const { o, out } = afterSync(p.ctx.obRef.current, batch, { status: 0 });
  assert.equal(out.retry, true);
  assert.deepEqual(o.items.map((x) => x.message_id), ['m1', 'm2']);
  assert.equal(o.attempts, 1);
});

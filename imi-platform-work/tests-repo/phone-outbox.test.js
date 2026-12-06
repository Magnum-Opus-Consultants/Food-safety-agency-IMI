// Item 11: the phone's pure pieces. The day number (UUIDv5, same as the server), the outbox (order, batches, urgent first
// but never ahead of the record's own earlier messages, results, retry waits) and the status lines.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash, webcrypto } from 'node:crypto';
import { uuid5, RECORD_NAMESPACE, recordId } from '../frontend/lib/phone/ids.mjs';
import { Outbox, nextBatch, applyResults, retryDelay, statusLines, REASON_TEXT, isUrgent } from '../frontend/lib/phone/outbox.mjs';

const sha1 = async (bytes) => new Uint8Array(createHash('sha1').update(bytes).digest());

test('the day number equals the server (Python uuid5) for a known case', async () => {
  // Python: uuid.uuid5(UUID("6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d"), "11111111-1111-1111-1111-111111111111|2027-01-04|Shift 1")
  assert.equal(RECORD_NAMESPACE, '6f1d3a0e-5b7c-5e7a-9c43-1e2f0a9b8c7d');
  assert.equal(await recordId('11111111-1111-1111-1111-111111111111', '2027-01-04', 'Shift 1', sha1), 'f11c7a4d-428b-523d-a976-cf2cf37f56ae');
  assert.equal(await uuid5('6ba7b810-9dad-11d1-80b4-00c04fd430c8', 'python.org', sha1), '886313e1-3b8a-5372-9b90-0c9aee199e5d');
});

function m(type, record, extra = {}) {
  return { message_id: webcrypto.randomUUID(), type, record_id: record, entered_at: '2027-01-04T05:00:00Z', payload: {}, ...extra };
}

test('a message stays in the outbox until the server has answered it', () => {
  const ob = new Outbox();
  const a = ob.add(m('entry.set', 'R1'));
  assert.equal(ob.items.length, 1);
  applyResults(ob, [a], { status: 503 });
  assert.equal(ob.items.length, 1, 'no answer: kept');
  applyResults(ob, [a], { status: 200, body: { results: [{ message_id: a.message_id, outcome: 'accepted', received_at: '2027-01-04T07:42:10+02:00', duplicate: false }] } });
  assert.equal(ob.items.length, 0);
  assert.equal(ob.lastReceived, '2027-01-04T07:42:10+02:00');
});

test('a rejected message never disappears: it goes to the needs-attention list with a sentence, and is never retried', () => {
  const ob = new Outbox();
  const a = ob.add(m('decision.record', 'R1'));
  applyResults(ob, [a], { status: 200, body: { results: [{ message_id: a.message_id, outcome: 'rejected', reason_code: 'needs_resolution' }] } });
  assert.equal(ob.items.length, 0);
  assert.equal(ob.needs.length, 1);
  assert.equal(ob.needs[0].sentence, REASON_TEXT.needs_resolution);
  assert.ok(REASON_TEXT.instruction_active.includes('may NOT commence'));
});

test('a held change is shown as waiting for the regional manager', () => {
  const ob = new Outbox();
  const a = ob.add(m('entry.set', 'R1'));
  applyResults(ob, [a], { status: 200, body: { results: [{ message_id: a.message_id, outcome: 'held', received_at: 'x' }] } });
  assert.equal(ob.held.length, 1);
  assert.ok(statusLines(ob).held.includes('Waiting for the regional manager'));
});

test('401: sign in again and NOTHING is lost', () => {
  const ob = new Outbox();
  const a = ob.add(m('entry.set', 'R1'));
  const r = applyResults(ob, [a], { status: 401 });
  assert.equal(r.signIn, true);
  assert.equal(ob.items.length, 1);
});

test('at most 20 per call; urgent records first; a record keeps its own order', () => {
  const ob = new Outbox();
  for (let i = 0; i < 15; i++) ob.add(m('entry.set', 'R-OTHER'));
  const e1 = ob.add(m('entry.set', 'R-URG'));
  const e2 = ob.add(m('entry.set', 'R-URG'));
  const d = ob.add(m('decision.record', 'R-URG', { payload: { verdict: 'not', reasons: 'x' } }));
  for (let i = 0; i < 10; i++) ob.add(m('entry.set', 'R-OTHER'));
  const batch = nextBatch(ob);
  assert.equal(batch.length, 20);
  assert.deepEqual(batch.slice(0, 3).map((x) => x.message_id), [e1.message_id, e2.message_id, d.message_id]);
  assert.ok(batch.slice(3).every((x) => x.record_id === 'R-OTHER'));
});

test('urgent: may NOT commence, a Critical non-conformance, a suspected or confirmed notifiable disease', () => {
  assert.equal(isUrgent(m('decision.record', 'R', { payload: { verdict: 'not' } })), true);
  assert.equal(isUrgent(m('decision.record', 'R', { payload: { verdict: 'may' } })), false);
  assert.equal(isUrgent(m('nc.raise', 'R', { payload: { level: 'Critical' } })), true);
  assert.equal(isUrgent(m('nc.raise', 'R', { payload: { level: 'Major' } })), false);
  assert.equal(isUrgent(m('entry.set', 'R', { payload: { item_key: 'am.notifiable', status: 'suspected' } })), true);
  assert.equal(isUrgent(m('entry.set', 'R', { payload: { item_key: 'am.notifiable', status: 'none' } })), false);
});

test('status lines: n waiting, NOT SENT for an unconfirmed urgent message, received at hh:mm', () => {
  const ob = new Outbox();
  assert.equal(statusLines(ob).waiting, 'Nothing waiting to send.');
  ob.add(m('entry.set', 'R1'));
  assert.equal(statusLines(ob).waiting, '1 waiting to send.');
  assert.equal(statusLines(ob).notSent, null);
  const d = ob.add(m('decision.record', 'R1', { payload: { verdict: 'not', reasons: 'x' } }));
  assert.equal(statusLines(ob).notSent, 'NOT SENT: phone the regional manager now.');
  applyResults(ob, ob.items.slice(), { status: 200, body: { results: ob.items.map((x) => ({ message_id: x.message_id, outcome: 'accepted', received_at: '2027-01-04T07:42:10+02:00' })) } });
  assert.equal(statusLines(ob).notSent, null);
  assert.equal(statusLines(ob).received, 'Received by FSA at 07:42.');
  assert.ok(d);
});

test('retry waits: 2, 4, 8, 16, 32 seconds, then every 60', () => {
  assert.deepEqual([1, 2, 3, 4, 5, 6, 9].map(retryDelay), [2000, 4000, 8000, 16000, 32000, 60000, 60000]);
});

test('the outbox survives being written and read back (the phone store)', () => {
  const ob = new Outbox();
  ob.add(m('entry.set', 'R1'));
  const back = Outbox.fromJSON(JSON.parse(JSON.stringify(ob.toJSON())));
  assert.equal(back.items.length, 1);
  assert.equal(back.items[0].record_id, 'R1');
});

test('200 messages made offline, every call answered or lost at random, sent until done: 200 kept once, nothing lost', () => {
  const ob = new Outbox();
  const server = new Map();                  // message_id -> stored (the server keeps each message once)
  for (let i = 0; i < 200; i++) ob.add(m(i % 7 === 0 ? 'decision.record' : 'entry.set', `R${i % 5}`, { payload: { verdict: i % 14 === 0 ? 'not' : 'may' } }));
  let seed = 7;
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  let calls = 0;
  while (ob.items.length && calls < 1000) {
    calls++;
    const batch = nextBatch(ob);
    assert.ok(batch.length <= 20);
    const results = batch.map((x) => { const dup = server.has(x.message_id); server.set(x.message_id, true); return { message_id: x.message_id, outcome: 'accepted', duplicate: dup, received_at: '2027-01-04T07:00:00+02:00' }; });
    const lost = rnd() < 0.4;                 // 40 % of answers never arrive (the server HAS stored them)
    applyResults(ob, batch, lost ? { status: 0 } : { status: 200, body: { results } });
  }
  assert.equal(ob.items.length, 0);
  assert.equal(server.size, 200);
  assert.equal(ob.needs.length, 0);
});

test('an urgent message never jumps ahead of its own record\'s earlier messages', () => {
  const ob = new Outbox();
  const a = ob.add(m('entry.set', 'R1'));
  ob.add(m('entry.set', 'R2'));
  const n = ob.add(m('decision.record', 'R1', { payload: { verdict: 'not', reasons: 'x' } }));
  const ids = nextBatch(ob).map((x) => x.message_id);
  assert.ok(ids.indexOf(a.message_id) < ids.indexOf(n.message_id));
  assert.equal(ids[0], a.message_id);
});

// Defects found by the debugging review (13 Nov 2026) in the phone's pure pieces. Each test was written BEFORE its fix.
//  F-P2  one refused CALL (413 or 422) moved every message of that call to the needs-attention list
//  F-P3  the red "NOT SENT" line went out when an urgent message was REFUSED (the regional manager was never told)
//  F-P4  after a new sign-in on the same phone, the earlier person's unsent work was sent under the new person's name
//  F-P5  a decision, close, resolution, non-conformance or release the server REFUSED still showed as done on the phone
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import * as O from '../frontend/lib/phone/outbox.mjs';

const { Outbox, nextBatch, applyResults, statusLines } = O;
const RED = 'NOT SENT: phone the regional manager now.';

function m(type, record, extra = {}) {
  return { message_id: webcrypto.randomUUID(), type, record_id: record, entered_at: '2027-01-04T05:00:00Z', payload: {}, ...extra };
}
const ok = (x) => ({ message_id: x.message_id, outcome: 'accepted', received_at: '2027-01-04T07:42:10+02:00' });
const no = (x, code) => ({ message_id: x.message_id, outcome: 'rejected', reason_code: code, received_at: '2027-01-04T07:42:10+02:00' });

// Sends until the outbox is empty or nothing more can be sent; `server` answers one call.
function drain(ob, server, owner = null) {
  for (let i = 0; i < 100; i++) {
    const batch = nextBatch(ob, undefined, owner);
    if (!batch.length) return;
    const out = applyResults(ob, batch, server(batch));
    if (out.retry || out.signIn) return;
  }
  throw new Error('the outbox never settled');
}

test('F-P2: a call refused as a whole (413 or 422) loses nothing: the messages go one at a time and only the bad one is set aside', () => {
  for (const status of [413, 422]) {
    const ob = new Outbox();
    const sent = [];
    for (let i = 0; i < 6; i++) ob.add(m('entry.set', 'R1', { payload: { item_key: 'k' + i } }));
    const bad = ob.items[3].message_id;
    drain(ob, (batch) => {
      if (batch.some((x) => x.message_id === bad)) return { status, body: { detail: 'refused' } };
      sent.push(...batch.map((x) => x.message_id));
      return { status: 200, body: { results: batch.map(ok) } };
    });
    assert.equal(ob.items.length, 0, `${status}: everything was answered`);
    assert.equal(sent.length, 5, `${status}: the five good messages reached the server`);
    assert.deepEqual(ob.needs.map((n) => n.message.message_id), [bad], `${status}: only the bad message needs attention`);
    assert.equal(nextBatch(Object.assign(ob, { items: Array.from({ length: 30 }, () => m('entry.set', 'R1')) })).length, 20, 'back to calls of 20');
  }
});

test('F-P3: the red NOT SENT line stays when an urgent message is REFUSED, until a later one of its kind is received', () => {
  const ob = new Outbox();
  const not1 = ob.add(m('decision.record', 'R1', { payload: { verdict: 'not', reasons: 'x' } }));
  assert.equal(statusLines(ob).notSent, RED);
  applyResults(ob, [not1], { status: 200, body: { results: [no(not1, 'decision_incomplete')] } });
  assert.equal(ob.items.length, 0);
  assert.equal(statusLines(ob).notSent, RED, 'refused is not sent: the regional manager was NOT told');
  const other = ob.add(m('entry.set', 'R1', { payload: { item_key: 'pre.floor', answer: 'no' } }));
  applyResults(ob, [other], { status: 200, body: { results: [ok(other)] } });
  assert.equal(statusLines(ob).notSent, RED, 'another kind of message does not clear it');
  const elsewhere = ob.add(m('decision.record', 'R2', { payload: { verdict: 'not', reasons: 'x' } }));
  applyResults(ob, [elsewhere], { status: 200, body: { results: [ok(elsewhere)] } });
  assert.equal(statusLines(ob).notSent, RED, 'a decision of another day does not clear it');
  const not2 = ob.add(m('decision.record', 'R1', { payload: { verdict: 'not', reasons: 'x' } }));
  applyResults(ob, [not2], { status: 200, body: { results: [ok(not2)] } });
  assert.equal(statusLines(ob).notSent, null, 'the decision was recorded again and received');
  assert.equal(ob.needs.length, 1, 'the refused message itself is never dropped');
});

test('F-P3: the same for a refused Critical non-conformance and a refused disease report; a refused ordinary message is not red', () => {
  const ob = new Outbox();
  const nc = ob.add(m('nc.raise', 'R1', { payload: { level: 'Critical' } }));
  const dis = ob.add(m('entry.set', 'R1', { payload: { item_key: 'am.notifiable', status: 'suspected', disease: 'X' } }));
  const plain = ob.add(m('entry.set', 'R1', { payload: { item_key: 'pre.floor', answer: 'no' } }));
  applyResults(ob, [plain], { status: 200, body: { results: [no(plain, 'record_closed')] } });
  applyResults(ob, [nc, dis], { status: 200, body: { results: [ok(nc), ok(dis)] } });
  assert.equal(statusLines(ob).notSent, null);
  const nc2 = ob.add(m('nc.raise', 'R1', { payload: { level: 'Critical' } }));
  applyResults(ob, [nc2], { status: 200, body: { results: [no(nc2, 'reasons_required')] } });
  assert.equal(statusLines(ob).notSent, RED);
  const dis2 = ob.add(m('entry.set', 'R1', { payload: { item_key: 'am.notifiable', status: 'confirmed', disease: 'X' } }));
  applyResults(ob, [dis2], { status: 200, body: { results: [ok(dis2)] } });
  assert.equal(statusLines(ob).notSent, RED, 'a disease report does not clear a refused non-conformance');
  const nc3 = ob.add(m('nc.raise', 'R1', { payload: { level: 'Critical' } }));
  applyResults(ob, [nc3], { status: 200, body: { results: [ok(nc3)] } });
  assert.equal(statusLines(ob).notSent, null);
});

test('F-P4: unsent work of an earlier sign-in is never sent under the next person\'s name', () => {
  const ob = new Outbox();
  const a = ob.add(m('decision.record', 'R1', { payload: { verdict: 'not', reasons: 'x' } }), 'insp1');
  ob.add(m('entry.set', 'R1'), 'insp1');
  const b = ob.add(m('entry.set', 'R1'), 'insp2');
  assert.deepEqual(nextBatch(ob, undefined, 'insp2').map((x) => x.message_id), [b.message_id], 'insp2 sends only insp2\'s work');
  assert.equal(nextBatch(ob, undefined, 'insp1').length, 2);
  const back = Outbox.fromJSON(JSON.parse(JSON.stringify(ob.toJSON())));
  assert.equal(nextBatch(back, undefined, 'insp2').length, 1, 'the owner survives the phone store');
  const lines = statusLines(ob, 'insp2');
  assert.equal(lines.waiting, '1 waiting to send.');
  assert.match(lines.others, /2 .*insp1.*sign in/);
  assert.equal(lines.notSent, RED, 'the earlier person\'s unsent NOT is still NOT SENT');
  assert.match(statusLines(ob, 'insp1').others, /1 .*insp2/);
  assert.equal(statusLines(ob).others, null, 'no sign-in named: nothing is counted as another person\'s');
  const wire = O.wire(a);
  assert.equal('owner' in wire, false, 'the owner is the phone\'s own note: the server\'s message shape has no such field');
  assert.equal(wire.message_id, a.message_id);
});

test('F-P5: what the server REFUSED is no longer shown as done', () => {
  const day = {
    decisions: [{ verdict: 'not', message_id: 'd1', resolution: { text: 'fixed', message_id: 'r1' } }, { verdict: 'may', message_id: 'd2', resolution: null }],
    ncs: [{ level: 'Critical', message_id: 'n1', released: { reason: 'ok', message_id: 'l1' } }, { level: 'Critical', message_id: 'n2', released: null }],
    closed: { at: 'x', message_id: 'c1' },
  };
  const none = O.undoRefused(day, []);
  assert.equal(none, day, 'nothing refused: the same day object');
  const d = O.undoRefused(day, [
    { type: 'decision.record', message_id: 'd2', reason_code: 'needs_resolution' },
    { type: 'morning.close', message_id: 'c1', reason_code: 'decision_out_of_date' },
    { type: 'resolution.record', message_id: 'r1', reason_code: 'needs_resolution' },
    { type: 'line.release', message_id: 'l1', reason_code: 'reasons_required' },
    { type: 'nc.raise', message_id: 'n2', reason_code: 'reasons_required' },
  ]);
  assert.equal(d.decisions[1].refused, 'needs_resolution');
  assert.deepEqual(O.liveDecisions(d).map((x) => x.message_id), ['d1'], 'the refused MAY is not the latest decision');
  assert.equal(d.closed, null, 'the Morning is not closed');
  assert.equal(d.decisions[0].resolution, null, 'the resolution was not recorded');
  assert.equal(d.ncs[0].released, null, 'the line is still held');
  assert.equal(d.ncs[1].refused, 'reasons_required');
  assert.equal(day.decisions[1].refused, undefined, 'the old day object is not changed');
});

test('F-P5: a refusal that means "already so on the server" keeps the phone\'s picture', () => {
  const day = {
    decisions: [{ verdict: 'not', message_id: 'd1', resolution: { text: 'fixed', message_id: 'r1' } }],
    ncs: [{ level: 'Critical', message_id: 'n1', released: { reason: 'ok', message_id: 'l1' } }],
    closed: { at: 'x', message_id: 'c1' },
  };
  const d = O.undoRefused(day, [
    { type: 'resolution.record', message_id: 'r1', reason_code: 'resolution_not_applicable' },
    { type: 'line.release', message_id: 'l1', reason_code: 'hold_not_open' },
    { type: 'morning.close', message_id: 'c1', reason_code: 'record_closed' },
  ]);
  assert.ok(d.decisions[0].resolution && d.ncs[0].released && d.closed);
});

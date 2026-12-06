// Decision D2 (13 Nov 2026): a decision the server REFUSED as out of date. The phone's pure pieces.
//  - the sentence says plainly that nothing was recorded and the phone now shows the server's answers
//  - adoptServerAnswers: the server's answers become the phone's picture, the phone's own UNSENT answers stay on top
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import * as O from '../frontend/lib/phone/outbox.mjs';

const { Outbox, applyResults, statusLines, undoRefused, REASON_TEXT } = O;

function m(type, record, extra = {}) {
  return { message_id: webcrypto.randomUUID(), type, record_id: record, entered_at: '2027-01-04T05:00:00Z', payload: {}, ...extra };
}

test('D2: the refusal sentence says nothing was recorded and that the phone now shows the server\'s answers', () => {
  const s = REASON_TEXT.decision_out_of_date;
  assert.match(s, /NOT recorded/);
  assert.match(s, /other answers/);
  assert.match(s, /server's answers/);
});

test('D2: a refused decision is set aside with that sentence, is not shown as recorded, and a refused NOT keeps the red line', () => {
  const ob = new Outbox();
  const d = ob.add(m('decision.record', 'R1', { payload: { verdict: 'not', reasons: 'x' } }));
  const out = applyResults(ob, [d], { status: 200, body: { results: [{ message_id: d.message_id, outcome: 'rejected', reason_code: 'decision_out_of_date', received_at: '2027-01-04T07:00:00+02:00' }] } });
  assert.equal(out.refused.length, 1);
  assert.equal(ob.needs[0].sentence, REASON_TEXT.decision_out_of_date);
  assert.equal(statusLines(ob).notSent, 'NOT SENT: phone the regional manager now.');
  const day = { decisions: [{ message_id: d.message_id, verdict: 'not' }] };
  const after = undoRefused(day, out.refused);
  assert.equal(after.decisions[0].refused, 'decision_out_of_date');
});

test('D2: adoptServerAnswers takes the server\'s answers and keeps only the phone\'s own unsent answers on top', () => {
  assert.equal(typeof O.adoptServerAnswers, 'function');
  const day = { rid: 'R1', date: '2027-01-04', values: { 'pre.floor#1': { answer: 'yes' }, 'pre.soap#1': { answer: 'yes' }, 'pre.hw#1': { answer: 'yes' } } };
  const server = { 'pre.floor#1': { answer: 'no' }, 'pre.soap#1': { answer: 'yes' }, 'pre.ster#1': { number: '1', value: '84' } };
  const pending = [{ type: 'entry.set', payload: { item_key: 'pre.soap', slot: 1, answer: 'no' } }];
  const out = O.adoptServerAnswers(day, server, pending);
  assert.notEqual(out, day, 'a NEW day object');
  assert.deepEqual(out.values['pre.floor#1'], { answer: 'no' }, "the server's answer replaces the phone's");
  assert.deepEqual(out.values['pre.soap#1'], { answer: 'no' }, "the phone's own unsent answer stays on top");
  assert.equal('pre.hw#1' in out.values, false, 'an answer the server never took is not kept as if it were there');
  assert.deepEqual(out.values['pre.ster#1'], { number: '1', value: '84' }, 'an answer the phone had not seen is taken');
  assert.equal(out.rid, 'R1');
  assert.deepEqual(day.values['pre.floor#1'], { answer: 'yes' }, 'the old object is not changed');
});

test('D2: an unsent clear removes the answer from the picture', () => {
  const out = O.adoptServerAnswers({ values: {} }, { 'pre.soap#1': { answer: 'yes' } }, [{ type: 'entry.set', payload: { item_key: 'pre.soap', slot: 1, clear: true } }]);
  assert.equal('pre.soap#1' in out.values, false);
});

// D2 changed (Louis, 13 Nov 2026): a stop recorded although the phone's picture was old comes back ACCEPTED with the warning
// phone_view_differs. Nothing is set aside, the red line goes (it was received), and the result carries the warning for the page.
test('a stop recorded on an old picture is accepted, sets nothing aside and carries the warning', () => {
  const ob = new Outbox();
  const d = ob.add({ message_id: 'dn', type: 'decision.record', record_id: 'r', payload: { verdict: 'not', reasons: 'x', phone_facts_hash: 'old' } }, 'insp1');
  const out = applyResults(ob, [d], { status: 200, body: { results: [{ message_id: 'dn', outcome: 'accepted', warnings: ['phone_view_differs'], received_at: '2027-01-04T07:00:00+02:00' }] } });
  assert.equal(ob.needs.length, 0);
  assert.equal(ob.items.length, 0);
  assert.deepEqual(out.refused, []);
  assert.deepEqual(out.results[0].warnings, ['phone_view_differs']);
  assert.equal(statusLines(ob, 'insp1').notSent, null);
});

// Louis, 13 Nov 2026 (answer 3): the phone's pure pieces for "ONE more decision on a closed Morning, then sign again".
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as O from '../frontend/lib/phone/outbox.mjs';

const day = () => ({
  rid: 'r1', closed: { at: '2027-01-04T05:10:00Z', message_id: 'c1' },
  decisions: [{ verdict: 'may', message_id: 'd1', fh: 'a' }, { verdict: 'may', message_id: 'd2', fh: 'b' }],
  redecided: { at: '2027-01-04T06:00:00Z', message_id: 'd2' }, resigned: { at: '2027-01-04T06:01:00Z', message_id: 's2' },
});

test('a refused second signature is not shown as done, and its reason has a plain sentence', () => {
  const d = O.undoRefused(day(), [{ type: 'morning.resign', message_id: 's2', record_id: 'r1', reason_code: 'resign_not_due' }]);
  assert.equal(d.resigned, null);
  assert.ok(d.closed, 'the Morning stays closed');
  assert.ok(d.redecided, 'the one more decision is not undone by a refused signature');
  assert.match(O.REASON_TEXT.resign_not_due, /record the decision again first/);
  assert.ok(O.REASON_TEXT.already_signed_again);
});

test('a refused one-more decision is not shown as used, so the phone does not ask for a signature on it', () => {
  const d = O.undoRefused(day(), [{ type: 'decision.record', message_id: 'd2', record_id: 'r1', reason_code: 'record_closed' }]);
  assert.equal(d.decisions[1].refused, 'record_closed');
  assert.equal(d.redecided, null);
  assert.equal(O.liveDecisions(d).length, 1);
});

test('a second signature is its own kind of message: "already so" for a close does not hide its refusal', () => {
  const d = O.undoRefused(day(), [{ type: 'morning.resign', message_id: 's2', record_id: 'r1', reason_code: 'record_closed' }]);
  assert.equal(d.resigned, null);
});

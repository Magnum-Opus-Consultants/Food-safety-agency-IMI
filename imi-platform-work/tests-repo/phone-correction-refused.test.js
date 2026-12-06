// QA report of fix-codex-r2 (14 Nov 2026), defect 3: a correction request the server REFUSED (a reading with 3 decimals) was shown as
// "Sent. You will see a line when it is decided." and "Asked at 06:21: pre.ster #2", also after reopening; the server held no request.
// Now the refusal is put on the correction itself (with the server's reason), so the screen shows it as NOT ACCEPTED, never as sent.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { undoRefused, REASON_TEXT } from '../frontend/lib/phone/outbox.mjs';

const day = () => ({ rid: 'r1', decisions: [], ncs: [], corrections: [
  { item_key: 'pre.ster', slot: 2, proposed: { number: '2', value: '79,123' }, reason: 'typo', at: '2026-11-14T06:21:00+02:00', message_id: 'c1' },
  { item_key: 'pre.soap', slot: 1, proposed: { answer: 'yes' }, reason: 'typo', at: '2026-11-14T06:22:00+02:00', message_id: 'c2' },
] });

test('QA defect 3: a refused correction request is marked refused, with the reason, and the other request is left alone', () => {
  const d = undoRefused(day(), [{ type: 'correction.request', message_id: 'c1', record_id: 'r1', reason_code: 'too_many_decimals' }]);
  assert.equal(d.corrections[0].refused, 'too_many_decimals');
  assert.equal(d.corrections[1].refused, undefined);
  assert.ok(REASON_TEXT.too_many_decimals);
});

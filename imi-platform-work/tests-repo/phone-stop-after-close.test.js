// Louis, 14 Nov 2026 ("stop recorded must be resolved and action taken recorded"), the phone twin of the server's lock_decision: a stop
// recorded AFTER the close, once RESOLVED, locks Production no more; any other stop locks until a MAY is recorded (R13).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { deriveMorning } from '../frontend/lib/phone/view.mjs';

const dec = (over) => ({ decision_id: 'd2', decision_seq: 2, verdict: 'not', reasons: 'Stunner (test)', message_id: 'm2', facts_hash: 'h',
  decided_at: '2026-11-14T09:00:00+02:00', resolution: null, after_close: true, ...over });
const day = (sd, extra = {}) => ({ decisions: [], ncs: [], server: { decision: sd, accepted_message_ids: ['m2'], open_holds: [], instruction_active: true, ...extra } });

test('an unresolved stop after the close locks Production and asks for its resolution', () => {
  const g = deriveMorning(day(dec()), 'h');
  assert.equal(g.prodLocked, true);
  assert.equal(g.needsRes, true);
});

test('a RESOLVED stop after the close locks nothing any more', () => {
  const g = deriveMorning(day(dec({ resolution: { text: 'Replaced (test)', resolved_by: 'x', resolved_at: '2026-11-14T10:00:00+02:00' } }), { instruction_active: false }), 'h');
  assert.equal(g.prodLocked, false);
  assert.equal(g.needsRes, false);
});

test('a resolved stop from BEFORE the close still locks until a MAY is recorded (R13 unchanged)', () => {
  const g = deriveMorning(day(dec({ after_close: false, resolution: { text: 'Fixed (test)', resolved_by: 'x', resolved_at: '2026-11-14T10:00:00+02:00' } })), 'h');
  assert.equal(g.prodLocked, true);
});

// Fable QA P2-1 (16 Nov 2026): a Morning closed under "may NOT commence" (a no-slaughter day), then a stop after the close, then that stop
// resolved. The server keeps Production locked (the closed Morning's own NOT counts again: instruction_active true). The phone must follow
// the server when the latest decision comes from the server, and must not show Production open.
const notMorning = { decision_id: 'd1', decision_seq: 1, verdict: 'not', reasons: 'No slaughter today (test)', message_id: 'm1', facts_hash: 'h',
  decided_at: '2026-11-14T06:00:00+02:00', resolution: null, after_close: false };
const resolvedStop = dec({ resolution: { text: 'Replaced (test)', resolved_by: 'x', resolved_at: '2026-11-14T10:00:00+02:00' } });

test('Fable P2-1: a resolved stop after the close on a day closed under may NOT: the phone follows the server and stays locked', () => {
  const g = deriveMorning(day(resolvedStop, { instruction_active: true, morning_outcome: notMorning }), 'h');
  assert.equal(g.prodLocked, true);
  assert.equal(g.needsRes, false);
});

test('Fable P2-1: the same stop resolved on THIS phone, not yet received: the closed Morning was a NOT, so Production stays locked', () => {
  const d = day(dec(), { instruction_active: true, morning_outcome: notMorning });
  d.decisions = [{ message_id: 'm2', verdict: 'not', resolution: { text: 'Replaced (test)', at: '2026-11-14T10:00:00+02:00' } }];
  const g = deriveMorning(d, 'h');
  assert.equal(g.prodLocked, true);
  assert.equal(g.needsRes, false);
});

test('Fable P2-1: resolved on this phone, not yet received, on a day closed under MAY: Production opens (unchanged)', () => {
  const d = day(dec(), { instruction_active: true, morning_outcome: { ...notMorning, verdict: 'may', reasons: '' } });
  d.decisions = [{ message_id: 'm2', verdict: 'not', resolution: { text: 'Replaced (test)', at: '2026-11-14T10:00:00+02:00' } }];
  assert.equal(deriveMorning(d, 'h').prodLocked, false);
});

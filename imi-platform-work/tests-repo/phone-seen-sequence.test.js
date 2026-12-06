// Codex round 1, finding 5 (13 Nov 2026): a refresh must not advance the "seen" ledger number past answers the phone never showed.
// Each answer the phone shows keeps the number of THAT answer (`shown`); an answer typed on the phone carries the number it was typed
// against until the server has answered it. Pure logic: no storage, no network.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { adoptSnapshot, baseFor, markSeen, mergeSnapshot, noteAccepted } from '../frontend/lib/phone/seen.mjs';

const yes = { answer: 'yes' }, no = { answer: 'no' };

// A shows floor = Yes (answered at ledger number 10); B then records No at 11; an unrelated answer is made at 12.
const dayA = () => ({ rid: 'r', values: { 'pre.floor#1': yes }, shown: { 'pre.floor#1': 10 }, seenSeq: 10, adopted: true });
const snap12 = { last_chain_seq: 12, values: { 'pre.floor#1': no, 'pre.soap#1': yes }, value_seqs: { 'pre.floor#1': 11, 'pre.soap#1': 12 } };

// QA defect 2 (14 Nov 2026) changed what a refresh does with B's newer, DIFFERENT answer: it is SHOWN, with a note of the change
// (tests-repo/phone-server-change.test.js), instead of being left off the screen. The Codex r1 point stands: the phone's "seen" number for
// the floor is the number of the answer it now SHOWS (B's 11), never the newest number of the whole day (12).
test('the Codex case: a refresh with a newer ledger number does not make A\'s old floor answer look up to date', () => {
  const d = mergeSnapshot(dayA(), snap12, new Set());
  assert.deepEqual(d.values['pre.floor#1'], no, 'B\'s newer answer is shown (QA defect 2), with a note of the change');
  assert.deepEqual(d.serverChanges.map((c) => c.k), ['pre.floor#1']);
  assert.equal(baseFor(d, 'pre.floor#1'), 11, 'a new tap names the answer A is now SHOWN (11), not the newest number of the day (12)');
  assert.equal(d.seenSeq, 12);
});

// The server holds the SAME floor answer at a newer number (someone typed the same): nothing on the screen changes.
const snapSame = { last_chain_seq: 12, values: { 'pre.floor#1': yes, 'pre.soap#1': yes }, value_seqs: { 'pre.floor#1': 11, 'pre.soap#1': 12 } };

test('an answer the phone had never shown is shown on refresh, and its number is the answer\'s own', () => {
  const d = mergeSnapshot(dayA(), snap12, new Set());
  assert.deepEqual(d.values['pre.soap#1'], yes);
  assert.equal(baseFor(d, 'pre.soap#1'), 12);
});

test('an answer with no number of its own falls back to the day\'s seen number, and to nothing before the first refresh', () => {
  const d = mergeSnapshot(dayA(), snap12, new Set());
  assert.equal(baseFor(d, 'pre.never#1'), 12);
  assert.equal(baseFor({ values: {}, shown: {} }, 'pre.never#1'), null);
});

test('an answer typed on the phone and not yet answered by the server is never replaced, and keeps the number it was typed against', () => {
  let d = { rid: 'r', values: {}, shown: {}, seenSeq: 10, adopted: true };
  d = { ...d, values: { 'pre.floor#1': yes }, shown: markSeen(d, 'pre.floor#1', 10) };
  const merged = mergeSnapshot(d, snap12, new Set(['pre.floor#1']));
  assert.deepEqual(merged.values['pre.floor#1'], yes);
  assert.equal(baseFor(merged, 'pre.floor#1'), 10, 'a second tap before the server answers still carries 10');
  assert.equal(merged.seenSeq, 12);
});

test('markSeen keeps an earlier number (the first typing wins)', () => {
  const d = { shown: { 'a#1': 5 } };
  assert.deepEqual(markSeen(d, 'a#1', 9), { 'a#1': 5 });
  assert.deepEqual(markSeen(d, 'b#1', 9), { 'a#1': 5, 'b#1': 9 });
  assert.deepEqual(markSeen(d, 'b#1', null), { 'a#1': 5 });
});

test('an answer typed on the phone and ACCEPTED is now shown and seen at the number the server gave it', () => {
  const d = noteAccepted({ values: { 'pre.floor#1': yes }, shown: { 'pre.floor#1': 10 } }, 'pre.floor#1', 20);
  assert.equal(baseFor(d, 'pre.floor#1'), 20);
});

test('a cleared answer on the phone is not brought back by a refresh while the clear is waiting', () => {
  const d = mergeSnapshot({ rid: 'r', values: {}, shown: {}, seenSeq: 10, adopted: true }, snap12, new Set(['pre.floor#1']));
  assert.equal('pre.floor#1' in d.values, false);
  assert.deepEqual(d.values['pre.soap#1'], yes);
});

test('a closed Morning with the one more decision takes the server\'s whole picture, numbers included', () => {
  const closed = { ...snap12, closed: true, redecision_allowed: true };
  const d = mergeSnapshot(dayA(), closed, new Set());
  assert.deepEqual(d.values['pre.floor#1'], no);
  assert.equal(baseFor(d, 'pre.floor#1'), 11);
});

test('after the server refuses a decision as out of date, the phone shows the server\'s answers with their numbers; its own unsent ones stay on top', () => {
  const pending = [{ payload: { item_key: 'pre.soap', slot: 1, answer: 'no' } }];
  const base = { ...dayA(), shown: { ...dayA().shown, 'pre.soap#1': 9 } };
  const d = adoptSnapshot(base, snap12, pending);
  assert.deepEqual(d.values['pre.floor#1'], no);
  assert.equal(baseFor(d, 'pre.floor#1'), 11);
  assert.deepEqual(d.values['pre.soap#1'], no, 'the unsent answer is kept on top');
  assert.equal(baseFor(d, 'pre.soap#1'), 9, 'and keeps the number it was typed against');
});

test('a server that sends no per-answer numbers (an older one) falls back to the day\'s newest number', () => {
  const d = mergeSnapshot({ rid: 'r', values: {}, shown: {}, adopted: false }, { last_chain_seq: 7, values: { 'pre.floor#1': no } }, new Set());
  assert.equal(baseFor(d, 'pre.floor#1'), 7);
});

// ---------- Codex round 2, finding B (14 Nov 2026): days cached BEFORE the `shown` map existed ----------
// The server's "first change wins" test (backend/ledger/conflicts.py detect): a tap is HELD for the regional manager when the answer was
// changed by another person at a ledger number above the one the tap names. Copied here so the test shows the end result, not just a number.
const serverHolds = (base, otherSeq) => base !== null && otherSeq > base;

test('Codex r2 B: a legacy cached day (no `shown`) shows floor = Yes at 10; B records No at 11; refresh at 12; A taps Yes: the tap is HELD', () => {
  const legacy = { rid: 'r', values: { 'pre.floor#1': yes }, seenSeq: 10, adopted: true };     // no `shown` map: cached by the older phone code
  const d = mergeSnapshot(legacy, snapSame, new Set());
  assert.deepEqual(d.values['pre.floor#1'], yes, 'the displayed answer is left as it is');
  const base = baseFor(d, 'pre.floor#1');
  assert.equal(base, 10, 'the displayed answer counts as seen at the day\'s OLD number, not the new 12');
  assert.equal(serverHolds(base, 11), true, 'a change at 11 is above what A saw: A\'s tap is held as a conflict, not applied');
  assert.equal(d.seenSeq, 12);
  const d2 = mergeSnapshot(legacy, snap12, new Set());       // QA defect 2: B's DIFFERENT answer at 11 is shown, with its own number
  assert.deepEqual(d2.values['pre.floor#1'], no);
  assert.equal(baseFor(d2, 'pre.floor#1'), 11);
});

test('Codex r2 B: a legacy day that was never refreshed (no seen number at all) counts its displayed answers as seen at 0', () => {
  const legacy = { rid: 'r', values: { 'pre.floor#1': yes }, adopted: false };
  const d = mergeSnapshot(legacy, snapSame, new Set());
  assert.equal(baseFor(d, 'pre.floor#1'), 0);
  assert.equal(serverHolds(baseFor(d, 'pre.floor#1'), 11), true);
});

test('Codex r2 B: the migration never lowers a number the phone already holds, and leaves answers the server sends new alone', () => {
  const day = { rid: 'r', values: { 'pre.floor#1': yes, 'pre.hw#1': { number: '1', value: '40' } }, shown: { 'pre.floor#1': 10 }, seenSeq: 9, adopted: true };
  const d = mergeSnapshot(day, snapSame, new Set());
  assert.equal(baseFor(d, 'pre.floor#1'), 10, 'its own number is kept');
  assert.equal(baseFor(d, 'pre.hw#1'), 9, 'the answer with no number of its own gets the OLD seen number (9)');
  assert.equal(baseFor(d, 'pre.soap#1'), 12, 'an answer taken from the server gets its own number');
});

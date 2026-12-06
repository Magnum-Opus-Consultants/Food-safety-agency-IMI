// QA report of fix-codex-r2 (14 Nov 2026), defect 2: after the regional manager overruled an answer (applied a held change), the first
// inspector's phone kept showing the old answer, after a sync and after reopening the page, with no line about it.
// Now a refresh shows the server's answer when the server holds a DIFFERENT answer at a NEWER ledger number than the one the phone showed
// (the manager's settlement, or another inspector who had seen it), and keeps a note of the change for the screen. The phone then counts
// that answer as seen at its new number (it is displayed). Not touched: answers still waiting to be sent, answers of this phone held for
// the regional manager while that clash is still open, and a difference only in how a number is written (81,99 against 81.99).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { baseFor, mergeSnapshot } from '../frontend/lib/phone/seen.mjs';

const yes = { answer: 'yes' }, no = { answer: 'no' };
const dayA = () => ({ rid: 'r', values: { 'pre.soap#1': yes }, shown: { 'pre.soap#1': 10 }, seenSeq: 10, adopted: true });
const settled = { last_chain_seq: 14, held_count: 0, values: { 'pre.soap#1': no }, value_seqs: { 'pre.soap#1': 13 } };

test('QA defect 2: the manager applied the held No: the refresh shows No and keeps a note that it changed from Yes', () => {
  const d = mergeSnapshot(dayA(), settled, new Set());
  assert.deepEqual(d.values['pre.soap#1'], no, 'the screen shows what the server holds');
  assert.equal(baseFor(d, 'pre.soap#1'), 13, 'the answer is displayed, so it is seen at its own new number');
  assert.equal(d.serverChanges.length, 1);
  assert.deepEqual(d.serverChanges[0], { k: 'pre.soap#1', from: yes, to: no, seq: 13 });
});

test('the note is kept once: a second refresh with the same picture adds nothing', () => {
  const d1 = mergeSnapshot(dayA(), settled, new Set());
  const d2 = mergeSnapshot(d1, settled, new Set());
  assert.equal(d2.serverChanges.length, 1);
});

test('an answer still waiting to be sent is never replaced', () => {
  const d = mergeSnapshot(dayA(), settled, new Set(['pre.soap#1']));
  assert.deepEqual(d.values['pre.soap#1'], yes);
  assert.equal((d.serverChanges || []).length, 0);
});

test('this phone\'s own answer held for the regional manager is not replaced while a clash is still open', () => {
  const open = { ...settled, held_count: 1 };
  const d = mergeSnapshot(dayA(), open, new Set(), new Set(['pre.soap#1']));
  assert.deepEqual(d.values['pre.soap#1'], yes);
  const after = mergeSnapshot(dayA(), settled, new Set(), new Set(['pre.soap#1']));
  assert.deepEqual(after.values['pre.soap#1'], no, 'once every clash of the day is settled, the server\'s answer is shown');
});

test('the same reading written with a comma or a point is not a change', () => {
  const day = { rid: 'r', values: { 'pre.ster#1': { number: '1', value: '82,5' } }, shown: { 'pre.ster#1': 10 }, seenSeq: 10 };
  const snap = { last_chain_seq: 12, held_count: 0, values: { 'pre.ster#1': { number: '1', value: '82.5' } }, value_seqs: { 'pre.ster#1': 11 } };
  const d = mergeSnapshot(day, snap, new Set());
  assert.deepEqual(d.values['pre.ster#1'], { number: '1', value: '82,5' });
  assert.equal((d.serverChanges || []).length, 0);
});

test('an older or equal server number changes nothing', () => {
  const snap = { last_chain_seq: 12, held_count: 0, values: { 'pre.soap#1': no }, value_seqs: { 'pre.soap#1': 10 } };
  const d = mergeSnapshot(dayA(), snap, new Set());
  assert.deepEqual(d.values['pre.soap#1'], yes);
});

// QA report of fix-codex-r2 (14 Nov 2026), defects 1 and 6: answers the server refused (a sterilizer number over 20 characters, a lot
// name over 40, a disease name over 100, a shift name over 32) stayed on the phone as recorded / "OK", and the only sign was a line in
// computer words at the top. Now (1) the phone has the SAME limits as the server where the person types (checked here against the
// server's own code), and (2) an answer the server refuses is marked NOT ACCEPTED on the answer itself, in plain words, until a later
// answer for the same question is accepted.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { LIMITS, clip, textLength, tooLong } from '../frontend/lib/phone/limits.mjs';
import { undoRefused, Outbox, applyResults } from '../frontend/lib/phone/outbox.mjs';
import { refusalSentence } from '../frontend/lib/phone/words.mjs';

const sync = readFileSync(new URL('../backend/ledger/sync.py', import.meta.url), 'utf8');
const decisions = readFileSync(new URL('../backend/ledger/decisions.py', import.meta.url), 'utf8');

test('the phone\'s limits are the server\'s limits', () => {
  assert.match(sync, new RegExp(`shift = text\\(p\\.get\\("shift"\\) or "Shift 1", ${LIMITS.shift}\\)`));
  assert.match(sync, new RegExp(`number = text\\(p\\.get\\("number"\\), ${LIMITS.number}\\)`));
  assert.match(sync, new RegExp(`raw = text\\(p\\.get\\("value"\\), ${LIMITS.value}\\)`));
  assert.match(sync, new RegExp(`lot = \\{k: text\\(p\\.get\\(k\\), ${LIMITS.lot}\\)`));
  assert.match(sync, new RegExp(`text\\(p\\.get\\("disease"\\), ${LIMITS.disease}\\)`));
  assert.match(decisions, new RegExp(`reasons = text\\(p\\.get\\("reasons"\\) or "", ${LIMITS.text}\\)`));
});

test('lengths are counted in characters, as the server counts them', () => {
  assert.equal(textLength('°C'), 2);
  assert.equal(textLength('😀a'), 2, 'one emoji is one character (two UTF-16 units)');
  assert.equal(tooLong('x'.repeat(20), LIMITS.number), false);
  assert.equal(tooLong('x'.repeat(21), LIMITS.number), true);
  assert.equal(clip('😀'.repeat(25), LIMITS.number), '😀'.repeat(20));
});

const day = () => ({ rid: 'r1', decisions: [], ncs: [], corrections: [], values: { 'pre.ster#3': { number: 'S'.repeat(21), value: '84' } } });

test('QA defect 6: an answer the server refused is marked NOT ACCEPTED on the answer itself', () => {
  const d = undoRefused(day(), [{ type: 'entry.set', message_id: 'm1', record_id: 'r1', reason_code: 'malformed', item_key: 'pre.ster', slot: 3 }]);
  assert.equal(d.refusedEntries['pre.ster#3'].reason_code, 'malformed');
});

test('the refusal sentence is plain English the inspector can act on (no computer words)', () => {
  const s = refusalSentence('entry.set', 'malformed');
  assert.doesNotMatch(s, /entry\.set|malformed|server could not read/);
  assert.match(s, /NOT accepted/i);
  assert.match(refusalSentence('day.open', 'malformed'), /day/i);
});

test('the sync result carries which answer a refusal is about (item and row), so the phone can mark it', () => {
  const ob = new Outbox();
  const m = ob.add({ message_id: 'm1', type: 'entry.set', record_id: 'r1', payload: { item_key: 'pre.ster', slot: 3, number: 'S'.repeat(21), value: '84' } });
  const out = applyResults(ob, [m], { status: 200, body: { results: [{ message_id: 'm1', outcome: 'rejected', reason_code: 'malformed' }] } });
  assert.deepEqual(out.refused[0], { type: 'entry.set', message_id: 'm1', record_id: 'r1', reason_code: 'malformed', item_key: 'pre.ster', slot: 3 });
});

// Integration (14 Nov 2026): form v2's boxes were written on the other branch, before fix-p2 gave the phone the server's limits. The join
// gives them the same rule: each takes no more than the server takes (QA defect 6), checked here against the server's own code.
const corrective = readFileSync(new URL('../backend/ledger/corrective.py', import.meta.url), 'utf8');
const disease = readFileSync(new URL('../backend/ledger/disease.py', import.meta.url), 'utf8');

test('form v2 boxes: the phone limits are the server limits', () => {
  assert.ok(Number.isInteger(LIMITS.lotSpeciesOther) && Number.isInteger(LIMITS.lotDefects) && Number.isInteger(LIMITS.lotAction), 'lot v2 limits missing');
  assert.match(sync, new RegExp(`"species_other": ${LIMITS.lotSpeciesOther},`));
  assert.match(sync, new RegExp(`"lk": ${LIMITS.lot},`));
  assert.match(sync, new RegExp(`"defects": ${LIMITS.lotDefects},`));
  assert.match(sync, new RegExp(`"action": ${LIMITS.lotAction}\\}`));
  assert.match(corrective, new RegExp(`text\\(p\\.get\\("action"\\) or "", ${LIMITS.caAction}\\)`));
  assert.match(corrective, new RegExp(`text\\(p\\.get\\("person_responsible"\\) or "", ${LIMITS.caPerson}\\)`));
  assert.match(corrective, new RegExp(`text\\(str\\(raw\\), ${LIMITS.value}\\)`));
  assert.match(disease, new RegExp(`species=\\(text\\(p\\.get\\("species"\\), ${LIMITS.caseShort}\\)`));
  assert.match(disease, new RegExp(`lot=\\(text\\(p\\.get\\("lot"\\), ${LIMITS.caseShort}\\)`));
  assert.match(disease, new RegExp(`clinical_signs=\\(text\\(p\\.get\\("clinical_signs"\\), ${LIMITS.caseLong}\\)`));
  assert.match(disease, new RegExp(`action_taken=\\(text\\(p\\.get\\("action_taken"\\), ${LIMITS.caseLong}\\)`));
});

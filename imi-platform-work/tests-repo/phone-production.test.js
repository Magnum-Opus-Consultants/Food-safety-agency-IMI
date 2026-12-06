// PRODUCTION on the web inspector page (build spec 29 Nov 2026): the messages, the rules and the words, written against the spec's
// contract (the message table and the definition JSON are fixed) and Louis's design (issues(), sbTab, detTab). The server with the new
// endpoints is not reachable from this test: everything here is the phone's own logic, with the server's answers faked. Invented data only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as P from '../frontend/lib/phone/production.mjs';
import { Outbox, applyResults, isUrgent, undoRefused, REASON_TEXT } from '../frontend/lib/phone/outbox.mjs';
import { answerName, prodLine, prodName, prodValueText, refusalSentence } from '../frontend/lib/phone/words.mjs';
import { KEPT_KEYS } from '../frontend/lib/phone/store.js';
import { messageOverBy } from '../frontend/lib/phone/limits.mjs';
import { DEF, SETUP_AB, LOW_AB } from './production-fixture.js';

const lines = P.linesOf(SETUP_AB);
const ctx = { def: DEF, lines };
// The payload exactly as the page sends it (app/phone/page.js act.setProd): {"item_key", "slot", "data"}.
const payload = (item_key, slot, data) => ({ item_key, slot, data });

// ---------------- the spec's message table: one example per item_key ----------------
test('one message per item_key, exactly the spec table', () => {
  const ex = {
    'prod.count': payload(P.K.count, P.countSlot(1, P.speciesIndex(DEF, 'Cattle')), P.countData(1, 'Cattle', '120').data),
    'prod.carcass_condemnation': payload(P.K.carcass, 1, P.carcassData(1, 'Cattle', 'Cysticercosis', '2', P.conditionsOf(DEF)).data),
    'prod.offal_condemnation': payload(P.K.offal, 1, P.offalData(1, 'Cattle', 'Livers', 'Fascioliasis', '3', P.offalItemsOf(DEF), P.conditionsOf(DEF)).data),
    'prod.post_mortem_done': payload(P.K.pm, 1, P.pmData(1, 'yes')),
    'prod.scheduled_check': payload(P.K.check, P.checkSlot(1, 1), P.checkData(1, 'ster1', 'yes', '84').data),
    'prod.stun_to_bleed': payload(P.K.stun, 1, P.stunData('Cattle', 45.21, 'timer').data),
    'prod.bleeding': payload(P.K.bleed, 1, P.bleedData('Cattle', 7.5, 'minutes').data),
    'prod.detained': payload(P.K.detained, 1, P.detainedData(' 112 ', 'Cattle', ' lesions in the liver ').data),
    'prod.notifiable': payload(P.K.notifiable, 1, P.notifiableData('suspected', 'Brucellosis')),
    'prod.complete': payload(P.K.complete, 1, P.completeData(true)),
  };
  assert.deepEqual(ex['prod.count'], { item_key: 'prod.count', slot: 101, data: { line: 1, species: 'Cattle', head: 120 } });
  assert.deepEqual(ex['prod.carcass_condemnation'].data, { line: 1, species: 'Cattle', condition: 'Cysticercosis', number: 2 });
  assert.deepEqual(ex['prod.offal_condemnation'].data, { line: 1, species: 'Cattle', item: 'Livers', condition: 'Fascioliasis', number: 3 });
  assert.deepEqual(ex['prod.post_mortem_done'].data, { line: 1, answer: 'yes' });
  assert.deepEqual(ex['prod.scheduled_check'], { item_key: 'prod.scheduled_check', slot: 101, data: { line: 1, check: 'ster1', ok: 'yes', value: 84 } });
  assert.deepEqual(ex['prod.stun_to_bleed'].data, { species: 'Cattle', seconds: 45.21, source: 'timer' });
  assert.deepEqual(ex['prod.bleeding'].data, { species: 'Cattle', value: 7.5, unit: 'minutes' });
  assert.deepEqual(ex['prod.detained'].data, { carcass_no: '112', species: 'Cattle', reason: 'lesions in the liver' });
  assert.deepEqual(ex['prod.notifiable'].data, { status: 'suspected', disease: 'Brucellosis' });
  assert.deepEqual(ex['prod.complete'].data, { done: true });
  for (const p of Object.values(ex)) {
    assert.deepEqual(Object.keys(p).sort(), ['data', 'item_key', 'slot'], 'nothing else in the payload');
    assert.ok(Number.isInteger(p.slot) && p.slot >= 1 && p.slot <= 9999);
    assert.ok(messageOverBy('entry.set', p) < 0, 'well inside one message');
  }
  // every number is a JSON number with at most 2 decimals; a typed comma goes as a dot
  assert.equal(JSON.stringify(P.checkData(1, 'bone1', 'no', '7,25').data.value), '7.25');
  assert.equal(JSON.stringify(P.stunData('Sheep', P.parseDec('12,5').value, 'typed').data), '{"species":"Sheep","seconds":12.5,"source":"typed"}');
});

test('removing a row is data null; undo of Production complete is data null; "none" rows', () => {
  assert.equal(P.completeData(false), null);
  assert.equal(P.countData(1, 'Cattle', '').data, null, 'a cleared head count removes the row');
  assert.deepEqual(P.noneData(2, 'Sheep'), { line: 2, species: 'Sheep', none: true });
  assert.equal(P.countData(1, 'Cattle', '0').data.head, 0, '0 is a count, recorded');
});

test('slots: count = line*100 + species index (definition order), check = line*100 + check index, post-mortem = line', () => {
  assert.equal(P.countSlot(2, P.speciesIndex(DEF, 'Pigs (porkers)')), 206);
  assert.equal(P.speciesIndex(DEF, 'Sheep'), 4);
  assert.equal(P.checkSlot(1, P.checksOf(DEF, 'medium').find((c) => c.id === 'bone2').index), 104);
  assert.equal(P.speciesIndex(DEF, 'Ostrich'), 0, 'a species not in the definition has no index');
});

test('the next free row: above every row this phone knows, removed rows not given again at once; full at 500', () => {
  assert.equal(P.nextFreeSlot({}, P.K.carcass), 1);
  assert.equal(P.nextFreeSlot({ 'prod.carcass_condemnation#1': {}, 'prod.carcass_condemnation#2': null, 'prod.offal_condemnation#7': {} }, P.K.carcass), 3);
  const full = {};
  for (let s = 1; s <= 500; s += 1) full[`prod.stun_to_bleed#${s}`] = { seconds: 1 };
  assert.equal(P.nextFreeSlot(full, P.K.stun), null);
  full['prod.stun_to_bleed#17'] = null;
  assert.equal(P.nextFreeSlot(full, P.K.stun), 17);
});

// ---------------- numbers ----------------
test('typed readings: whole number or at most 2 decimals, a comma or a dot; more decimals refused, never rounded', () => {
  assert.deepEqual(P.parseDec('7,25'), { value: 7.25, err: null });
  assert.deepEqual(P.parseDec(' 84 '), { value: 84, err: null });
  assert.equal(P.parseDec('7,255').err, 'too_many_decimals');
  assert.equal(P.parseDec('abc').err, 'not_a_number');
  assert.equal(P.parseDec('−2').value, -2, 'a phone keyboard minus');
  assert.equal(P.countData(1, 'Cattle', '12.5').err, P.WHOLE_BAD);
  assert.equal(P.countData(1, 'Cattle', '100001').err, 'At most 100 000');
  assert.equal(P.carcassData(1, 'Cattle', 'Cysticercosis', '0', P.conditionsOf(DEF)).err.startsWith('The number'), true, 'a condemnation needs 1 or more');
  assert.match(P.carcassData(1, 'Cattle', 'Not a condition', '1', P.conditionsOf(DEF)).err, /condition/);
  assert.match(P.offalData(1, 'Cattle', 'Feet', 'Fever', '1', P.offalItemsOf(DEF), P.conditionsOf(DEF)).err, /offal item/);
});

test('the stopwatch is rounded UP to 0,01 s (Louis 12 Nov 2026: 10,01 s is flagged; Codex: 60,00000001 s stays over)', () => {
  assert.equal(P.ceil2(10.001), 10.01);
  assert.equal(P.ceil2(45.2), 45.2);
  assert.equal(P.ceil2(60.00000001), 60.01);
  assert.equal(P.stunOver(DEF, P.ceil2(60.00000001)), true);
  assert.equal(P.stunOver(DEF, 60), false, '60 s is within "60 seconds at most"');
  assert.equal(P.fmtSec(P.ceil2(4.567)), '4,57 s');
});

test('stun-to-bleed and bleeding: the limits of the definition, the flags, the spec ranges', () => {
  assert.equal(P.stunTypedResult(DEF, '61').text, '61,00 s: OVER the limit of 60 s');
  assert.equal(P.stunTypedResult(DEF, '59,99').text, '59,99 s: within 60 s');
  assert.equal(P.stunTypedResult(DEF, '1,234').text, P.PREC_BAD);
  assert.equal(P.stunData('Cattle', 601, 'typed').err, 'At most 600 seconds');
  assert.equal(P.stunData('Cattle', 0, 'typed').err, 'Type the seconds as a number above 0');
  assert.equal(P.bleedTypedResult(DEF, 'Cattle', '7,5').text, '7,5 minutes: BELOW 8 minutes (flagged)');
  assert.equal(P.bleedTypedResult(DEF, 'Calves', '6').text, '6 minutes: 6 minutes or more');
  assert.equal(P.bleedTypedResult(DEF, 'Goats', '2').text, '2 minutes: no limit for Goats in regulation 75 (to be confirmed)');
  assert.equal(P.bleedFlag(DEF, 'Goats', 0.5), false, 'goats: no limit, no flag');
  assert.equal(P.bleedData('Sheep', 121, 'minutes').err, 'At most 120 minutes');
  assert.deepEqual(P.stunNcPrefill(DEF, 'Pigs (porkers)', 61.5),
    { area: 'Stunning', category: 'Animal welfare', description: 'Stun-to-bleed 61,50 s on Pigs, limit 60 s (red meat regulation 74(1)).' });
  assert.deepEqual(P.bleedNcPrefill(DEF, 'Cattle', 7.5), { area: 'Bleeding', category: 'Animal welfare', description: 'Bleeding time 7,5 minutes on Cattle, below 8 minutes.' });
});

test('units: the regulation\'s ratio from the hint (600 sheep = 100 units, not 100,02); the design\'s count text', () => {
  assert.equal(P.unitFactor(DEF, 'Sheep'), 1 / 6);
  assert.equal(P.unitFactor(DEF, 'Calves'), 0.5);
  const vals = { 'prod.count#101': { line: 1, species: 'Cattle', head: 10 }, 'prod.count#104': { line: 1, species: 'Sheep', head: 600 } };
  assert.equal(P.countText(DEF, vals, 1, ['Cattle', 'Sheep']), '610 head = 110 units');
  assert.equal(P.oneCount(DEF, 3, 'Sheep'), '3 head = 0,5 units');
  assert.equal(P.oneCount(DEF, 6, 'Sheep'), '6 head = 1 unit');
  assert.equal(P.fmtNum(123456.5), '123 456,5');
  const noHint = { species: [{ code: 'X', label: 'X', unit_factor: 0.25, unit_hint: '' }] };
  assert.equal(P.unitFactor(noHint, 'X'), 0.25, 'without a readable hint the unit_factor counts');
});

// ---------------- issues(): the design's list, before "Production complete" ----------------
const tier = P.tierOf(SETUP_AB);
test('issues: nothing recorded yet', () => {
  assert.deepEqual(P.issues({ def: DEF, tier, lines, vals: {} }), ['Nothing recorded yet: enter the slaughter count for at least one line. ("None condemned" is recorded when you tap it.)']);
});

test('issues: per line and species, as the design names them', () => {
  const vals = {
    'prod.count#101': { line: 1, species: 'Cattle', head: 2 },
    'prod.carcass_condemnation#1': { line: 1, species: 'Cattle', condition: 'Cysticercosis', number: 3 },
    'prod.offal_condemnation#1': { line: 1, species: 'Sheep', item: 'Livers', condition: 'Fascioliasis', number: 1 },
    'prod.carcass_condemnation#2': { line: 2, species: 'Pigs (porkers)', none: true },
  };
  const drafts = { heads: {}, '1|Cattle': { c: { cond: 'Fever', n: '' }, o: { item: '', cond: '', n: '' } } };
  const out = P.issues({ def: DEF, tier, lines, vals, drafts });
  assert.deepEqual(out, [
    'Line 1 · Cattle: a carcass entry is not added yet. Tap "Add carcasses" or "Clear".',
    'Line 1 · Cattle: more whole carcasses condemned (3) than slaughtered (2).',
    'Line 1 · Sheep: condemnations recorded but no sheep slaughtered.',
    'Line 1: answer the checks that are due.',
    'Pig line: enter the slaughter count. "None condemned today" is already recorded.',
    'Pig line: answer the checks that are due.',
  ]);
  const bad = P.issues({ def: DEF, tier, lines, vals, drafts: { heads: { '1|Sheep': '1,5' } } });
  assert.ok(bad.includes('Line 1: a number is not valid (whole numbers, 0 or more).'));
});

test('issues: low tier asks the post-mortem question; checks answered and counts in order leave nothing open', () => {
  const low = P.linesOf(LOW_AB);
  const vals = { 'prod.count#101': { line: 1, species: 'Cattle', head: 12 } };
  assert.deepEqual(P.issues({ def: DEF, tier: 'low', lines: low, vals }), ['Line 1: answer the post-mortem question.']);
  assert.deepEqual(P.issues({ def: DEF, tier: 'low', lines: low, vals: { ...vals, 'prod.post_mortem_done#1': { line: 1, answer: 'no' } } }), []);
  const med = { 'prod.count#101': { line: 1, species: 'Cattle', head: 12 } };
  for (const c of P.checksOf(DEF, 'medium')) med[`prod.scheduled_check#${100 + c.index}`] = { line: 1, check: c.id, ok: 'yes', value: null };
  assert.deepEqual(P.issues({ def: DEF, tier: 'medium', lines: [lines[0]], vals: med }), []);
  // a check the definition marks as not due is not asked for
  const def2 = { ...DEF, checks: { ...DEF.checks, medium: DEF.checks.medium.map((c) => ({ ...c, due: c.id.endsWith('1') })) } };
  const half = { 'prod.count#101': { line: 1, species: 'Cattle', head: 12 }, 'prod.scheduled_check#101': { line: 1, check: 'ster1', ok: 'no', value: 80 },
    'prod.scheduled_check#102': { line: 1, check: 'bone1', ok: 'yes', value: 3 } };
  assert.deepEqual(P.issues({ def: def2, tier: 'medium', lines: [lines[0]], vals: half }), []);
});

test('the part state on the day screen: Locked / Done / In progress / Not started', () => {
  assert.equal(P.partState(true, { 'prod.complete#1': { done: true } }), 'locked');
  assert.equal(P.partState(false, { 'prod.complete#1': { done: true } }), 'done');
  assert.equal(P.partState(false, { 'prod.count#101': { line: 1, species: 'Cattle', head: 1 } }), 'progress');
  assert.equal(P.partState(false, {}), 'todo');
  assert.equal(P.partState(false, {}, true), 'progress', 'a vet\'s decision entered counts as started');
});

test('species of a line: set-up order, then species added here, then species with entries; the dot', () => {
  const vals = { 'prod.count#106': { line: 1, species: 'Pigs (porkers)', head: 4 } };
  assert.deepEqual(P.lineSpecies(DEF, lines[0], vals, ['Goats']), ['Cattle', 'Sheep', 'Goats', 'Pigs (porkers)']);
  assert.equal(P.speciesHasEntries(DEF, vals, 1, 'Pigs (porkers)', {}), true);
  assert.equal(P.speciesHasEntries(DEF, vals, 1, 'Cattle', { '1|Cattle': { c: { cond: '', n: '3' }, o: {} } }), true, 'a started draft shows the dot');
  assert.equal(P.speciesHasEntries(DEF, vals, 1, 'Sheep', {}), false);
});

// ---------------- what the phone shows: its own rows merged with the server's ----------------
test('the server\'s Production rows are read from its picture; this phone\'s waiting rows stay on top', () => {
  assert.equal(P.serverProdValues({ values: { 'pre.soap#1': { answer: 'yes' } } }), null, 'a picture without Production rows');
  const snap = { values: { 'pre.soap#1': { answer: 'yes' } }, production: { values: { 'prod.count#101': { line: 1, species: 'Cattle', head: 7 } },
    entries: [{ item_key: 'prod.bleeding', slot: 2, data: { species: 'Cattle', value: 9, unit: 'minutes' } }] } };
  const sv = P.serverProdValues(snap);
  assert.deepEqual(Object.keys(sv).sort(), ['prod.bleeding#2', 'prod.count#101']);
  assert.deepEqual(Object.keys(P.serverProdValues({ values: { 'prod.complete#1': { done: true } } })), ['prod.complete#1']);
  const local = { 'prod.count#101': { line: 1, species: 'Cattle', head: 9 }, 'prod.carcass_condemnation#3': null };
  const m = P.mergeProd(local, sv, new Set(['prod.count#101']));
  assert.equal(m['prod.count#101'].head, 9, 'the waiting row stays');
  assert.equal(m['prod.bleeding#2'].value, 9, 'another inspector\'s row is shown');
  assert.equal(m['prod.carcass_condemnation#3'], null, 'a row removed here and not listed by the server stays removed');
  assert.equal(P.mergeProd(local, sv, new Set())['prod.count#101'].head, 7, 'answered: the server\'s row counts');
  assert.deepEqual(Object.keys(P.shownValues(m)).sort(), ['prod.bleeding#2', 'prod.count#101']);
});

// The server's own Production summary (record_state["production"], backend/ledger/production.py production_summary), as written 29 Nov 2026.
const SUMMARY = {
  definition: { code: 'RM-PRODUCTION', version_no: 1 }, tier: 'medium', state: 'done', started: true,
  lines: [{ line: 1, name: 'Line 1', post_mortem_done: null, units: 130,
    species: [
      { species: 'Cattle', head: 120, units: 120, carcass: { total: 2, none: false, rows: [{ slot: 1, condition: 'Cysticercosis', number: 2, notifiable: false }] },
        offal: { total: 0, none: true, rows: [] }, has_entries: true, flags: [] },
      { species: 'Sheep', head: 60, units: 10, carcass: { total: 0, none: true, none_slot: 4, rows: [] },
        offal: { total: 3, none: false, rows: [{ slot: 2, item: 'Livers', condition: 'Fascioliasis', number: 3 }] }, has_entries: true, flags: [] }],
    checks: [{ check: 'ster1', name: 'Sterilizer 82 °C or more', when: '08:00', unit: '°C', ok: 'yes', value: 84 }, { check: 'bone1', ok: null, value: null },
      { check: 'ster2', ok: 'no', value: null }, { check: 'bone2', ok: null, value: null }] }],
  stun_to_bleed: [{ slot: 1, species: 'Cattle', seconds: 61, source: 'typed', flags: ['over_limit'] }],
  bleeding: [{ slot: 1, species: 'Cattle', value: 7.5, unit: 'minutes', limit: 8, flags: ['below_minimum'] }],
  detained: { open: 0, decided: 1, items: [{ slot: 1, entry_id: 'e-1', carcass_no: '112', species: 'Cattle', reason: 'lesions', decided: true, decision: 'Passed' }] },
  notifiable: { answer: { status: 'suspected', disease: 'Brucellosis', at: '2026-11-29T10:00:00+02:00' }, raised: true, from_condemnations: [] },
  complete: { done: true, at: '2026-11-29T15:02:00+02:00', by: 'Inspector (invented)' }, issues: [], flags_count: 2,
};

test('the server\'s Production summary is read back into rows (another inspector\'s work shows on this phone)', () => {
  const v = P.serverProdValues({ values: {}, production: SUMMARY }, DEF);
  assert.deepEqual(v['prod.count#101'], { line: 1, species: 'Cattle', head: 120 });
  assert.deepEqual(v['prod.count#104'], { line: 1, species: 'Sheep', head: 60 });
  assert.deepEqual(v['prod.carcass_condemnation#1'], { line: 1, species: 'Cattle', condition: 'Cysticercosis', number: 2 });
  assert.deepEqual(v['prod.carcass_condemnation#4'], { line: 1, species: 'Sheep', none: true }, 'a "none" row with its row number');
  assert.equal(Object.values(v).filter((x) => x.none).length, 1, 'a "none" row without its row number is not made up');
  assert.deepEqual(v['prod.offal_condemnation#2'], { line: 1, species: 'Sheep', item: 'Livers', condition: 'Fascioliasis', number: 3 });
  assert.deepEqual(v['prod.scheduled_check#101'], { line: 1, check: 'ster1', ok: 'yes', value: 84 });
  assert.deepEqual(v['prod.scheduled_check#103'], { line: 1, check: 'ster2', ok: 'no', value: null }, 'the check index is its place in the tier\'s list');
  assert.equal(v['prod.scheduled_check#102'], undefined, 'an unanswered check is no row');
  assert.deepEqual(v['prod.stun_to_bleed#1'], { species: 'Cattle', seconds: 61, source: 'typed' });
  assert.deepEqual(v['prod.bleeding#1'], { species: 'Cattle', value: 7.5, unit: 'minutes' });
  assert.deepEqual(v['prod.detained#1'], { carcass_no: '112', species: 'Cattle', reason: 'lesions' });
  assert.deepEqual(v['prod.notifiable#1'], { status: 'suspected', disease: 'Brucellosis' });
  assert.deepEqual(v['prod.complete#1'], { done: true });
  assert.equal(P.completedAt({ server: { production: SUMMARY } }), '2026-11-29T15:02:00+02:00');
  assert.equal(P.completedAt({ prodAt: { 'prod.complete#1': '2026-11-29T14:00:00+02:00' } }), '2026-11-29T14:00:00+02:00', 'else when this phone recorded it');
  const issues = P.issues({ def: DEF, tier: 'medium', lines: [lines[0]], vals: v });
  assert.deepEqual(issues, ['Line 1: answer the checks that are due.'], 'the phone\'s list agrees with the server\'s rows');
  assert.equal(P.serverProdValues({ production: { definition: null, state: 'not_started', lines: [] } }), null, 'no definition on the server: nothing claimed');
  assert.deepEqual(P.serverProdValues({ production: { definition: { version_no: 1 }, state: 'not_started', lines: [], complete: null } }, DEF), {});
});

test('the definition\'s own texts are used when it carries them (else the design\'s)', () => {
  assert.equal(P.notifQuestion(DEF), 'Suspected or confirmed notifiable disease found during inspection?');
  assert.equal(P.notifQuestion({ ...DEF, notifiable_question: 'Q?' }), 'Q?');
  assert.equal(P.triggerNote(DEF), 'A condemnation of Brucellosis, Lumpy Skin Disease, Swine Fever or Tuberculosis raises the same alert by itself (trigger list to be confirmed).');
  assert.equal(P.triggerNote({ ...DEF, notifiable_trigger_note: 'N.' }), 'N.');
  assert.equal(P.bleedNoLimitNote(DEF), 'Goats are not named in regulation 75: no limit is applied to them until confirmed.');
  assert.equal(P.bleedNoLimitNote({ ...DEF, limits: { ...DEF.limits, bleed_no_limit_note: 'G.' } }), 'G.');
});

test('the vet\'s decision is the EXISTING vet.marked: only its own keys, always entered by the inspector for the vet', () => {
  const vet = readFileSync(new URL('../backend/ledger/vet.py', import.meta.url), 'utf8');
  const fields = (vet.match(/DECISION_FIELDS = \(([^)]*)\)/) || [])[1].match(/"([a-z_]+)"/g).map((x) => x.slice(1, -1));
  const marked = new Set([...(vet.match(/MARKED_KEYS = \{([^}]*)\}/) || [])[1].match(/"([a-z_]+)"/g).map((x) => x.slice(1, -1)), ...fields]);
  const p1 = P.vetMarkedPayload({ detentionEntryId: 'e-1', vetId: 'v-1', outcome: 'partially_condemned', portion: ' left hindquarter ', paperSigned: true });
  assert.deepEqual(p1, { detention_entry_id: 'e-1', vet_id: 'v-1', mode: 'inspector_for_vet', paper_signed: true, outcome: 'partially_condemned', portion: 'left hindquarter' });
  const p2 = P.vetMarkedPayload({ detentionMessageId: 'm-1', vetId: 'v-1', outcome: 'passed', paperSigned: false });
  assert.deepEqual(p2, { detention_message_id: 'm-1', vet_id: 'v-1', mode: 'inspector_for_vet', paper_signed: false, outcome: 'passed' });
  for (const p of [p1, p2]) for (const k of Object.keys(p)) assert.ok(marked.has(k), `${k} is a key vet.marked takes`);
  const outcomes = (readFileSync(new URL('../backend/ledger/models.py', import.meta.url), 'utf8').match(/VET_OUTCOMES = \[([^\]]*)\]/) || [])[1].match(/"([a-z_]+)"/g).map((x) => x.slice(1, -1));
  assert.deepEqual(P.VET_OUTCOMES.map(([k]) => k).sort(), outcomes.slice().sort(), 'the four outcomes of the server');
  assert.deepEqual(P.VET_OUTCOMES.map(([, w]) => w), ['Passed', 'Partially condemned', 'Condemned', 'Conditionally passed'], 'the design\'s words and order');
  assert.equal(P.vetMarkedReady({ outcome: 'partially_condemned', portion: '', vetId: 'v', paperSigned: true }), false, 'which portion is required');
  assert.equal(P.vetMarkedReady({ outcome: 'condemned', vetId: 'v', paperSigned: null }), false, 'the paper certificate question is required');
  assert.equal(P.vetMarkedReady({ outcome: 'condemned', vetId: 'v', paperSigned: false }), true);
});

test('the vets to pick: the set-up\'s list, else the day\'s, else the vets on the FSA people list', () => {
  assert.deepEqual(P.vetsFor({ vets: [{ vet_id: 'a', display_name: 'Vet A (invented)' }] }, null, null), [{ vet_id: 'a', display_name: 'Vet A (invented)' }]);
  assert.deepEqual(P.vetsFor({}, { vets: [{ person_id: 'b', display_name: 'Vet B (invented)' }] }, null), [{ vet_id: 'b', display_name: 'Vet B (invented)' }]);
  const staff = { state: 'ok', people: [{ person_id: 'c', display_name: 'Insp C (invented)', role: 'inspector' }, { person_id: 'd', display_name: 'Vet D (invented)', role: 'inspector, veterinarian' }] };
  assert.deepEqual(P.vetsFor({}, {}, staff), [{ vet_id: 'd', display_name: 'Vet D (invented)' }]);
  assert.deepEqual(P.vetsFor(null, null, null), []);
  // the server's set-up list (orchestrator, 29 Nov 2026): the abattoir's vets with and without a login, {person_id, display_name, has_login}
  assert.deepEqual(P.vetsFor({ vets: [{ person_id: 'p1', display_name: 'Vet E (invented)', has_login: false }, { person_id: 'p2', display_name: 'Vet F (invented)', has_login: true }] }, null, staff),
    [{ vet_id: 'p1', display_name: 'Vet E (invented)' }, { vet_id: 'p2', display_name: 'Vet F (invented)' }], 'the set-up list wins over the FSA people list');
});

// ---------------- the outbox: urgency, refusals ----------------
test('a suspected or confirmed notifiable disease in Production goes first, as the Morning\'s does', () => {
  const m = (data) => ({ type: 'entry.set', record_id: 'r', payload: payload(P.K.notifiable, 1, data) });
  assert.equal(isUrgent(m({ status: 'suspected', disease: 'Brucellosis' })), true);
  assert.equal(isUrgent(m({ status: 'confirmed', disease: '' })), true);
  assert.equal(isUrgent(m({ status: 'none', disease: '' })), false);
  assert.equal(isUrgent({ type: 'entry.set', payload: payload(P.K.count, 101, { line: 1, species: 'Cattle', head: 1 }) }), false);
  assert.equal(isUrgent({ type: 'entry.set', payload: { item_key: 'am.notifiable', slot: 1, status: 'suspected' } }), true, 'the Morning unchanged');
});

test('a refused Production row is marked NOT ACCEPTED where it stands; a refused vet\'s decision too', () => {
  const ob = new Outbox();
  const sent = [ob.add({ message_id: 'm1', type: 'entry.set', record_id: 'r', payload: payload(P.K.count, 101, { line: 1, species: 'Cattle', head: 3 }) }, 'p:x'),
    ob.add({ message_id: 'm2', type: 'vet.marked', record_id: 'r', payload: { detention_message_id: 'd', vet_id: 'v', mode: 'inspector_for_vet', paper_signed: true, outcome: 'passed' } }, 'p:x')];
  const out = applyResults(ob, sent, { status: 200, body: { results: [{ message_id: 'm1', outcome: 'rejected', reason_code: 'instruction_active' },
    { message_id: 'm2', outcome: 'rejected', reason_code: 'not_a_vet' }] } });
  const day = { prod: { 'prod.count#101': { line: 1, species: 'Cattle', head: 3 } }, vetMarks: [{ message_id: 'm2', slot: 1, outcome: 'passed' }] };
  const d = undoRefused(day, out.refused);
  assert.deepEqual(d.refusedEntries['prod.count#101'], { reason_code: 'instruction_active', message_id: 'm1' });
  assert.equal(d.vetMarks[0].refused, 'not_a_vet');
  assert.equal(ob.items.length, 0, 'answered: out of the outbox, never sent again');
  assert.match(REASON_TEXT.not_a_vet, /vet/);
  assert.match(refusalSentence('entry.set', 'record_closed', REASON_TEXT.record_closed, 'prod.count'), /The day is closed: nothing more can be recorded in Production/);
  assert.match(refusalSentence('entry.set', 'record_closed', REASON_TEXT.record_closed, 'pre.soap'), /Morning is closed/, 'the Morning unchanged');
  assert.match(refusalSentence('vet.marked', 'not_a_vet', REASON_TEXT.not_a_vet), /^The vet's decision was NOT accepted by FSA\. Pick the vet/);
});

test('the store keeps the production definition (and the sign-out leaves it, as the forms)', () => {
  assert.ok(KEPT_KEYS.includes('prodDefs'));
  const page = readFileSync(new URL('../frontend/app/phone/page.js', import.meta.url), 'utf8');
  assert.match(page, /S\.delMany\(\['auth', 'pin', 'pinFails', 'setup', 'staffList'\]\)/, 'the sign-out list is unchanged: prodDefs stays');
  assert.match(page, /production\/definition\?species_group=\$\{encodeURIComponent\(grp\)\}/, 'the definition is fetched by species group');
  assert.match(page, /enqueue\('entry\.set', \{ item_key, slot, data \}/, 'the one Production message shape');
  assert.doesNotMatch(page, /probe:/, 'the slice 1 test count is gone');
});

// ---------------- the definition (data) ----------------
test('the definition: kept offline, fetched again when the set-up names a newer version', () => {
  assert.equal(P.defLooksRight(DEF), true);
  assert.equal(P.defLooksRight({ detail: 'not found' }), false);
  assert.equal(P.conditionsOf(DEF).length, 49, 'the design\'s 48 Schedule 8 conditions + Other');
  assert.equal(P.offalItemsOf(DEF).length, 11);
  assert.equal(P.conditionsOf({ conditions: { groups: [{ g: 'A', items: ['x', 'y'] }, { g: 'B', items: ['z'] }] } }).length, 3, 'a grouped list too');
  assert.equal(P.defNeedsFetch({}, {}, 'red_meat'), true);
  assert.equal(P.defNeedsFetch({ red_meat: DEF }, {}, 'red_meat'), false);
  assert.equal(P.defNeedsFetch({ red_meat: DEF }, { forms: { 'RM-PRODUCTION': { version_no: 2 } } }, 'red_meat'), true);
  assert.equal(P.defNeedsFetch({ red_meat: DEF }, { production_definitions: { red_meat: { version_no: 1 } } }, 'red_meat'), false);
  assert.equal(P.tierOf({ tier: 'high' }), 'high');
  assert.equal(P.tierOf({}), 'low', 'an older set-up without the tier');
  assert.deepEqual(P.linesOf({ lines: [{ name: 'A', species: ['Cattle'] }, { line_no: 5, name: 'B', species: [] }] }).map((l) => l.line_no), [1, 5]);
  assert.deepEqual(P.checksOf(DEF, 'low'), []);
  assert.deepEqual(P.checksOf(DEF, 'high').map((c) => c.id), ['ster', 'bone', 'thermo', 'disp']);
});

// ---------------- the words (the server writes the same lines for the manager's ledger) ----------------
test('every Production line in plain words', () => {
  const W = (k, s, d) => prodLine(k, s, d, ctx);
  assert.equal(W(P.K.count, 101, { line: 1, species: 'Cattle', head: 120 }), 'Line 1 · Cattle, slaughtered: 120 head = 120 units');
  assert.equal(W(P.K.count, 206, { line: 2, species: 'Pigs (porkers)', head: 8 }), 'Pig line · Pigs, slaughtered: 8 head = 2 units');
  assert.equal(W(P.K.carcass, 3, { line: 1, species: 'Cattle', condition: 'Cysticercosis', number: 2 }), 'Line 1 · Cattle, whole carcasses condemned: 2 × Cysticercosis');
  assert.equal(W(P.K.carcass, 4, { line: 1, species: 'Sheep', none: true }), 'Line 1 · Sheep: No carcasses condemned today');
  assert.equal(W(P.K.offal, 1, { line: 1, species: 'Cattle', item: 'Livers', condition: 'Fascioliasis', number: 3 }), 'Line 1 · Cattle, offal condemned: 3 × Livers · Fascioliasis');
  assert.equal(W(P.K.offal, 2, { line: 2, species: 'Pigs (porkers)', none: true }), 'Pig line · Pigs: No offal condemned today');
  assert.equal(W(P.K.pm, 1, { line: 1, answer: 'yes' }), 'Line 1: Post-mortem inspection done on all carcasses on this line today: Yes');
  assert.equal(W(P.K.check, 101, { line: 1, check: 'ster1', ok: 'yes', value: 84 }), 'Line 1: Sterilizer 82 °C or more (08:00): OK, 84 °C');
  assert.equal(W(P.K.check, 204, { line: 2, check: 'disp', ok: 'no', value: null }), 'Pig line: Dispatch check (Per load · next 14:00): Not OK');
  assert.equal(W(P.K.stun, 2, { species: 'Cattle', seconds: 61, source: 'timer' }), 'Stun-to-bleed sample 2: Cattle 61,00 s (stopwatch): OVER the limit of 60 s');
  assert.equal(W(P.K.stun, 3, { species: 'Sheep', seconds: 12.5, source: 'typed' }), 'Stun-to-bleed sample 3: Sheep 12,50 s (typed): OK');
  assert.equal(W(P.K.bleed, 1, { species: 'Cattle', value: 7.5, unit: 'minutes' }), 'Bleeding time sample 1: Cattle 7,5 minutes: BELOW 8 minutes: flagged');
  assert.equal(W(P.K.bleed, 2, { species: 'Goats', value: 3, unit: 'minutes' }), 'Bleeding time sample 2: Goats 3 minutes: no limit set');
  assert.equal(W(P.K.detained, 1, { carcass_no: '112', species: 'Cattle', reason: 'lesions in the liver' }), 'Detained for the vet 1: carcass 112 · Cattle: lesions in the liver');
  assert.equal(W(P.K.notifiable, 1, { status: 'suspected', disease: 'Brucellosis' }), 'Notifiable disease (Production): Suspected: Brucellosis');
  assert.equal(W(P.K.notifiable, 1, { status: 'none', disease: '' }), 'Notifiable disease (Production): None');
  assert.equal(W(P.K.complete, 1, { done: true }), 'Production complete');
  assert.equal(W(P.K.complete, 1, null), 'Production complete: undone (not complete)');
  assert.equal(W(P.K.carcass, 3, null), 'Whole carcasses condemned (row 3): removed');
  assert.equal(W(P.K.count, 104, null), 'Line 1 · Sheep, slaughtered: removed', 'a removed count is still named by its slot');
  // without the definition and the set-up the names still read
  assert.equal(prodLine(P.K.count, 101, { line: 1, species: 'Cattle', head: 5 }), 'Line 1 · Cattle, slaughtered: 5 head');
  assert.equal(prodValueText(P.K.stun, { species: 'Cattle', seconds: 5, source: 'typed' }), 'Cattle 5,00 s (typed)');
  // the phone's "Not accepted" and "changed on the server" lines name Production rows in the same words
  assert.equal(answerName(null, 'prod.count#101', ctx), 'Line 1 · Cattle, slaughtered');
  assert.equal(answerName(null, 'prod.stun_to_bleed#4', ctx), 'Stun-to-bleed sample 4');
  assert.equal(prodName(P.K.notifiable, 1, null, ctx), 'Notifiable disease (Production)');
  for (const k of P.PROD_ITEM_KEYS) assert.doesNotMatch(prodName(k, 101, null, ctx), /prod\./, `${k}: no computer key in the words`);
});

// ---------------- the manager page ----------------
test('the manager page: the day\'s Production state and totals from the server\'s day list', () => {
  const row = { production: { state: 'done', totals: { head: 610, units: 110, carcasses: 3, offal: 4 }, completed_at: '2026-11-29T15:02:00+02:00', detained_open: 1,
    flags: ['condemned more than slaughtered: Line 1 · Cattle'] } };
  const p = P.managerProduction(row);
  assert.equal(p.word, 'Done');
  assert.equal(p.totals, '610 head = 110 units · carcasses condemned 3 · offal condemned 4');
  assert.equal(p.detainedOpen, 1);
  assert.deepEqual(p.flags, ['condemned more than slaughtered: Line 1 · Cattle']);
  assert.equal(P.managerProduction({ production: { state: 'in_progress' } }).word, 'In progress');
  assert.equal(P.managerProduction({ production: { state: 'not_started' } }).word, 'Not started');
  assert.equal(P.managerProduction({ production: { state: 'locked' } }).word, 'Locked');
  assert.equal(P.managerProduction({ instruction_active: true }).word, 'Locked', 'an older server: the instruction says Locked');
  assert.equal(P.managerProduction({}), null, 'an older server and no instruction: nothing is claimed');
});

test('the manager page reads the server\'s own day-list row (backend/ledger/production.py manager_line)', () => {
  const row = { production: { state: 'in_progress', complete_at: null, head_by_species: { Cattle: 120, Sheep: 60, 'Pigs (porkers)': 8 }, units: 132,
    carcass_condemned: 2, offal_condemned: 3, flags_count: 2, detained_open: 1, detained_decided: 0, notifiable_raised: true, issues_count: 6,
    issues: ['Line 1: answer the checks that are due.', 'Pig line: answer the checks that are due.'] } };
  const p = P.managerProduction(row);
  assert.equal(p.word, 'In progress');
  assert.equal(p.totals, '188 head = 132 units · carcasses condemned 2 · offal condemned 3');
  assert.equal(p.bySpecies, 'Cattle 120 · Sheep 60 · Pigs 8');
  assert.equal(p.flagsCount, 2);
  assert.equal(p.notifiable, true);
  assert.equal(p.detainedOpen, 1);
  assert.deepEqual(p.issues, row.production.issues);
  assert.equal(p.issuesCount, 6);
  const done = P.managerProduction({ production: { state: 'done', complete_at: '2026-11-29T15:02:00+02:00', head_by_species: { Cattle: 10 }, units: 10, carcass_condemned: 0, offal_condemned: 0, flags_count: 0, detained_open: 0, issues: [] } });
  assert.equal(done.completedAt, '2026-11-29T15:02:00+02:00');
  assert.deepEqual(done.issues, [], 'a day that is done shows no open items');
  assert.equal(P.managerProduction({ production: { state: 'not_started' } }).totals, '', 'nothing recorded: no totals');
});

// Found by the preview test of 29 Nov 2026: the server's record state gives production.values as a LIST of rows.
test("the server's production.values as built: a list of rows {item_key, slot, data}, all taken", () => {
  const v = P.serverProdValues({ production: { state: 'in_progress', values: [
    { item_key: 'prod.count', slot: 101, data: { line: 1, species: 'Cattle', head: 30 } },
    { item_key: 'prod.stun_to_bleed', slot: 1, data: { species: 'Cattle', seconds: 75.25, source: 'timer' } },
    { item_key: 'prod.detained', slot: 1, data: { carcass_no: 'C-1', species: 'Cattle', reason: 'Abscess (invented)' } },
  ] } });
  assert.deepEqual(Object.keys(v).sort(), ['prod.count#101', 'prod.detained#1', 'prod.stun_to_bleed#1']);
  assert.equal(v['prod.count#101'].head, 30);
});

// The PHONE's Morning rules (frontend/lib/rules/morning.mjs) against the SAME vectors as the server's rules.
// Includes the agreement block: the phone's fingerprint of every day must equal the server's, byte for byte.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as R from '../frontend/lib/rules/morning.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const V = JSON.parse(readFileSync(join(root, 'shared/rules-vectors.json'), 'utf8'));
const FORM = JSON.parse(readFileSync(join(root, 'backend/formdefs/data/RM-MORNING-v1.json'), 'utf8'));
const clone = (o) => JSON.parse(JSON.stringify(o));

function dayValues(c) {
  const values = 'replace_values' in c ? clone(c.replace_values) : clone(V.base_day.values);
  for (const [k, v] of Object.entries(c.patch || {})) { if (v === null) delete values[k]; else values[k] = v; }
  return values;
}
function apply(values, patch) {
  const out = clone(values);
  for (const [k, v] of Object.entries(patch || {})) { if (v === null) delete out[k]; else out[k] = v; }
  return out;
}
const sha = (s) => createHash('sha256').update(s, 'utf8').digest('hex');

test('R1 parse vectors', () => {
  for (const [text, want, err] of V.parse) assert.deepEqual(R.parseReading(text), [want, err], JSON.stringify(text));
});

test('R1 judge vectors (exactly on the limit is OK)', () => {
  for (const b of V.judge) for (const [v, want] of b.cases) assert.equal(R.judge(v, b.direction, b.limit), want, `${v} vs ${b.direction} ${b.limit}`);
});

test('R6 lot vectors', () => {
  for (const c of V.lots) { const g = R.lotEval(c.lot); assert.deepEqual([g.ok, g.msg], [c.ok, c.msg]); }
});

test('R2 to R8 day vectors', () => {
  for (const c of V.days) {
    const ev = R.evaluate(FORM, V.base_day.chillers, dayValues(c));
    const e = c.expect;
    for (const k of ['complete', 'fails', 'missing', 'am_missing', 'photo_wanted', 'am_problems']) if (k in e) assert.deepEqual(ev[k], e[k], `${c.name}: ${k}`);
    for (const w of e.missing_includes || []) assert.ok(ev.missing.includes(w), `${c.name}: missing ${w}`);
    for (const [verdict, reasons, code] of e.decide || []) assert.equal(R.decideCheck(verdict, reasons, ev), code, `${c.name}: ${verdict}`);
  }
});

test('R12 stale vectors', () => {
  const base = dayValues({ patch: {} });
  for (const c of V.stale) {
    const decided = apply(base, c.decided_on);
    const h = sha(R.canonicalFacts(FORM, 2, decided));
    assert.equal(sha(R.canonicalFacts(FORM, 2, apply(decided, c.now))) !== h, c.stale, c.name);
    if (c.back !== null) assert.equal(sha(R.canonicalFacts(FORM, 2, apply(decided, c.back))) !== h, c.stale_after_back, c.name);
  }
});

test('R13/R14 production probe vectors', () => {
  for (const c of V.probe) {
    const g = R.productionProbe(c.latest, c.stale);
    assert.equal(g.outcome, c.outcome);
    if (c.outcome === 'rejected') assert.equal(g.reason, c.reason); else assert.deepEqual(g.warnings, c.warnings);
  }
});

test('the phone fingerprint equals the server fingerprint for every day (agreement block)', () => {
  assert.ok(V.agreement, 'no agreement block');
  for (const c of V.days) assert.equal(sha(R.canonicalFacts(FORM, V.base_day.chillers, dayValues(c))), V.agreement[c.name], c.name);
});

test('an ante-mortem answer becomes a failed item by form data only (same as the server)', () => {
  const form = clone(FORM);
  for (const i of form.items) if (i.item_key === 'am.dead') i.fail_value = 'yes';
  const ev = R.evaluate(form, 2, dayValues({ patch: { 'am.dead#1': { answer: 'yes' } } }));
  assert.deepEqual(ev.fails, ['Ante-mortem: Dead or dying in the pens? (Yes = problem): Yes']);
  assert.equal(R.decideCheck('may', '', ev), 'reasons_required');
});

test('every ante-mortem problem answer is a finding, not a failed item, and MAY needs no reason (same as the server)', () => {
  const ev = R.evaluate(FORM, 2, dayValues({ patch: { 'am.declaration#1': { answer: 'no' }, 'am.dead#1': { answer: 'yes' }, 'am.welfare#1': { answer: 'yes' }, 'am.water#1': { answer: 'no' } } }));
  assert.deepEqual(ev.am_problems, ['am.declaration#1', 'am.dead#1', 'am.welfare#1', 'am.water#1']);
  assert.deepEqual(ev.fails, []);
  assert.equal(ev.complete, true);
  assert.equal(R.decideCheck('may', '', ev), null);
  assert.equal(R.decideCheck('not', 'a reason', ev), null);
});

test('Louis Q4 (14 Nov 2026): a failed Critical form item no longer blocks MAY; it is an ordinary failed item (same as the server)', () => {
  const form = clone(FORM);
  for (const i of form.items) if (i.item_key === 'pre.soap') i.critical = true;
  const ev = R.evaluate(form, 2, dayValues({ patch: { 'pre.soap#1': { answer: 'no' } } }));
  assert.deepEqual(ev.fails, ['Soap at all hand-wash basins: No']);
  assert.ok(!('critical_fails' in ev));
  assert.equal(R.decideCheck('may', '', ev), 'reasons_required');
  assert.equal(R.decideCheck('may', 'a reason', ev), null);
  assert.equal(R.decideCheck('not', 'a reason', ev), null);
  assert.ok(!readFileSync(join(root, 'frontend/lib/rules/morning.mjs'), 'utf8').includes('critical_item_failed'));
});

test('the phone rules module touches no storage, network or clock', () => {
  const src = readFileSync(join(root, 'frontend/lib/rules/morning.mjs'), 'utf8');
  for (const bad of ['fetch(', 'localStorage', 'indexedDB', 'XMLHttpRequest', 'Date.now', 'new Date', 'parseFloat', 'Math.random']) {
    assert.ok(!src.includes(bad), `rules module must not use ${bad}`);
  }
});

// Codex round 2, finding E (14 Nov 2026): the 2-decimal cap is for NEW readings only (capture). A reading already accepted is read as
// before D7 (up to 4 decimals), so the evaluation and the fingerprint of a record do not change by an upgrade.
test('Codex r2 E: readings already accepted are read with the pre-D7 cap of 4 decimals (parse_stored vectors)', () => {
  assert.ok(V.parse_stored && V.parse_stored.length, 'no parse_stored vectors');
  for (const [text, want, err] of V.parse_stored) assert.deepEqual(R.parseReading(text, R.STORED_MAX_DECIMALS), [want, err], JSON.stringify(text));
});

test('Codex r2 E: a NEW reading of 81.999 is still refused where it is typed (the phone input uses the 2-decimal cap)', () => {
  assert.deepEqual(R.parseReading('81.999'), [null, 'too_many_decimals']);
  assert.equal(R.MAX_DECIMALS, 2);
});

// ---------------- form version 2 (design addendum 08; Louis's answers of 14 Nov 2026): the phone twin of the server's FormV2RuleTests ----------------
const FORM2 = JSON.parse(readFileSync(join(root, 'backend/formdefs/data/RM-MORNING-v2.json'), 'utf8'));
const V2 = V.v2 || {};
const v2Form = (s) => { const f = clone(FORM2); if (s !== undefined && s !== null) f.settings = s; return f; };
function v2Values(c) {
  const values = 'replace_values' in c ? clone(c.replace_values) : clone(V2.base_day.values);
  for (const [k, v] of Object.entries(c.patch || {})) { if (v === null) delete values[k]; else values[k] = v; }
  return values;
}

test('form v2: day vectors (R3, R4, R5, R8, R23)', () => {
  assert.ok(V2.days && V2.days.length, 'no v2 day vectors');
  for (const c of V2.days) {
    const ev = R.evaluate(v2Form(c.settings), V2.base_day.chillers, v2Values(c));
    const e = c.expect;
    for (const k of ['complete', 'fails', 'missing', 'am_missing', 'photo_wanted', 'am_problems', 'hints', 'lot_findings', 'short_readings']) if (k in e) assert.deepEqual(ev[k], e[k], `${c.name}: ${k}`);
    for (const w of e.missing_includes || []) assert.ok(ev.missing.includes(w), `${c.name}: missing ${w}`);
    for (const [verdict, reasons, code] of e.decide || []) assert.equal(R.decideCheck(verdict, reasons, ev), code, `${c.name}: ${verdict}`);
  }
});

test('form v2: lot vectors (R6 with last kill, species, permits, procedures)', () => {
  const li = FORM2.items.find((i) => i.item_key === 'am.lot');
  for (const c of V2.lots) { const g = R.lotEval(c.lot, li); assert.deepEqual([g.ok, g.msg], [c.ok, c.msg], c.name); }
});

test('form v2: stale vectors (R12, including the pinned site numbers)', () => {
  const base = v2Values({ patch: {} });
  for (const c of V2.stale) {
    const decided = apply(base, c.decided_on);
    const h = sha(R.canonicalFacts(v2Form(c.settings_decided), 2, decided));
    const now = apply(decided, c.now);
    assert.equal(sha(R.canonicalFacts(v2Form(c.settings_now !== undefined ? c.settings_now : c.settings_decided), 2, now)) !== h, c.stale, c.name);
  }
});

test('form v2: the phone fingerprint equals the server fingerprint for every v2 day (agreement block)', () => {
  assert.deepEqual(Object.keys(V2.agreement || {}).sort(), V2.days.map((c) => c.name).sort());
  for (const c of V2.days) assert.equal(sha(R.canonicalFacts(v2Form(c.settings), V2.base_day.chillers, v2Values(c))), V2.agreement[c.name], c.name);
});

test('a v1 day is judged by v1 whatever v2 says (no hints, no lot findings)', () => {
  const ev = R.evaluate(FORM, 2, dayValues({ patch: {} }));
  assert.equal(ev.complete, true);
  assert.deepEqual([ev.hints, ev.lot_findings], [[], []]);
});

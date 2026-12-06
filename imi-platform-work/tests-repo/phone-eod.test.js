// END OF DAY on the web inspector page (orchestrator's decision of 29 Nov 2026: the day closes at End of day on the app and the website;
// the Morning ends with the decision). The summary's lines in the app's words and order (imi-flutter end_of_day_screen.dart), and the
// close as the EXISTING signed morning.close. Invented data only; the server is faked (the day's picture is plain data).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { eodSummary } from '../frontend/lib/phone/eod.mjs';
import { DEF, SETUP_AB, LOW_AB } from './production-fixture.js';
import { BASE, FORM, makeDay, makeG } from './eod-fixture.js';

const hhmm = (iso) => (String(iso).match(/T(\d\d:\d\d)/) || [])[1] || '';

const lines = (o) => eodSummary({ day: o.day, form: FORM, g: o.g, def: DEF, abattoir: o.ab || SETUP_AB, hhmm });
const byKey = (ls) => Object.fromEntries(ls.map((l) => [l.key, l]));

test('the summary: the app\'s lines in its order, with the production totals per line and species', () => {
  const day = makeDay();
  const ls = lines({ day, g: makeG(day) });
  assert.deepEqual(ls.map((l) => l.label), [
    'Abattoir', 'Date', 'Pre-op decision', 'Morning', 'Not in order', 'Ante-mortem', 'Production', 'Line 1 (Schedule 8)', 'Pig line (Schedule 8)',
    'Cattle', 'Sheep', 'Pigs', 'Schedule 8 legal unit sum', 'Stun-to-bleed', 'Bleeding', 'Detained for the vet', 'Notifiable disease (Production)',
    'Notifiable disease', 'Non-conformances']);
  const k = byKey(ls);
  assert.equal(k.abattoir.value, 'INV-T · Abattoir T (invented)');
  assert.equal(k.date.value, '2026-11-29 · Shift 1');
  assert.deepEqual([k.decision.value, k.decision.tone], ['Slaughter MAY commence at 07:10', 'yes']);
  assert.deepEqual([k.morning.value, k.morning.tone], ['Complete', 'yes']);
  assert.equal(k.fails.value, 'None');
  assert.equal(k.am.value, 'inspected 12, dead on arrival 0, dead in pen 0, fit for slaughter 12 · No findings');
  assert.deepEqual([k.prod.value, k.prod.tone], ['Completed at 15:02', 'yes']);
  assert.equal(k['prod-line-1'].value, '180 head = 130 units · carcasses 2 · No offal condemned today (confirmed)');
  assert.equal(k['prod-line-2'].value, '8 head = 2 units · No carcasses condemned today (confirmed) · offal 0');
  assert.equal(k['sp-Cattle'].value, '120 head = 120 units · carcasses condemned 2 · offal condemned 0');
  assert.equal(k['sp-Sheep'].value, '60 head = 10 units · carcasses condemned 0 · offal condemned 0');
  assert.equal(k.units.value, '132 units (this abattoir, today)');
  assert.deepEqual([k.sb.value, k.sb.tone], ['2 samples, 1 over the limit', 'no']);
  assert.deepEqual([k.bleed.value, k.bleed.tone], ['1 sample, 1 flagged', 'no']);
  assert.equal(k.det.value, '2 in all, 1 still waiting for the vet', 'the vet\'s decision on carcass 113 counts as decided');
  assert.deepEqual([k['prod-notif'].value, k['prod-notif'].tone], ['Suspected: Brucellosis', 'no']);
  assert.equal(k.notif.value, 'None', 'the Morning\'s notifiable answer');
  assert.equal(k.ncs.value, 'Major: Knife steriliser cold (invented)');
});

test('the summary\'s states: no decision, out of date, things missing, no slaughter (locked), production in progress or not started', () => {
  const day = makeDay({ prod: {}, values: { ...BASE.values, 'pre.soap#1': undefined } });
  delete day.values['pre.soap#1'];
  const k = byKey(lines({ day, g: makeG(day, { latest: null }) }));
  assert.deepEqual([k.decision.value, k.decision.tone], ['No decision recorded', 'warn']);
  assert.match(k.morning.value, /^\d+ still missing$/);
  assert.equal(k.prod.value, 'Nothing recorded');
  assert.equal(k['prod-line-1'], undefined, 'no production rows: only the state line (as the app)');
  const day2 = makeDay();
  const k2 = byKey(lines({ day: day2, g: makeG(day2, { stale: true, latest: { verdict: 'not', at: '2026-11-29T07:10:00+02:00' }, prodLocked: true }) }));
  assert.deepEqual([k2.decision.value, k2.decision.tone], ['Slaughter may NOT commence at 07:10 (out of date)', 'no']);
  assert.equal(k2.prod.value, 'No slaughter today: slaughter may NOT commence (entries made before the decision are kept)');
  const day3 = makeDay({ prod: { 'prod.count#101': { line: 1, species: 'Cattle', head: 5 } } });
  assert.equal(byKey(lines({ day: day3, g: makeG(day3) })).prod.value, 'In progress: "Production complete" not recorded yet');
  const day4 = makeDay({ ncs: [{ message_id: 'n1', level: 'Critical', description: 'Stopper broken (invented)' }], server: { cars: [], accepted_message_ids: [] } });
  assert.equal(byKey(lines({ day: day4, g: makeG(day4) })).ncs.value, 'Critical: Stopper broken (invented)', 'raised here, not yet received, is listed');
  const day5 = makeDay({ server: { cars: [], accepted_message_ids: [] } });
  assert.equal(byKey(lines({ day: day5, g: makeG(day5) })).ncs.value, 'None raised');
  const low = makeDay({ prod: { 'prod.count#101': { line: 1, species: 'Cattle', head: 5 } } });
  assert.equal(byKey(lines({ day: low, g: makeG(low), ab: LOW_AB })).abattoir.value, 'INV-T · Abattoir L (invented)');
});

test('an ante-mortem finding is named as the Result screen names it', () => {
  const day = makeDay();
  const g = makeG(day);
  g.ev = { ...g.ev, am_problems: ['am.dead#1'], lot_findings: [{ text: 'Lot 1: permits not present' }] };
  const k = byKey(lines({ day, g }));
  assert.equal(k.am.value, 'inspected 12, dead on arrival 0, dead in pen 0, fit for slaughter 12 · Dead or dying in the pens: Yes; Lot 1: permits not present');
  assert.equal(k.am.tone, 'warn');
});

test('the close is the EXISTING signed morning.close, sent from End of day; the Morning no longer closes', () => {
  const page = readFileSync(new URL('../frontend/app/phone/page.js', import.meta.url), 'utf8');
  const screens = readFileSync(new URL('../frontend/app/phone/screens.js', import.meta.url), 'utf8');
  const eod = readFileSync(new URL('../frontend/app/phone/endofday.js', import.meta.url), 'utf8');
  assert.match(page, /enqueue\('morning\.close', \{ signature_png: png, facts_hash: fh \}/, 'only signature_png and facts_hash go to the server');
  assert.match(page, /other_issues: otherIssues/, 'the other issues are kept on this phone (closed.other_issues), as the app keeps them');
  assert.doesNotMatch(screens, /<SignaturePad onDone=\{act\.close\}/, 'the Morning\'s Result has no close any more');
  assert.match(eod, /Submit and close the day\?/);
  assert.match(eod, /After you submit, this day cannot be changed on this device\. A correction goes through the regional manager\./);
  assert.match(page, /if \(closed && !\(prefill && prefill\.replaces_car_ref\)\) \{ setNcClosed\(true\); return; \}/,
    'a submitted day takes no new non-conformance here (the replacement of a withdrawn CAR stays open)');
  assert.match(page, /This day was submitted\. A non-conformance for it goes through the regional manager\./);
  assert.doesNotMatch(page, /Later slice/, 'End of day is the third part, open');
});

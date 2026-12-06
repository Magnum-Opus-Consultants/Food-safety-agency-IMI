// PRODUCTION on the web inspector page (build spec 29 Nov 2026): the SCREENS themselves. The real app/phone/production.js (and the Raise
// screen in screens.js) is compiled with the front end's own compiler (Next's SWC, from frontend/node_modules) and rendered with React's
// server renderer, for each state that matters: the three sub-tabs, the tiers, the lock, the flags with "Raise non-conformance", the
// detained list, the notifiable question. Same words and order as Louis's design. The server is faked (the day's picture is plain data).
// A missing compiler is a FAILURE, not a skip (run `npm install` in frontend/ first). Invented data only.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { DEF, SETUP_AB, LOW_AB } from './production-fixture.js';
import { loadJsx, text, tag, disabled } from './jsx-render.js';

let React; let render; let ProductionView; let NcView;

before(async () => {
  const j = await loadJsx();
  ({ React, render } = j);
  ({ ProductionView } = await j.load('phone/production.js'));
  ({ NcView } = await j.load('phone/screens.js'));
});

const hhmm = (iso) => (String(iso).match(/T(\d\d:\d\d)/) || [])[1] || '';
const MAY = { verdict: 'may', at: '2026-11-29T07:10:00+02:00', reasons: '' };
const NOT = { verdict: 'not', at: '2026-11-29T07:10:00+02:00', reasons: 'Floor dirty (invented)' };
const G = (over = {}) => ({ latest: MAY, prodLocked: false, stale: false, waitingToSend: () => false, ...over });
const ACT = { go() {}, openNc() {}, setProd: async () => ({}), vetMarked: async () => ({}) };
const FORM = { version_no: 1, items: [{ item_key: 'am.notifiable', kind: 'notifiable', options: ['none', 'suspected', 'confirmed'], disease_list: ['Anthrax', 'Brucellosis', 'Other'] }] };
const VETS = [{ vet_id: 'v-1', display_name: 'Vet One (invented)' }];

function show({ prod = {}, server = null, ui = { psec: 'counts' }, g = G(), ab = SETUP_AB, def = DEF, vetMarks = [], refusedEntries, prodMsg = {} } = {}) {
  const day = { rid: 'r1', abattoir_id: ab.abattoir_id, date: '2026-11-29', shift: 'Shift 1', values: {}, prod, server, vetMarks, refusedEntries, prodMsg, prodAt: {} };
  return render(React.createElement(ProductionView, { day, g, act: ACT, hhmm, def, abattoir: ab, form: FORM, vets: VETS, ui, setUi() {} }));
}
const ROWS = {
  'prod.count#101': { line: 1, species: 'Cattle', head: 120 },
  'prod.count#104': { line: 1, species: 'Sheep', head: 60 },
  'prod.carcass_condemnation#1': { line: 1, species: 'Cattle', condition: 'Cysticercosis', number: 2 },
  'prod.carcass_condemnation#2': { line: 1, species: 'Cattle', condition: 'Tuberculosis', number: 1 },
  'prod.offal_condemnation#1': { line: 1, species: 'Sheep', none: true },
};

test('Counts: sub-tabs, the line picker, head counts with unit hints, species chips with the dot, the design\'s words', () => {
  const h = show({ prod: ROWS });
  const t = text(h);
  assert.ok(tag(h, 'psec-counts') && tag(h, 'psec-sb') && tag(h, 'psec-det'));
  assert.match(t, /Counts .*Stun and bleed .*Detained \/ disease/, 'the three sub-tabs in the design\'s order');
  assert.match(t, /Schedule 8 · red meat · Medium tier · kept separately per line, shift and species/);
  assert.match(t, /Which slaughter line\? ✓ Line 1 Pig line/, 'the line shown is the chosen one (a tick, not colour alone)');
  assert.match(t, /Slaughtered this shift · Line 1/);
  assert.match(t, /Head per species; units are worked out per species and in total\./);
  assert.match(t, /Cattle \(1 = 1 unit\)/);
  assert.match(t, /Sheep \(6 = 1 unit\)/);
  assert.match(tag(h, 'head-Cattle'), /value="120"/);
  assert.match(tag(h, 'head-Sheep'), /value="60"/);
  assert.match(t, /\+ Add another species on this line/);
  assert.match(t, /Condemnations for \(one species at a time; ● = has entries\)/);
  assert.ok(tag(h, 'dot-Cattle') && tag(h, 'dot-Sheep'), 'both species have entries');
  assert.match(t, /This shift on this line: 180 head = 130 units · carcasses condemned 3 · offal 0/);
  assert.match(t, /Cattle: slaughtered 120 head = 120 units · carcasses 3 · offal 0/);
  assert.ok(!disabled(h, 'head-Cattle') && !disabled(h, 'prod-done'));
});

test('Counts: whole carcasses and offal condemned, condition picker, Add, Remove, "No ... condemned today"', () => {
  const h = show({ prod: ROWS });
  const t = text(h);
  assert.match(t, /Whole carcasses condemned · Cattle 2 × Cysticercosis Remove 1 × Tuberculosis/);
  assert.match(t, /NOTIFIABLE DISEASE: the regional managers and the IMI manager are alerted\./, 'a trigger condition says it raises the alert');
  assert.ok(tag(h, 'carcass-del-1') && tag(h, 'carcass-del-2'));
  assert.ok(!tag(h, 'no-carc'), '"No carcasses condemned today" only while there are none');
  assert.match(t, /Condition \(Schedule 8, red meat \(DAFF national form, revised Oct 2014\)\)/);
  assert.match(tag(h, 'carc-cond-search'), /placeholder="Type to search, e.g. cyst"/);
  assert.match(t, /All 49/);
  assert.match(t, /Number of carcasses/);
  assert.ok(disabled(h, 'carc-add'), 'Add carcasses needs a condition and a number');
  assert.match(t, /Offal condemned · Cattle None yet\. No offal condemned today/);
  assert.match(t, /Offal item \(Schedule 8 offal columns\)/);
  assert.match(tag(h, 'off-item-search'), /placeholder="Search offal item…"/);
  assert.match(t, /Condition \(same list as carcasses\) .*How many .*Add offal/);
  const sheep = show({ prod: ROWS, ui: { psec: 'counts', sel: { 1: 'Sheep' } } });
  assert.match(text(sheep), /No offal condemned today: recorded \(tap to undo\)/, 'the "none" row is shown as recorded');
  assert.match(text(sheep), /Whole carcasses condemned · Sheep None yet\. No carcasses condemned today/);
});

test('Counts: the checks of the tier (medium: twice a shift; high: one tap each; low: the post-mortem question)', () => {
  const t = text(show({ prod: ROWS }));
  assert.match(t, /Checks · twice a shift · Line 1/);
  assert.match(t, /Sterilizer 82 °C or more Shift 1 · 08:00 .*OK Not OK/);
  assert.match(t, /Not-due checks remind you later\. You can still answer them now\./);
  const high = text(show({ ab: { ...SETUP_AB, tier: 'high' } }));
  assert.match(high, /Scheduled checks · one tap each · Line 1/);
  assert.match(high, /Dispatch check Per load · next 14:00/);
  assert.match(high, /Schedule 8 · red meat · High tier · kept separately per line and species/);
  assert.match(high, /Slaughtered this shift · Line 1/, 'all tiers TYPE the head count (scope decision 1)');
  const low = show({ ab: LOW_AB });
  assert.match(text(low), /Post-mortem inspection done on all carcasses on this line today\? Yes No/);
  assert.match(text(low), /Slaughtered today · Line 1/);
  assert.match(text(low), /Line: Line 1/, 'one line: no picker');
  assert.ok(!tag(low, 'checks'));
});

test('the lock: "may NOT commence" is an instruction; every capture is read-only, the tabs still open', () => {
  const h = show({ prod: ROWS, g: G({ latest: NOT, prodLocked: true }) });
  assert.equal(text(h).includes('Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.'), true);
  assert.match(text(h), /Reasons: Floor dirty \(invented\)/);
  for (const id of ['head-Cattle', 'head-Sheep', 'carc-cond-search', 'carc-n', 'off-item-search', 'no-off', 'carcass-del-1', 'check-ster1-yes', 'check-val-ster1', 'prod-done', 'line-2']) {
    assert.ok(disabled(h, id), `${id} is locked`);
  }
  assert.ok(!disabled(h, 'psec-sb') && !disabled(h, 'raise-nc'), 'switching tabs and Raise non-conformance stay open');
  const sb = show({ prod: ROWS, g: G({ latest: NOT, prodLocked: true }), ui: { psec: 'sb' } });
  for (const id of ['sw-start', 'sb-typed', 'sb-add', 'bleed-typed', 'bleed-add']) assert.ok(disabled(sb, id), `${id} is locked`);
  const det = show({ prod: { 'prod.detained#1': { carcass_no: '112', species: 'Cattle', reason: 'lesions (invented)' } }, prodMsg: { 'prod.detained#1': 'm-1' },
    g: G({ latest: NOT, prodLocked: true }), ui: { psec: 'det' } });
  for (const id of ['det-no', 'det-reason', 'det-add', 'notif-prod-suspected']) assert.ok(disabled(det, id), `${id} is locked`);
  assert.ok(!disabled(det, 'detdec-1-Passed') && !disabled(det, 'det-vet-1-v-1'), 'the vet\'s decision is NOT locked (R30: vet lines always flow in)');
});

test('no decision yet: the warning, not a block; out of date: the red line', () => {
  const h = show({ g: G({ latest: null }) });
  assert.match(text(h), /No morning decision is recorded yet\. Slaughter may only commence after the decision in the Morning part\./);
  assert.ok(!disabled(h, 'head-Cattle'));
  assert.match(text(show({ g: G({ stale: true }) })), /The morning inspection was changed after the decision\. Record the decision again in the Morning part\./);
});

test('Stun and bleed: stopwatch and typed seconds, samples with flags in red and "Raise non-conformance", the bleeding note', () => {
  const prod = {
    'prod.count#101': { line: 1, species: 'Cattle', head: 10 }, 'prod.count#206': { line: 2, species: 'Pigs (porkers)', head: 8 },
    'prod.stun_to_bleed#1': { species: 'Cattle', seconds: 45.2, source: 'timer' }, 'prod.stun_to_bleed#2': { species: 'Pigs (porkers)', seconds: 61.5, source: 'typed' },
    'prod.bleeding#1': { species: 'Cattle', value: 7.5, unit: 'minutes' }, 'prod.bleeding#2': { species: 'Sheep', value: 6, unit: 'minutes' },
  };
  const h = show({ prod, ui: { psec: 'sb' } });
  const t = text(h);
  assert.match(t, /Counts ✓ Stun and bleed Detained/, 'the chosen tab carries the tick (never a second one)');
  assert.match(text(show({ prod, ui: { psec: 'counts' } })), /✓ Counts ✓ Stun and bleed Detained/, 'the design: a tab is ticked once there is a stun and a bleeding sample');
  assert.match(t, /Stun-to-bleed time \(a timed sample\) From the stun to the bleeding cut: 60 seconds at most \(red meat regulation 74\(1\)\)\./);
  assert.match(t, /0,0 s Start the timer/);
  assert.match(t, /Or type the seconds \(timed by hand\)/);
  assert.match(t, /The stopwatch time is rounded UP to 0,01 s\./);
  assert.match(tag(h, 'sb-typed'), /placeholder="seconds"/);
  assert.match(t, /Cattle · 45,20 s · OK/);
  assert.match(t, /Pigs · 61,50 s · OVER the limit of 60 s Raise non-conformance Remove/);
  assert.ok(tag(h, 'sb-nc-1') && !tag(h, 'sb-nc-0'), 'Raise non-conformance only on the flagged sample');
  assert.match(t, /Bleeding time \(a sample\) Minimum or maximum: to be confirmed with McAuley\./);
  assert.match(t, /Goats are not named in regulation 75: no limit is applied to them until confirmed\./);
  assert.match(t, /Bleeding time in minutes/);
  assert.match(t, /Cattle · 7,5 minutes · BELOW 8 minutes: flagged Raise non-conformance/);
  assert.match(t, /Sheep · 6 minutes · OK/);
  assert.match(t, /How many animals are sampled, and how often, is to be confirmed \(the old SOP-B001 form was a weekly grid\)\./);
  assert.ok(tag(h, 'sbsel-Cattle') && tag(h, 'sbsel-Pigs'), 'the day\'s species to pick');
  const sw = text(show({ prod, ui: { psec: 'sb', sw: { run: false, t0: 0, el: 60.01 } } }));
  assert.match(sw, /60,01 s Start the timer Clear 60,01 s: OVER the limit of 60 s/, 'a stopwatch time over the limit is flagged before it is added');
  assert.match(text(show({ ui: { psec: 'sb' } })), /No samples yet\..*No samples yet\./);
});

test('Detained / disease: add to the list, "Record the vet\'s decision" (vet.marked), the open count, the notifiable question', () => {
  const prod = { 'prod.detained#1': { carcass_no: '112', species: 'Cattle', reason: 'lesions in the liver (invented)' },
    'prod.detained#2': { carcass_no: '113', species: 'Sheep', reason: 'abscess (invented)' } };
  const server = { vet_detentions: [{ entry_id: 'e-2', slot: 2, carcass: '113', detained_at: '2026-11-29T09:41:00+02:00',
    current: { outcome: 'passed', outcome_label: 'Passed', at: '2026-11-29T11:00:00+02:00', mark: 'entered by the inspector for Vet One (invented)' }, awaiting_vet_confirmation: true }] };
  const h = show({ prod, server, prodMsg: { 'prod.detained#1': 'm-1' }, ui: { psec: 'det' } });
  const t = text(h);
  assert.match(t, /Detained for the vet A carcass stays on this list until the vet's decision/);
  assert.match(t, /Carcass number .*Reason for detaining .*Add to the detained list/);
  assert.match(tag(h, 'det-no'), /placeholder="e.g. 112"/);
  assert.match(tag(h, 'det-reason'), /placeholder="e.g. lesions in the liver, for the vet"/);
  assert.match(t, /Detained list 1 open/);
  assert.match(t, /Carcass 112 · Cattle Waiting for the vet/);
  assert.match(t, /Vet's decision Passed Partially condemned Condemned Conditionally passed/);
  assert.match(t, /Did the vet sign the paper certificate\? Yes No/);
  assert.match(t, /Entered by the inspector for the vet, and marked so\./);
  assert.ok(disabled(h, 'det-record-1'), 'needs the decision and the paper question first');
  assert.match(t, /Carcass 113 · Sheep Passed abscess \(invented\) · detained 09:41/);
  assert.match(t, /Vet's decision: Passed on 2026-11-29 \(entered by the inspector for Vet One \(invented\)\) · waiting for the vet's own confirmation/);
  assert.match(t, /1 carcass is still waiting for the vet\. That does not block the rest of the record\./);
  assert.match(t, /Suspected or confirmed notifiable disease found during inspection\? No notifiable disease Suspected Confirmed/);
  assert.match(t, /A condemnation of Brucellosis, Lumpy Skin Disease, Swine Fever or Tuberculosis raises the same alert by itself/);
  // a detained carcass another phone sent, not yet in the server's picture: its vet's decision waits (nothing to name it by)
  const other = show({ prod: { 'prod.detained#5': { carcass_no: '9', species: 'Cattle', reason: 'x' } }, ui: { psec: 'det' } });
  assert.ok(tag(other, 'det-wait-5') && disabled(other, 'det-record-5'));
  // this phone's own decision, not yet received
  const mine = text(show({ prod, prodMsg: { 'prod.detained#1': 'm-1' }, vetMarks: [{ slot: 1, outcome: 'condemned', vet_name: 'Vet One (invented)', message_id: 'v-m', at: '2026-11-29T10:00:00+02:00' }],
    ui: { psec: 'det' } }).replace('', ''));
  assert.match(mine, /Carcass 112 · Cattle Condemned/);
  const refused = text(show({ prod, prodMsg: { 'prod.detained#1': 'm-1' }, vetMarks: [{ slot: 1, outcome: 'passed', vet_name: 'x', message_id: 'v-m', refused: 'not_a_vet' }], ui: { psec: 'det' } }));
  assert.match(refused, /NOT ACCEPTED: the vet's decision \(Passed\) was not recorded\. Record it again\./);
});

test('the production notifiable question: once raised it stays raised; the alert in red', () => {
  const h = show({ prod: { 'prod.notifiable#1': { status: 'suspected', disease: 'Brucellosis' } }, ui: { psec: 'det' } });
  const t = text(h);
  assert.ok(!tag(h, 'notif-prod-none'), '"No notifiable disease" is gone once raised');
  assert.ok(tag(h, 'notif-prod-suspected') && tag(h, 'notif-prod-confirmed'));
  assert.match(t, /Which disease\? Anthrax ✓ Brucellosis/);
  assert.match(t, /NOTIFIABLE DISEASE: Suspected Brucellosis\. The regional managers and the IMI manager are alerted on the office website\./);
  assert.match(t, /An alert that has been raised stays raised: an e-mail cannot be called back\. A suspected case can be upgraded to confirmed\./);
  const conf = show({ prod: { 'prod.notifiable#1': { status: 'confirmed', disease: 'Anthrax' } }, ui: { psec: 'det' } });
  assert.ok(!tag(conf, 'notif-prod-suspected') && tag(conf, 'notif-prod-confirmed'), 'confirmed cannot go back to suspected');
});

test('"Production complete": the button; done: the time and the undo; a refused row is marked NOT ACCEPTED', () => {
  assert.match(text(show()), /Production complete/);
  const done = show({ prod: { ...ROWS, 'prod.complete#1': { done: true } }, server: { production: { completed_at: '2026-11-29T15:02:00+02:00' } } });
  assert.match(text(done), /Production completed at 15:02\. Production is not complete after all \(undo\)/);
  assert.ok(!tag(done, 'prod-done'));
  const done2 = show({ prod: { ...ROWS, 'prod.complete#1': { done: true } }, server: { production: { definition: { version_no: 1 }, complete: { done: true, at: '2026-11-29T16:20:00+02:00' } } } });
  assert.match(text(done2), /Production completed at 16:20\./, 'the server\'s summary: complete.at');
  const ref = text(show({ prod: ROWS, refusedEntries: { 'prod.count#101': { reason_code: 'instruction_active', message_id: 'x' } } }));
  assert.match(ref, /NOT ACCEPTED: This answer was NOT accepted by FSA\./);
});

test('no definition on the phone yet: it says so, and nothing can be typed', () => {
  const h = show({ def: null });
  assert.match(text(h), /The production list \(species, conditions, limits\) is not on this phone yet\. It is fetched as soon as there is signal\./);
  assert.ok(!tag(h, 'head-Cattle'));
});

test('a flag\'s "Raise non-conformance" opens the Raise screen pre-filled as in the design (where, what, the description)', () => {
  const pre = { area: 'Stunning', category: 'Animal welfare', description: 'Stun-to-bleed 61,50 s on Pigs, limit 60 s (red meat regulation 74(1)).' };
  const h = render(React.createElement(NcView, { act: ACT, back() {}, recordDate: '2026-11-29', prefill: pre, staff: { state: 'missing', people: [] } }));
  assert.match(tag(h, 'area-Stunning'), /aria-pressed="true"/);
  assert.match(tag(h, 'cat-Animal welfare'), /aria-pressed="true"/);
  assert.match(h, /Stun-to-bleed 61,50 s on Pigs, limit 60 s \(red meat regulation 74\(1\)\)\.<\/textarea>/);
  assert.match(tag(h, 'sev-Minor'), /aria-pressed="false"/, 'the level is the inspector\'s choice');
  const plain = render(React.createElement(NcView, { act: ACT, back() {}, recordDate: '2026-11-29', prefill: null, staff: { state: 'missing', people: [] } }));
  assert.match(tag(plain, 'area-Stunning'), /aria-pressed="false"/, 'without a flag nothing is pre-filled');
});

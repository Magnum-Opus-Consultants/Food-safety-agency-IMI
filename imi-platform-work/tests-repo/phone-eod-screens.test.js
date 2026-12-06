// END OF DAY on the web inspector page (orchestrator's decision of 29 Nov 2026): the SCREENS. The real app/phone/endofday.js, the Morning's
// Result (no close any more: the Morning ends with the decision) and Production after the day is submitted (read-only; the vet's decision
// still flows in, R30), compiled with the front end's own compiler and rendered. Invented data only.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { DEF, SETUP_AB } from './production-fixture.js';
import { FORM, makeDay, makeG } from './eod-fixture.js';
import { loadJsx, text, tag, disabled } from './jsx-render.js';

let React; let render; let EndOfDayView; let MorningView; let ProductionView;
before(async () => {
  const j = await loadJsx();
  ({ React, render } = j);
  ({ EndOfDayView } = await j.load('phone/endofday.js'));
  ({ MorningView } = await j.load('phone/screens.js'));
  ({ ProductionView } = await j.load('phone/production.js'));
});

const hhmm = (iso) => (String(iso).match(/T(\d\d:\d\d)/) || [])[1] || '';
const ACT = { go() {}, openNc() {}, close: async () => ({}), setProd: async () => ({}), vetMarked: async () => ({}), sec: 'result', setSec() {} };
const eod = (day, g, extra = {}) => render(React.createElement(EndOfDayView, { day, form: FORM, g, act: ACT, hhmm, def: DEF, abattoir: SETUP_AB, ...extra }));

test('End of day, open: the summary first, other issues, then sign and "Submit and close the day"', () => {
  const day = makeDay();
  const h = eod(day, makeG(day));
  const t = text(h);
  assert.match(t, /← The three parts Raise non-conformance End of day Check the summary, add other issues, then sign and submit\. Summary/);
  assert.match(t, /Abattoir INV-T · Abattoir T \(invented\) Date 2026-11-29 · Shift 1 Pre-op decision Slaughter MAY commence at 07:10 Morning Complete/);
  assert.match(t, /Production Completed at 15:02 Line 1 \(Schedule 8\) 180 head = 130 units · carcasses 2 · No offal condemned today \(confirmed\)/);
  assert.match(t, /Stun-to-bleed 2 samples, 1 over the limit Bleeding 1 sample, 1 flagged Detained for the vet 2 in all, 1 still waiting for the vet/);
  assert.match(t, /Non-conformances Major: Knife steriliser cold \(invented\) Other issues Other issues of the day \(optional\)/);
  assert.match(t, /Sign and submit Sign with your finger or the mouse .*Clear the signature .*Submit and close the day/);
  assert.ok(tag(h, 'close-card') && tag(h, 'sig-pad') && disabled(h, 'close-go'), 'the button waits for the signature');
  assert.ok(!tag(h, 'eod-confirm-card') && !tag(h, 'eod-submitted'));
});

test('End of day: the app\'s blockers (a decision, not out of date, everything answered); no signature pad then', () => {
  const day = makeDay();
  const nodec = eod(day, makeG(day, { latest: null }));
  assert.match(text(nodec), /Record the decision first\./);
  assert.ok(!tag(nodec, 'sig-pad') && disabled(nodec, 'close-go'));
  assert.match(text(eod(day, makeG(day, { stale: true }))), /Answers changed after the decision — record it again\./);
  const partial = makeDay();
  delete partial.values['pre.soap#1'];
  assert.match(text(eod(partial, makeG(partial))), /\d+ items? still missing\./);
  assert.match(text(eod(day, { ...makeG(day), ev: null })), /The form for this day is not on this phone yet/);
});

test('End of day, submitted: read-only, "Submitted at hh:mm. A correction goes through the regional manager."; waiting to send; refused', () => {
  const day = makeDay({ closed: { at: '2026-11-29T16:05:00+02:00', message_id: 'c1', other_issues: 'Water pressure low (invented)' } });
  const h = eod(day, makeG(day, { closed: true }));
  assert.match(text(h), /This day is submitted\./);
  assert.match(text(h), /Submitted at 16:05\. A correction goes through the regional manager\./);
  assert.match(text(h), /Other issues Water pressure low \(invented\)/);
  assert.ok(!tag(h, 'sig-pad') && !tag(h, 'eod-other') && !tag(h, 'close-go'));
  assert.match(text(eod(day, makeG(day, { closed: true }), { closePending: true })), /Saved, waiting to send \(signed at 16:05\)\. The day is submitted once FSA accepts it\./);
  const open = makeDay();
  assert.match(text(eod(open, makeG(open), { closeRefusal: 'The Morning is closed. Ask for a correction.' })),
    /FSA did not accept the submit: The Morning is closed\. Ask for a correction\. The day is open again\./);
});

test('the Morning ends with the decision: no close on its Result any more', () => {
  const day = makeDay();
  day.server = { ...day.server, morning_state: 'decided_may' };
  const g = { ...makeG(day), decisions: [{ verdict: 'may', at: '2026-11-29T07:10:00+02:00' }], holds: [], waiting: [], needsRes: false, canDecide: () => true };
  const h = render(React.createElement(MorningView, { day, form: FORM, g, act: ACT, hhmm }));
  assert.match(text(h), /Slaughter MAY commence \(07:10\)/);
  assert.ok(!tag(h, 'close-card') && !tag(h, 'sig-pad') && !/Close the Morning/.test(h));
  const closed = render(React.createElement(MorningView, { day: { ...day, closed: { at: '2026-11-29T16:05:00+02:00' } }, form: FORM, g: { ...g, closed: true }, act: ACT, hhmm }));
  assert.match(text(closed), /This day is submitted \(at 16:05\)\. Shown read-only\. A correction goes through the regional manager\./);
  assert.ok(tag(closed, 'corr-card'), 'the correction request stays after the close');
});

test('Production after the day is submitted: read-only, the vet\'s decision still open (R30)', () => {
  const day = makeDay({ prodMsg: { 'prod.detained#1': 'm1' } });
  delete day.prod['prod.complete#1'];
  const g = makeG(day, { closed: true });
  const base = { day, g, act: ACT, hhmm, def: DEF, abattoir: SETUP_AB, form: FORM, vets: [{ vet_id: 'v1', display_name: 'Vet (invented)' }], setUi() {} };
  const c = render(React.createElement(ProductionView, { ...base, ui: { psec: 'counts' } }));
  assert.match(text(c), /This day is submitted\. Shown read-only\. A correction goes through the regional manager\./);
  assert.ok(!tag(c, 'prod-instruction'), 'not the "may NOT commence" instruction');
  for (const id of ['head-Cattle', 'carc-add', 'no-off', 'check-ster1-yes', 'prod-done']) assert.ok(disabled(c, id), `${id} is read-only`);
  const d = render(React.createElement(ProductionView, { ...base, ui: { psec: 'det' } }));
  assert.ok(disabled(d, 'det-add') && disabled(d, 'notif-prod-confirmed'));
  assert.ok(!disabled(d, 'detdec-1-Passed') && !disabled(d, 'det-vet-1-v1'), 'the vet\'s decision flows in after the close (R30)');
});

// Fable review 17 Nov 2026, P2-2 and P2-4 (phone side): the issue screen. Invented dates only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { issuePayload, issueTypeChoices } from '../frontend/lib/phone/car.mjs';
import { REASON_TEXT } from '../frontend/lib/phone/outbox.mjs';

const car = { record_id: 'r1', nc_id: 'n1', car_hash: 'h', due_on: '2027-01-11', recipient_type: 'abattoir' };

test('P2-4: the issue always sends the due date shown, also when it was set at raise', () => {
  const p = issuePayload(car, { rt: 'abattoir', name: '', due: '2027-01-11', paper: '', png: 'sig' });
  assert.equal(p.due_on, '2027-01-11');
  assert.equal(p.car_hash, 'h');
  assert.equal('recipient' in p, false);                 // nothing empty is sent
});

test('P2-4: a due date typed at issue (none set at raise) is sent', () => {
  const p = issuePayload({ ...car, due_on: null }, { rt: 'supplier', name: ' Invented supplier ', due: '2027-02-01', paper: ' P-1 ', png: 'sig' });
  assert.deepEqual([p.due_on, p.recipient, p.paper_car_no], ['2027-02-01', 'Invented supplier', 'P-1']);
});

test('P2-2: a CAR raised against FSA staff offers only "FSA staff" at issue; others offer all four types', () => {
  assert.deepEqual(issueTypeChoices({ recipient_type: 'fsa_staff' }).map(([k]) => k), ['fsa_staff']);
  assert.deepEqual(issueTypeChoices({ recipient_type: 'abattoir' }).map(([k]) => k), ['abattoir', 'supplier', 'service_provider', 'fsa_staff']);
});

test('P2-2: the two new refusals have plain words on the phone', () => {
  assert.match(REASON_TEXT.recipient_type_changed, /FSA staff/);
  assert.match(REASON_TEXT.own_car, /directed at you/);
});

// Fix batch 4 (19 Nov 2026), item 4 (practice copy question 2; Fable part 2 appendix, screens.js:709): an FSA-staff CAR whose person was
// PICKED at the raise is linked already, so the issue does not ask the inspector to type the name again (the server keeps the person
// and fills "FSA staff member"). The record state says only THAT it is linked (recipient_linked), never who.
test('fix 4 item 4: no name to type at issue when the FSA-staff CAR is linked to the person picked at the raise', async () => {
  const { issueNeedsName } = await import('../frontend/lib/phone/car.mjs');
  const linked = { ...car, recipient_type: 'fsa_staff', recipient_linked: true };
  assert.equal(issueNeedsName(linked, 'fsa_staff', ''), false);
  assert.equal('recipient' in issuePayload(linked, { rt: 'fsa_staff', name: '', due: '2027-01-11', paper: '', png: 'sig' }), false);
  // typed at the raise (not linked): the name is still required, as before
  assert.equal(issueNeedsName({ ...car, recipient_type: 'fsa_staff', recipient_linked: false }, 'fsa_staff', ''), true);
  assert.equal(issueNeedsName({ ...car, recipient_type: 'fsa_staff' }, 'fsa_staff', '  '), true);
  // other types: unchanged (abattoir needs none, supplier and service provider need a name)
  assert.equal(issueNeedsName(car, 'abattoir', ''), false);
  assert.equal(issueNeedsName(car, 'supplier', ''), true);
  assert.equal(issueNeedsName(car, 'supplier', 'Invented supplier'), false);
  // a CAR raised to the abattoir and issued to FSA staff is not linked: the name is required
  assert.equal(issueNeedsName({ ...car, recipient_linked: false }, 'fsa_staff', ''), true);
});

// Batch A part 1 (design addendum 11 v2.5), the phone's CAR helpers. Invented dates only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { proposeDue, dateWarnings, raisePayload, recipientLabel } from '../frontend/lib/phone/car.mjs';

test('A1: a Critical proposes the record date as due date; Major and Minor propose nothing', () => {
  assert.equal(proposeDue('Critical', '2027-01-04'), '2027-01-04');
  assert.equal(proposeDue('Major', '2027-01-04'), '');
  assert.equal(proposeDue('Minor', '2027-01-04'), '');
});

test('A1: a replacement proposes the old CAR due date (R5-D2b)', () => {
  assert.equal(proposeDue('Major', '2027-01-04', '2027-01-11'), '2027-01-11');
  assert.equal(proposeDue('Critical', '2027-01-04', '2027-01-11'), '2027-01-11');
});

test('A1: the phone warns while typing, never blocks (R-N3)', () => {
  assert.deepEqual(dateWarnings('2027-01-04', '2027-01-11', '2027-01-04'), []);
  assert.equal(dateWarnings('2027-01-05', '', '2027-01-04').length, 1);
  assert.equal(dateWarnings('2026-12-28', '', '2027-01-04').length, 0);     // exactly 7 days back
  assert.equal(dateWarnings('2026-12-27', '', '2027-01-04').length, 1);
  assert.match(dateWarnings('2027-01-04', '2027-01-03', '2027-01-04')[0], /before the date observed/);
});

test('A1: the payload sends only what was filled in; the old payload shape still works', () => {
  assert.deepEqual(raisePayload({ level: 'Minor', area: 'Lairage', category: 'Hygiene', description: ' d ', immediate_action: '' }),
    { level: 'Minor', area: 'Lairage', category: 'Hygiene', description: 'd', recipient_type: 'abattoir' });
  const p = raisePayload({ level: 'Major', area: 'Lairage', category: 'Hygiene', description: 'd', immediate_action: 'i', due_on: '2027-01-11',
    recipient_type: 'supplier', recipient: 'Invented Feed Co', recipient_person_id: 'x' });
  assert.deepEqual([p.due_on, p.recipient_type, p.recipient, p.recipient_person_id], ['2027-01-11', 'supplier', 'Invented Feed Co', undefined]);
  assert.equal(raisePayload({ level: 'Minor', area: 'A', category: 'c', description: 'd', recipient_type: 'fsa_staff', recipient_person_id: 'p1' }).recipient_person_id, 'p1');
});

test('A1: the recipient type words', () => {
  assert.equal(recipientLabel('service_provider'), 'Service provider');
  assert.equal(recipientLabel('fsa_staff'), 'FSA staff');
});

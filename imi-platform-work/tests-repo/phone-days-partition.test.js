// Codex round 1, finding 1 (13 Nov 2026): a shared phone must not show the previous person's cached days. The phone keeps its days
// PER PERSON, and a person sees only the days of the abattoirs in the scope of the current sign-in. Pure logic, no storage.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { identityChanged, ownerOf, mergeVisible, migrateLegacy, partitionFor, visibleDays, withPartition } from '../frontend/lib/phone/days.mjs';

const dayA = { rid: 'rA', abattoir_id: 'ab-A', values: { 'pre.floor#1': { answer: 'yes' } }, decisions: [{ verdict: 'may' }] };
const dayC = { rid: 'rC', abattoir_id: 'ab-C', values: {}, decisions: [] };

test('each person has their own partition; the other person gets nothing of it', () => {
  let all = {};
  all = withPartition(all, 'insp1', { rA: dayA });
  all = withPartition(all, 'insp3', { rC: dayC });
  assert.deepEqual(Object.keys(partitionFor(all, 'insp1')), ['rA']);
  assert.deepEqual(Object.keys(partitionFor(all, 'insp3')), ['rC']);
  assert.deepEqual(partitionFor(all, 'insp2'), {});
  assert.deepEqual(partitionFor(all, null), {});
});

test('writing one person never changes another person\'s partition (their unsent work stays whole)', () => {
  const all = withPartition({}, 'insp1', { rA: dayA });
  const after = withPartition(all, 'insp3', { rC: dayC });
  assert.equal(after.insp1.rA, dayA);
  assert.equal(all.insp3, undefined, 'the input is not changed');
});

test('a person sees only the days of the abattoirs in the current scope', () => {
  const part = { rA: dayA, rC: dayC };
  assert.deepEqual(Object.keys(visibleDays(part, ['ab-A'])), ['rA']);
  assert.deepEqual(Object.keys(visibleDays(part, [])), []);
  assert.deepEqual(Object.keys(visibleDays(part, ['ab-A', 'ab-C'])).sort(), ['rA', 'rC']);
});

test('saving what a person sees keeps their own days that are out of scope today', () => {
  const part = { rA: dayA, rC: dayC };
  const seen = visibleDays(part, ['ab-A']);
  const edited = { rA: { ...dayA, values: {} } };
  const merged = mergeVisible(part, edited, ['ab-A']);
  assert.deepEqual(Object.keys(merged).sort(), ['rA', 'rC']);
  assert.deepEqual(merged.rA.values, {});
  assert.equal(merged.rC, dayC);
  assert.deepEqual(Object.keys(seen), ['rA']);
});

test('days saved by the older phone code (one flat list) go to the person who was signed in, or to nobody', () => {
  const legacy = { rA: dayA };
  assert.deepEqual(Object.keys(migrateLegacy(legacy, 'insp1')), ['insp1']);
  const nobody = migrateLegacy(legacy, null);
  assert.deepEqual(Object.keys(nobody).length, 1);
  assert.deepEqual(partitionFor(nobody, 'insp3'), {});
  assert.deepEqual(partitionFor(nobody, 'insp1'), {});
});

test('an identity change is another owner; the same person signing in again is not a change', () => {
  assert.equal(identityChanged('insp1', 'insp3'), true);
  assert.equal(identityChanged('insp1', 'insp1'), false);
  assert.equal(identityChanged(null, 'insp1'), true);
  // fix batch 7 (P2-1): the owner is the person id; an older sign-in's login name is read only until the page turns it into a fingerprint
  assert.equal(ownerOf({ person: { person_id: 'id-1', login_hint: 'insp1' } }), 'p:id-1');
  assert.equal(ownerOf({ person: { login_name: 'insp1' } }), 'insp1');
  assert.equal(ownerOf(null), null);
});

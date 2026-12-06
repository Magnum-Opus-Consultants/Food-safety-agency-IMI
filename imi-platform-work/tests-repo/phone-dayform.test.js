// Form v2 on the phone (addendum 08, R19 phone twin): a day is judged by its OWN form version and its PINNED site numbers.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as R from '../frontend/lib/rules/morning.mjs';
import { daySettings, formForDay, settingsForNewDay } from '../frontend/lib/phone/dayform.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const V1 = { ...JSON.parse(readFileSync(join(root, 'backend/formdefs/data/RM-MORNING-v1.json'), 'utf8')), form_version_id: 'f1' };
const V2 = { ...JSON.parse(readFileSync(join(root, 'backend/formdefs/data/RM-MORNING-v2.json'), 'utf8')), form_version_id: 'f2' };
const VEC = JSON.parse(readFileSync(join(root, 'shared/rules-vectors.json'), 'utf8'));
const forms = { f1: V1, f2: V2 };
const sha = (s) => createHash('sha256').update(s, 'utf8').digest('hex');

test('a new v2 day takes the set-up numbers of its abattoir; a v1 form has none', () => {
  const setup = { site_settings: { A: { 'pre.ster': 3, 'pre.hw': 5 } } };
  assert.deepEqual(settingsForNewDay(setup, 'A', V2), { 'pre.ster': 3, 'pre.hw': 5 });
  assert.deepEqual(settingsForNewDay({}, 'A', V2), { 'pre.ster': 5, 'pre.hw': 5 });      // no set-up yet: the form's own default
  assert.equal(settingsForNewDay(setup, 'A', V1), null);
});

test('a newer set-up never changes a day already open (the day keeps the number it was opened with)', () => {
  const setup = { site_settings: { A: { 'pre.ster': 3, 'pre.hw': 5 } } };
  const day = { form_version_id: 'f2', settings: settingsForNewDay(setup, 'A', V2), server: null };
  setup.site_settings.A['pre.ster'] = 4;                                                // the regional manager changes it at 09:00
  assert.equal(formForDay(forms, day).settings['pre.ster'], 3);
  const values = {};
  for (let i = 1; i <= 3; i++) values[`pre.ster#${i}`] = { number: String(i), value: '85' };
  assert.ok(!R.evaluate(formForDay(forms, day), 2, values).missing.some((m) => m.startsWith('Sterilizer: at least')));
});

test("the server's snapshot wins once the phone has the server's picture of the day", () => {
  const day = { form_version_id: 'f2', settings: { 'pre.ster': 3, 'pre.hw': 5 }, server: { settings_snapshot: { 'pre.ster': 5, 'pre.hw': 5 } } };
  assert.equal(daySettings(day)['pre.ster'], 5);
  const v1day = { form_version_id: 'f1', settings: null, server: { settings_snapshot: null } };
  assert.equal(daySettings(v1day), null);
});

test('a day is judged by its OWN form version, not the newest one (a v1 day after v2 is published)', () => {
  const day = { form_version_id: 'f1', settings: null, server: null };
  const f = formForDay(forms, day);
  assert.equal(f.version_no, 1);
  assert.ok(!('settings' in f));
  assert.equal(formForDay({ f2: V2 }, day), null);                                      // its form is not on this phone yet: say so, never guess
  const ev = R.evaluate(f, 2, VEC.base_day.values);
  assert.equal(ev.complete, true);                                                      // 2 sterilizer readings are enough on v1
  assert.equal(sha(R.canonicalFacts(f, 2, VEC.base_day.values)), VEC.agreement['all in order']);   // the server's v1 fingerprint
});

test("the phone's fingerprint of a v2 day with its snapshot equals the server's (agreement)", () => {
  const c = VEC.v2.days.find((x) => x.settings);
  const day = { form_version_id: 'f2', settings: null, server: { settings_snapshot: c.settings } };
  const values = { ...VEC.v2.base_day.values };
  for (const [k, v] of Object.entries(c.patch)) { if (v === null) delete values[k]; else values[k] = v; }
  assert.equal(sha(R.canonicalFacts(formForDay(forms, day), 2, values)), VEC.v2.agreement[c.name]);
});

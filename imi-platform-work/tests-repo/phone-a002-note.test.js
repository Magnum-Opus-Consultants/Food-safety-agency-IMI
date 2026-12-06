// Batch A part 2, item A3b (design addendum 11 v2.6, section 3.1): "A002: 'C, T and F branded animals' stays in the built 'description of
// defects' text until McAuley explains the brands." No new field is built: the phone tells the inspector, right under the description of
// defects of every form-v2 lot, to note branded animals there. Checked in the phone's own screen code.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const screens = readFileSync(new URL('../frontend/app/phone/screens.js', import.meta.url), 'utf8');

test('the A002 note sits with the description of defects of a lot, and no brand field is built', () => {
  const line = screens.split('\n').find((l) => l.includes("lf.includes('defects')"));
  assert.ok(line, 'the description-of-defects line of a lot');
  assert.match(line, /data-testid=\{`lot-defects-note-\$\{s\}`\}/);
  assert.match(line, /C, T and F branded animals: note them in this description, with the letter and the number\./);
  assert.doesNotMatch(screens, /lot-brand/);           // no separate brand choice until McAuley explains the letters
});

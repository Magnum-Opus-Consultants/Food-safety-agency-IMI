// Fix batch 4 (19 Nov 2026), item 5c (Fable 17 Nov 2026, P3-8): root cause and corrective action may each be 4 000 characters, but one
// message may be at most 8 000 (backend/ledger/sync.py, 413 "a message is too big"). A reply with both near the limit was set aside by the
// phone and never reached the server. Same class: a raise with description and immediate action near the limit. Now the phone works out
// the message's size the way the server does (whole message, JSON, counted in characters) and does not save one that is too big; it says
// in plain words how much to shorten. Invented text only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const sync = readFileSync(new URL('../backend/ledger/sync.py', import.meta.url), 'utf8');

test('the phone stops a reply or a raise the server would refuse as too big, and lets a normal one through', async () => {
  const { MESSAGE_MAX, messageTooBig, messageOverBy } = await import('../frontend/lib/phone/limits.mjs');
  assert.match(sync, new RegExp(`if size > ${MESSAGE_MAX}:`));                    // the same cap as the server
  const reply = (n) => ({ nc_id: 'aaaaaaaa-0000-4000-8000-000000000001', root_cause: 'r'.repeat(n), corrective_action: 'c'.repeat(n),
                          corrected_by: 'Floor manager (invented)', corrected_on: '2026-11-19', signed_on_paper: true, round_no: 1 });
  assert.equal(messageTooBig('nc.reply', reply(4000)), true);                      // both boxes full: 8 000+ characters
  assert.ok(messageOverBy('nc.reply', reply(4000)) > 0);
  assert.equal(messageTooBig('nc.reply', reply(3000)), false);
  assert.equal(messageTooBig('nc.reply', reply(50)), false);
  // escapes count as the server counts them: a new line is two characters in the message
  assert.equal(messageTooBig('nc.reply', { ...reply(0), root_cause: '\n'.repeat(3600) }), false);
  assert.equal(messageTooBig('nc.reply', { ...reply(0), root_cause: '\n'.repeat(4000), corrective_action: 'x' }), true);
  const raise = { level: 'Major', area: 'Lairage', category: 'Hygiene', description: 'd'.repeat(4000), immediate_action: 'i'.repeat(4000) };
  assert.equal(messageTooBig('nc.raise', raise), true);
  assert.equal(messageTooBig('nc.raise', { ...raise, immediate_action: 'i'.repeat(3000) }), false);
});

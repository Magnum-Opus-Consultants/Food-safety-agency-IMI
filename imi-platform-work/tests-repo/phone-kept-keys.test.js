// Fix batch 8, P3-7 (Fable re-check of fix batch 7, 23 Nov 2026): the store's list of what the phone keeps (KEPT_KEYS) did not name
// ownerSalt (fix batch 7) or forms (form v2). It is a description, not used to clear anything: the PIN lock-out deletes only auth, pin
// and staffList, and keeps the work, the forms and the salt (the salt is needed to claim work again). Written BEFORE the change.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { KEPT_KEYS } from '../frontend/lib/phone/store.js';

test('the list of what the phone keeps names every key the page writes', () => {
  for (const k of ['auth', 'pin', 'pinFails', 'setup', 'form', 'forms', 'days', 'daysBy', 'outbox', 'staffList', 'ownerSalt']) {
    assert.ok(KEPT_KEYS.includes(k), k);
  }
});

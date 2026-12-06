// A complete invented day for the End of day tests: the shared rules vectors' base day (a complete red meat Morning on form v1) with a
// MAY decision, Production rows on two lines, samples, detained carcasses, a non-conformance. Used by phone-eod*.test.js only.
import { readFileSync } from 'node:fs';
import * as R from '../frontend/lib/rules/morning.mjs';
import { SETUP_AB } from './production-fixture.js';

export const FORM = JSON.parse(readFileSync(new URL('../backend/formdefs/data/RM-MORNING-v1.json', import.meta.url), 'utf8'));
export const BASE = JSON.parse(readFileSync(new URL('../shared/rules-vectors.json', import.meta.url), 'utf8')).base_day;
export const PROD = {
  'prod.count#101': { line: 1, species: 'Cattle', head: 120 }, 'prod.count#104': { line: 1, species: 'Sheep', head: 60 },
  'prod.carcass_condemnation#1': { line: 1, species: 'Cattle', condition: 'Cysticercosis', number: 2 },
  'prod.offal_condemnation#1': { line: 1, species: 'Cattle', none: true },
  'prod.carcass_condemnation#2': { line: 2, species: 'Pigs (porkers)', none: true }, 'prod.count#206': { line: 2, species: 'Pigs (porkers)', head: 8 },
  'prod.stun_to_bleed#1': { species: 'Cattle', seconds: 61, source: 'typed' }, 'prod.stun_to_bleed#2': { species: 'Cattle', seconds: 30, source: 'timer' },
  'prod.bleeding#1': { species: 'Cattle', value: 7.5, unit: 'minutes' },
  'prod.detained#1': { carcass_no: '112', species: 'Cattle', reason: 'lesions' }, 'prod.detained#2': { carcass_no: '113', species: 'Sheep', reason: 'abscess' },
  'prod.notifiable#1': { status: 'suspected', disease: 'Brucellosis' },
  'prod.complete#1': { done: true },
};
export function makeDay(over = {}) {
  return { rid: 'r1', abattoir_id: SETUP_AB.abattoir_id, abattoir_code: 'INV-T', date: '2026-11-29', shift: 'Shift 1', values: { ...BASE.values }, prod: { ...PROD },
    prodAt: { 'prod.complete#1': '2026-11-29T15:02:00+02:00' }, vetMarks: [{ slot: 2, outcome: 'passed', vet_name: 'Vet (invented)', message_id: 'vm' }],
    ncs: [], server: { cars: [{ level: 'Major', description: 'Knife steriliser cold (invented)' }], accepted_message_ids: [] }, ...over };
}
export function makeG(day, over = {}) {
  const ev = R.evaluate(FORM, BASE.chillers, day.values);
  return { ev, latest: { verdict: 'may', at: '2026-11-29T07:10:00+02:00', reasons: '' }, stale: false, prodLocked: false, closed: false, waitingToSend: () => false, ...over };
}

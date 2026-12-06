// Batch A part 1 (design addendum 11 v2.5): the CAR on the phone. Pure functions, tested in tests-repo/phone-car.test.js.
// The phone WARNS while typing; the server never refuses a raise for a date or a recipient (R-N2, R-N3): it stores and flags.

export const RECIPIENT_TYPES = [['abattoir', 'Abattoir'], ['supplier', 'Supplier'], ['service_provider', 'Service provider'], ['fsa_staff', 'FSA staff']];
export const OBSERVED_DAYS_BACK = 7;          // the same safe setting as the server (backend/ledger/car.py)

const day = (s) => (s ? Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / 86400000 : null);

// A1: a Critical proposes the record date as the due date (Louis, 29 Oct); a replacement proposes the old CAR's due date (R5-D2b).
// Major and Minor: no proposal (no fixed 7, 14, 30 days; Louis, 8 Nov).
export function proposeDue(level, recordDate, replacedDue) {
  if (replacedDue) return replacedDue;
  return level === 'Critical' ? recordDate : '';
}

// The warnings the phone shows while typing (never a block).
export function dateWarnings(observed, due, today) {
  const out = [];
  const o = day(observed), d = day(due), t = day(today);
  if (o !== null && o > t) out.push('Observed on is after today: check the date.');
  if (o !== null && o < t - OBSERVED_DAYS_BACK) out.push(`Observed on is more than ${OBSERVED_DAYS_BACK} days ago: check the date.`);
  if (d !== null && d < (o ?? t)) out.push('The due date is before the date observed: check the date.');
  return out;
}

// The nc.raise payload: the built keys plus the A1 keys that were filled in. Nothing empty is sent.
export function raisePayload(d) {
  const p = { level: d.level, area: d.area, category: d.category, description: (d.description || '').trim() };
  const imm = (d.immediate_action || '').trim();
  if (imm) p.immediate_action = imm;
  for (const k of ['observed_on', 'due_on', 'clause', 'recipient', 'replaces_car_ref']) {
    const v = (d[k] || '').trim();
    if (v) p[k] = v;
  }
  p.recipient_type = d.recipient_type || 'abattoir';
  if (p.recipient_type === 'fsa_staff' && d.recipient_person_id) p.recipient_person_id = d.recipient_person_id;
  return p;
}

export function recipientLabel(t) {
  return (RECIPIENT_TYPES.find(([k]) => k === t) || [t, t])[1];
}

// Fable review 17 Nov 2026, P2-2: a CAR raised against FSA staff keeps that type at issue (the server refuses another type), so the
// issue screen offers only "FSA staff" for it; any other CAR offers all four types.
export function issueTypeChoices(car) {
  return car && car.recipient_type === 'fsa_staff' ? RECIPIENT_TYPES.filter(([k]) => k === 'fsa_staff') : RECIPIENT_TYPES;
}

// Fix batch 4 (19 Nov 2026), item 4: does the issue screen need a typed recipient name? Not for the abattoir (the app fills its name), and
// not for an FSA-staff CAR already linked to the person picked at the raise (the server keeps that person and fills "FSA staff member");
// the record state says only THAT it is linked (recipient_linked), never who. Every other case: a name is required, as before.
export function issueNeedsName(car, rt, name) {
  if (rt === 'abattoir') return false;
  if (rt === 'fsa_staff' && car && car.recipient_type === 'fsa_staff' && car.recipient_linked === true) return false;
  return !(name || '').trim();
}

// Fable review 17 Nov 2026, P2-4: the nc.issue payload. The due date SHOWN is always sent (also when it was set at raise), so a due date
// changed by someone else a minute earlier is refused by the server ('due_date_fixed') instead of being stored unseen.
export function issuePayload(car, { rt, name, due, paper, png }) {
  const p = { record_id: car.record_id, nc_id: car.nc_id, recipient_type: rt, due_on: due, signature_png: png, car_hash: car.car_hash };
  const n = (name || '').trim();
  if (n) p.recipient = n;
  const pc = (paper || '').trim();
  if (pc) p.paper_car_no = pc;
  return p;
}

// Fix batch 6 (Codex round 3, P1-2, 19 Nov 2026): a CAR form closes only when the phone has really saved it. enqueue() returns null when
// the phone's own store could not save (the outbox and the local change were rolled back, the red "Do it again" message shows). Every new
// CAR action returns what enqueue() returned, so the form can tell; nothing undefined is sent (as before).
const defined = (payload) => Object.fromEntries(Object.entries(payload || {}).filter(([, v]) => v !== undefined));

export function carActions(enqueue, dayId) {
  return {
    carStep: (type, payload, rid) => enqueue(type, defined(payload), rid || dayId),           // nc.receipt, nc.due_change
    checkCar: (payload, rid) => enqueue('nc.check', defined(payload), rid || dayId),
    replyCar: (payload, rid) => enqueue('nc.reply', defined(payload), rid || dayId),
    // a CAR of an earlier day is issued on ITS own day record (its chain)
    issueCar: ({ record_id: carRid, ...payload }) => enqueue('nc.issue', defined(payload), carRid || dayId),
  };
}

// Runs a form's save: busy while it runs; closes the form only on a confirmed save (a non-null result). On a failed (or throwing) save the
// form stays open with everything typed, the busy state is cleared and Save can be pressed again. Returns the save's result or null.
export async function saveThenClose(save, close, setBusy) {
  setBusy(true);
  let r = null;
  try { r = await save(); } catch { r = null; }
  if (!r) { setBusy(false); return null; }
  close(r);
  return r;
}

// The phone's outbox (design 03, sections 4 and 5). Pure logic: no storage, no network, no clock (the page supplies them).
// A message stays here until the server has ANSWERED it (accepted, held or rejected). A rejected message is never
// dropped and never retried: it goes to the needs-attention list with a plain sentence. Urgent messages (may NOT
// commence, a Critical non-conformance, a suspected or confirmed notifiable disease) go first, but never ahead of their
// own record's earlier messages.
import { maskLogin } from './days.mjs';

export const MAX_BATCH = 20;

export const REASON_TEXT = {
  // batch A part 1 (addendum 11): the CAR
  car_out_of_date: 'The CAR changed on the server since it was shown. Look at it again and sign again.',
  due_date_required: 'A CAR cannot be issued without the date it must be corrected.',
  due_date_fixed: 'The due date set at raise is not changed at issue.',
  recipient_type_changed: 'This CAR was raised against FSA staff: it is issued to the same FSA staff member, never to another recipient.',
  own_car: 'This CAR is directed at you: another inspector must do this.',
  recipient_required: 'Choose the recipient type and type the recipient.',
  already_issued: 'This CAR was already issued.',
  nc_unknown: 'FSA does not know this non-conformance (yet).',
  car_issued: 'The CAR is already issued: only the regional manager can change its due date now.',
  car_withdrawn: 'This CAR was withdrawn by the regional manager or the IMI manager.',
  not_a_number: 'The reading is not a number.',
  too_many_decimals: 'The reading has more than 2 decimals.',
  unknown_item: 'This question is not on the form of this day.',
  form_version_not_accepted: 'The form on this phone is out of date. Open the page with signal to update it.',
  missing_prerequisite: 'Something this needs was not recorded first.',
  decision_incomplete: 'The decision cannot be recorded: something is still missing.',
  reasons_required: 'Reasons are required.',
  facts_hash_required: 'The decision could not be checked against the server (the phone sent no fingerprint). Open the Morning again and record it again.',
  needs_resolution: 'Record what was resolved first.',
  resolution_not_applicable: 'There is no "may NOT commence" to resolve.',
  instruction_active: 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.',
  record_closed: 'The Morning is closed. Ask for a correction.',
  resign_not_due: 'There is nothing to sign again yet: record the decision again first.',
  already_signed_again: 'The Morning was already signed again.',
  decision_out_of_date: "NOT recorded: the server holds other answers than this phone showed. The phone now shows the server's answers. Look at them, then do it again.",
  not_permitted: 'You are not allowed to do this.',
  wrong_abattoir: 'This abattoir is not yours.',
  message_id_reused: 'This message clashed with another one. Enter it again.',
  dependency_unknown: 'The day was not opened on the server yet.',
  record_id_mismatch: 'The day number does not match. Open the day again.',
  wrong_date: 'The date is not today.',
  bad_slot: 'There is no such chiller or row.',
  bad_answer: 'That answer is not one of the choices.',
  malformed: 'The phone sent something the server could not read.',
  unknown_message_type: 'The server does not know this kind of message.',
  refused_by_database: 'The server refused this.',
  hold_not_open: 'That line hold is not open.',
  notifiable_cannot_be_cleared: 'A raised notifiable disease cannot be set back to none.',
  // form v2 (addendum 08)
  ca_not_applicable: 'A corrective action is recorded only on a reading the server judged NOT OK.',
  ca_missing: 'Write the corrective action and the person responsible (and record it before you sign it off).',
  signoff_done: 'This corrective action was already signed off.',
  no_disease_reported: 'Record the suspected or confirmed disease first.',
  notified_time_required: 'Type the time it was done.',
  notified_time_in_future: 'That time is in the future. Type the time it was done.',
  cases_exceed_batch: 'The cases are more than the batch size.',
  bad_number: 'Whole numbers only (0 or more).',
  // Production (build spec 29 Nov 2026) and the vet's decision on a detained carcass (vet.marked, R28)
  unknown_species: 'That species is not on the production list.',
  unknown_line: 'That slaughter line is not in the set-up of this abattoir.',
  unknown_condition: 'That condition is not on the condemnation list.',
  unknown_offal_item: 'That offal item is not on the list.',
  unknown_check: 'That check is not on the list for this abattoir.',
  not_a_detention: 'FSA does not know this detained carcass (yet). Record the vet\'s decision again when the carcass shows as received.',
  not_a_vet: 'Pick the vet from the abattoir\'s list.',
  paper_signed_required: 'Say whether the vet signed the paper certificate.',
  portion_required: 'Write which portion was condemned.',
};

export function isUrgent(msg) {
  const p = msg.payload || {};
  if (msg.type === 'decision.record') return p.verdict === 'not';
  if (msg.type === 'nc.raise') return p.level === 'Critical';
  // Production (build spec 29 Nov 2026) sends its answer inside `data`: {"item_key": "prod.notifiable", "slot": 1, "data": {"status": ...}}
  const st = p.item_key === 'prod.notifiable' && p.data && typeof p.data === 'object' ? p.data.status : p.status;
  if (msg.type === 'entry.set') return (p.item_key === 'am.notifiable' || p.item_key === 'prod.notifiable') && (st === 'suspected' || st === 'confirmed');
  return false;
}

export class Outbox {
  constructor() { this.items = []; this.needs = []; this.held = []; this.lastReceived = null; this.attempts = 0; this.single = false; }

  // owner: the owner key of the person who entered it ('p:<person_id>', lib/phone/days.mjs); ownerLabel: his display name (what
  // another person on this phone is shown, never the login name). Both are the phone's own notes and are never sent (see wire()).
  add(msg, owner = null, label = null) {
    const item = { ...msg, urgent: isUrgent(msg) };
    if (owner) item.owner = owner;
    if (owner && label) item.ownerLabel = label;
    this.items.push(item);
    return item;
  }

  // Codex round 2, finding C (14 Nov 2026): a snapshot is INDEPENDENT of the outbox it came from. Before, fromJSON(toJSON()) shared the
  // arrays, so add() on a "copy" also changed the original: after a failed save the page put back an outbox that still held the failed
  // message, and it was sent on the next sync. The lists are copied, and each entry with them (applyResults changes a needs-attention
  // line in place). The messages themselves are plain data that is never changed in place.
  toJSON() {
    return { items: copyList(this.items), needs: copyList(this.needs), held: copyList(this.held), lastReceived: this.lastReceived, attempts: this.attempts,
             single: this.single };
  }

  static fromJSON(o) {
    const ob = new Outbox();
    Object.assign(ob, { items: copyList(o.items), needs: copyList(o.needs), held: copyList(o.held), lastReceived: o.lastReceived || null,
                        attempts: o.attempts || 0, single: !!o.single });
    return ob;
  }
}

function copyList(xs) {
  return Array.isArray(xs) ? xs.map((x) => (x && typeof x === 'object' ? { ...x } : x)) : [];
}

// Whose work may go out with this sign-in: the signed-in person's own (and messages from before owners were noted).
// A person's unsent work is NEVER sent under another person's sign-in: the server would record it in the wrong name.
const mine = (x, owner) => !owner || !x.owner || x.owner === owner;

export function nextBatch(ob, max = MAX_BATCH, owner = null) {
  const items = ob.items.filter((x) => mine(x, owner));
  const urgentRecords = new Set(items.filter((x) => x.urgent).map((x) => x.record_id));
  const first = items.filter((x) => urgentRecords.has(x.record_id));
  const rest = items.filter((x) => !urgentRecords.has(x.record_id));
  // After a call was refused as a whole (413 or 422) the messages go one at a time, so only the bad one is set aside.
  return [...first, ...rest].slice(0, ob.single ? 1 : max);
}

// The message as the server's fixed shape wants it: without the phone's own notes.
export function wire(item) {
  const { owner, ownerLabel, ...rest } = item;
  return rest;
}

// An urgent message the server REFUSED was not sent: the regional manager has not been told. It keeps the red line
// until a later message of the same kind for the same day is received (the inspector recorded it again).
const sameKind = (a, b) => a.type === b.type && a.record_id === b.record_id && (a.type !== 'entry.set' || (a.payload || {}).item_key === (b.payload || {}).item_key);
// QA P3 8 (14 Nov 2026): the "Not accepted" box no longer grows without end. A line is marked `resolved` (no longer shown) when a later
// message of the same kind for the same day is accepted, or refused again (the newer line replaces it). A line of a stop that was NOT
// SENT (notSent) is never hidden that way by a later refusal: only its own kind being received takes the red line away.
function setAside(ob, m, reason_code) {
  for (const n of ob.needs) if (!n.notSent && !n.resolved && sameKind(n.message, m)) n.resolved = true;
  ob.needs.push({ message: m, reason_code, sentence: REASON_TEXT[reason_code] || reason_code, ...(m.urgent ? { notSent: true } : {}) });
}

// A refusal as the page uses it; for an answer it says WHICH answer (QA defect 6: the refusal is marked on the answer itself).
function refusal(m, reason_code) {
  const r = { type: m.type, message_id: m.message_id, record_id: m.record_id, reason_code };
  if (m.type === 'entry.set' && m.payload) { r.item_key = m.payload.item_key; r.slot = m.payload.slot; }
  return r;
}

// res: { status, body } of the POST /sync call, or { status: 0 } when the call never got an answer.
// Returns { signIn, retry, results?, refused }: refused = the messages of this call the server did not accept.
export function applyResults(ob, sent, res) {
  if (res.status === 401) return { signIn: true, retry: false, refused: [] };
  if (res.status === 200 && res.body && Array.isArray(res.body.results)) {
    const byId = new Map(res.body.results.map((r) => [r.message_id, r]));
    const done = new Set();
    const refused = [];
    for (const m of sent) {
      const r = byId.get(m.message_id);
      if (!r) continue;
      done.add(m.message_id);
      if (r.received_at && (!ob.lastReceived || r.received_at > ob.lastReceived)) ob.lastReceived = r.received_at;
      if (r.outcome === 'rejected') { setAside(ob, m, r.reason_code); refused.push(refusal(m, r.reason_code)); }
      else for (const n of ob.needs) if (sameKind(n.message, m)) { if (n.notSent) n.notSent = false; n.resolved = true; }
      if (r.outcome === 'held') ob.held.push({ message: m, received_at: r.received_at });
    }
    ob.items = ob.items.filter((x) => !done.has(x.message_id));
    ob.attempts = 0;
    if (sent.length === 1) ob.single = false;
    return { signIn: false, retry: false, results: res.body.results, refused };
  }
  if (res.status === 422 || res.status === 413) {
    if (sent.length > 1) {              // which one is it? Nothing is given up: send them again one at a time
      ob.single = true;
      return { signIn: false, retry: false, refused: [] };
    }
    for (const m of sent) setAside(ob, m, 'malformed');
    const ids = new Set(sent.map((x) => x.message_id));
    ob.items = ob.items.filter((x) => !ids.has(x.message_id));
    ob.single = false;
    return { signIn: false, retry: false, refused: sent.map((m) => refusal(m, 'malformed')) };
  }
  ob.attempts += 1;                       // no answer, or 503: keep everything and try again later
  return { signIn: false, retry: true, refused: [] };
}

export function retryDelay(attempt) {
  const s = [2, 4, 8, 16, 32];
  return (attempt <= s.length ? s[attempt - 1] : 60) * 1000;
}

const hhmm = (iso) => { const x = String(iso || '').match(/T(\d\d:\d\d)/); return x ? x[1] : ''; };

export function statusLines(ob, owner = null) {
  const own = ob.items.filter((x) => mine(x, owner));
  const others = ob.items.filter((x) => !mine(x, owner));
  const n = own.length;
  // fix batch 7 (P2-1): the other person's display name; an owner kept by the older phone code shows only its last 4 digits
  const who = Array.from(new Set(others.map((x) => x.ownerLabel || (/^[ph]:/.test(String(x.owner)) ? 'another person' : maskLogin(x.owner))))).join(', ');
  return {
    waiting: n === 0 ? 'Nothing waiting to send.' : `${n} waiting to send.`,
    notSent: ob.items.some((x) => x.urgent) || ob.needs.some((x) => x.notSent) ? 'NOT SENT: phone the regional manager now.' : null,
    received: ob.lastReceived ? `Received by FSA at ${hhmm(ob.lastReceived)}.` : null,
    held: ob.held.length ? `Waiting for the regional manager to settle: ${ob.held.length} change(s).` : null,
    others: others.length ? `${others.length} waiting from another sign-in (${who}): NOT sent. That person must sign in on this phone to send them.` : null,
  };
}

// ---------- what the server REFUSED is not shown as done (the phone records its own actions before the answer comes) ----------
// "Already so on the server" refusals keep the phone's picture: the resolution, release or close is there, by someone else.
const ALREADY = { 'resolution.record': 'resolution_not_applicable', 'line.release': 'hold_not_open', 'morning.close': 'record_closed' };

export function undoRefused(day, refused) {
  let d = day;
  for (const r of refused || []) {
    if (!d || ALREADY[r.type] === r.reason_code) continue;
    const id = r.message_id;
    if (r.type === 'decision.record' && (d.decisions || []).some((x) => x.message_id === id && !x.refused)) {
      d = { ...d, decisions: d.decisions.map((x) => (x.message_id === id ? { ...x, refused: r.reason_code } : x)) };
      if (d.redecided && d.redecided.message_id === id) d = { ...d, redecided: null };      // the one more decision was refused: not used
    } else if (r.type === 'resolution.record' && (d.decisions || []).some((x) => x.resolution && x.resolution.message_id === id)) {
      d = { ...d, decisions: d.decisions.map((x) => (x.resolution && x.resolution.message_id === id ? { ...x, resolution: null } : x)) };
    } else if (r.type === 'morning.close' && d.closed && d.closed.message_id === id) {
      d = { ...d, closed: null };
    } else if (r.type === 'morning.resign' && d.resigned && d.resigned.message_id === id) {
      d = { ...d, resigned: null };
    } else if (r.type === 'nc.raise' && (d.ncs || []).some((x) => x.message_id === id && !x.refused)) {
      d = { ...d, ncs: d.ncs.map((x) => (x.message_id === id ? { ...x, refused: r.reason_code } : x)) };
    } else if (r.type === 'entry.set' && r.item_key !== undefined && r.slot !== undefined) {
      // QA defect 6 (14 Nov 2026): the answer the server refused is marked NOT ACCEPTED where it stands (never shown as recorded or "OK");
      // the mark goes when a new answer for the same question is typed, or one is accepted (page.js).
      d = { ...d, refusedEntries: { ...(d.refusedEntries || {}), [`${r.item_key}#${r.slot}`]: { reason_code: r.reason_code, message_id: id } } };
    } else if (r.type === 'correction.request' && (d.corrections || []).some((x) => x.message_id === id && !x.refused)) {
      // QA defect 3 (14 Nov 2026): a refused correction request is shown as NOT ACCEPTED with the reason, never as sent
      d = { ...d, corrections: d.corrections.map((x) => (x.message_id === id ? { ...x, refused: r.reason_code } : x)) };
    } else if (r.type === 'line.release' && (d.ncs || []).some((x) => x.released && x.released.message_id === id)) {
      d = { ...d, ncs: d.ncs.map((x) => (x.released && x.released.message_id === id ? { ...x, released: null } : x)) };
    } else if (r.type === 'vet.marked' && (d.vetMarks || []).some((x) => x.message_id === id && !x.refused)) {
      // Production (29 Nov 2026): a refused vet's decision is shown NOT ACCEPTED on its carcass, never as recorded
      d = { ...d, vetMarks: d.vetMarks.map((x) => (x.message_id === id ? { ...x, refused: r.reason_code } : x)) };
    }
  }
  return d;
}

// D2 (13 Nov 2026): when the server refuses a decision, a close or a second signature as OUT OF DATE, this phone's picture of the
// answers is not the server's (another inspector changed one, or an answer was held or refused). The server's answers become
// the phone's picture, so the inspector sees what the server holds and decides again; only this phone's OWN answers that are
// still waiting to be sent stay on top (they are not on the server yet). Returns a NEW day object.
export function adoptServerAnswers(day, serverValues, pendingEntries) {
  const values = { ...(serverValues || {}) };
  for (const m of pendingEntries || []) {
    const { item_key: k, slot, clear, ...v } = m.payload || {};
    if (k === undefined || slot === undefined) continue;
    if (clear) delete values[`${k}#${slot}`]; else values[`${k}#${slot}`] = v;
  }
  return { ...day, values };
}

// The "Not accepted" lines still shown: not resolved by a later message and not cleared by the person ("I have read these").
export const shownNeeds = (ob) => (ob.needs || []).filter((n) => !n.resolved && !n.cleared);

// "I have read these": every shown line is cleared EXCEPT a stop that was not sent (it stays until it is received).
export function clearRead(ob) {
  const o = Outbox.fromJSON(ob.toJSON());
  o.needs = o.needs.map((n) => (n.notSent ? n : { ...n, cleared: true }));
  return o;
}

export const liveDecisions = (day) => ((day && day.decisions) || []).filter((x) => !x.refused);

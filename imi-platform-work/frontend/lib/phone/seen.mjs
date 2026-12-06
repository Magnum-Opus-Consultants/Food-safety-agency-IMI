// "What this phone has SEEN" (Codex round 1, finding 5, 13 Nov 2026). First change wins (item 13): an answer names the ledger number the
// phone had seen, and the server holds it for the regional manager if that answer changed after that number, by another person.
// Before, an answer named the newest number of the WHOLE day as of the last refresh, although the refresh left the displayed answers
// as they were: a tap on an answer another inspector had meanwhile changed then looked up to date and silently replaced it.
// Now every answer the phone shows keeps the ledger number of THAT answer (`day.shown`), and `day.seenSeq` is only the number the phone
// last asked the server at (used for answers it holds no number for). Pure functions: no storage, no network, no clock.

const key = (k, slot) => `${k}#${slot}`;

// The ledger number a new answer for `k` names, or null when the phone has asked the server nothing yet.
export function baseFor(day, k) {
  const s = day && day.shown && day.shown[k];
  if (s !== undefined && s !== null) return s;
  return day && day.seenSeq !== undefined && day.seenSeq !== null ? day.seenSeq : null;
}

// The `shown` map with k's number fixed at the one the answer is typed against (the FIRST typing wins: a second tap before the
// server has answered the first still carries the same number). Returns a NEW map.
export function markSeen(day, k, base) {
  const shown = { ...((day && day.shown) || {}) };
  if (base !== null && base !== undefined && !(k in shown)) shown[k] = base;
  return shown;
}

// The server accepted this phone's own answer for k at ledger number `seq`: it is now shown, and seen, at that number.
export function noteAccepted(day, k, seq) {
  return { ...day, shown: { ...((day && day.shown) || {}), [k]: seq } };
}

// Codex round 2, finding B (14 Nov 2026): days cached by the older phone code have no `shown` map, and an answer typed before the phone
// had asked the server anything has no number of its own. Such a DISPLAYED answer counts as seen at the day's OLD seen number (the last
// number the phone had asked at before this refresh), or at 0 when it had asked nothing: never at the new number. So a tap on it names
// what the phone really saw, and a change another person made in between is held as a conflict instead of being replaced unseen.
const oldSeen = (day) => (Number.isInteger(day && day.seenSeq) ? day.seenSeq : 0);

const seqOf = (snap, k) => (snap.value_seqs && snap.value_seqs[k] !== undefined ? snap.value_seqs[k] : snap.last_chain_seq);

// A refresh: the server's answers the phone does not yet show (and has nothing waiting for) are shown, each with its own number; answers
// already shown keep what they show and the number they were seen at; `seenSeq` follows the server. A closed Morning that may change by
// an approved correction takes the server's whole picture. pendingKeys: the keys with an answer (or a clear) still waiting to be sent.
//
// QA defect 2 (14 Nov 2026): when the server holds a DIFFERENT answer at a NEWER ledger number than the one the phone showed (the regional
// manager applied a held change, or another inspector who had seen the answer changed it), the server's answer is shown and a note of the
// change is kept in `serverChanges` for the screen; it is then seen at its new number (it is displayed). Not touched: answers waiting to be
// sent (pendingKeys), this phone's own answers held for the regional manager while a clash of the day is still open (heldKeys), and a
// difference only in how a number is written (81,99 against 81.99).
const same = (a, b) => JSON.stringify(norm(a)) === JSON.stringify(norm(b));
function norm(v) {
  if (!v || typeof v !== 'object') return v;
  const o = {};
  for (const k of Object.keys(v).sort()) o[k] = typeof v[k] === 'string' ? v[k].trim().replace(',', '.') : v[k];
  return o;
}

export function mergeSnapshot(day, snap, pendingKeys, heldKeys = new Set()) {
  const values = { ...(day.values || {}) };
  const shown = { ...(day.shown || {}) };
  const changes = [...(day.serverChanges || [])];
  const clashOpen = (snap.held_count || 0) > 0;
  for (const k of Object.keys(values)) if (shown[k] === undefined || shown[k] === null) shown[k] = oldSeen(day);    // Codex r2 B
  for (const k of Object.keys(snap.values || {})) {
    if (pendingKeys.has(k)) continue;
    if (!(k in values)) { values[k] = snap.values[k]; shown[k] = seqOf(snap, k); continue; }
    const seq = seqOf(snap, k);
    if (clashOpen && heldKeys.has(k)) continue;
    if (Number.isInteger(seq) && seq > shown[k] && !same(values[k], snap.values[k])) {
      changes.push({ k, from: values[k], to: snap.values[k], seq });
      values[k] = snap.values[k]; shown[k] = seq;
    }
  }
  let out = { ...day, values, shown, adopted: true, seenSeq: snap.last_chain_seq };
  if (changes.length) out.serverChanges = changes;
  if (snap.closed && (snap.redecision_allowed || snap.resign_due)) {      // a closed Morning changes only by an approved correction: the server's picture is the truth
    const v = { ...(snap.values || {}) };
    const sh = {};
    for (const k of Object.keys(v)) sh[k] = seqOf(snap, k);
    out = { ...out, values: v, shown: sh };
  }
  return out;
}

// The server refused a decision, a close or a signature as OUT OF DATE (D2): the server's answers become the phone's picture, with
// their numbers; this phone's own answers still waiting to be sent stay on top, with the number each was typed against.
export function adoptSnapshot(day, snap, pendingEntries) {
  const values = { ...(snap.values || {}) };
  const shown = {};
  for (const k of Object.keys(values)) shown[k] = seqOf(snap, k);
  for (const m of pendingEntries || []) {
    const { item_key: ik, slot, clear, ...v } = m.payload || {};
    if (ik === undefined || slot === undefined) continue;
    const k = key(ik, slot);
    if (clear) delete values[k]; else values[k] = v;
    const own = day.shown && day.shown[k];
    shown[k] = own !== undefined && own !== null ? own : oldSeen(day);    // Codex r2 B: never the new number for an answer it has none for
  }
  return { ...day, values, shown, seenSeq: snap.last_chain_seq };
}

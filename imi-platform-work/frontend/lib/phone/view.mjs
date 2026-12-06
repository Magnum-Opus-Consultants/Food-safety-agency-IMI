// What the phone SHOWS about the Morning's decision, the instruction, the line holds and what can be resolved or released, built from the
// server's latest picture of the record (`day.server`) with the phone's OWN not-yet-answered actions on top (Codex round 1, finding 4).
// Before, the phone used only its own local lists: after another inspector recorded "may NOT commence" and raised a Critical, a phone that had
// recorded MAY went on showing "Done: Slaughter MAY commence" and Production open, with none of the stop's controls, and a phone that joined
// the day later never took the decision and holds the server already held.
//
// The overlay rule: a local decision, resolution, Critical or release is shown on top until the server's picture lists its message number in
// `accepted_message_ids` (the picture then carries it). A refused one is never shown. With no server picture yet (no signal since the day
// was opened) the local record alone is shown, as before. Pure function: no storage, no network, no clock.
//
// Codex round 2, finding A (14 Nov 2026): a decision of this phone that the server has NOT accepted yet is only a wish until it arrives.
// A waiting MAY never hides a "may NOT commence" that the server holds (another inspector's stop, received in the last refresh): the
// server's stop is shown, Production stays locked, and the MAY is listed apart as WAITING (`waiting`), not as done. The one exception is
// a MAY typed against THAT very stop (its message number is in the MAY's `over` note: the inspector saw the stop, resolved it, and
// decided again); then the MAY is shown on top, as before. A waiting NOT is always shown on top (a stop goes first).
import { liveDecisions } from './outbox.mjs';

const fromServerDecision = (sd) => ({
  verdict: sd.verdict, reasons: sd.reasons || '', at: sd.decided_at, message_id: sd.message_id, fh: sd.facts_hash, decision_id: sd.decision_id,
  resolution: sd.resolution ? { text: sd.resolution.text, at: sd.resolution.resolved_at } : null, fromServer: true, afterClose: !!sd.after_close,
});

const fromServerHold = (h) => ({
  message_id: h.nc_message_id, hold_id: h.hold_id, car_number: h.car_number, area: h.area, description: h.description, level: 'Critical', fromServer: true,
  byCorrection: !!h.opened_by_correction,          // A9: a Critical made by the regional manager's level correction: no hold to release
});

function prodLocked(latest, server) {
  if (!latest || latest.verdict !== 'not') return false;                 // a MAY (or no decision) locks nothing (R13)
  if (latest.fromServer && server && typeof server.instruction_active === 'boolean') {
    const resolvedHereOnly = !!latest.resolution && !(server.decision && server.decision.resolution);
    if (!resolvedHereOnly) return server.instruction_active;
    if (!latest.afterClose) return true;                                  // R13: a resolved stop before the close locks until a MAY
    const own = server.morning_outcome;
    return !!own && own.verdict === 'not';                                // the closed Morning's own decision counts again
  }
  return !(latest.afterClose && latest.resolution);
}

export function deriveMorning(day, fh) {
  const local = liveDecisions(day).filter((x) => !x.mirror);
  const server = day ? day.server : null;
  const ncs = ((day && day.ncs) || []).filter((n) => !n.refused);
  let latest = null;
  let holds;
  let earlier;
  let waiting = [];
  if (!server) {
    latest = local.length ? local[local.length - 1] : null;
    earlier = local.slice(0, -1);
    holds = ncs.filter((n) => n.level === 'Critical' && !n.released);
  } else {
    const acc = new Set(server.accepted_message_ids || []);
    const pend = local.filter((x) => !acc.has(x.message_id));
    const sd = server.decision ? fromServerDecision(server.decision) : null;
    const top = pend.length ? pend[pend.length - 1] : null;
    if (top && top.verdict === 'may' && sd && sd.verdict === 'not' && top.over !== sd.message_id) {
      waiting = [top];                                                      // Codex r2 A: the server's stop wins over a MAY not yet received
      latest = sd;
    } else latest = top || sd;
    if (latest && latest.fromServer && !latest.resolution) {                 // a resolution typed here for the server's NOT, not yet in the picture
      const mirror = ((day && day.decisions) || []).find((x) => x.message_id === latest.message_id && x.resolution && !x.refused);
      if (mirror) latest = { ...latest, resolution: mirror.resolution };
    }
    const notEarlier = new Set(waiting.map((x) => x.message_id));
    earlier = local.filter((x) => (!latest || x.message_id !== latest.message_id) && !notEarlier.has(x.message_id));
    const released = new Set(ncs.filter((n) => n.released).map((n) => n.message_id));     // released here, answered or not yet
    const fromServer = (server.open_holds || []).filter((h) => !released.has(h.nc_message_id)).map(fromServerHold);
    const pendingHere = ncs.filter((n) => n.level === 'Critical' && !n.released && !n.mirror && !acc.has(n.message_id));
    holds = [...fromServer, ...pendingHere];
  }
  const decisions = latest ? [...earlier, latest] : earlier;
  return {
    decisions, latest, holds, waiting,
    needsRes: !!latest && latest.verdict === 'not' && !latest.resolution,
    // Louis, 14 Nov 2026: a stop recorded after the close, once RESOLVED with the action taken, locks nothing any more (the closed Morning's
    // signed decision counts again). Any other NOT locks Production until a MAY is recorded (R13). The server's state says the same.
    // Fable QA P2-1 (16 Nov 2026): when the latest decision comes from the server, the phone FOLLOWS the server's instruction_active
    // (a resolved stop after the close on a day closed under "may NOT" stays locked: the closed Morning's own NOT counts again). Only a
    // resolution typed on this phone and not yet received is judged here, against the closed Morning's own decision (morning_outcome).
    prodLocked: prodLocked(latest, server),
    stale: !!latest && !!fh && !!latest.fh && latest.fh !== fh,
  };
}

// The phone page's ONE save (Codex round 1, finding 6), moved out of app/phone/page.js unchanged so it can be tested with a real
// failing store (Codex round 2, finding C, 14 Nov 2026). The outbox and/or the days go to the phone's store in a single transaction,
// so a local change and its message are never saved apart. If the store refuses (full, or closed) NOTHING of this change is kept in
// memory either (the earlier state is put back), so a later save can never write half of it; it returns false.
//
// ctx: { obRef, daysRef, allDaysRef, ownerRef, abIdsRef, saveRef } (React refs: { current }), putMany (the store's one-transaction write),
//      setOb, setDays, setSaveError (the page's state setters; plain functions in a test).
//
// Fable review P2-1 and P2-2 (14 Nov 2026): saves run ONE AFTER THE OTHER (a queue kept in saveRef), and a change may be given as a
// FUNCTION that builds it when its turn comes, from the state the store has confirmed (a failed save before it has been put back by
// then). So a second save can never carry the first one's unsaved message or answer, and when both fail nothing of either stays in
// memory. The sync takes its messages only from the outbox the store has CONFIRMED (sendableBatch), never from one whose save is still
// on its way. The red line about a failed save is cleared only by a save asked for AFTER that failure (not by one typed at the same moment).
import { Outbox, applyResults, nextBatch } from './outbox.mjs';
import { mergeVisible, partitionFor, withPartition } from './days.mjs';

function queueOf(ctx) {
  if (!ctx.saveRef) ctx.saveRef = { current: null };
  if (!ctx.saveRef.current) ctx.saveRef.current = { tail: Promise.resolve(), saved: undefined, failures: 0 };
  return ctx.saveRef.current;
}

// The outbox the store has confirmed (before the first save of this page: the one the page loaded from the store).
export function confirmedOutbox(ctx) {
  const q = queueOf(ctx);
  return q.saved === undefined ? ctx.obRef.current : q.saved;
}

// The next messages the sync may send: only saved ones, only this person's own.
export function sendableBatch(ctx, owner, max) {
  if (!owner) return [];             // fix batch 8 (P2-A): with no owner nothing is sent (never "everything is mine")
  return nextBatch(Outbox.fromJSON(confirmedOutbox(ctx).toJSON()), max, owner);
}

// change: { outbox, days } or a function returning it (called when this save's turn comes). Returns a promise of true (saved) or false.
export function commitChange(ctx, change) {
  const q = queueOf(ctx);
  const failuresAsked = q.failures;
  const run = q.tail.then(() => saveNow(ctx, q, typeof change === 'function' ? change() : change, failuresAsked));
  q.tail = run.catch(() => {});
  return run;
}

async function saveNow(ctx, q, change, failuresAsked) {
  const { outbox, days, allDays, extra } = change || {};
  const { obRef, daysRef, allDaysRef, ownerRef, abIdsRef } = ctx;
  const writes = { ...(extra || {}) };          // fix batch 8 (P3-4): other keys saved in the SAME transaction (e.g. the sign-in)
  if (q.saved === undefined) q.saved = obRef.current;
  const was = { ob: obRef.current, days: daysRef.current, all: allDaysRef.current };
  let c = null; let d = null;
  if (outbox) { c = Outbox.fromJSON(outbox.toJSON()); obRef.current = c; ctx.setOb(c); writes.outbox = c.toJSON(); }
  // fix batch 7 (P2-1): every person's days at once (a sign-in claims the days the older phone code kept under his login name)
  if (allDays) { allDaysRef.current = allDays; writes.daysBy = allDays; }
  if (days) {
    d = { ...days };
    daysRef.current = d; ctx.setDays(d);
    const owner = ownerRef.current;
    if (owner) {
      const part = mergeVisible(partitionFor(allDaysRef.current, owner), d, abIdsRef.current);
      allDaysRef.current = withPartition(allDaysRef.current, owner, part);
      writes.daysBy = allDaysRef.current;
    }
  }
  if (!Object.keys(writes).length) return true;
  try {
    await ctx.putMany(writes);
    if (c) q.saved = c;
    if (q.failures === failuresAsked) ctx.setSaveError(false);
    return true;
  } catch {
    if (c && obRef.current === c) { obRef.current = was.ob; ctx.setOb(was.ob); }
    if (d && daysRef.current === d) { daysRef.current = was.days; ctx.setDays(was.days); allDaysRef.current = was.all; }
    if (allDays && allDaysRef.current === writes.daysBy) allDaysRef.current = was.all;      // the claim was not saved: nothing of it is kept
    q.failures += 1;
    ctx.setSaveError(true);
    return false;
  }
}

// The outbox a new message is added to: a snapshot of the current one (enqueue in app/phone/page.js), and the message added to it.
export function withMessage(current, msg, owner, label = null) {
  const o = Outbox.fromJSON(current.toJSON());
  if (!owner) return { o, item: null };          // fix batch 8 (P2-A): no work is added with no owner
  const item = o.add(msg, owner, label);
  return { o, item };
}

// The server's answer to a sync call, applied to the outbox AS IT IS NOW (after the call), not to the copy taken before it: an answer
// typed while the call was on its way is in the current outbox and must stay there. Before the snapshot fix the copies shared one array,
// which hid this; with independent snapshots, writing back the earlier copy dropped those answers (found by the real-browser walk).
export function afterSync(current, sent, res) {
  const o = Outbox.fromJSON(current.toJSON());
  return { o, out: applyResults(o, sent, res) };
}

'use client';
// Batch A part 1 (addendum 11 v2.5, 2.7): the CAR register (a view) and the CAR print (16 lines, B005 V3), current wording only.
// P3 (19 Nov 2026): the register is shown as Louis's option C (see below), no longer as the 12-column table.
// "For outside FSA" prints never carry an FSA staff member's name (Louis, 16 Nov 2026, second sheet, answer 4).
import { useEffect, useRef, useState } from 'react';
import { api } from '../../lib/web-api';

// A15 walk fix (17 Nov 2026): a refusal is shown in plain words, never as a code.
export const CAR_REFUSAL = {
  check_required: 'a Major or Critical CAR needs an effective check on site in this round before it can be accepted',
  reply_required: 'the recipient\'s reply of this round is not recorded yet',
  reasons_required: 'a written reason is required',
  due_date_required: 'a new due date is required',
  car_not_issued: 'the CAR is not issued yet',
  car_withdrawn: 'the CAR is withdrawn',
  car_closed: 'the CAR is already closed',
  already_withdrawn: 'the CAR is already withdrawn',
  own_car: 'you raised this CAR or it is directed at you: someone else must do this',
  not_permitted: 'your role or area does not allow this on this CAR (a CAR to FSA staff: only the regional manager or the IMI manager)',
  review_not_applicable: 'this CAR is not in a state for this review',
  review_conditions_not_met: 'the conditions for this review are not met (reply and check of this round)',
  malformed: 'the form was not complete or not in the right form',
  // A9: the regional manager's correction window (72 hours since Louis, 19 Nov 2026): built from the server's number, see refusalWords
  nothing_changed: 'nothing was changed',
  immediate_action_required: 'a Major or Critical needs the immediate action: type it in the same correction',
  refused_by_database: 'the database refused it',
};
// Louis 19 Nov 2026: correction window 72 hours. Every word about it is built from the number the server sends
// (register: correction_window_hours, the ONE constant carcorrect.CORRECTION_WINDOW_HOURS), never written in here.
export function windowWords(hours) { return hours ? `${hours} hours` : 'hours of the correction window'; }
export function refusalWords(status, code, hours) {
  if (status === 403) return 'your role or area does not allow this on this CAR';
  if (code === 'correction_window_closed') return `the ${windowWords(hours)} for a correction are over (counted from when FSA received the CAR). Withdraw this CAR and the inspector raises a new one`;
  return CAR_REFUSAL[code] || `refused (${code || status})`;
}

// Fix batch 5, item 2 (Fable P3-3, 19 Nov 2026): the register printed for outside FSA says ON THE PAPER which CARs it holds (the line is
// the table's caption, so it prints with the table). Nothing when every CAR is listed ("Show older CARs").
export function printWindowLine(win) {
  if (!win || win.older_shown) return '';
  if (win.date_from || win.date_to) {
    const span = win.date_from && win.date_to ? `from ${win.date_from} to ${win.date_to}`
      : win.date_from ? `from ${win.date_from} onwards` : `up to ${win.date_to}`;
    return `Shows only the CARs of the dates asked for: ${span}. CARs outside these dates, open or closed, are not on this list.`;
  }
  if (win.from) return `Shows CARs from the last ${win.days} days (from ${win.from}) and every older CAR still open. Tick "Show older CARs" for all.`;
  return '';
}

// P3 register option C (Louis, 19 Nov 2026: the 12-column register is "absolutely too busy, it will frustrate the operator especially if
// there are a lot of NCRs"; after the research sheet: "I like c please"). A LIST on the left and ONE open CAR on the right.
// - Three big filter buttons: Needs me / Waiting on others / Closed, with counts. The server decides which list a CAR is in FOR THIS
//   PERSON (bucket, needs_reasons: the same permission rules as the buttons and the routes). 'Needs me' is the default when it is not empty.
// - A search box (CAR number, abattoir, words of the description) that looks in all three lists.
// - One short entry per CAR: level as a WORD (MINOR / MAJOR / ! CRITICAL), the main reason or status in words, abattoir and area, number.
//   Colour is never the only signal: every warning starts with "!" and is written out.
// - The open CAR shows every field the old table had (N1 to N9, wording, comments) and its buttons. "Correct (72 hours)" only while the
//   server says the correction is still open (correction_open: the correct route's own rule).
// - Under 700 px wide (a phone): the list fills the screen; tapping a CAR opens it full screen with a big Back button.
// The CAR print and "Print for outside FSA" (FSA staff names hidden) are unchanged.
const LEVEL_WORD = { Minor: 'MINOR', Major: 'MAJOR', Critical: '! CRITICAL' };
const REASON_ORDER = ['critical_open', 'overdue', 'not_issued', 'to_review', 'check_on_site', 'new_today', 'correction_open'];
const URGENT = new Set(['critical_open', 'overdue', 'not_issued']);
const PAGE = 12;
const FILTERS = [['needs_me', 'Needs me'], ['waiting', 'Waiting on others'], ['closed', 'Closed']];

export function reasonWords(r, reason, hours) {
  const d = r.days_overdue || 0;
  return {
    critical_open: '! CRITICAL OPEN',
    overdue: `! OVERDUE ${d} day${d === 1 ? '' : 's'}: no reply yet`,
    not_issued: '! NOT ISSUED yet',
    to_review: 'TO REVIEW: the reply is in',
    check_on_site: 'CHECK ON SITE: the reply is in',
    new_today: `NEW TODAY: check the wording (${windowWords(hours)})`,
    correction_open: `Wording may still be corrected (${windowWords(hours)})`,
  }[reason] || reason;
}

// Second round (Fable P3-3): the flags that ask for attention ("date to be checked", "a late line arrived", "closed late", "corrected by
// the regional manager") are said on the line too, not only in the open CAR. Overdue, not issued and awaiting replacement are already said.
const SAID_ON_LINE = new Set(['overdue', 'not_issued_reminder', 'awaiting_replacement']);
export function flagHint(r) {
  const f = r.flags || [];
  const t = r.flag_texts || [];
  const i = f.findIndex((x) => !SAID_ON_LINE.has(x));
  return i >= 0 && t[i] ? `! ${t[i]}` : '';
}

export function statusLine(r, hours) {
  if (r.needs_reasons && r.needs_reasons.length) return reasonWords(r, r.needs_reasons[0], hours);
  // second round (Fable P3-4): an overdue CAR says so also to a viewer who does not follow it up (a vet)
  if (r.status === 'issued' && (r.flags || []).includes('overdue')) return `! OVERDUE ${r.days_overdue || 0} day${r.days_overdue === 1 ? '' : 's'}: waiting for the reply`;
  if (r.status === 'withdrawn') return (r.flags || []).includes('awaiting_replacement') ? 'withdrawn: waiting for the new CAR' : 'withdrawn';
  if (r.status === 'closed') return r.N6 === 'Yes (closed without reply)' ? 'closed without reply' : 'closed';
  return {
    raised: 'waiting: the inspector issues it',
    issued: `waiting for the reply${r.due_on ? ` (due ${r.due_on})` : ''}`,
    awaiting_check: 'waiting for the check on site',
    awaiting_review: 'waiting for the office review',
  }[r.status] || r.status_text;
}

function rank(r) {
  const i = REASON_ORDER.indexOf((r.needs_reasons || [])[0]);
  return i < 0 ? 99 : i;
}
export function sortRows(list, bucket) {
  const out = [...list];
  if (bucket === 'needs_me') out.sort((a, b) => rank(a) - rank(b) || (b.days_overdue || 0) - (a.days_overdue || 0) || a.date.localeCompare(b.date) || a.N2.localeCompare(b.N2));
  else if (bucket === 'waiting') out.sort((a, b) => (a.due_on || '9999').localeCompare(b.due_on || '9999') || a.date.localeCompare(b.date) || a.N2.localeCompare(b.N2));
  else out.sort((a, b) => b.date.localeCompare(a.date) || b.N2.localeCompare(a.N2));
  return out;
}
function matches(r, q) {
  const w = r.wording || {};
  return [r.N2, r.abattoir_code, r.abattoir_name, r.N3, w.description, w.category, w.immediate_action, r.recipient, r.status_text,
    ...(r.flag_texts || [])].some((x) => (x || '').toLowerCase().includes(q));
}

// Veritas look (27 Nov 2026): the switches and the print button in one tidy bar, the filters, the abattoir and the search side by side,
// the open CAR as a card, and every action (correct, review, new due date, withdraw) as a form card in the app's style: a title, labelled
// boxes one under the other, choices as tappable chips, the buttons in a footer. On a phone the open CAR fills the screen (no frame).
// Look only: every word, box, condition and data-testid is unchanged.
const C_CSS = `
[data-testid=cars-register] { scroll-margin-top: calc(var(--top, 60px) + 8px); }
.imi-c-tools { display: flex; flex-direction: column; gap: 10px; margin: 4px 0 14px; padding: 12px 14px; border: 1px solid var(--line, #DCDCDC); border-radius: 8px; background: var(--card, #fff); }
.imi-office main.imi-mgr p.imi-c-win { margin: 0; font-size: 13px; color: var(--muted, var(--muted, #6D6D6D)); }
.imi-c-win:empty { display: none; }
.imi-c-toolrow { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.imi-c-toggle { display: inline-flex; align-items: center; gap: 2px; min-height: 36px; padding: 4px 12px 4px 10px; border: 1.5px solid var(--line, #DCDCDC); border-radius: 6px;
  background: var(--card, #fff); font-size: 13px; font-weight: 500; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); line-height: 1.35; cursor: pointer; }
.imi-c-toggle:hover { background: var(--chip, #F6F6F6); }
.imi-c-toggle:has(input:checked) { border-color: var(--teal, var(--brand, #007890)); background: var(--teal-soft, #E9F4F6); color: var(--ink, var(--ink, #1D1D1D)); }
.imi-office .imi-c-toggle input[type=checkbox] { flex: none; margin: 0 6px 0 0; }
.imi-office .imi-c-toolrow .imi-c-printbtn { margin-left: auto; }
.imi-c-filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
/* Louis's look (28 Nov 2026): the three lists as his round filter buttons (the chosen one soft green with a green frame) */
.imi-office .imi-c-filter { border: 2px solid var(--line, #DCDCDC); border-radius: 999px; padding: 6px 16px; background: var(--card, #fff); color: var(--ink, var(--ink, #1D1D1D)); font-weight: 500; min-width: 44px; }
.imi-office .imi-c-filter:hover:not(:disabled) { background: var(--chip, #F6F6F6); }
.imi-office .imi-c-filter[aria-pressed="true"], .imi-office .imi-c-filter[aria-pressed="true"]:hover:not(:disabled) { background: var(--teal-soft, #E9F4F6); border-color: var(--teal, var(--brand, #007890)); color: var(--teal, var(--brand, #007890)); font-weight: 700; }
.imi-c-find { display: flex; flex-wrap: wrap; gap: 10px 14px; margin: 4px 0 12px; }
.imi-c-search { display: flex; flex-direction: column; gap: 4px; flex: 1 1 320px; min-width: 0; margin: 0; font-weight: 600; font-size: 13px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-c-search.imi-c-ab { flex: 0 1 320px; }
.imi-office main.imi-mgr .imi-c-search select, .imi-office main.imi-mgr .imi-c-search input { display: block; width: 100%; max-width: none; margin: 0; background: var(--card, #fff); font-weight: 400; }
.imi-office main.imi-mgr p.imi-c-found { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin: 0 0 12px; font-size: 13.5px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-c-split { display: grid; grid-template-columns: 1fr; gap: 16px; }
@media (min-width: 900px) { .imi-c-split { grid-template-columns: 400px 1fr; align-items: start; } }
.imi-c-list { border: 1px solid var(--line, #DCDCDC); border-radius: 8px; overflow: hidden; background: var(--card, #fff); }
.imi-office .imi-c-line { display: block; width: 100%; text-align: left; background: var(--card, #fff); border: 0; border-radius: 0; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); padding: 10px 14px; min-height: 60px; cursor: pointer; color: var(--ink, var(--ink, #1D1D1D)); font-weight: 400; }
.imi-office .imi-c-line:hover { background: var(--chip, #F6F6F6); }
.imi-office .imi-c-line[aria-current="true"] { background: var(--teal-soft, #E9F4F6); box-shadow: inset 4px 0 0 var(--teal, var(--brand, #007890)); }
.imi-c-l1 { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
/* the level as Louis's severity pills: Minor grey, Major amber, Critical red */
.imi-c-lvl { display: inline-block; font-weight: 700; font-size: 11.5px; padding: 1px 9px; border-radius: 999px; background: var(--chip, #F6F6F6); color: var(--muted, var(--muted, #6D6D6D)); border: 0; letter-spacing: .3px; }
.imi-c-lvl.lvl-major { background: var(--amber-soft, var(--warn-soft, #FFF4E0)); color: var(--amber, var(--warn, #8A5A00)); }
.imi-c-lvl.crit { background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); }
.imi-c-why { font-weight: 600; font-size: 14px; }
/* the register's "problem" red is #B00020 (the browser tests read this exact colour; colour is never the only signal: "!" is written too) */
.imi-office main.imi-mgr .imi-c-why.urgent { color: #B00020; }
.imi-c-flag { font-size: 12.5px; font-weight: 600; color: var(--amber, var(--warn, #8A5A00)); }
.imi-c-l2 { display: block; font-size: 13px; color: var(--muted, var(--muted, #6D6D6D)); margin-top: 3px; }
.imi-c-num { font-family: var(--mono, Menlo, Consolas, monospace); font-size: 12.5px; }
.imi-c-pane { border: 1px solid var(--line, #DCDCDC); border-radius: 8px; padding: 16px 20px; background: var(--card, #fff); min-width: 0; container-type: inline-size; }
.imi-office main.imi-mgr .imi-c-pane > h3 { margin: 0 0 6px; font-size: 18px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.imi-office main.imi-mgr p.imi-c-openwhy { margin: 0 0 6px; }
.imi-c-dl { display: grid; grid-template-columns: 1fr; gap: 10px 20px; margin: 12px 0; padding: 12px 0; border-top: 1px solid var(--hair, var(--line, #ECECEC)); border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); }
@media (min-width: 900px) { .imi-c-dl { grid-template-columns: repeat(3, minmax(0, 1fr)); } .imi-c-dl .wide { grid-column: 1 / -1; } }
.imi-c-dl dt { font-size: 12px; color: var(--muted, var(--muted, #6D6D6D)); font-weight: 600; }
.imi-c-dl dd { margin: 0; }
.imi-office main.imi-mgr .imi-c-bad { color: #B00020; }
.imi-office main.imi-mgr .imi-c-crit { color: #B00020; font-weight: 700; }
.imi-c-small { font-size: .85em; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-c-flagtext { display: inline; margin-left: 4px; padding: 1px 8px; border-radius: 6px; background: var(--amber-soft, var(--warn-soft, #FFF4E0)); color: var(--amber, var(--warn, #8A5A00)); font-weight: 600; font-size: 13px;
  -webkit-box-decoration-break: clone; box-decoration-break: clone; }
.imi-office main.imi-mgr p.imi-c-hint { margin: 0 0 8px; padding: 8px 12px; border-left: 4px solid var(--teal, var(--brand, #007890)); border-radius: 8px; background: var(--teal-soft, #E9F4F6); font-size: 13.5px; }
.imi-c-acts { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 4px; }
.imi-c-acts button, .imi-c-more, .imi-c-back { min-width: 44px; padding: 0 16px; font-weight: 600; }
.imi-office .imi-c-more { border: 0 !important; border-radius: 0 !important; min-height: 48px; width: 100%; }
.imi-office .imi-c-back { font-size: 16px !important; min-height: 52px !important; margin-bottom: 12px; width: 100%; }
.imi-office .imi-c-back + h3, .imi-office [data-testid=car-back-bottom] { margin-top: 4px; }
/* ---- the action forms (correct, review, new due date, withdraw): a card with a title, labelled boxes and a footer with the buttons ---- */
.imi-office .imi-c-form { padding: 0; margin: 14px 0 6px; background: var(--card, #fff); border: 1px solid var(--line, #DCDCDC); border-radius: 8px; overflow: hidden;
  box-shadow: inset 0 3px 0 var(--teal, var(--brand, #007890)); }
.imi-c-form-head { padding: 14px 16px 10px; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); font-size: 15.5px; line-height: 1.4; }
.imi-office main.imi-mgr .imi-c-form-head b { font-weight: 700; }
.imi-c-fbody { padding: 14px 16px 2px; }
.imi-office main.imi-mgr .imi-c-fbody p { margin: 0 0 12px; }
.imi-office main.imi-mgr .imi-c-fbody p.imi-c-intro { font-size: 13px; color: var(--muted, var(--muted, #6D6D6D)); }
.imi-c-field { display: flex; flex-direction: column; gap: 5px; margin: 0 0 14px; font-size: 13px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); min-width: 0; }
.imi-office main.imi-mgr .imi-c-field input:not([type=checkbox]):not([type=radio]), .imi-office main.imi-mgr .imi-c-field select, .imi-office main.imi-mgr .imi-c-field textarea {
  width: 100%; max-width: 100%; margin: 0; font-weight: 400; color: var(--ink, var(--ink, #1D1D1D)); }
.imi-office main.imi-mgr .imi-c-field input[type=date]:not([type=checkbox]):not([type=radio]) { width: auto; min-width: 200px; align-self: flex-start; }
.imi-office main.imi-mgr .imi-c-field textarea { min-height: 76px; resize: vertical; }
.imi-c-two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 12px; }
.imi-c-cap { display: block; margin: 0 0 6px; font-size: 13px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-c-opts { display: flex; flex-direction: column; gap: 8px; margin: 0 0 14px; }
.imi-c-opt { display: flex; align-items: center; gap: 4px; min-height: 44px; padding: 8px 12px; border: 1.5px solid var(--line, #DCDCDC); border-radius: 6px; background: var(--card, #fff);
  font-size: 14px; font-weight: 500; color: var(--ink, var(--ink, #1D1D1D)); line-height: 1.35; cursor: pointer; }
.imi-c-opt:hover { background: var(--chip, #F6F6F6); }
.imi-c-opt:has(input:checked) { border-color: var(--teal, var(--brand, #007890)); background: var(--teal-soft, #E9F4F6); font-weight: 600; }
.imi-c-opt.is-warn:has(input:checked) { border-color: var(--amber-line, #E8C88A); background: var(--amber-soft, var(--warn-soft, #FFF4E0)); }
.imi-office .imi-c-opt input { flex: none; margin: 0 8px 0 0; }
.imi-office .imi-c-chips { display: flex; flex-wrap: wrap; gap: 8px; border: 0; padding: 0; margin: 0 0 14px; min-width: 0; }
.imi-office .imi-c-chips legend { float: left; width: 100%; padding: 0; margin: 0 0 6px; font-size: 13px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-c-chip { display: inline-flex; align-items: center; gap: 2px; min-height: 40px; min-width: 104px; padding: 4px 14px 4px 12px; border: 1.5px solid var(--line, #DCDCDC); border-radius: 6px;
  background: var(--chip, #F6F6F6); font-weight: 600; font-size: 14px; color: var(--ink, var(--ink, #1D1D1D)); cursor: pointer; }
.imi-c-chip.lvl-Minor { border-color: var(--teal, var(--brand, #007890)); }
.imi-c-chip.lvl-Major { border-color: #A87A1F; }
.imi-c-chip.lvl-Critical { border-color: var(--red-line, var(--no, #EC343C)); }
.imi-c-chip.lvl-Minor:has(input:checked) { background: var(--teal-soft, #E9F4F6); color: var(--teal, var(--brand, #007890)); }
.imi-c-chip.lvl-Major:has(input:checked) { background: var(--amber-soft, var(--warn-soft, #FFF4E0)); color: var(--amber, var(--warn, #8A5A00)); }
.imi-c-chip.lvl-Critical:has(input:checked) { background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); }
.imi-office .imi-c-chip input { flex: none; margin: 0 8px 0 0; }
.imi-office .imi-c-chip.lvl-Major input { accent-color: var(--amber, var(--warn, #8A5A00)); }
.imi-office .imi-c-chip.lvl-Critical input { accent-color: var(--red, var(--no, #C42630)); }
.imi-c-sig { margin: 0 0 14px; }
.imi-office main.imi-mgr .imi-c-sig canvas { display: block; box-sizing: content-box; width: 300px; height: 110px; max-width: none; }
.imi-office main.imi-mgr p.imi-c-alert { padding: 10px 14px; border: 1.5px solid var(--red-line, var(--no, #EC343C)); border-radius: 6px; background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); font-weight: 600; }
.imi-c-form-acts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 12px 16px; border-top: 1px solid var(--hair, var(--line, #ECECEC)); background: var(--wash, var(--wash, #FAFAFA)); }
.imi-office .imi-c-form-acts button { min-width: 104px; }
.imi-c-fbody > div[data-testid=car-correct-closed] > p:last-child { margin-bottom: 12px; }
/* ---- the CAR print on the screen: the paper's 16 lines as a tidy list (label left, value right) ---- */
.imi-office .imi-c-print { padding: 0; margin: 14px 0 6px; overflow: hidden; }
.imi-office main.imi-mgr .imi-c-print > h3 { margin: 0; padding: 14px 16px 10px; font-size: 15.5px; line-height: 1.4; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); box-shadow: inset 0 3px 0 var(--teal, var(--brand, #007890)); }
.imi-office main.imi-mgr .imi-c-print > p { margin: 10px 16px 0; }
.imi-office main.imi-mgr .imi-c-print > p[data-testid=car-print-internal] { padding: 8px 12px; border-radius: 8px; background: var(--amber-soft, var(--warn-soft, #FFF4E0)); color: var(--amber, var(--warn, #8A5A00)); }
.imi-c-ptable { width: calc(100% - 32px); margin: 8px 16px 4px; border-collapse: collapse; font-size: 13.5px; }
.imi-c-ptable td { padding: 7px 8px 7px 0; vertical-align: top; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); }
.imi-c-ptable tr:last-child td { border-bottom: 0; }
.imi-c-ptable td.imi-c-pno { width: 1%; white-space: nowrap; padding-right: 12px; color: var(--muted, var(--muted, #6D6D6D)); font-size: 12px; font-weight: 600; }
.imi-c-ptable td.imi-c-plab { width: 36%; color: var(--muted, var(--muted, #6D6D6D)); }
.imi-c-ptable td.imi-c-pval { color: var(--ink, var(--ink, #1D1D1D)); font-weight: 500; }
.imi-office main.imi-mgr .imi-c-print > p.imi-c-pfoot { margin: 6px 16px 14px; font-size: 13px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
@container (max-width: 520px) {
  .imi-c-two { grid-template-columns: minmax(0, 1fr); }
  .imi-c-ptable td.imi-c-plab { width: 40%; }
}
/* ---- a phone: the open CAR fills the screen, no frame; the buttons share the width ---- */
[data-testid=cars-register][data-view=car] .imi-c-pane { border: 0; border-radius: 0; padding: 0; }
@media (max-width: 699px) {
  .imi-c-tools { padding: 12px; }
  .imi-c-toolrow { flex-direction: column; align-items: stretch; }
  .imi-c-toggle { min-height: 44px; font-size: 14px; }
  .imi-office .imi-c-toolrow .imi-c-printbtn { margin-left: 0; width: 100%; }
  .imi-c-search, .imi-c-search.imi-c-ab { flex: 1 1 100%; }
  .imi-office .imi-c-acts button { flex: 1 1 auto; }
  .imi-office .imi-c-form { margin-left: 0; margin-right: 0; }
  .imi-c-form-head { padding: 12px 12px 10px; }
  .imi-c-fbody { padding: 12px 12px 2px; }
  .imi-c-form-acts { padding: 12px; }
  .imi-office .imi-c-form-acts button { flex: 1 1 120px; }
  .imi-office main.imi-mgr .imi-c-field input[type=date]:not([type=checkbox]):not([type=radio]) { width: 100%; align-self: stretch; }
  .imi-c-chip { flex: 1 1 96px; min-width: 0; min-height: 44px; }
  .imi-c-ptable { width: calc(100% - 24px); margin-left: 12px; margin-right: 12px; }
  .imi-office main.imi-mgr .imi-c-print > h3 { padding-left: 12px; padding-right: 12px; }
  .imi-office main.imi-mgr .imi-c-print > p { margin-left: 12px; margin-right: 12px; }
  .imi-office main.imi-mgr .imi-c-print > p.imi-c-pfoot { margin-left: 12px; margin-right: 12px; }
}
.imi-c-printonly { display: none; }
/* third round (Fable re-check P3-2): what goes on PAPER. With one CAR's print open: only that block. Otherwise: only the register table.
   Never Today's mornings, alerts, the list or the open CAR box. Not while the C015 print is open: then c015.js prints only the C015 (27 Nov 2026; before, the whole page). */
@media print {
  main.imi-mgr:not(:has([data-testid=c015])) > *:not([data-testid=cars-register]) { display: none !important; }
  main.imi-mgr:not(:has([data-testid=c015])) [data-testid=cars-register] > *:not(.imi-c-printonly):not(.imi-c-split) { display: none !important; }
  [data-testid=cars-register].imi-print-register .imi-c-split { display: none !important; }
  [data-testid=cars-register].imi-print-car .imi-c-printonly { display: none !important; }
  [data-testid=cars-register].imi-print-car .imi-c-list { display: none !important; }
  [data-testid=cars-register].imi-print-car .imi-c-pane { border: 0 !important; padding: 0 !important; }
  [data-testid=cars-register].imi-print-car .imi-c-pane > *:not([data-testid=car-print]) { display: none !important; }
  [data-testid=car-print] button { display: none !important; }
  /* Veritas look: the CAR's paper takes the whole width (the hidden list must not leave it in the narrow first column), plainly lined */
  [data-testid=cars-register].imi-print-car .imi-c-split { display: block !important; }
  [data-testid=car-print] .imi-c-form-acts { display: none !important; }
  .imi-office .imi-c-print { overflow: visible !important; }
  .imi-office main.imi-mgr .imi-c-print > h3 { padding: 0 0 8px !important; border: 0 !important; box-shadow: none !important; font-size: 16px; }
  .imi-office main.imi-mgr .imi-c-print > p { margin: 6px 0 0 !important; }
  .imi-office main.imi-mgr .imi-c-print > p[data-testid=car-print-internal] { padding: 0 !important; background: none !important; color: #000 !important; }
  .imi-c-ptable { width: 100% !important; margin: 6px 0 !important; font-size: 12px; }
  .imi-c-ptable td { border: 1px solid #999 !important; padding: 5px 6px !important; color: #000 !important; }
  .imi-c-ptable td.imi-c-plab { width: 32%; }
}
@media print { .imi-c-printonly { display: table; border-collapse: collapse; width: 100%; font-size: 11px; } .imi-c-printonly td, .imi-c-printonly th { border: 1px solid #999; padding: 2px 4px; vertical-align: top; }
  /* dates and CAR numbers stay whole (the page's "break anywhere" would cut "not issued" and the numbers into pieces) */
  .imi-c-printonly td, .imi-c-printonly th { overflow-wrap: break-word; word-break: normal; }
  .imi-c-printonly td:nth-child(1), .imi-c-printonly td:nth-child(2) { white-space: nowrap; } }
`;

export default function Cars({ me, tick, auto, setNote }) {
  const [rows, setRows] = useState(null);
  const [counts, setCounts] = useState(null);
  const [abattoirs, setAbattoirs] = useState([]);      // Louis, 19 Nov 2026: the abattoirs of the viewer's scope (from the server)
  const [abattoir, setAbattoir] = useState('');        // '' = all my abattoirs
  const [winHours, setWinHours] = useState(null);      // Louis 19 Nov 2026: the correction window in hours, from the server (72)
  const [external, setExternal] = useState(false);
  // fix batch 4 (19 Nov 2026): the register opens on the last 90 days plus every older CAR still open; "show older" lists every CAR
  const [older, setOlder] = useState(false);
  const [win, setWin] = useState(null);
  const [print, setPrint] = useState(null);
  const [reload, setReload] = useState(0);
  // null = the default list: 'Needs me' when it is not empty, else 'Waiting on others'. Second round (Fable P3-2): the default is FOLLOWED
  // at every refresh until the person presses a filter button himself (new work that arrives then shows as a list, not only as a number).
  const [filter, setFilter] = useState(null);
  const sectionRef = useRef(null);
  const backRef = useRef(null);
  const [backTo, setBackTo] = useState(null);         // phone: the CAR whose line gets the focus again after Back
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState(null);     // nc_id of the open CAR
  const [shown, setShown] = useState(PAGE);
  const [isPhone, setIsPhone] = useState(false);
  const [phoneOpen, setPhoneOpen] = useState(false);  // on a phone: the open CAR fills the screen
  const can = me.permissions.includes('record.read');
  const shownFor = useRef(null);         // A15 walk 5 fix: which register (inside or outside FSA) the rows on screen belong to
  // Codex round 3 (19 Nov 2026), P1: a CAR print asked for under one audience (inside or outside FSA) must never be shown under the
  // other. Every change of the tick, of the open CAR and every Back makes a new generation: an answer is taken only if its generation
  // AND its audience still match; and a print is shown (and printable) only while print.external equals the tick.
  const printGen = useRef(0);
  const externalNow = useRef(false);
  externalNow.current = external;
  const dropPrint = () => { printGen.current += 1; setPrint(null); };
  const latest = useRef(0);
  // A6: withdraw (RM or IMI manager; reason and kind required; any status) and due date change (ARM or RM, issued CARs)
  const [act, setAct] = useState(null);           // {row, kind: 'withdraw'|'due'|'review', ...}
  const sigRef = useRef(null);
  const drawing = useRef(false);
  const [drawn, setDrawn] = useState(false);
  // Fable review 17 Nov 2026, P3-2: one call at a time; a double click on Confirm never sends a second review, withdrawal or due date.
  const busy = useRef(false);
  const [sending, setSending] = useState(false);
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined;
    const mq = window.matchMedia('(max-width: 699px)');
    const on = () => setIsPhone(mq.matches);
    on();
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);
  useEffect(() => {
    if (!can) return;
    // A15 walk 5 fix (17 Nov 2026): when "Print for outside FSA" is switched, the rows of the OTHER register (with FSA staff names) are
    // taken off the screen at once, not left there until the new list arrives; and an older answer that arrives late never replaces a newer one.
    // Codex round 3 P1: on a switch of the tick, any print still on its way was asked for under the other audience: thrown away
    if (shownFor.current !== external) { setRows(null); setPrint(null); printGen.current += 1; }
    const n = ++latest.current;
    const qs = [external ? 'for=external' : '', older ? 'older=1' : ''].filter(Boolean).join('&');
    api('cars/register' + (qs ? `?${qs}` : ''), { auto }).then((r) => {
      if (n !== latest.current) return;
      shownFor.current = external;
      setRows(r.status === 200 ? r.data.rows : { error: r.status });
      setCounts(r.status === 200 ? r.data.counts || null : null);
      setAbattoirs(r.status === 200 ? r.data.abattoirs || [] : []);
      if (r.status === 200 && r.data.correction_window_hours) setWinHours(r.data.correction_window_hours);
      setWin(r.status === 200 ? r.data.window || null : null);
    });
  }, [can, tick, auto, external, older, reload]);
  // the rows on screen are shown only while they belong to the register asked for (inside or outside FSA): in the one render between
  // ticking "Print for outside FSA" and the effect that clears them, the old rows (with FSA staff names) must not be shown as "outside"
  const fresh = shownFor.current === external;
  const ok = Array.isArray(rows) && fresh;
  // the abattoir dropdown (Louis, 19 Nov 2026): one abattoir, or all of the viewer's; it narrows the lists, the counts and the search
  const all = ok ? (abattoir ? rows.filter((x) => x.abattoir_code === abattoir) : rows) : [];
  const n = (!abattoir && counts) || { needs_me: all.filter((r) => r.bucket === 'needs_me').length, waiting: all.filter((r) => r.bucket === 'waiting').length,
    closed: all.filter((r) => r.bucket === 'closed').length };
  const current = filter || (n.needs_me ? 'needs_me' : n.waiting ? 'waiting' : n.closed ? 'closed' : 'needs_me');
  const q = search.trim().toLowerCase();
  const list = q ? [...sortRows(all.filter((r) => r.bucket === 'needs_me'), 'needs_me'), ...sortRows(all.filter((r) => r.bucket === 'waiting'), 'waiting'),
    ...sortRows(all.filter((r) => r.bucket === 'closed'), 'closed')].filter((r) => matches(r, q))
    : sortRows(all.filter((r) => r.bucket === current), current);
  // Second round (Fable P3-1): the open CAR never switches under the person's hands. The CAR open by default (the first of the list) is
  // stored as THE chosen one; at the 30-second refresh, or when the list changes, the same CAR stays open while the list still holds it,
  // and while a form (withdraw, review, correct, due date) is open it stays open even if the list no longer holds it.
  // third round (Fable re-check P3-1): the saved row of an open form is used ONLY under the audience it was opened under (inside or
  // outside FSA), so a staff name of an inside row can never show under the outside-FSA tick
  const open = all.find((r) => r.nc_id === selected) || (act && act.row && act.aud === external && act.row.nc_id === selected ? act.row : null)
    || (!isPhone && !q && !selected ? list[0] : null) || null;
  useEffect(() => {
    if (!ok) return;
    if (!isPhone && !selected && open) setSelected(open.nc_id);
    // fix batch 7 (Fable A-P3-2, 23 Nov 2026): the open CAR dropped off the list: its print box closes with it (it stayed open under another CAR)
    if (selected && !act && !all.some((r) => r.nc_id === selected)) { setSelected(null); dropPrint(); }
    if (abattoir && !abattoirs.some((a) => a.code === abattoir)) setAbattoir('');        // Fable P3-7: an abattoir no longer in scope
  }, [ok, rows, isPhone, selected, act, abattoirs]);       // eslint-disable-line react-hooks/exhaustive-deps
  // third round (Fable re-check P3-1): switching either tick closes any open form and print and forgets the open CAR (its row belongs to
  // the list asked for before the switch); the first CAR of the new list opens as usual
  const ticks = useRef(null);
  useEffect(() => {
    const now = `${external}|${older}`;
    if (ticks.current !== null && ticks.current !== now) { setAct(null); setSelected(null); dropPrint(); }
    ticks.current = now;
  }, [external, older]);                    // eslint-disable-line react-hooks/exhaustive-deps
  const phoneCarNow = isPhone && phoneOpen && !!open;
  // Second round (Fable P2-2): on a phone the CAR opens IN the register section: that section comes into view and Back gets the focus;
  // after Back, the line of that CAR comes into view and gets the focus (not the top of the office page).
  useEffect(() => {
    if (phoneCarNow && sectionRef.current) {
      sectionRef.current.scrollIntoView({ block: 'start' });
      if (backRef.current) backRef.current.focus({ preventScroll: true });
    }
  }, [phoneCarNow, open && open.nc_id]);    // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (phoneCarNow || !backTo || typeof document === 'undefined') return;
    const el = document.querySelector(`[data-testid="car-row-${backTo}"]`);
    if (el) { el.scrollIntoView({ block: 'center' }); el.focus({ preventScroll: true }); }
    setBackTo(null);
  }, [phoneCarNow, backTo]);
  if (!can) return null;
  function pick(r) {
    if (!open || open.nc_id !== r.nc_id) { setAct(null); dropPrint(); }
    setSelected(r.nc_id);
    if (isPhone) setPhoneOpen(true);
  }
  function chooseAbattoir(code) {
    const base = ok ? (code ? rows.filter((x) => x.abattoir_code === code) : rows) : [];
    const b = base.some((x) => x.bucket === 'needs_me') ? 'needs_me' : base.some((x) => x.bucket === 'waiting') ? 'waiting' : 'closed';
    const first = sortRows(base.filter((x) => x.bucket === b), b)[0];
    setAbattoir(code); setFilter(null); setShown(PAGE); setAct(null); dropPrint(); setSelected(first ? first.nc_id : null); setPhoneOpen(false);
  }
  function chooseFilter(b) {
    setFilter(b); setSearch(''); setShown(PAGE); setAct(null); dropPrint();
    const first = sortRows(all.filter((r) => r.bucket === b), b)[0];
    setSelected(first ? first.nc_id : null);
  }
  async function doAct() {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    try { await doActOnce(); } finally { busy.current = false; setSending(false); }
  }
  async function doActOnce() {
    if (act.kind === 'correct') return doCorrect();
    const r = act.kind === 'withdraw'
      ? await api(`records/${act.row.record_id}/cars/${act.row.nc_id}/withdraw`, { method: 'POST', body: { kind: act.wkind, reason: act.reason } })
      : act.kind === 'review'
        ? await api(`records/${act.row.record_id}/cars/${act.row.nc_id}/review`, { method: 'POST', body: { outcome: act.outcome, text: act.reason,
            new_due_on: act.outcome === 'returned' ? act.due : undefined, accepted_without_check: !!act.without, signature_png: sigRef.current ? sigRef.current.toDataURL('image/png') : '' } })
        : await api(`records/${act.row.record_id}/cars/${act.row.nc_id}/due-change`, { method: 'POST', body: { due_on: act.due, reason: act.reason } });
    setNote(r.status === 200 ? (act.kind === 'withdraw' ? `CAR ${act.row.N2} withdrawn. Its text and history stay as evidence.` : act.kind === 'review' ? `CAR ${act.row.N2}: ${act.outcome.replace(/_/g, ' ')}.` : `New due date for CAR ${act.row.N2}.`)
      : `Not done: ${refusalWords(r.status, r.data.reason_code, winHours)}.`);
    setAct(null);
    setReload((x) => x + 1);
  }
  // A9 (addendum 11 2.3 step 8, 2.5): the regional manager corrects the wording and the level within the correction window (72 hours since Louis, 19 Nov 2026) of FSA receiving the CAR.
  // After that the server refuses, and this form offers the route that replaces it (Louis, Q2): withdraw the CAR, a new one is raised.
  async function doCorrect() {
    const w = act.w;
    const r = await api(`records/${act.row.record_id}/cars/${act.row.nc_id}/correct`, { method: 'POST', body: {
      level: w.level, area: w.area, category: w.category, description: w.description, immediate_action: w.immediate_action || '', clause: w.clause || '', reason: act.reason } });
    if (r.status === 200) {
      setNote(`CAR ${act.row.N2} corrected by the regional manager${r.data.level_changed ? ` (level now ${r.data.level})` : ''}${r.data.revision ? `: re-print it as Revision ${r.data.revision}` : ''}. The inspector is told on the phone.`);
      setAct(null);
      setReload((x) => x + 1);
      return;
    }
    const code = r.data.reason_code;
    setNote(`Not corrected: ${refusalWords(r.status, code, winHours)}.`);
    if (code === 'correction_window_closed') setAct({ ...act, closed: true });
  }
  async function openPrint(row) {
    const g = ++printGen.current;
    const ext = external;
    setPrint(null);
    const r = await api(`records/${row.record_id}/cars/${row.nc_id}/print` + (ext ? '?for=external' : ''));
    if (g !== printGen.current || ext !== externalNow.current) return;      // asked under another audience or overtaken: thrown away
    if (r.status === 200 && !!r.data.external === ext) setPrint(r.data); else if (r.status !== 200) setNote(`The CAR could not be loaded (${r.status}).`);
  }
  const phoneCar = isPhone && phoneOpen && open;
  const r = open;
  const p = me.permissions;
  return (
    <section ref={sectionRef} data-testid="cars-register" data-view={phoneCar ? 'car' : 'list'}
      className={print && !!print.external === external && fresh ? 'imi-print-car' : 'imi-print-register'}>
      <style>{C_CSS}</style>
      <h2>CARs</h2>
      {phoneCar ? null : (
      <div className="imi-c-tools">
        <p data-testid="cars-window" className="imi-c-win">{!win ? '' : !win.older_shown && win.from
          ? `Showing the CARs raised in the last ${win.days} days (from ${win.from}) and every older CAR that is still open.`
          : 'Showing every CAR, also the older closed and withdrawn ones.'}</p>
        <div className="imi-c-toolrow">
          <label className="imi-c-toggle"><input type="checkbox" data-testid="cars-older" checked={older} onChange={(e) => setOlder(e.target.checked)} /> Show older CARs</label>
          <label className="imi-c-toggle"><input type="checkbox" data-testid="cars-external" checked={external} onChange={(e) => setExternal(e.target.checked)} /> Print for outside FSA (abattoir, auditor, Department): FSA staff names hidden</label>
          <button type="button" data-testid="cars-print-register" className="imi-c-printbtn" onClick={() => { dropPrint(); setTimeout(() => window.print(), 50); }}>Print the register</button>
        </div>
      </div>)}
      {rows && rows.error ? <p>Could not load ({rows.error}).</p> : !rows || !fresh ? <p>Loading...</p> : rows.length === 0 ? <p data-testid="cars-empty">{older ? 'No CARs in your area.' : 'No CARs in your area in this period. Tick "Show older CARs" to see older ones.'}</p> : (<>
        {phoneCar ? null : <>
        <div className="imi-c-filters" role="group" aria-label="Which CARs to list">
          {FILTERS.map(([b, words]) => (
            <button key={b} type="button" className="imi-c-filter" data-testid={`cars-filter-${b}`} data-count={n[b]} aria-pressed={!q && current === b}
              onClick={() => chooseFilter(b)}>{words} ({n[b]})</button>))}
        </div>
        <div className="imi-c-find">
          {abattoirs.length > 1 ? (
            <label className="imi-c-search imi-c-ab">Abattoir
              <select data-testid="cars-abattoir" value={abattoir} onChange={(e) => chooseAbattoir(e.target.value)}>
                <option value="">All my abattoirs ({abattoirs.length})</option>
                {abattoirs.map((a) => <option key={a.code} value={a.code}>{a.name} ({a.code})</option>)}
              </select></label>) : null}
          <label className="imi-c-search">Search: CAR number, abattoir or words of the description
            <input data-testid="cars-search" type="search" value={search} onChange={(e) => { setSearch(e.target.value); setShown(PAGE); }} /></label>
        </div>
        {q ? <p data-testid="cars-search-note" className="imi-c-found">{list.length} found in all three lists. <button type="button" data-testid="cars-search-clear" onClick={() => setSearch('')}>Clear the search</button></p> : null}
        </>}
        <div className="imi-c-split">
          {phoneCar ? null : (
            <div className="imi-c-list" data-testid="cars-list" data-for={shownFor.current ? 'external' : 'inside'}>
              {list.length === 0 ? <p data-testid="cars-bucket-empty" style={{ padding: '8px 12px' }}>{q ? 'No CAR matches this search.' : current === 'needs_me' ? 'Nothing needs you now.' : current === 'waiting' ? 'No CAR is waiting on others.' : 'No closed or withdrawn CAR in this period.'}</p> : null}
              {list.slice(0, shown).map((x) => {
                const why = statusLine(x, winHours);
                const urgent = URGENT.has((x.needs_reasons || [])[0]);
                return (
                  <button key={x.nc_id} type="button" className="imi-c-line" data-testid={`car-row-${x.N2}`} aria-current={!!open && open.nc_id === x.nc_id && !isPhone}
                    onClick={() => pick(x)}>
                    <span className="imi-c-l1"><span className={`imi-c-lvl lvl-${String(x.N5 || '').toLowerCase()}${x.N5 === 'Critical' ? ' crit' : ''}`}>{LEVEL_WORD[x.N5] || x.N5}</span>
                      <span className={`imi-c-why${urgent ? ' urgent' : ''}`} data-testid="car-line-why">{why}</span>
                      {flagHint(x) ? <span className="imi-c-flag" data-testid="car-line-flag">{flagHint(x)}</span> : null}</span>
                    <span className="imi-c-l2">{x.abattoir_name || x.abattoir_code} · {x.N3} · <span className="imi-c-num">{x.N2}</span></span>
                  </button>);
              })}
              {list.length > shown ? <button type="button" className="imi-c-more" data-testid="cars-more" style={{ width: '100%' }} onClick={() => setShown((s) => s + PAGE)}>Show {Math.min(PAGE, list.length - shown)} more ({list.length - shown} not shown yet)</button> : null}
            </div>)}
          {r && (!isPhone || phoneCar) ? (
            <div className="imi-c-pane" data-testid="car-open" data-car={r.N2}>
              {phoneCar ? <button type="button" className="imi-c-back" data-testid="car-back" ref={backRef} onClick={() => { setBackTo(r.N2); setPhoneOpen(false); setAct(null); dropPrint(); }}>&larr; Back to the list</button> : null}
              <h3><span className={`imi-c-lvl lvl-${String(r.N5 || '').toLowerCase()}${r.N5 === 'Critical' ? ' crit' : ''}`}>{LEVEL_WORD[r.N5] || r.N5}</span> CAR <span className="imi-c-num">{r.N2}</span></h3>
              <p className={`imi-c-why imi-c-openwhy${URGENT.has((r.needs_reasons || [])[0]) ? ' urgent' : ''}`} data-testid="car-open-why">{statusLine(r, winHours)}</p>
              <dl className="imi-c-dl">
                <div><dt>Abattoir and area (N3)</dt><dd>{r.abattoir_name || r.abattoir_code}, {r.N3}</dd></div>
                <div><dt>Recipient</dt><dd data-testid="car-recipient">{r.recipient_type}: {r.recipient}</dd></div>
                <div><dt>Raised by (N4)</dt><dd>{r.N4}</dd></div>
                <div><dt>Level (N5)</dt><dd data-testid="car-n5" className={r.N5 === 'Critical' ? 'imi-c-bad' : undefined}>{r.N5}{r.N5_note ? <div data-testid="car-n5-note" className="imi-c-small">{r.N5_note}</div> : null}{r.critical_open ? <div data-testid="car-critical-open" className="imi-c-crit">Critical open</div> : null}</dd></div>
                <div><dt>Raised / issued (N1)</dt><dd>{r.date} / {r.N1 || 'not issued'}</dd></div>
                <div><dt>Due</dt><dd>{r.due_on || '-'}</dd></div>
                <div><dt>Complete (N6)</dt><dd data-testid="car-n6">{r.N6}</dd></div>
                <div><dt>Signature (N8)</dt><dd>{r.N8 || '-'}</dd></div>
                <div><dt>Check on site (N9)</dt><dd>{r.N9 || '-'}</dd></div>
                <div className="wide"><dt>Status</dt><dd data-testid="car-status" className={(r.flags || []).some((f) => f === 'overdue' || f === 'not_issued_reminder') ? 'imi-c-bad' : undefined}>{r.status_text || r.status}{(r.flag_texts || []).length ? <span className="imi-c-flagtext"> {r.flag_texts.join('; ')}</span> : null}</dd></div>
                {r.wording ? <div className="wide"><dt>What was found ({r.wording.category})</dt><dd>{r.wording.description}</dd></div> : null}
                <div className="wide"><dt>Comments and history (N7)</dt><dd>{(r.N7 || []).length ? r.N7.map((c, i) => <div key={i}>{c}</div>) : '-'}</dd></div>
              </dl>
              {(r.needs_reasons || []).includes('check_on_site') ? <p data-testid="car-open-vet-hint" className="imi-c-hint">Record your check on site under "CARs to check on site" on this page.</p> : null}
              <div className="imi-c-acts">
                <button data-testid={`car-print-${r.N2}`} onClick={() => openPrint(r)}>Print CAR</button>
                {p.includes('nc.correct_24h') && r.correction_open && r.wording ? <button data-testid={`car-correct-${r.N2}`} onClick={() => setAct({ aud: external, row: r, kind: 'correct', w: { ...r.wording }, reason: '', closed: false })}>Correct ({windowWords(winHours)})</button> : null}
                {(p.includes('nc.review') || p.includes('nc.close_no_reply')) && r.N1 && !['withdrawn', 'closed'].includes(r.status)
                  ? <button data-testid={`car-review-${r.N2}`} onClick={() => { setDrawn(false); setAct({ aud: external, row: r, kind: 'review', outcome: p.includes('nc.review') ? 'accepted' : 'closed_no_reply', reason: '', due: '', without: false }); }}>Review</button> : null}
                {p.includes('nc.due_change') && r.N1 && !['withdrawn', 'closed'].includes(r.status) ? <button data-testid={`car-due-${r.N2}`} onClick={() => setAct({ aud: external, row: r, kind: 'due', due: '', reason: '' })}>New due date</button> : null}
                {p.includes('nc.withdraw') && r.status !== 'withdrawn' ? <button data-testid={`car-withdraw-${r.N2}`} onClick={() => setAct({ aud: external, row: r, kind: 'withdraw', wkind: 'to_be_replaced', reason: '' })}>Withdraw</button> : null}
              </div>
      {act ? (
        <div data-testid="car-act" className="imi-card imi-form-card imi-c-form">
          <div className="imi-c-form-head"><b>{act.kind === 'withdraw' ? `Withdraw CAR ${act.row.N2}` : act.kind === 'review' ? `Office review of CAR ${act.row.N2}` : act.kind === 'correct' ? `Correct CAR ${act.row.N2} (regional manager, within ${windowWords(winHours)})` : `New due date for CAR ${act.row.N2}`}</b></div>
          <div className="imi-c-fbody">
          {act.kind === 'correct' ? (act.closed ? (
            <div data-testid="car-correct-closed">
              <p className="imi-c-alert">The {windowWords(winHours)} for a correction of CAR {act.row.N2} are over. There is no later correction: withdraw this CAR (it stays as evidence) and the inspector raises a new CAR that names it.</p>
              {me.permissions.includes('nc.withdraw')
                ? <p><button data-testid="car-correct-offer-withdraw" onClick={() => setAct({ aud: external, row: act.row, kind: 'withdraw', wkind: 'to_be_replaced', reason: '' })}>Withdraw and raise a new CAR</button></p>
                : <p>Ask the regional manager or the IMI manager to withdraw it.</p>}
            </div>
          ) : (
            <div data-testid="car-correct-form">
              <p className="imi-c-intro">The old wording is kept in the history (ledger view); prints show the new wording only. A Critical is recorded and alerted once; it gates nothing.</p>
              <fieldset className="imi-c-chips"><legend>Level</legend>
                {['Minor', 'Major', 'Critical'].map((l) => <label key={l} className={`imi-c-chip lvl-${l}`}><input type="radio" data-testid={`car-correct-level-${l}`} checked={act.w.level === l} onChange={() => setAct({ ...act, w: { ...act.w, level: l } })} /> {l}</label>)}
              </fieldset>
              <div className="imi-c-two">
                <label className="imi-c-field">Area<select data-testid="car-correct-area" value={act.w.area} onChange={(e) => setAct({ ...act, w: { ...act.w, area: e.target.value } })}>
                  {['Lairage', 'Slaughter floor', 'Stunning', 'Bleeding', 'Evisceration', 'Carcass wash', 'Chiller', 'Cut-up', 'Dispatch', 'Other'].map((a) => <option key={a} value={a}>{a}</option>)}</select></label>
                <label className="imi-c-field">Category<input data-testid="car-correct-category" maxLength={60} value={act.w.category} onChange={(e) => setAct({ ...act, w: { ...act.w, category: e.target.value } })} /></label>
              </div>
              <label className="imi-c-field">Description<textarea data-testid="car-correct-desc" rows={3} cols={60} value={act.w.description} onChange={(e) => setAct({ ...act, w: { ...act.w, description: e.target.value } })} /></label>
              <label className="imi-c-field">Immediate action {act.w.level !== 'Minor' ? '(required for a Major or Critical)' : '(optional for a Minor)'}<textarea data-testid="car-correct-imm" rows={2} cols={60} value={act.w.immediate_action || ''} onChange={(e) => setAct({ ...act, w: { ...act.w, immediate_action: e.target.value } })} /></label>
              <label className="imi-c-field">Regulation quoted (optional)<input data-testid="car-correct-clause" maxLength={120} value={act.w.clause || ''} onChange={(e) => setAct({ ...act, w: { ...act.w, clause: e.target.value } })} /></label>
            </div>
          )) : act.kind === 'review' ? (
            <div data-testid="car-review-form">
              <p className="imi-c-intro">Status: {act.row.status_text}. Never the person who raised it; a CAR to FSA staff only by the regional manager or the IMI manager.</p>
              <div className="imi-c-opts">
                {[['accepted', 'Accepted (closes the CAR)', 'nc.review'], ['returned', 'Returned (reason and new due date: a new round)', 'nc.review'], ['closed_no_reply', 'Closed without the recipient\'s reply (reason)', 'nc.close_no_reply']]
                  .filter(([, , perm]) => me.permissions.includes(perm)).map(([k, w]) => (
                    <label key={k} className="imi-c-opt"><input type="radio" checked={act.outcome === k} onChange={() => setAct({ ...act, outcome: k })} /> {w}</label>))}
                {act.outcome === 'accepted' && act.row.recipient_type === 'FSA staff' ? <label className="imi-c-opt is-warn"><input type="checkbox" checked={act.without} onChange={(e) => setAct({ ...act, without: e.target.checked })} /> Accept without on-site check (nobody else can check: written reason required)</label> : null}
              </div>
              {act.outcome === 'returned' ? <label className="imi-c-field">New due date (a new round) <input type="date" data-testid="car-review-due" value={act.due} onChange={(e) => setAct({ ...act, due: e.target.value })} /></label> : null}
              <div className="imi-c-sig">
                <span className="imi-c-cap">Sign with the mouse or a finger:</span>
                <canvas ref={sigRef} data-testid="car-review-sig" width={300} height={110} style={{ touchAction: 'none' }}
                  onPointerDown={(e) => { drawing.current = true; const c = e.currentTarget; const x = c.getContext('2d'); const b = c.getBoundingClientRect(); x.lineWidth = 3; x.beginPath(); x.moveTo(e.clientX - b.left, e.clientY - b.top); }}
                  onPointerMove={(e) => { if (!drawing.current) return; const c = e.currentTarget; const x = c.getContext('2d'); const b = c.getBoundingClientRect(); x.lineTo(e.clientX - b.left, e.clientY - b.top); x.stroke(); setDrawn(true); }}
                  onPointerUp={() => { drawing.current = false; }} />
              </div>
            </div>
          ) : act.kind === 'withdraw' ? (
            <div className="imi-c-opts">
              <label className="imi-c-opt"><input type="radio" checked={act.wkind === 'to_be_replaced'} onChange={() => setAct({ ...act, wkind: 'to_be_replaced' })} /> To be replaced (the inspector raises a new CAR that names this one)</label>
              <label className="imi-c-opt"><input type="radio" checked={act.wkind === 'raised_in_error'} onChange={() => setAct({ ...act, wkind: 'raised_in_error' })} /> Raised in error</label></div>
          ) : <label className="imi-c-field">New due date <input type="date" data-testid="car-act-due" value={act.due} onChange={(e) => setAct({ ...act, due: e.target.value })} /></label>}
          {act.kind === 'correct' && act.closed ? null
            : <label className="imi-c-field">{act.kind === 'review' && act.outcome === 'accepted' && !act.without ? 'Review text (optional)' : act.kind === 'correct' ? 'Reason for the correction (required)' : 'Reason (required)'}<textarea data-testid="car-act-reason" placeholder="Reason" value={act.reason} onChange={(e) => setAct({ ...act, reason: e.target.value })} /></label>}
          </div>
          {act.kind === 'correct' && act.closed ? <div className="imi-c-form-acts"><button onClick={() => setAct(null)}>Cancel</button></div> : (
          <div className="imi-c-form-acts">
          <button data-testid="car-act-go" disabled={sending || act.kind === 'review'
            ? (!drawn || ((act.outcome !== 'accepted' || act.without) && !act.reason.trim()) || (act.outcome === 'returned' && !act.due))
            : act.kind === 'correct'
              ? (!act.reason.trim() || !act.w.description.trim() || !act.w.category.trim() || (act.w.level !== 'Minor' && !(act.w.immediate_action || '').trim()))
              : (!act.reason.trim() || (act.kind === 'due' && !act.due))} onClick={doAct}>Confirm</button> <button onClick={() => setAct(null)}>Cancel</button></div>)}
        </div>
      ) : null}
      {print && !!print.external === external && fresh ? (
        <div data-testid="car-print" className="imi-card imi-c-print">
          <h3>Corrective Action Request {print.car_number} ({print.layout})</h3>
          {print.internal_text ? <p data-testid="car-print-internal" style={{ fontWeight: 700 }}>{print.internal_text}. Not handed to the abattoir.</p> : null}
          {(print.marks || []).map((m, i) => <p key={i} data-testid="car-print-mark"><b>{m}</b></p>)}
          <table className="imi-c-ptable"><tbody>{print.lines.map((l) => <tr key={l.no}><td className="imi-c-pno">{l.no}</td><td className="imi-c-plab">{l.label}</td><td className="imi-c-pval" data-testid={`car-print-${l.no}`}>{l.value}</td></tr>)}</tbody></table>
          <p className="imi-c-pfoot">Observed on {print.observed_on}. Regulation quoted: {print.regulation_quoted || '-'}. Immediate action: {print.immediate_action || '-'}.{print.paper_car_no ? ` Paper CAR number: ${print.paper_car_no}.` : ''}</p>
          <div className="imi-c-form-acts"><button className="imi-primary" onClick={() => window.print()}>Print</button> <button onClick={() => setPrint(null)}>Close</button></div>
        </div>
      ) : null}
              {phoneCar ? <button type="button" className="imi-c-back" data-testid="car-back-bottom" onClick={() => { setBackTo(r.N2); setPhoneOpen(false); setAct(null); dropPrint(); }}>&larr; Back to the list</button> : null}
            </div>) : null}
        </div>
        {/* Second round (Fable P2-1, 19 Nov 2026; Louis's design sheet: "the busy 12-column table goes away from the screen (it stays for
            the print)"): the FULL register (every CAR of the window, N1 to N9) is on the paper, never on the screen. Built from the same
            rows as the screen, so from the same audience (outside FSA: FSA staff names hidden by the server); the window line is its
            caption, so it prints with the table. Not narrowed by the filter buttons or the search; third round item 5 (Fable P3-4; Louis
            19 Nov 2026 "yes go with your recommendation on all"): it FOLLOWS the abattoir dropdown and then names the abattoir. */}
        <table className="imi-c-printonly" data-testid="cars-print-table">
          {(external && printWindowLine(win)) || abattoir ? <caption style={{ captionSide: 'top', textAlign: 'left', fontWeight: 700, padding: '4px 0' }}>
            {abattoir ? <div data-testid="cars-print-abattoir">Abattoir: {(abattoirs.find((a) => a.code === abattoir) || {}).name || abattoir} ({abattoir}) only.</div> : null}
            {external && printWindowLine(win) ? <div data-testid="cars-print-window">{printWindowLine(win)}</div> : null}</caption> : null}
          <thead><tr><th>N1 Issued</th><th>N2 CAR</th><th>N3 Area</th><th>Recipient</th><th>N4 Issuer</th><th>N5 Level</th><th>N6 Complete</th><th>N7 Comments</th><th>N8 Signature</th><th>N9 Check on site</th><th>Status</th></tr></thead>
          <tbody>{all.map((x) => (
            <tr key={x.nc_id}>
              <td>{x.N1 || 'not issued'}</td><td>{x.N2}</td><td>{x.N3}</td><td data-testid="car-print-recipient">{x.recipient_type}: {x.recipient}</td><td>{x.N4}</td>
              <td>{x.N5}{x.N5_note ? <div>{x.N5_note}</div> : null}{x.critical_open ? <div><b>Critical open</b></div> : null}</td><td>{x.N6}</td>
              <td>{(x.N7 || []).map((c, i) => <div key={i}>{c}</div>)}</td><td>{x.N8}</td><td>{x.N9}</td>
              <td>{x.status_text || x.status}{(x.flag_texts || []).length ? ` (${x.flag_texts.join('; ')})` : ''}</td>
            </tr>))}</tbody>
        </table>
      </>)}
    </section>
  );
}

// Plain words for the phone's screen (QA report of fix-codex-r2, 14 Nov 2026, defects 2, 6 and 8): an answer is named by its question on
// the form ("Soap available", "Sterilizer reading 2"), never by its computer key ("pre.soap#1"), and a value is written as a person reads it.
import * as P from './production.mjs';

// "pre.ster#2" -> "Sterilizer reading 2" (the form's own label; the row number when an item has more than one row).
// A Production line (prod.*) is named by prodName below (it is not on the Morning form).
export function answerName(form, k, ctx) {
  if (P.isProdKey(String(k || ''))) { const [ik, slot] = P.splitKey(k); return prodName(ik, slot, null, ctx); }
  const [item_key, slotS] = String(k || '').split('#');
  const it = form && Array.isArray(form.items) ? form.items.find((i) => i.item_key === item_key) : null;
  const slot = Number(slotS);
  const label = it ? String(it.label).replace(' (Yes = problem)', '').replace(/\?$/, '') : 'An answer';
  const many = it ? (it.group_key === 'per_chiller' || (it.repeat_max || 1) > 1 || item_key === 'am.lot') : slot > 1;
  if (it && it.group_key === 'per_chiller') return `Chiller ${slot}: ${label.replace(/^Chiller: /, '')}`;
  if (item_key === 'am.lot') return `Ante-mortem lot ${slot}`;
  if (it && it.kind === 'notifiable') return 'Notifiable disease';
  return many && slot ? `${label} ${slot}` : label;
}

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

// A value as stored ({ answer } / { number, value } / { value } / { status, disease } / a lot) in plain words.
export function answerText(v) {
  if (v === undefined || v === null) return 'no answer';
  if (typeof v !== 'object') return String(v);
  if ('head' in v || 'none' in v || 'carcass_no' in v || 'seconds' in v || 'check' in v || 'done' in v || ('condition' in v && 'number' in v)
      || ('species' in v && 'unit' in v && 'value' in v)) return prodValueText(null, v);
  if ('answer' in v) return cap(String(v.answer));
  if ('status' in v) return v.status === 'none' ? 'None' : `${cap(String(v.status))}${v.disease ? `: ${v.disease}` : ''}`;
  if ('lot' in v) return `${v.lot || 'lot'} (inspected ${v.insp || '-'}, fit ${v.fit || '-'})`;
  if ('number' in v && 'value' in v) return `number ${v.number || '-'}, reading ${String(v.value || '-').replace('.', ',')}`;
  if ('value' in v) return String(v.value).replace('.', ',');
  return 'changed';
}

// What a refusal means, in plain words the person can act on (QA defects 6 and 8): which kind of thing was not accepted, and what to do.
const WHAT = {
  'entry.set': 'This answer', 'day.open': 'Opening this day', 'decision.record': 'The decision', 'resolution.record': 'What was resolved',
  'nc.raise': 'The non-conformance', 'line.release': 'What was done about the Critical', 'morning.close': 'Closing the Morning',
  'morning.resign': 'The second signature', 'correction.request': 'The correction request',
  'nc.issue': 'Issuing the CAR', 'nc.reply': 'The recipient\'s reply', 'nc.receipt': 'The receipt of the CAR', 'nc.check': 'The check on site', 'nc.due_change': 'The new due date',
  'vet.marked': 'The vet\'s decision',
};
const DO = {
  malformed: 'It is too long or not in the right form. Type it again, shorter.',
  too_many_decimals: 'A reading may have at most 2 decimals. Type it again.',
  not_a_number: 'The reading is not a number. Type it again.',
  bad_answer: 'That answer is not one of the choices. Choose again.',
  dependency_unknown: 'The day was not opened on FSA\'s side. Open the day again with signal.',
};
export function refusalSentence(type, reason_code, sentence, item_key) {
  const what = WHAT[type] || 'This';
  // Production (29 Nov 2026): after the day is closed nothing more is recorded in Production (the vet's decision still flows in, R30)
  if (type === 'entry.set' && P.isProdKey(item_key) && reason_code === 'record_closed') {
    return 'This answer was NOT accepted by FSA. The day is closed: nothing more can be recorded in Production. Phone the regional manager.';
  }
  if (type === 'day.open' && reason_code === 'malformed') {
    return 'Opening this day was NOT accepted by FSA (the shift name is too long or not in the right form). Nothing on this day reaches FSA: open a new day with a shorter shift name, and phone the regional manager about any stop.';
  }
  return `${what} was NOT accepted by FSA. ${DO[reason_code] || sentence || 'Phone the regional manager.'}`;
}

// ---------------- Production (build spec 29 Nov 2026): every line in plain words ----------------
// The words follow Louis's design (the counts screen's live line, the lists, the history lines: "Stun-to-bleed sample: Cattle 45,20 s",
// "Carcass 112 detained for the vet") and the office website's ledger (backend/ledger/words.py writes the same lines for the manager).
// ctx: { def: the production definition, lines: [{ line_no, name }] } (both optional: without them the line and the species keep their
// own names, "Line 1", "Cattle").
const lineW = (ctx, n) => P.lineName(ctx && ctx.lines, n);
const spW = (ctx, x) => (ctx && ctx.def ? P.spName(ctx.def, x) : String(x || '').replace(' (porkers)', ''));
const yesNoW = (a) => (a === 'yes' ? 'Yes' : a === 'no' ? 'No' : '-');
const PROD_NAMES = {
  [P.K.count]: 'Slaughtered', [P.K.carcass]: 'Whole carcasses condemned', [P.K.offal]: 'Offal condemned', [P.K.pm]: 'Post-mortem inspection',
  [P.K.check]: 'Scheduled check', [P.K.stun]: 'Stun-to-bleed sample', [P.K.bleed]: 'Bleeding time sample', [P.K.detained]: 'Detained for the vet',
  [P.K.notifiable]: 'Notifiable disease (Production)', [P.K.complete]: 'Production complete',
};

// Which line of Production: "Line 1 · Cattle, slaughtered", "Stun-to-bleed sample 3", "Line 1: Sterilizer 82 °C or more (08:00)".
export function prodName(item_key, slot, data, ctx) {
  const d = data || {};
  const def = ctx && ctx.def;
  if (item_key === P.K.count) {
    const line = Number.isInteger(d.line) ? d.line : Math.floor(slot / 100);
    const sp = d.species || (def ? P.speciesCodes(def)[(slot % 100) - 1] : null);
    return sp ? `${lineW(ctx, line)} · ${spW(ctx, sp)}, slaughtered` : `${lineW(ctx, line)}, slaughtered`;
  }
  if (item_key === P.K.carcass || item_key === P.K.offal) {
    const what = item_key === P.K.carcass ? 'whole carcasses condemned' : 'offal condemned';
    return Number.isInteger(d.line) && d.species ? `${lineW(ctx, d.line)} · ${spW(ctx, d.species)}, ${what}` : `${PROD_NAMES[item_key]} (row ${slot})`;
  }
  if (item_key === P.K.pm) return `${lineW(ctx, slot)}: ${P.pmQuestion(def).replace(/\?$/, '')}`;
  if (item_key === P.K.check) {
    const line = Number.isInteger(d.line) ? d.line : Math.floor(slot / 100);
    const all = def ? [...P.checksOf(def, 'medium'), ...P.checksOf(def, 'high')] : [];
    const c = all.find((x) => x.id === d.check) || null;
    return `${lineW(ctx, line)}: ${c ? `${c.name}${c.when ? ` (${c.when})` : ''}` : d.check ? `check ${d.check}` : 'scheduled check'}`;
  }
  if (item_key === P.K.notifiable || item_key === P.K.complete) return PROD_NAMES[item_key];
  return `${PROD_NAMES[item_key] || 'A Production entry'} ${slot}`;
}

// The value of a Production line in words (data null = the row was removed).
export function prodValueText(item_key, data, ctx) {
  if (data === null || data === undefined) return item_key === P.K.complete ? 'undone (not complete)' : 'removed';
  const d = data;
  const def = ctx && ctx.def;
  const ik = item_key || (('head' in d) ? P.K.count : ('carcass_no' in d) ? P.K.detained : ('seconds' in d) ? P.K.stun
    : ('check' in d) ? P.K.check : ('done' in d) ? P.K.complete : ('item' in d) ? P.K.offal : ('unit' in d) ? P.K.bleed : ('status' in d) ? P.K.notifiable
      : ('answer' in d) ? P.K.pm : P.K.carcass);
  if (ik === P.K.count) return def ? P.oneCount(def, d.head, d.species) : `${P.fmtNum(d.head)} head`;
  if (ik === P.K.carcass) return d.none ? 'No carcasses condemned today' : `${P.fmtNum(d.number)} × ${d.condition}`;
  if (ik === P.K.offal) return d.none ? 'No offal condemned today' : `${P.fmtNum(d.number)} × ${d.item} · ${d.condition}`;
  if (ik === P.K.pm) return yesNoW(d.answer);
  if (ik === P.K.check) {
    const all = def ? [...P.checksOf(def, 'medium'), ...P.checksOf(def, 'high')] : [];
    const c = all.find((x) => x.id === d.check);
    const unit = c && c.unit ? ` ${c.unit}` : '';
    return `${d.ok === 'yes' ? 'OK' : d.ok === 'no' ? 'Not OK' : '-'}${d.value !== null && d.value !== undefined ? `, ${P.fmtT(d.value)}${unit}` : ''}`;
  }
  if (ik === P.K.stun) {
    const how = d.source === 'timer' ? 'stopwatch' : d.source === 'typed' ? 'typed' : '';
    const flag = def ? (P.stunOver(def, d.seconds) ? `OVER the limit of ${P.stunMax(def)} s` : 'OK') : '';
    return `${spW(ctx, d.species)} ${P.fmtSec(d.seconds)}${how ? ` (${how})` : ''}${flag ? `: ${flag}` : ''}`;
  }
  if (ik === P.K.bleed) {
    const unit = d.unit || (def ? P.bleedUnit(def) : 'minutes');
    let flag = '';
    if (def) { const lim = P.bleedMin(def, d.species); flag = lim === null ? 'no limit set' : d.value < lim ? `BELOW ${lim} ${unit}: flagged` : 'OK'; }
    return `${spW(ctx, d.species)} ${P.fmtT(d.value)} ${unit}${flag ? `: ${flag}` : ''}`;
  }
  if (ik === P.K.detained) return `carcass ${d.carcass_no} · ${spW(ctx, d.species)}: ${d.reason}`;
  if (ik === P.K.notifiable) return d.status === 'none' ? 'None' : `${cap(String(d.status || ''))}${d.disease ? `: ${d.disease}` : ' (disease not named yet)'}`;
  if (ik === P.K.complete) return d.done ? 'done' : 'not complete';
  return 'changed';
}

// One Production line in words, as the ledger shows it: "Line 1 · Cattle, slaughtered: 120 head = 120 units",
// "Line 1 · Cattle: No carcasses condemned today", "Stun-to-bleed sample 2: Cattle 61,00 s (stopwatch): OVER the limit of 60 s".
export function prodLine(item_key, slot, data, ctx) {
  if (data && data.none && (item_key === P.K.carcass || item_key === P.K.offal)) return `${lineW(ctx, data.line)} · ${spW(ctx, data.species)}: ${prodValueText(item_key, data, ctx)}`;
  if (item_key === P.K.complete) return data && data.done ? 'Production complete' : 'Production complete: undone (not complete)';
  return `${prodName(item_key, slot, data, ctx)}: ${prodValueText(item_key, data, ctx)}`;
}

// The vet's decision line (vet.marked), as the detained list shows it.
export function vetLine(carcassNo, outcomeWord, mark) {
  return `Vet's decision on carcass ${carcassNo}: ${outcomeWord}${mark ? ` (${mark})` : ''}`;
}

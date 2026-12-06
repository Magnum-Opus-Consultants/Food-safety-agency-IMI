// PRODUCTION on the web inspector page (build spec of 29 Nov 2026; Louis's design "IMI phone - three-part day (12 Nov 2026).html":
// renderProduction, renderCounts, sbTab, detTab, issues(), prodLocked()). Pure logic: no storage, no network, no clock (the page supplies
// them), so every rule is tested in tests-repo/phone-production.test.js.
//
// The contract (spec, "The messages"): every Production capture is ONE message `entry.set` with the payload
// {"item_key": K, "slot": N, "data": {...}}; {"item_key": K, "slot": N, "data": null} removes the row. The latest message per
// (item_key, slot) wins. `line` is the line_no (1-based, set-up order); `species` a code of the production definition. Numbers are JSON
// numbers with at most 2 decimals (a typed comma is sent as a dot). The vet's decision on a detained carcass is the EXISTING `vet.marked`.
// The definition (GET /api/v1/production/definition?species_group=red_meat) is data: species, conditions, offal items, limits, checks.

export const K = {
  count: 'prod.count', carcass: 'prod.carcass_condemnation', offal: 'prod.offal_condemnation', pm: 'prod.post_mortem_done',
  check: 'prod.scheduled_check', stun: 'prod.stun_to_bleed', bleed: 'prod.bleeding', detained: 'prod.detained',
  notifiable: 'prod.notifiable', complete: 'prod.complete',
};
export const PROD_ITEM_KEYS = Object.values(K);
export const isProdKey = (k) => typeof k === 'string' && k.startsWith('prod.');

// The spec's ranges (the server checks the same).
export const MAX_ROW = 500;              // rows 1..500 of a list (condemnations, samples, detained)
export const HEAD_MAX = 100000;          // head count 0..100 000
export const STUN_SECONDS_MAX = 600;     // 0 < seconds <= 600
export const BLEED_VALUE_MAX = 120;      // 0 < value <= 120

// Design wording (Codex round 1, 12 Nov 2026: one precision rule for every typed reading).
export const PREC_NOTE = 'Readings: a whole number or up to 2 decimals (for example 7,25). More decimals are refused, so a reading is never rounded to the other side of a limit.';
export const PREC_BAD = 'Use at most 2 decimals (for example 7,25)';
export const WHOLE_BAD = 'Whole number, 0 or more';
export const SCHED_NAME = { red_meat: 'Schedule 8 · red meat', poultry: 'Schedule 9 · poultry' };
export const TIER_NAME = { low: 'Low', medium: 'Medium', high: 'High' };
// The design's bleeding note (sbTab) and detained note (detTab), used only when the definition does not carry its own.
export const BLEED_NOTE_DESIGN = 'Minimum or maximum: to be confirmed with McAuley. Built as red meat regulation 75 reads: an animal may only be dressed after bleeding for AT LEAST 8 minutes (cattle, horses) or 6 minutes (calves, pigs, sheep), so a time BELOW that is flagged. McAuley called these maximums.';
export const DETAINED_NOTE_DESIGN = 'A carcass stays on this list until the vet\'s decision (passed, partially condemned, condemned, conditionally passed) is entered. It may stay open after 10:00 tomorrow without blocking the rest of the record.';
export const SAMPLING_NOTE_DESIGN = 'How many animals are sampled, and how often, is to be confirmed (the old SOP-B001 form was a weekly grid).';
export const PM_QUESTION_DESIGN = 'Post-mortem inspection done on all carcasses on this line today?';

// The vet's decision (vet.py VET_OUTCOMES) in the design's order and words (DET_DECISIONS).
export const VET_OUTCOMES = [
  ['passed', 'Passed'], ['partially_condemned', 'Partially condemned'], ['condemned', 'Condemned'], ['conditionally_passed_freezing', 'Conditionally passed'],
];
export const VET_PORTION_MAX = 200;      // vet.py: portion text(..., 200)

// ---------------- numbers in words ----------------
// The design's fmt(): en-ZA, a space between thousands, a decimal comma, at most 2 decimals.
export function fmtNum(n) {
  const x = Number(n);
  if (!Number.isFinite(x)) return '-';
  const r = Math.round(x * 100) / 100;
  const [i, f] = Math.abs(r).toFixed(2).split('.');
  const int = i.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  const frac = f.replace(/0+$/, '');
  return `${r < 0 ? '−' : ''}${int}${frac ? `,${frac}` : ''}`;
}
// A reading as typed, exactly (at most 2 decimals), with a decimal comma (design fmtT).
export const fmtT = (n) => String(parseFloat(Number(n).toFixed(4))).replace('.', ',').replace('-', '−');
// Seconds of the stun-to-bleed (design fmtSec): always 2 decimals.
export const fmtSec = (x) => `${Number(x).toFixed(2).replace('.', ',')} s`;
// The stopwatch only: rounded UP to 0,01 s, never below the time measured (Codex r1; Louis 12 Nov 2026: 10,01 s is flagged).
export function ceil2(x) {
  let r = Math.ceil(x * 100) / 100;
  if (r < x) r = (Math.round(r * 100) + 1) / 100;
  return r;
}

// A typed reading: whitespace removed, a comma or a dot, the minus signs a phone keyboard gives. At most 2 decimals; nothing is rounded.
const norm = (v) => String(v ?? '').replace(/\s/g, '').replace(',', '.').replace(/[−–]/g, '-');
export function parseDec(raw) {
  const c = norm(raw);
  if (c === '') return { value: null, err: null };
  if (/^-?\d+\.\d{3,}$/.test(c)) return { value: null, err: 'too_many_decimals' };
  if (!/^-?\d+(\.\d{1,2})?$/.test(c)) return { value: null, err: 'not_a_number' };
  return { value: Number(c), err: null };
}
// A whole number, 0 or more (head counts, numbers condemned). Blank is "nothing typed".
export function parseWhole(raw) {
  const c = String(raw ?? '').replace(/\s/g, '');
  if (c === '') return { value: null, err: null };
  if (!/^\d+$/.test(c)) return { value: null, err: 'not_whole' };
  return { value: parseInt(c, 10), err: null };
}

// ---------------- the definition (data) ----------------
export const speciesOf = (def) => (def && Array.isArray(def.species) ? def.species : []);
export const speciesCodes = (def) => speciesOf(def).map((s) => s.code);
export function speciesIndex(def, code) {
  const i = speciesCodes(def).indexOf(code);
  return i < 0 ? 0 : i + 1;
}
export const speciesEntry = (def, code) => speciesOf(def).find((s) => s.code === code) || null;
export const speciesLabel = (def, code) => (speciesEntry(def, code) || {}).label || code;
// The design's spName(): "Pigs (porkers)" is "Pigs" on a chip and in a sentence.
export const spName = (def, code) => String(speciesLabel(def, code) || '').replace(' (porkers)', '');
export const unitHint = (def, code) => (speciesEntry(def, code) || {}).unit_hint || '';
// Units per head. The hint is the regulation's own ratio ("6 = 1 unit": reg 1(z)); unit_factor 0.1667 is only its rounding, and
// 600 sheep must be 100 units, not 100,02. So the hint is used when it reads "<n> = <m> unit(s)", else unit_factor.
export function unitFactor(def, code) {
  const s = speciesEntry(def, code);
  if (!s) return 0;
  const m = String(s.unit_hint || '').match(/^\s*(\d+)\s*=\s*(\d+)\s*units?\s*$/);
  if (m && Number(m[1]) > 0) return Number(m[2]) / Number(m[1]);
  return Number(s.unit_factor) || 0;
}
export function conditionsOf(def) {
  const c = def && def.conditions;
  if (!c) return [];
  if (Array.isArray(c.items)) return c.items.map(String);
  if (Array.isArray(c.groups)) return c.groups.flatMap((g) => (Array.isArray(g.items) ? g.items.map(String) : []));
  return Array.isArray(c) ? c.map(String) : [];
}
export const conditionsSource = (def) => (def && def.conditions && def.conditions.source) || '';
export const offalItemsOf = (def) => (def && Array.isArray(def.offal_items) ? def.offal_items.map(String) : []);
export const limitsOf = (def) => (def && def.limits) || {};
export const stunMax = (def) => Number(limitsOf(def).stun_max_seconds) || 60;
export const stunRegulation = (def) => limitsOf(def).stun_regulation || 'red meat regulation 74(1)';
export const bleedUnit = (def) => limitsOf(def).bleed_unit || 'minutes';
export function bleedMin(def, code) {
  const m = limitsOf(def).bleed_min || {};
  return Object.prototype.hasOwnProperty.call(m, code) && Number.isFinite(Number(m[code])) ? Number(m[code]) : null;
}
export const bleedNote = (def) => limitsOf(def).bleed_note || BLEED_NOTE_DESIGN;
export const triggersOf = (def) => (def && Array.isArray(def.notifiable_trigger) ? def.notifiable_trigger : []);
export const pmQuestion = (def) => (def && def.post_mortem_question) || PM_QUESTION_DESIGN;
// The design's texts, the definition's own when it carries them (detTab's notifiable question and trigger note; sbTab's goats line).
export const notifQuestion = (def) => (def && def.notifiable_question) || 'Suspected or confirmed notifiable disease found during inspection?';
export const bleedNoLimitNote = (def) => limitsOf(def).bleed_no_limit_note || 'Goats are not named in regulation 75: no limit is applied to them until confirmed.';
export function triggerNote(def) {
  if (def && def.notifiable_trigger_note) return def.notifiable_trigger_note;
  const xs = triggersOf(def);
  const list = xs.length < 2 ? (xs[0] || 'a notifiable disease') : `${xs.slice(0, -1).join(', ')} or ${xs[xs.length - 1]}`;
  return `A condemnation of ${list} raises the same alert by itself (trigger list to be confirmed).`;
}
export const detainedNote = (def) => (def && def.detained_note) || DETAINED_NOTE_DESIGN;
export const samplingNote = (def) => (def && def.sampling_note) || SAMPLING_NOTE_DESIGN;

// The checks of a tier: low has none (the post-mortem question instead); medium and high the design's checksFor() without val/ok/due.
export function checksOf(def, tier) {
  const xs = (def && def.checks && Array.isArray(def.checks[tier]) ? def.checks[tier] : []);
  return xs.map((c, i) => (typeof c === 'string' ? { id: c, name: c, when: '', unit: '', index: i + 1 }
    : { id: String(c.id ?? i + 1), name: String(c.name ?? c.id ?? ''), when: String(c.when ?? ''), unit: String(c.unit ?? ''), due: c.due, index: i + 1 }));
}
// Which checks must be answered before "Production complete" (design issues(): "answer the checks that are due"). The definition leaves
// the design's `due` out, so a check counts as due unless the definition marks it `due: false`: at the end of production every
// scheduled check of the shift has come round.
export const checkIsDue = (c) => c.due !== false;

// ---------------- which definition the phone needs (kept offline, key prodDefs: { species_group: definition }) ----------------
export const groupOf = (abattoir) => (abattoir && abattoir.species_group) || 'red_meat';
// The version the set-up names for a species group (the spec: set-up includes the definition's version_no so phones cache it offline).
// Read where a set-up may carry it; null when it names none.
export function setupDefVersion(setup, group) {
  const n = (x) => (Number.isInteger(x) ? x : x && Number.isInteger(x.version_no) ? x.version_no : null);
  const s = setup || {};
  const tries = [
    s.production_definitions && s.production_definitions[group],
    s.production && s.production[group],
    group === 'red_meat' && s.forms ? s.forms['RM-PRODUCTION'] : null,
    ...((s.abattoirs || []).filter((a) => groupOf(a) === group).map((a) => a.production_version_no ?? a.production_definition)),
  ];
  for (const t of tries) { const v = n(t); if (v !== null) return v; }
  return null;
}
export function defNeedsFetch(defs, setup, group) {
  const have = defs && defs[group];
  if (!have) return true;
  const want = setupDefVersion(setup, group);
  return want !== null && have.version_no !== want;
}
// A definition answer is kept only when it is one (species and conditions present).
export const defLooksRight = (d) => !!d && typeof d === 'object' && Array.isArray(d.species) && d.species.length > 0 && conditionsOf(d).length > 0;

// ---------------- the set-up (tier, lines) ----------------
export function tierOf(abattoir) {
  const t = abattoir && abattoir.tier;
  return t === 'low' || t === 'medium' || t === 'high' ? t : 'low';
}
// The lines in set-up order; line_no is the server's when it gives one, else the 1-based place in the list.
export function linesOf(abattoir) {
  const ls = (abattoir && Array.isArray(abattoir.lines) ? abattoir.lines : []);
  const out = ls.map((l, i) => {
    const n = Number.isInteger(l.line_no) ? l.line_no : i + 1;
    return { line_no: n, name: l.name || `Line ${n}`, species: Array.isArray(l.species) ? l.species.map(String) : [] };
  });
  return out.length ? out : [{ line_no: 1, name: 'Line 1', species: [] }];
}
export const lineName = (lines, n) => ((lines || []).find((l) => l.line_no === n) || {}).name || `Line ${n}`;

// ---------------- slots ----------------
export const countSlot = (line, spIdx) => line * 100 + spIdx;
export const checkSlot = (line, checkIdx) => line * 100 + checkIdx;
export const keyOf = (item_key, slot) => `${item_key}#${slot}`;
export function splitKey(k) {
  const i = String(k).lastIndexOf('#');
  return i < 0 ? [String(k), 1] : [String(k).slice(0, i), Number(String(k).slice(i + 1))];
}

// ---------------- what the phone shows: its own entries merged with the server's ----------------
// The server's Production summary of the day (record_state["production"], backend/ledger/production.py production_summary: lines with
// species, head, carcass and offal rows; checks; post-mortem; stun_to_bleed; bleeding; detained items; notifiable answer; complete) made
// back into rows {"prod.count#101": data, ...}, so a phone shows what another inspector recorded on the same day. A "none" row is taken
// only when the summary gives its row number (none_slot); without it the phone keeps its own.
export function valuesFromSummary(def, p) {
  const out = {};
  if (!p || typeof p !== 'object') return out;
  const int = Number.isInteger;
  for (const ln of Array.isArray(p.lines) ? p.lines : []) {
    const n = ln && ln.line;
    if (!int(n)) continue;
    for (const s of Array.isArray(ln.species) ? ln.species : []) {
      const sp = s && s.species;
      if (!sp) continue;
      const idx = speciesIndex(def, sp);
      if (int(s.head) && idx) out[keyOf(K.count, countSlot(n, idx))] = { line: n, species: sp, head: s.head };
      for (const [key, part] of [[K.carcass, s.carcass], [K.offal, s.offal]]) {
        if (!part || typeof part !== 'object') continue;
        for (const r of Array.isArray(part.rows) ? part.rows : []) {
          if (!int(r.slot)) continue;
          out[keyOf(key, r.slot)] = key === K.offal ? { line: n, species: sp, item: r.item, condition: r.condition, number: r.number }
            : { line: n, species: sp, condition: r.condition, number: r.number };
        }
        const ns = int(part.none_slot) ? part.none_slot : part.none && int(part.none.slot) ? part.none.slot : null;
        if (ns) out[keyOf(key, ns)] = { line: n, species: sp, none: true };
      }
    }
    if (ln.post_mortem_done === 'yes' || ln.post_mortem_done === 'no') out[keyOf(K.pm, n)] = { line: n, answer: ln.post_mortem_done };
    (Array.isArray(ln.checks) ? ln.checks : []).forEach((c, i) => {
      if (c && (c.ok === 'yes' || c.ok === 'no')) out[keyOf(K.check, checkSlot(n, i + 1))] = { line: n, check: c.check, ok: c.ok, value: c.value ?? null };
    });
  }
  for (const r of Array.isArray(p.stun_to_bleed) ? p.stun_to_bleed : []) if (int(r.slot)) out[keyOf(K.stun, r.slot)] = { species: r.species, seconds: r.seconds, source: r.source };
  for (const r of Array.isArray(p.bleeding) ? p.bleeding : []) if (int(r.slot)) out[keyOf(K.bleed, r.slot)] = { species: r.species, value: r.value, unit: r.unit || bleedUnit(def) };
  for (const r of (p.detained && Array.isArray(p.detained.items) ? p.detained.items : [])) {
    if (int(r.slot)) out[keyOf(K.detained, r.slot)] = { carcass_no: r.carcass_no, species: r.species, reason: r.reason };
  }
  const a = p.notifiable && p.notifiable.answer;
  if (a && a.status) out[keyOf(K.notifiable, 1)] = { status: a.status, disease: a.disease || '' };
  if (p.complete && p.complete.done === true) out[keyOf(K.complete, 1)] = { done: true };
  return out;
}

// When Production was completed, as the server's summary says (complete.at), else as this phone recorded it.
export function completedAt(day) {
  const p = day && day.server && day.server.production;
  return (p && p.complete && p.complete.at) || (p && p.completed_at) || (day && day.prodAt && day.prodAt[keyOf(K.complete, 1)]) || null;
}

// The server's Production values of the day, if its picture carries them: the summary above (production.lines ...), or a flat map
// production.values / production_values {"prod.count#101": data}, or production.entries [{item_key, slot, data}], or prod.* keys among
// the day's values. null = the picture has none (an older server).
export function serverProdValues(snap, def = null) {
  if (!snap || typeof snap !== 'object') return null;
  const p = snap.production && typeof snap.production === 'object' ? snap.production : null;
  const map = (p && p.values && typeof p.values === 'object' && !Array.isArray(p.values) ? p.values : null)
    || (snap.production_values && typeof snap.production_values === 'object' && !Array.isArray(snap.production_values) ? snap.production_values : null);
  const out = {};
  let found = false;
  if (p && p.definition && (Array.isArray(p.lines) || p.detained || p.complete !== undefined)) { found = true; Object.assign(out, valuesFromSummary(def, p)); }
  if (map) { found = true; for (const [k, v] of Object.entries(map)) if (isProdKey(k) && v !== null && v !== undefined) out[k] = v; }
  // The server's record state gives production.values as rows [{item_key, slot, data}] (latest per row, removed rows left out).
  for (const rows of [p && p.entries, p && p.values]) {
    if (!Array.isArray(rows)) continue;
    found = true;
    for (const e of rows) if (e && isProdKey(e.item_key) && Number.isInteger(e.slot) && e.data) out[keyOf(e.item_key, e.slot)] = e.data;
  }
  if (snap.values && typeof snap.values === 'object') {
    for (const [k, v] of Object.entries(snap.values)) if (isProdKey(k) && v && typeof v === 'object') { out[k] = v; found = true; }
  }
  return found ? out : null;
}

// A refresh: the server's rows the phone does not show yet (and has nothing waiting for) are shown; a row the phone holds and the server
// holds differently takes the server's; this phone's own rows still waiting to be sent (pendingKeys) stay on top. Nothing is dropped
// because the server does not list it (as the Morning's mergeSnapshot). prod: { key: data, or null = removed here }. Returns a NEW map.
export function mergeProd(prod, serverVals, pendingKeys = new Set()) {
  const out = { ...(prod || {}) };
  if (!serverVals) return out;
  for (const [k, v] of Object.entries(serverVals)) if (!pendingKeys.has(k)) out[k] = v;
  return out;
}

// The rows shown (removed rows left out).
export function shownValues(prod) {
  const out = {};
  for (const [k, v] of Object.entries(prod || {})) if (v !== null && v !== undefined && isProdKey(k)) out[k] = v;
  return out;
}

export function rowsOf(vals, item_key) {
  const out = [];
  for (const [k, v] of Object.entries(vals || {})) {
    const [ik, slot] = splitKey(k);
    if (ik === item_key && v) out.push({ slot, k, data: v });
  }
  return out.sort((a, b) => a.slot - b.slot);
}

// The next free row of a list (the phone takes it, spec): one above every row this phone knows (also removed ones, so a removed row's
// number is not given to a new entry at once); when 500 is used, the lowest row that holds nothing. null when all 500 hold something.
export function nextFreeSlot(prod, item_key) {
  let max = 0;
  const used = new Set();
  for (const [k, v] of Object.entries(prod || {})) {
    const [ik, slot] = splitKey(k);
    if (ik !== item_key || !Number.isInteger(slot)) continue;
    max = Math.max(max, slot);
    if (v !== null && v !== undefined) used.add(slot);
  }
  if (max < MAX_ROW) return max + 1;
  for (let s = 1; s <= MAX_ROW; s += 1) if (!used.has(s)) return s;
  return null;
}

const sameLS = (d, line, sp) => d && d.line === line && d.species === sp;
export function headOf(vals, def, line, sp) {
  const d = vals[keyOf(K.count, countSlot(line, speciesIndex(def, sp)))];
  return d && sameLS(d, line, sp) && Number.isInteger(d.head) ? d.head : 0;
}
export const headRow = (vals, def, line, sp) => {
  const d = vals[keyOf(K.count, countSlot(line, speciesIndex(def, sp)))];
  return d && sameLS(d, line, sp) ? d : null;
};
export const carcassRows = (vals, line, sp) => rowsOf(vals, K.carcass).filter((r) => sameLS(r.data, line, sp) && !r.data.none);
export const offalRows = (vals, line, sp) => rowsOf(vals, K.offal).filter((r) => sameLS(r.data, line, sp) && !r.data.none);
export const noneRow = (vals, item_key, line, sp) => rowsOf(vals, item_key).find((r) => sameLS(r.data, line, sp) && r.data.none === true) || null;
const sumN = (rows) => rows.reduce((a, r) => a + (Number.isInteger(r.data.number) ? r.data.number : 0), 0);
export const carcassCount = (vals, line, sp) => sumN(carcassRows(vals, line, sp));
export const offalCount = (vals, line, sp) => sumN(offalRows(vals, line, sp));
export function pmAnswer(vals, line) {
  const d = vals[keyOf(K.pm, line)];
  return d && (d.answer === 'yes' || d.answer === 'no') ? d.answer : null;
}
export function checkAnswer(vals, line, c) {
  const d = vals[keyOf(K.check, checkSlot(line, c.index))];
  return d && d.line === line ? d : null;
}
export const notifiableOf = (vals) => vals[keyOf(K.notifiable, 1)] || null;
export const isComplete = (vals) => !!(vals[keyOf(K.complete, 1)] && vals[keyOf(K.complete, 1)].done === true);

// The species a line shows: its set-up species, then any species added on this line here (extra), then any species with entries on it.
export function lineSpecies(def, line, vals, extra = []) {
  const known = new Set(speciesCodes(def));
  const out = [];
  const add = (x) => { if (known.has(x) && !out.includes(x)) out.push(x); };
  (line.species || []).forEach(add);
  (extra || []).forEach(add);
  for (const k of [K.count, K.carcass, K.offal]) for (const r of rowsOf(vals, k)) if (r.data.line === line.line_no) add(r.data.species);
  return out;
}
// The species of the day (stun-to-bleed, bleeding and detained chips): every line's species, then any species with a count.
export function daySpecies(def, lines, vals) {
  const out = [];
  for (const l of lines || []) for (const x of lineSpecies(def, l, vals)) if (!out.includes(x)) out.push(x);
  if (!out.length && speciesCodes(def).length) out.push(speciesCodes(def)[0]);
  return out;
}

export function unitsOfLine(def, vals, line, species) {
  return species.reduce((a, x) => a + headOf(vals, def, line, x) * unitFactor(def, x), 0);
}
export const uw = (n) => (n === 1 ? 'unit' : 'units');
export function countText(def, vals, line, species) {
  const head = species.reduce((a, x) => a + headOf(vals, def, line, x), 0);
  const u = unitsOfLine(def, vals, line, species);
  return `${fmtNum(head)} head = ${fmtNum(u)} ${uw(Math.round(u * 100) / 100)}`;
}
export function oneCount(def, n, x) {
  const u = n * unitFactor(def, x);
  return `${fmtNum(n)} head = ${fmtNum(u)} ${uw(Math.round(u * 100) / 100)}`;
}

// ---------------- the data of each message (the spec's table); null = removes the row ----------------
export function countData(line, sp, raw) {
  const { value, err } = parseWhole(raw);
  if (err) return { err: WHOLE_BAD };
  if (value === null) return { data: null };
  if (value > HEAD_MAX) return { err: `At most ${fmtNum(HEAD_MAX)}` };
  return { data: { line, species: sp, head: value } };
}
export function carcassData(line, sp, condition, raw, conditions) {
  const { value, err } = parseWhole(raw);
  if (!conditions.includes(condition)) return { err: 'Pick the condition from the list' };
  if (err || value === null || value < 1) return { err: 'The number: a whole number, 1 or more' };
  return { data: { line, species: sp, condition, number: value } };
}
export function offalData(line, sp, item, condition, raw, items, conditions) {
  const { value, err } = parseWhole(raw);
  if (!items.includes(item)) return { err: 'Pick the offal item from the list' };
  if (!conditions.includes(condition)) return { err: 'Pick the condition from the list' };
  if (err || value === null || value < 1) return { err: 'How many: a whole number, 1 or more' };
  return { data: { line, species: sp, item, condition, number: value } };
}
export const noneData = (line, sp) => ({ line, species: sp, none: true });
export const pmData = (line, answer) => ({ line, answer });
export function checkData(line, checkId, ok, raw) {
  const { value, err } = parseDec(raw);
  if (err) return { err: err === 'too_many_decimals' ? PREC_BAD : 'Not a number' };
  if (ok !== 'yes' && ok !== 'no') return { err: 'Tap OK or Not OK to record it' };
  return { data: { line, check: checkId, ok, value } };
}
export function stunData(sp, seconds, source) {
  if (!(seconds > 0)) return { err: 'Type the seconds as a number above 0' };
  if (seconds > STUN_SECONDS_MAX) return { err: `At most ${STUN_SECONDS_MAX} seconds` };
  return { data: { species: sp, seconds, source } };
}
export function bleedData(sp, value, unit) {
  if (!(value > 0)) return { err: `Type ${unit} as a number above 0` };
  if (value > BLEED_VALUE_MAX) return { err: `At most ${BLEED_VALUE_MAX} ${unit}` };
  return { data: { species: sp, value, unit } };
}
export function detainedData(carcassNo, sp, reason) {
  const no = String(carcassNo ?? '').trim();
  const why = String(reason ?? '').trim();
  if (!no || !why) return { err: 'Type the carcass number and the reason' };
  return { data: { carcass_no: no, species: sp, reason: why } };
}
export const notifiableData = (status, disease) => ({ status, disease: status === 'none' ? '' : (disease || '') });
export const completeData = (done) => (done ? { done: true } : null);

// The vet's decision (EXISTING message vet.marked, R28): always "entered by the inspector for the vet". The detained carcass is named by
// its entry id when the server's picture has it, else (offline) by the message that sent it.
export function vetMarkedPayload({ detentionEntryId, detentionMessageId, vetId, outcome, portion, paperSigned }) {
  const p = detentionEntryId ? { detention_entry_id: detentionEntryId } : { detention_message_id: detentionMessageId };
  p.vet_id = vetId;
  p.mode = 'inspector_for_vet';
  p.paper_signed = paperSigned === true;
  p.outcome = outcome;
  if (outcome === 'partially_condemned') p.portion = String(portion ?? '').trim();
  return p;
}
export function vetMarkedReady({ outcome, portion, vetId, paperSigned }) {
  if (!VET_OUTCOMES.some(([k]) => k === outcome) || !vetId || typeof paperSigned !== 'boolean') return false;
  return outcome !== 'partially_condemned' || String(portion ?? '').trim() !== '';
}
export const vetOutcomeWord = (o) => (VET_OUTCOMES.find(([k]) => k === o) || [o, o])[1];

// The vets the inspector may pick (vet.py vet_list): the set-up's or the day's own list when the server gives one, else the vets on this
// abattoir's FSA people list (vets with a login). [{ vet_id, display_name }]
export function vetsFor(abattoir, snap, staff) {
  const norm1 = (xs) => (Array.isArray(xs) ? xs : []).map((v) => ({ vet_id: v.vet_id || v.person_id, display_name: v.display_name || v.name || '' }))
    .filter((v) => typeof v.vet_id === 'string' && v.vet_id && v.display_name);
  const a = norm1(abattoir && abattoir.vets);
  if (a.length) return a;
  const s = norm1(snap && snap.vets);
  if (s.length) return s;
  return norm1(((staff && staff.people) || []).filter((p) => /veterinarian/.test(String(p.role || ''))));
}

// ---------------- flags (the server flags the same and never refuses for them) ----------------
export const stunOver = (def, s) => Number(s) > stunMax(def);
export function bleedFlag(def, sp, v) {
  const lim = bleedMin(def, sp);
  return lim !== null && Number(v) < lim;
}
export function stunTypedResult(def, raw) {
  const { value, err } = parseDec(raw);
  if (String(raw ?? '').replace(/\s/g, '') === '') return null;
  if (err || !(value > 0)) return { bad: true, text: err === 'too_many_decimals' ? PREC_BAD : 'Type the seconds as a number above 0' };
  if (value > STUN_SECONDS_MAX) return { bad: true, text: `At most ${STUN_SECONDS_MAX} seconds` };
  return stunOver(def, value) ? { bad: true, value, text: `${fmtSec(value)}: OVER the limit of ${stunMax(def)} s` } : { ok: true, value, text: `${fmtSec(value)}: within ${stunMax(def)} s` };
}
export function bleedTypedResult(def, sp, raw) {
  const unit = bleedUnit(def);
  const { value, err } = parseDec(raw);
  if (String(raw ?? '').replace(/\s/g, '') === '') return null;
  if (err || !(value > 0)) return { bad: true, text: err === 'too_many_decimals' ? PREC_BAD : `Type ${unit} as a number above 0` };
  if (value > BLEED_VALUE_MAX) return { bad: true, text: `At most ${BLEED_VALUE_MAX} ${unit}` };
  const lim = bleedMin(def, sp);
  if (lim === null) return { value, text: `${fmtT(value)} ${unit}: no limit for ${spName(def, sp)} in regulation 75 (to be confirmed)` };
  return value < lim ? { bad: true, value, text: `${fmtT(value)} ${unit}: BELOW ${lim} ${unit} (flagged)` } : { ok: true, value, text: `${fmtT(value)} ${unit}: ${lim} ${unit} or more` };
}

// "Raise non-conformance" pre-filled as in the design (sbTab: data-area, data-what, data-desc).
export function stunNcPrefill(def, sp, s) {
  return { area: 'Stunning', category: 'Animal welfare', description: `Stun-to-bleed ${fmtSec(s)} on ${spName(def, sp)}, limit ${stunMax(def)} s (${stunRegulation(def)}).` };
}
export function bleedNcPrefill(def, sp, v) {
  const unit = bleedUnit(def);
  return { area: 'Bleeding', category: 'Animal welfare', description: `Bleeding time ${fmtT(v)} ${unit} on ${spName(def, sp)}, below ${bleedMin(def, sp)} ${unit}.` };
}

// ---------------- the drafts on the screen (typed, not yet added) ----------------
// drafts: { "<line>|<species>": { c: {cond, n}, o: {item, cond, n} }, heads: { "<line>|<species>": "typed text that is not valid" } }
const blank = (v) => String(v ?? '').replace(/\s/g, '') === '';
export const cStarted = (dr) => !!dr && !!dr.c && (!!dr.c.cond || !blank(dr.c.n));
export const oStarted = (dr) => !!dr && !!dr.o && (!!dr.o.item || !!dr.o.cond || !blank(dr.o.n));
const draftOf = (drafts, line, sp) => (drafts && drafts[`${line}|${sp}`]) || null;

export function speciesHasEntries(def, vals, line, sp, drafts) {
  const dr = draftOf(drafts, line, sp);
  return headOf(vals, def, line, sp) > 0 || carcassRows(vals, line, sp).length > 0 || offalRows(vals, line, sp).length > 0 || cStarted(dr) || oStarted(dr);
}

// ---------------- the design's issues(): everything still open before "Production complete", per line and species ----------------
// A line with ANY entered evidence must be accounted for (design hasEvidence()); it is never silently dropped.
export function lineEvidence(def, tier, line, vals, drafts = {}, extra = []) {
  const n = line.line_no;
  const sps = lineSpecies(def, line, vals, extra);
  const badHead = sps.some((x) => drafts.heads && !blank(drafts.heads[`${n}|${x}`]));
  const anyDraft = sps.some((x) => cStarted(draftOf(drafts, n, x)) || oStarted(draftOf(drafts, n, x)));
  const none = sps.some((x) => noneRow(vals, K.carcass, n, x) || noneRow(vals, K.offal, n, x));
  const head = sps.reduce((a, x) => a + headOf(vals, def, n, x), 0);
  const cond = sps.some((x) => carcassRows(vals, n, x).length || offalRows(vals, n, x).length);
  const answered = pmAnswer(vals, n) !== null || checksOf(def, tier).some((c) => checkAnswer(vals, n, c));
  const has = none || head > 0 || cond || anyDraft || badHead || answered;
  return { line, sps, badHead, none, head, has };
}

export function issues({ def, tier, lines, vals, drafts = {}, extra = {} }) {
  const out = [];
  const checks = checksOf(def, tier);
  const ev = lines.map((line) => lineEvidence(def, tier, line, vals, drafts, extra[line.line_no])).filter((e) => e.has);
  if (!ev.length) return ['Nothing recorded yet: enter the slaughter count for at least one line. ("None condemned" is recorded when you tap it.)'];
  for (const { line, sps, badHead, none, head } of ev) {
    const n = line.line_no;
    const L = line.name;
    const badDraft = sps.some((x) => { const dr = draftOf(drafts, n, x); return dr && ((dr.c && parseWhole(dr.c.n).err) || (dr.o && parseWhole(dr.o.n).err)); });
    if (badHead || badDraft) out.push(`${L}: a number is not valid (whole numbers, 0 or more).`);
    if (head === 0) out.push(none ? `${L}: enter the slaughter count. "None condemned today" is already recorded.` : `${L}: no slaughter count recorded.`);
    for (const x of sps) {
      const LS = `${L} · ${spName(def, x)}`;
      const dr = draftOf(drafts, n, x);
      const cn = carcassCount(vals, n, x);
      const hn = headOf(vals, def, n, x);
      if (cStarted(dr)) out.push(`${LS}: a carcass entry is not added yet. Tap "Add carcasses" or "Clear".`);
      if (oStarted(dr)) out.push(`${LS}: an offal entry is not added yet. Tap "Add offal" or "Clear".`);
      if ((cn > 0 || offalCount(vals, n, x) > 0) && hn === 0) out.push(`${LS}: condemnations recorded but no ${spName(def, x).toLowerCase()} slaughtered.`);
      else if (cn > hn) out.push(`${LS}: more whole carcasses condemned (${fmtNum(cn)}) than slaughtered (${fmtNum(hn)}).`);
    }
    if (tier === 'low' && pmAnswer(vals, n) === null) out.push(`${L}: answer the post-mortem question.`);
    if (tier !== 'low' && !checks.filter(checkIsDue).every((c) => { const a = checkAnswer(vals, n, c); return a && (a.ok === 'yes' || a.ok === 'no'); })) out.push(`${L}: answer the checks that are due.`);
  }
  return out;
}

// ---------------- the part's state on the day screen (design partState('production')) ----------------
export function partState(locked, vals, extraStarted = false) {
  if (locked) return 'locked';
  if (isComplete(vals)) return 'done';
  return Object.keys(vals || {}).some((k) => isProdKey(k) && k !== keyOf(K.complete, 1)) || extraStarted ? 'progress' : 'todo';
}

// ---------------- the vet's decisions shown on the detained list ----------------
// The server's picture (vet.py vet_state: vet_detentions [{entry_id, slot, carcass, current, ...}]) by row; the last line of a row counts.
export function serverDetentions(snap) {
  const by = {};
  for (const d of (snap && Array.isArray(snap.vet_detentions) ? snap.vet_detentions : [])) if (d && Number.isInteger(d.slot)) by[d.slot] = d;
  return by;
}

// The vet's decision of a detained row: the server's current line (vet.py), else this phone's own marked entry that was not refused.
// null = still waiting for the vet.
export function vetDecisionOf(day, slot, sdet = serverDetentions(day && day.server)) {
  const s = sdet[slot];
  if (s && s.current) return { word: s.current.outcome_label || vetOutcomeWord(s.current.outcome), at: s.current.at, mark: s.current.mark, fromServer: true, awaiting: !!s.awaiting_vet_confirmation };
  const m = ((day && day.vetMarks) || []).filter((x) => x.slot === slot && !x.refused).pop();
  if (m) return { word: vetOutcomeWord(m.outcome), at: m.at, mark: `entered by the inspector for ${m.vet_name}`, local: true, message_id: m.message_id };
  return null;
}

// ---------------- the searchable pick-list (design picker(): type to filter, "All n", at most 12 shown while typing) ----------------
export function pickMatches(options, q, all) {
  const t = String(q || '').trim().toLowerCase();
  if (!t && !all) return { shown: options.length > 3 ? [] : options, more: 0, none: false };
  const m = t ? options.filter((x) => x.toLowerCase().includes(t)) : options;
  if (!m.length) return { shown: [], more: 0, none: true };
  const shown = t ? m.slice(0, 12) : m;
  return { shown, more: m.length - shown.length, none: false };
}

// ---------------- manager page: the Production state of a day, from the server's day list ----------------
// The server's row (manager/today; backend/ledger/production.py manager_line) is read as: production { state: not_started | in_progress |
// done | locked, complete_at, head_by_species {species: head}, units, carcass_condemned, offal_condemned, flags_count, detained_open,
// notifiable_raised, issues_count, issues [words] } (a `totals` object and `flags` words are read too). A row without it (an older
// server) shows Locked when the instruction stands, else nothing is claimed.
export const MGR_STATE_WORDS = { not_started: 'Not started', in_progress: 'In progress', done: 'Done', locked: 'Locked' };
export function managerProduction(row) {
  const p = row && row.production && typeof row.production === 'object' ? row.production : null;
  const raw = (p && (p.state || p.production_state)) || (row && row.production_state) || null;
  let state = raw && MGR_STATE_WORDS[raw] ? raw : null;
  if (!state && row && row.instruction_active) state = 'locked';
  if (!state) return null;
  const num = (x) => (x !== null && x !== undefined && Number.isFinite(Number(x)) ? Number(x) : null);
  const t = (p && (p.totals || p.total)) || {};
  const hbs = p && p.head_by_species && typeof p.head_by_species === 'object' ? p.head_by_species : null;
  const head = num(t.head ?? t.head_total) ?? (hbs ? Object.values(hbs).reduce((a, x) => a + (Number(x) || 0), 0) : null);
  const units = num(p && p.units) ?? num(t.units);
  const carcasses = num(p && p.carcass_condemned) ?? num(t.carcasses ?? t.carcass ?? t.carcass_condemned);
  const offal = num(p && p.offal_condemned) ?? num(t.offal ?? t.offal_condemned);
  const parts = [];
  if (head !== null && (head > 0 || units !== null)) parts.push(`${fmtNum(head)} head${units !== null ? ` = ${fmtNum(units)} ${uw(units)}` : ''}`);
  if (carcasses !== null) parts.push(`carcasses condemned ${fmtNum(carcasses)}`);
  if (offal !== null) parts.push(`offal condemned ${fmtNum(offal)}`);
  const bySpecies = hbs ? Object.entries(hbs).filter(([, h]) => Number(h) > 0).map(([sp, h]) => `${String(sp).replace(' (porkers)', '')} ${fmtNum(h)}`).join(' · ') : '';
  const detOpen = p && Number.isInteger(p.detained_open) ? p.detained_open : 0;
  const flags = p && Array.isArray(p.flags) ? p.flags.map((f) => (typeof f === 'string' ? f : (f && (f.text || f.flag)) || '')).filter(Boolean) : [];
  const flagsCount = p && Number.isInteger(p.flags_count) ? p.flags_count : flags.length;
  const issues = state === 'in_progress' && p && Array.isArray(p.issues) ? p.issues.filter((x) => typeof x === 'string') : [];
  return { state, word: MGR_STATE_WORDS[state], totals: parts.join(' · '), bySpecies, completedAt: (p && (p.complete_at || p.completed_at)) || null,
           detainedOpen: detOpen, flags, flagsCount, notifiable: !!(p && p.notifiable_raised), issues, issuesCount: p && Number.isInteger(p.issues_count) ? p.issues_count : issues.length };
}

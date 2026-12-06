// The Morning rules for the PHONE: a line-by-line port of backend/rules/morning.py (R1 to R8, R12, R14).
// Both pass shared/rules-vectors.json (tests-repo/rules-js.test.js), including the server's fingerprints byte for byte.
// Numbers are handled as TEXT (never floats), so 7.00004 is never rounded to 7. No storage, no network, no clock.

// D7 (Louis, 13 Nov 2026): a reading is a whole number or has at most 2 decimals, judged on the digits exactly as typed (7.000 is three
// decimals). It was 4. The form's own limits keep their 4 stored decimals (see limText).
export const MAX_DECIMALS = 2;
// Codex round 2, finding E: the cap above is for a NEW reading where it is typed (app/phone/screens.js). A reading already saved is read
// with the cap of before D7 (4 decimals) in the evaluation and the fingerprint, exactly as the server does (STORED_MAX_DECIMALS).
export const STORED_MAX_DECIMALS = 4;
const MAX_INT_DIGITS = 15;
const NUM = /^-?\d+(\.\d+)?$/;
const WHOLE = /^\d+$/;

// ---------- R1 ----------
export function parseReading(text, maxDecimals = MAX_DECIMALS) {
  if (text === null || text === undefined) return [null, 'empty'];
  let c = String(text).trim();
  if (c === '') return [null, 'empty'];
  c = c.replaceAll('−', '-').replaceAll('–', '-');
  if ((c.match(/,/g) || []).length === 1 && !c.includes('.')) c = c.replace(',', '.');
  if (!NUM.test(c)) return [null, 'not_a_number'];
  const neg = c.startsWith('-');
  const body = neg ? c.slice(1) : c;
  let [whole, frac = ''] = body.split('.');
  if (maxDecimals !== null && frac.length > maxDecimals) return [null, 'too_many_decimals'];
  whole = whole.replace(/^0+/, '') || '0';
  if (whole.length > MAX_INT_DIGITS) return [null, 'not_a_number'];
  frac = frac.replace(/0+$/, '');
  let out = whole + (frac ? '.' + frac : '');
  if (neg && out !== '0') out = '-' + out;
  return [out, null];
}

// Exact comparison of two decimal texts (no floats, no decimal cap, like Python's Decimal): -1, 0 or 1.
function normDec(x) {
  let c = String(x).trim().replaceAll('\u2212', '-');
  if (!NUM.test(c)) throw new Error('not a decimal: ' + x);
  const neg = c.startsWith('-');
  let [w, f = ''] = (neg ? c.slice(1) : c).split('.');
  w = w.replace(/^0+/, '') || '0';
  f = f.replace(/0+$/, '');
  return { neg: neg && !(w === '0' && f === ''), w, f };
}
function cmpDec(a, b) {
  const A = normDec(a), B = normDec(b);
  if (A.neg !== B.neg) return A.neg ? -1 : 1;
  const len = Math.max(A.f.length, B.f.length);
  const fa = A.f.padEnd(len, '0'), fb = B.f.padEnd(len, '0');
  let mag;
  if (A.w.length !== B.w.length) mag = A.w.length < B.w.length ? -1 : 1;
  else if (A.w !== B.w) mag = A.w < B.w ? -1 : 1;
  else if (fa !== fb) mag = fa < fb ? -1 : 1;
  else mag = 0;
  return A.neg ? -mag : mag;
}

export function judge(value, direction, limit) {
  const c = cmpDec(value, limit);
  if (direction === 'max') return c <= 0 ? 'ok' : 'out';
  if (direction === 'min') return c >= 0 ? 'ok' : 'out';
  throw new Error('direction must be max or min');
}

const limText = (d) => parseReading(String(d), null)[0];

// ---------- R6 ----------
const LOT_BASE = ['lot', 'insp', 'doa', 'dip', 'em', 'fit'];
// `item` is the form's lot item; a v1 lot item (no lot_fields) is judged exactly as before. Form v2 (addendum 08, A002 V3) adds
// species, permits, procedures, last kill ("lk"), defects and action taken (the server's _lot_eval_v2, line for line).
export function lotEval(lot, item) {
  const fields = (item && item.lot_fields) || [];
  if (fields.length) return lotEvalV2(lot, item, fields);
  const ks = ['insp', 'doa', 'dip', 'em', 'fit'];
  const g = {};
  for (const k of [...ks, 'lot']) g[k] = String(lot[k] ?? '').trim();
  if (ks.some((k) => g[k] !== '' && !WHOLE.test(g[k]))) return { ok: false, msg: 'Whole numbers only (0 or more).' };
  if (g.lot === '' || g.insp === '' || g.fit === '') return { ok: false, msg: 'The lot, the number inspected and the number fit for slaughter are needed.' };
  const n = {};
  for (const k of ks) n[k] = g[k] !== '' ? Number(g[k]) : 0;
  if (n.fit > n.insp) return { ok: false, msg: 'The number fit is more than the number inspected.' };
  const s = n.fit + n.doa + n.dip;
  if (s !== n.insp) return { ok: true, msg: `Check: fit ${n.fit} + dead on arrival ${n.doa} + dead in pen ${n.dip} = ${s}, inspected ${n.insp}.` };
  return { ok: true, msg: '' };
}

function lotEvalV2(lot, item, fields) {
  const ks = ['insp', 'doa', 'dip', 'em', 'fit', ...(fields.includes('lk') ? ['lk'] : [])];
  const g = {};
  for (const k of [...ks, 'lot']) g[k] = String(lot[k] ?? '').trim();
  if (ks.some((k) => g[k] !== '' && !WHOLE.test(g[k]))) return { ok: false, msg: 'Whole numbers only (0 or more).' };
  if (g.lot === '' || g.insp === '' || g.fit === '') return { ok: false, msg: 'The lot / range number, the number inspected and the number fit for slaughter are needed.' };
  const n = { lk: 0 };
  for (const k of ks) n[k] = g[k] !== '' ? Number(g[k]) : 0;
  if (n.fit > n.insp) return { ok: false, msg: 'The number fit is more than the number inspected.' };
  if (n.lk > n.insp) return { ok: false, msg: 'The last kill is more than the number inspected.' };
  if (fields.includes('species')) {
    const sp = String(lot.species ?? '').trim();
    const opts = item.species_options || [];
    if (sp === '' || (opts.length && !opts.includes(sp))) return { ok: false, msg: 'Choose the species.' };
    if (sp === 'Other' && fields.includes('species_other') && blank(lot.species_other)) return { ok: false, msg: 'Type the species.' };
  }
  for (const [f, q] of [['permits', 'Permits / removal certificates present?'], ['procedures', 'Ante-mortem procedures followed correctly?']]) {
    if (fields.includes(f) && !['yes', 'no'].includes(String(lot[f] ?? ''))) return { ok: false, msg: `Answer: ${q}` };
  }
  const s = n.fit + n.doa + n.dip + n.em + n.lk;
  if (s !== n.insp) return { ok: true, msg: `Check: fit ${n.fit} + dead on arrival ${n.doa} + dead in pen ${n.dip} + emergency ${n.em} + last kill ${n.lk} = ${s}, inspected ${n.insp}.` };
  return { ok: true, msg: '' };
}

// Form v2 (addendum 08 3.4, Louis Q1): a lot with a problem needs "action taken" before MAY (the server's lot_problem).
export function lotProblem(lot) {
  if (String(lot.procedures ?? '') === 'no') return true;
  for (const k of ['doa', 'dip', 'em', 'lk']) { const v = String(lot[k] ?? '').trim(); if (WHOLE.test(v) && Number(v) > 0) return true; }
  return !blank(lot.defects);
}

// ---------- helpers ----------
const key = (k, slot) => `${k}#${slot}`;
function slotsOf(values, itemKey) {
  const out = [];
  for (const k of Object.keys(values)) {
    const i = k.lastIndexOf('#');
    if (i > 0 && k.slice(0, i) === itemKey && /^\d+$/.test(k.slice(i + 1))) out.push(Number(k.slice(i + 1)));
  }
  return out.sort((a, b) => a - b);
}
const blank = (v) => v === null || v === undefined || String(v).trim() === '';
const short = (l) => (l.endsWith('?') ? l.slice(0, -1) : l);
const chillerLabel = (l, n) => l.replace('Chiller:', `Chiller ${n}:`);
const readingName = (l) => (l.endsWith(' reading') ? l.slice(0, -' reading'.length) : l);

// ---------- R2 to R5 ----------
export function evaluate(form, chillers, values) {
  const items = form.items;
  const fails = [], missing = [], amMissing = [], photo = [], problems = [];
  const hints = [], lotFindings = [];
  const shortReadings = [];                              // Louis, 14 Nov 2026: fewer complete readings than the site's pinned number (a deviation)
  const settings = form.settings || {};          // form v2: the day's pinned site numbers (R19, R20)
  const hint = (item) => { const h = item.commence_hint; if (h && !hints.includes(h)) hints.push(h); };   // R23: never refuses anything
  let groupDone = false;
  const fail = (label, item, slot) => { fails.push(label); if (item.photo_if_no) photo.push(key(item.item_key, slot)); };
  const req = (item) => item.required !== false;

  function chillerItem(item, n) {
    const v = values[key(item.item_key, n)];
    if (item.kind === 'yes_no') {
      if (!v || blank(v.answer)) { if (req(item)) missing.push(chillerLabel(item.label, n)); }
      else if (v.answer === item.fail_value) {
        fail(item.fail_label ? `Chiller ${n} ${item.fail_label}` : `${short(chillerLabel(item.label, n))}: No`, item, n);
      }
    } else if (item.kind === 'reading') {
      if (!v || blank(v.value)) { if (req(item)) missing.push(chillerLabel(item.label, n)); return; }
      const [num, err] = parseReading(v.value, STORED_MAX_DECIMALS);
      if (err) { missing.push(`Chiller ${n}: reading is not a number`); return; }
      let lim;
      if (item.limit_variants) {
        const lv = item.limit_variants, pick = values[key(lv.by_item, n)];
        if (!pick || blank(pick.answer) || !(pick.answer in lv.limits)) { missing.push(`Chiller ${n}: Fresh or Frozen?`); return; }
        lim = lv.limits[pick.answer];
      } else lim = item.limit_num;
      if (judge(num, item.direction, lim) === 'out') {
        const word = item.direction === 'max' ? 'over the limit' : 'under the limit';
        const tail = item.direction === 'max' ? 'or below' : 'or more';
        const u = item.unit || '';
        fail(`Chiller ${n}: product at ${num} ${u} is ${word} (${limText(lim)} ${u} ${tail})`, item, n);
      }
    } else if (item.kind === 'choice') {
      if ((!v || blank(v.answer)) && req(item)) missing.push(chillerLabel(item.label, n));
    }
  }

  for (const item of items) {
    const k = item.item_key;
    if (item.group_key === 'per_chiller') {
      if (groupDone) continue;
      groupDone = true;
      const group = items.filter((i) => i.group_key === 'per_chiller');
      for (let n = 1; n <= Number(chillers); n++) for (const gi of group) chillerItem(gi, n);
      continue;
    }
    if (k.startsWith('am.')) continue;
    if (item.kind === 'yes_no') {
      const v = values[key(k, 1)];
      if (!v || blank(v.answer)) { if (req(item)) missing.push(item.label); }
      else if (v.answer === item.fail_value) { fail(`${short(item.label)}: No`, item, 1); hint(item); }
    } else if (item.kind === 'choice') {
      const v = values[key(k, 1)];
      if ((!v || blank(v.answer)) && req(item)) missing.push(item.label);
    } else if (item.kind === 'reading') {
      const name = readingName(item.label);
      let done = 0, outs = 0;
      for (const s of slotsOf(values, k)) {
        const v = values[key(k, s)];
        if (!v) continue;
        const hasNo = !blank(v.number), hasT = !blank(v.value);
        if (item.number_required) {
          if (!hasNo && !hasT) continue;
          if (!hasNo || !hasT) { missing.push(`${name} reading incomplete`); continue; }
        } else if (!hasT) continue;
        const [num, err] = parseReading(v.value, STORED_MAX_DECIMALS);
        if (err) { missing.push(`${name} reading incomplete`); continue; }
        done++;
        if (judge(num, item.direction, item.limit_num) === 'out') {
          outs++;
          const who = item.number_required ? `${name} ${String(v.number).trim()}` : name;
          const rel = item.direction === 'min' ? 'below' : 'above';
          const u = item.unit || '';
          fail(`${who}: ${num} ${u} is ${rel} ${limText(item.limit_num)} ${u}`, item, s);
        }
      }
      if (item.commence_hint_when === 'all_out' && done > 0 && outs === done) hint(item);
      const need = req(item) ? Number(k in settings ? settings[k] : (item.repeat_min ?? 1)) : 0;
      if (k in settings && done < need) shortReadings.push({ item_key: k, required: need, complete: done });   // only against the SITE's number
      if (done < need) missing.push(need > 1 ? `${name}: at least ${need} readings (${done} so far)` : item.label);
    }
  }

  const am = items.filter((i) => i.item_key.startsWith('am.'));
  const yn = am.filter((i) => i.kind === 'yes_no');
  if (yn.some((i) => { const v = values[key(i.item_key, 1)]; return !v || blank(v.answer); })) amMissing.push(`answer the ${yn.length} questions`);
  for (const i of yn) {
    const v = values[key(i.item_key, 1)];
    if (v && i.problem_value && v.answer === i.problem_value) problems.push(key(i.item_key, 1));
    if (v && i.fail_value && v.answer === i.fail_value) fail(`Ante-mortem: ${short(i.label)}: ${v.answer[0].toUpperCase()}${v.answer.slice(1)}`, i, 1);
  }
  for (const li of am.filter((i) => i.kind === 'lot')) {
    const liveS = slotsOf(values, li.item_key).map((s) => [s, values[key(li.item_key, s)]]).filter(([, x]) => !x.removed);
    const live = liveS.map(([, x]) => x);
    if (live.length < Number(li.repeat_min ?? 1) || !live.every((x) => lotEval(x, li).ok)) amMissing.push('complete the lot details');
    const fields = li.lot_fields || [];
    for (const [s, x] of fields.length ? liveS : []) {
      const name = String(x.lot ?? '').trim() || `#${s}`;
      if (fields.includes('action') && lotEval(x, li).ok && lotProblem(x) && blank(x.action)) amMissing.push(`Lot / range ${name}: write the action taken`);
      if (fields.includes('permits') && x.permits === 'no') lotFindings.push({ key: key(li.item_key, s), text: `Lot / range ${name}: permits / removal certificates not present` });
      if (fields.includes('procedures') && x.procedures === 'no') lotFindings.push({ key: key(li.item_key, s), text: `Lot / range ${name}: ante-mortem procedures not followed correctly` });
    }
  }
  for (const ni of am.filter((i) => i.kind === 'notifiable')) {
    const v = values[key(ni.item_key, 1)];
    if (!v || blank(v.status)) amMissing.push('answer the notifiable-disease question');
    else if (v.status !== 'none' && blank(v.disease)) amMissing.push('name the disease');
  }
  return { fails, missing, am_missing: amMissing, photo_wanted: photo, am_problems: problems, hints, lot_findings: lotFindings, short_readings: shortReadings, complete: missing.length === 0 && amMissing.length === 0 };
}

// ---------- R7, R8 ----------
export function decideCheck(verdict, reasons, ev) {
  if (verdict !== 'may' && verdict !== 'not') return 'unknown_verdict';
  if (verdict === 'may' && !ev.complete) return 'decision_incomplete';   // R7 for MAY only: a stop is never refused for missing answers (Codex r2 D)
  // Louis, 14 Nov 2026 (addendum 08, Q4, R24): the rule that a failed Critical form item blocked MAY is REMOVED (as on the server).
  const has = !blank(reasons);
  if (verdict === 'not' && !has) return 'reasons_required';
  if (verdict === 'may' && ev.fails.length && !has) return 'reasons_required';
  return null;
}

// ---------- R12: the same canonical text as the server (sorted keys, no spaces, raw unicode) ----------
function canonValue(item, v) {
  if (v === null || v === undefined) return null;
  if (item.kind === 'reading') {
    const [num, err] = parseReading(v.value, STORED_MAX_DECIMALS);
    const out = { value: err ? '!' + String(v.value ?? '').trim() : num };
    if (item.number_required) out.number = String(v.number ?? '').trim();
    return out;
  }
  if (item.kind === 'lot') {
    if (v.removed) return { removed: 'yes' };
    const o = {};
    for (const k of [...LOT_BASE, ...(item.lot_fields || [])]) o[k] = String(v[k] ?? '').trim();
    return o;
  }
  if (item.kind === 'notifiable') return { status: String(v.status ?? ''), disease: String(v.disease ?? '').trim() };
  return { answer: String(v.answer ?? '') };
}

// Python json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":")) for strings, arrays and objects.
export function canonicalJson(o) {
  if (o === null) return 'null';
  if (Array.isArray(o)) return '[' + o.map(canonicalJson).join(',') + ']';
  if (typeof o === 'object') {
    // Python sorts keys by code point; JavaScript's default sort compares UTF-16 units. Keys here are ASCII.
    return '{' + Object.keys(o).sort().map((k) => JSON.stringify(k) + ':' + canonicalJson(o[k])).join(',') + '}';
  }
  if (typeof o === 'string') return JSON.stringify(o);
  throw new Error('canonicalJson: strings, arrays and objects only');
}

export function canonicalFacts(form, chillers, values) {
  const ev = evaluate(form, chillers, values);
  const facts = [];
  for (const item of form.items) {
    const k = item.item_key;
    let slots;
    if (item.group_key === 'per_chiller') slots = Array.from({ length: Number(chillers) }, (_, i) => i + 1);
    else { slots = slotsOf(values, k); if (!slots.length) slots = [1]; }
    for (const s of slots) {
      const cv = canonValue(item, values[key(k, s)]);
      if (cv !== null) facts.push([k, String(s), cv]);
    }
  }
  const body = [ev.fails, ev.missing, ev.am_missing, facts];
  // form v2: the day's pinned numbers are part of what was decided (R12, R19); v1 days have none. Same insertion order as the server's dict.
  if (form.settings !== undefined && form.settings !== null) body.push(Object.fromEntries(Object.entries(form.settings).map(([k, v]) => [k, String(v)])));
  return canonicalJson(body);
}

// ---------- R13 / R14 ----------
export function productionProbe(latestVerdict, stale) {
  if (latestVerdict === 'not') return { outcome: 'rejected', reason: 'instruction_active', warnings: [] };
  if (latestVerdict === null || latestVerdict === undefined) return { outcome: 'accepted', reason: null, warnings: ['no_decision'] };
  return { outcome: 'accepted', reason: null, warnings: stale ? ['decision_out_of_date'] : [] };
}

// END OF DAY's summary on the web inspector page, line by line, in the app's words and order (imi-flutter end_of_day_screen.dart
// _summary and _production; Louis's design renderEod: "Pre-operational decision", the ante-mortem totals, each line "(Schedule 8)", the
// species, the stun-to-bleed and bleeding samples with their flags, the detained carcasses, notifiable disease, non-conformances).
// Pure: no storage, no network, no clock. Each line: { key, label, value, tone } (tone: 'yes' | 'no' | 'warn' | undefined).
import * as P from './production.mjs';
import { answerText, prodValueText } from './words.mjs';

const whole = (v) => { const n = parseInt(String(v ?? '').trim(), 10); return Number.isFinite(n) && n >= 0 ? n : 0; };
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;

// The ante-mortem: the lots' totals (design) and the findings (app: "No findings" or the findings).
function anteMortem(day, form, ev) {
  const lots = Object.entries(day.values || {}).filter(([k, v]) => k.startsWith('am.lot#') && v && typeof v === 'object');
  const t = lots.reduce((a, [, l]) => ({ i: a.i + whole(l.insp), doa: a.doa + whole(l.doa), dip: a.dip + whole(l.dip), fit: a.fit + whole(l.fit) }), { i: 0, doa: 0, dip: 0, fit: 0 });
  const items = (form && Array.isArray(form.items)) ? form.items : [];
  const findings = [
    ...((ev && ev.am_problems) || []).map((k) => {
      const it = items.find((i) => i.item_key === String(k).split('#')[0]);
      if (!it) return String(k);
      return `${String(it.label).replace(' (Yes = problem)', '').replace(/\?$/, '')}: ${it.problem_value === 'yes' ? 'Yes' : 'No'}`;
    }),
    ...((ev && ev.lot_findings) || []).map((f) => f.text),
  ];
  const totals = lots.length ? `inspected ${P.fmtNum(t.i)}, dead on arrival ${P.fmtNum(t.doa)}, dead in pen ${P.fmtNum(t.dip)}, fit for slaughter ${P.fmtNum(t.fit)}` : '';
  const f = findings.length ? findings.join('; ') : 'No findings';
  return { value: totals ? `${totals} · ${f}` : f, tone: findings.length ? 'warn' : undefined };
}

// The day's non-conformances: FSA's CARs of the day, and the ones raised on this phone not yet received (app: raisedToday).
function nonConformances(day) {
  const cars = (day.server && Array.isArray(day.server.cars)) ? day.server.cars : [];
  const acc = new Set((day.server && day.server.accepted_message_ids) || []);
  const mine = (day.ncs || []).filter((n) => !n.refused && !n.mirror && !acc.has(n.message_id));
  return [...cars.map((c) => `${c.level}: ${c.description}`), ...mine.map((n) => `${n.level}: ${n.description}`)];
}

export function eodSummary({ day, form, g, def, abattoir, hhmm }) {
  const out = [];
  const add = (key, label, value, tone) => out.push({ key, label, value: String(value), tone });
  const ev = g.ev;
  add('abattoir', 'Abattoir', [day.abattoir_code, abattoir && abattoir.name].filter(Boolean).join(' · '));
  add('date', 'Date', `${day.date}${day.shift ? ` · ${day.shift}` : ''}`);
  const may = g.latest ? g.latest.verdict === 'may' : null;
  add('decision', 'Pre-op decision', may === null ? 'No decision recorded'
    : `${may ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} at ${hhmm(g.latest.at)}${g.stale ? ' (out of date)' : ''}`, may === null ? 'warn' : may ? 'yes' : 'no');
  const missing = ev ? [...ev.missing, ...ev.am_missing] : [];
  add('morning', 'Morning', !ev ? 'The form is not on this phone yet' : missing.length ? `${missing.length} still missing` : 'Complete', !ev || missing.length ? 'warn' : 'yes');
  const fails = (ev && ev.fails) || [];
  add('fails', 'Not in order', fails.length ? fails.join('; ') : 'None', fails.length ? 'no' : undefined);
  const am = anteMortem(day, form, ev);
  add('am', 'Ante-mortem', am.value, am.tone);
  // ---- Production (the app's _production; the design's summary lines and species table)
  const vals = P.shownValues(day.prod);
  const started = Object.keys(vals).length > 0;
  const complete = P.isComplete(vals);
  const at = P.completedAt(day);
  if (g.prodLocked) add('prod', 'Production', `No slaughter today: slaughter may NOT commence${started ? ' (entries made before the decision are kept)' : ''}`, 'no');
  else if (complete) add('prod', 'Production', `Completed${at ? ` at ${hhmm(at)}` : ''}`, 'yes');
  else if (started) add('prod', 'Production', 'In progress: "Production complete" not recorded yet', 'warn');
  else add('prod', 'Production', 'Nothing recorded');
  if (def && started) {
    const tier = P.tierOf(abattoir);
    const lines = P.linesOf(abattoir);
    const sched = P.groupOf(def) === 'poultry' ? 9 : 8;
    for (const line of lines) {
      const e = P.lineEvidence(def, tier, line, vals);
      if (!e.has) continue;
      const n = line.line_no;
      const cn = e.sps.reduce((a, x) => a + P.carcassCount(vals, n, x), 0);
      const on = e.sps.reduce((a, x) => a + P.offalCount(vals, n, x), 0);
      const noneC = cn === 0 && e.sps.some((x) => P.noneRow(vals, P.K.carcass, n, x));
      const noneO = on === 0 && e.sps.some((x) => P.noneRow(vals, P.K.offal, n, x));
      add(`prod-line-${n}`, `${line.name} (Schedule ${sched})`, `${P.countText(def, vals, n, e.sps)} · ${noneC ? 'No carcasses condemned today (confirmed)' : `carcasses ${P.fmtNum(cn)}`} · ${noneO ? 'No offal condemned today (confirmed)' : `offal ${P.fmtNum(on)}`}`);
    }
    let units = 0;
    for (const sp of P.speciesCodes(def)) {
      let head = 0; let c = 0; let o = 0;
      for (const line of lines) {
        if (!P.lineSpecies(def, line, vals).includes(sp)) continue;
        head += P.headOf(vals, def, line.line_no, sp); c += P.carcassCount(vals, line.line_no, sp); o += P.offalCount(vals, line.line_no, sp);
      }
      if (!head && !c && !o) continue;
      units += head * P.unitFactor(def, sp);
      add(`sp-${sp.split(' ')[0]}`, P.spName(def, sp), `${P.oneCount(def, head, sp)} · carcasses condemned ${P.fmtNum(c)} · offal condemned ${P.fmtNum(o)}`);
    }
    if (out.some((l) => l.key.startsWith('sp-'))) {
      const u = Math.round(units * 100) / 100;
      add('units', `Schedule ${sched} legal unit sum`, `${P.fmtNum(u)} ${P.uw(u)} (this abattoir, today)`);
    }
    const stun = P.rowsOf(vals, P.K.stun);
    const over = stun.filter((r) => P.stunOver(def, r.data.seconds)).length;
    add('sb', 'Stun-to-bleed', `${plural(stun.length, 'sample')}, ${over} over the limit`, over ? 'no' : undefined);
    const bleed = P.rowsOf(vals, P.K.bleed);
    const flagged = bleed.filter((r) => P.bleedFlag(def, r.data.species, r.data.value)).length;
    add('bleed', 'Bleeding', `${plural(bleed.length, 'sample')}, ${flagged} flagged`, flagged ? 'no' : undefined);
    const det = P.rowsOf(vals, P.K.detained);
    const open = det.filter((r) => !P.vetDecisionOf(day, r.slot)).length;
    add('det', 'Detained for the vet', `${det.length} in all, ${open} still waiting for the vet`);
    const pn = P.notifiableOf(vals);
    if (pn) add('prod-notif', 'Notifiable disease (Production)', prodValueText(P.K.notifiable, pn), pn.status === 'none' ? undefined : 'no');
  }
  const notif = (day.values || {})['am.notifiable#1'];
  if (notif) add('notif', 'Notifiable disease', answerText(notif), notif.status && notif.status !== 'none' ? 'no' : undefined);
  const ncs = nonConformances(day);
  add('ncs', 'Non-conformances', ncs.length ? ncs.join('\n') : 'None raised');
  return out;
}

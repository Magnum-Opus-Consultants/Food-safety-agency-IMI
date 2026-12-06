'use client';
// Office website tab "Schedule 8 and 9": Louis's design (renderSched, s8Block, s9Block in IMI website mock-up - DEMO COPY for Department,
// 6 Nov 2026), on the real server. Contract: ../OFFICE-BUILD-CONTRACT.md
// Every number comes from GET office/views/schedules (officeviews: the month's day records read from the ledger, per species, scoped to
// the signed-in person). The month is the sum of the days, so nothing is typed again. Schedule 8 (red meat) and Schedule 9 (poultry)
// are separate forms and are never added together; every species is its own block (Louis, 5 Nov 2026). Figures the phone does not
// record yet (partial condemnations in kg, conditionally passed, down, destroyed, born in pen, poultry mass) say "not recorded", never 0.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';
import { DOA_NOTE, HistPanel, ProvFilter, SplitTable, downloadCsv, fmt, qs, useDeclutter } from './morning';

const POULTRY_GROUPS = [
  { g: 'Controlled diseases', items: ['Controlled disease (name it on the website)'] },
  { g: 'General conditions', items: ['Bruising/Injuries', 'Over scalding', 'Contamination/Soiling', 'Residues', 'Neoplasm', 'Other (general)'] },
  { g: 'Degenerative conditions', items: ['Cachexia', 'Under Developed', 'Edema/Ascetics', 'Abnormal Odor & Colour', 'Other (degenerative)'] },
  { g: 'Inflammatory / septic conditions', items: ['Gangrene', 'Tenosynovitis/Arthritis', 'Air-sacculitis/Pneumonia', 'Peritonitis/Pericarditis', 'Dermatitis/Cellutitis', 'Breast blisters', 'Other (inflammatory / septic)'] },
];
const NR = 'not recorded';

// DEMO FIGURES for Schedule 9 (Ethan, 30 Nov 2026: "it's for a demo, so fake data"). The app cannot record poultry yet (no poultry
// Production form, waiting for Louis), so the server has no poultry days. Until it does, this page shows MADE-UP figures made in the
// browser the way Louis's design makes its own (a fixed number maker per abattoir and day, so the same month always shows the same
// numbers): every Monday to Friday of the month up to yesterday, broilers at every poultry abattoir and spent hens at about half of them.
// Nothing is stored and nothing reaches the ledger or the reports. When the server sends real poultry days, these are no longer used.
function rngOf(seed) {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i += 1) { h ^= seed.charCodeAt(i); h = Math.imul(h, 16777619); }
  return () => { h += 0x6D2B79F5; let t = h; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const S9_WEIGHTS = { 'Bruising/Injuries': 18, 'Contamination/Soiling': 14, 'Over scalding': 6, 'Air-sacculitis/Pneumonia': 12, 'Peritonitis/Pericarditis': 9,
  'Dermatitis/Cellutitis': 8, 'Cachexia': 7, 'Under Developed': 6, 'Edema/Ascetics': 5, 'Tenosynovitis/Arthritis': 5, 'Breast blisters': 4, 'Gangrene': 2,
  'Abnormal Odor & Colour': 2, 'Neoplasm': 1, 'Residues': 1 };
function demoS9(d) {
  const [y, m] = String(d.month || '').split('-').map(Number);
  if (!y || !m) return null;
  const now = new Date(); const todayKey = now.getFullYear() * 10000 + (now.getMonth() + 1) * 100 + now.getDate();
  const abs = d.abattoir ? d.group.filter((a) => a.code === d.abattoir) : d.group;
  const agg = {}; let days = 0;
  const add = (sp) => (agg[sp] = agg[sp] || { head: 0, doa: 0, massW: 0, conds: {} });
  const last = new Date(y, m, 0).getDate();
  for (let day = 1; day <= last; day += 1) {
    const dt = new Date(y, m - 1, day); const dow = dt.getDay();
    if (dow === 0 || dow === 6 || y * 10000 + m * 100 + day >= todayKey) continue;
    let any = false;
    abs.forEach((a) => {
      const r = rngOf(`${a.code}|${y}-${m}-${day}`);
      if (r() < 0.06) return;                                           // a day without slaughter now and then
      any = true;
      const kinds = [['Broilers', 14000 + Math.round(r() * 22000), 1.75 + r() * 0.45]];
      if (rngOf(`${a.code}|hens`)() < 0.5 && r() < 0.6) kinds.push(['Spent hens', 1200 + Math.round(r() * 2600), 1.35 + r() * 0.4]);
      kinds.forEach(([sp, head, mass]) => {
        const o = add(sp); o.head += head; o.doa += Math.round(head * (0.0012 + r() * 0.0025)); o.massW += head * mass;
        const condemned = Math.round(head * (0.0018 + r() * 0.0032));
        const names = Object.keys(S9_WEIGHTS); const tot = names.reduce((t, k) => t + S9_WEIGHTS[k], 0);
        let left = condemned;
        names.forEach((c, i) => {
          const n = i === names.length - 1 ? left : Math.min(left, Math.round(condemned * (S9_WEIGHTS[c] / tot) * (0.6 + r() * 0.8)));
          left -= n;
          if (n > 0) { const x = (o.conds[c] = o.conds[c] || { n: 0, kg: 0 }); x.n += n; x.kg += n * mass * (0.18 + r() * 0.2); }
        });
      });
    });
    if (any) days += 1;
  }
  const species = ['Broilers', 'Spent hens'].filter((sp) => agg[sp]);
  if (!species.length) return null;
  const split = species.map((sp) => { const o = agg[sp]; const carcass = Object.values(o.conds).reduce((t, x) => t + x.n, 0);
    const kg = Object.values(o.conds).reduce((t, x) => t + x.kg, 0);
    return { species: sp, head: o.head, doa: o.doa, carcass, offal: 0, kg: Math.round(kg * 100) / 100 }; });
  const blocks = species.map((sp) => { const o = agg[sp];
    return { species: sp, head: o.head, doa: o.doa, avg_mass: Math.round((o.massW / o.head) * 100) / 100,
      conds: Object.entries(o.conds).map(([condition, x]) => ({ condition, n: x.n, kg: Math.round(x.kg * 100) / 100 })) }; });
  return { split, blocks, slaughter_days: days };
}

function S8Block({ b, d, showAll }) {
  const id = b.species.replace(/[^A-Za-z]/g, '');
  const have = Object.fromEntries(b.conds.map((c) => [c.condition, c]));
  const conds = showAll ? d.conditions : d.conditions.filter((c) => have[c]).concat(b.conds.map((c) => c.condition).filter((c) => !d.conditions.includes(c)));
  const tot = { aff: 0, whole: 0, off: {} };
  const rows = conds.map((c) => {
    const x = have[c] || { whole: 0, off: {} };
    const aff = x.whole;
    tot.aff += aff; tot.whole += x.whole; d.offal_items.forEach((i) => { tot.off[i] = (tot.off[i] || 0) + (x.off[i] || 0); });
    return (
      <tr key={c}><td>{c}</td><td className="n">{aff ? fmt(aff) : ''}</td><td className="n">{x.whole ? fmt(x.whole) : ''}</td><td className="n">-</td><td className="n">-</td>
        {d.offal_items.map((i) => <td key={i} className="n">{x.off[i] ? fmt(x.off[i]) : ''}</td>)}</tr>
    );
  });
  return (
    <div className="spblock" data-testid={`s8-sp-${id}`}><h4>{b.species}</h4>
      <div className="lbl2">Totals: {b.species}</div>
      <div className="scroll"><table data-split className="compact"><tbody><tr><th>Species</th><th className="n">Total slaughtered</th><th className="n">Total partial condemns (kg)</th><th className="n">Dead on arrival</th><th className="n">Dead in pens</th></tr>
        <tr data-sp={b.species}><td>{b.species}</td><td className="n" data-testid={`s8-head-${id}`}>{fmt(b.head)}</td><td className="n">{NR}</td><td className="n">{fmt(b.doa)}</td><td className="n">{fmt(b.dip)}</td></tr></tbody></table></div>
      <div className="lbl2">Lairage report: {b.species}</div>
      <div className="scroll"><table data-split className="compact"><tbody><tr><th>Species</th><th className="n">Dead on arrival</th><th className="n">Dead in pen</th><th className="n">Down on arrival</th><th className="n">Down in pen</th><th className="n">Destroyed</th><th className="n">Born in pen</th></tr>
        <tr data-sp={b.species}><td>{b.species}</td><td className="n">{fmt(b.doa)}</td><td className="n">{fmt(b.dip)}</td><td className="n">{NR}</td><td className="n">{NR}</td><td className="n">{NR}</td><td className="n">{NR}</td></tr></tbody></table></div>
      <div className="lbl2">Condemnations by condition: {b.species} (carcasses and offal kept in separate columns)</div>
      <div className="scroll"><table className="compact" data-sp-table={b.species}><tbody>
        <tr><th>Condition</th><th className="n">Animals affected</th><th className="n">Carcass: whole (No)</th><th className="n">Carcass: partial (kg)</th><th className="n">Conditionally passed</th>{d.offal_items.map((i) => <th key={i} className="n">{i}</th>)}</tr>
        {rows.length ? rows : <tr><td colSpan={16}>No condemnations.</td></tr>}
        <tr className="tot"><td>Total {b.species}</td><td className="n">{fmt(tot.aff)}</td><td className="n" data-testid={`s8-whole-${id}`}>{fmt(tot.whole)}</td><td className="n">-</td><td className="n">-</td>{d.offal_items.map((i) => <td key={i} className="n">{fmt(tot.off[i] || 0)}</td>)}</tr>
      </tbody></table></div></div>
  );
}

function S9Block({ b }) {
  const id = b.species.replace(/[^A-Za-z]/g, '');
  const have = Object.fromEntries(b.conds.map((c) => [c.condition, c]));
  let tn = 0; let tk = 0; let anyKg = false;
  const rows = [];
  POULTRY_GROUPS.forEach((g) => g.items.forEach((it) => { const x = have[it]; if (!x) return; tn += x.n; if (x.kg !== null && x.kg !== undefined) { tk += x.kg; anyKg = true; } rows.push(<tr key={it}><td>{g.g}</td><td>{it}</td><td className="n">{x.n ? fmt(x.n) : ''}</td><td className="n">{x.kg === null ? NR : fmt(x.kg, 2)}</td></tr>); }));
  return (
    <div className="spblock" data-testid={`s9-sp-${id}`}><h4>{b.species}</h4>
      <div className="lbl2">Totals: {b.species}</div>
      <div className="scroll"><table data-split className="compact"><tbody><tr><th>Poultry type</th><th className="n">Total slaughtered</th><th className="n">Dead on arrival</th><th className="n">Average mass (kg)</th></tr>
        <tr data-sp={b.species}><td>{b.species}</td><td className="n" data-testid={`s9-head-${id}`}>{fmt(b.head)}</td><td className="n">{fmt(b.doa)}</td><td className="n">{b.avg_mass === null ? NR : fmt(b.avg_mass, 2)}</td></tr></tbody></table></div>
      <div className="lbl2">Condemns by condition: {b.species} (carcasses as a number, portions in kg)</div>
      <div className="scroll"><table className="compact" data-sp-table={b.species}><tbody><tr><th>Group</th><th>Condition</th><th className="n">Carcasses (No)</th><th className="n">Portions (kg)</th></tr>
        {rows.length ? rows : <tr><td colSpan={4}>No condemns.</td></tr>}
        <tr className="tot"><td colSpan={2}>Total {b.species}</td><td className="n">{fmt(tn)}</td><td className="n">{anyKg ? fmt(tk, 2) : NR}</td></tr></tbody></table></div></div>
  );
}

export default function SchedPage({ view, params, setNote }) {
  const root = useRef(null);
  const [mode, setMode] = useState(params.mode === 's9' ? 's9' : 's8');
  const [prov, setProv] = useState(params.prov || '');
  const [code, setCode] = useState(params.code || '');
  const [month, setMonth] = useState(params.month || '');
  const [showAll, setShowAll] = useState(false);
  const [dRaw, setD] = useState(null);
  const [err, setErr] = useState('');

  // the frame keeps every section mounted: "Open Schedule 8 for this abattoir" (go('sched', { mode, code, month })) arrives as new params
  useEffect(() => { if (params.mode !== undefined) setMode(params.mode === 's9' ? 's9' : 's8'); }, [params.mode]);
  useEffect(() => { if (params.prov !== undefined) setProv(params.prov || ''); }, [params.prov]);
  useEffect(() => { if (params.code !== undefined) setCode(params.code || ''); }, [params.code]);
  useEffect(() => { if (params.month !== undefined) setMonth(params.month || ''); }, [params.month]);

  const load = useCallback(async () => {
    const r = await api('office/views/schedules?' + qs({ mode, province: prov, abattoir: code, month }));
    if (r.status === 200) { setD(r.data); setErr(''); } else setErr(r.status === 403 ? 'Not available for this role.' : (r.data.detail || 'The schedules could not be loaded.'));
  }, [mode, prov, code, month]);
  useEffect(() => { load(); }, [load]);
  useDeclutter(root);

  if (err) return <div ref={root}><h2>Schedule 8 and 9</h2><div className="alert" data-testid="sched-error">{err}</div></div>;
  let d = dRaw;
  if (!d) return <div ref={root}><h2>Schedule 8 and 9</h2><p className="muted">Loading...</p></div>;
  const isS8Raw = d.mode !== 's9';
  const demo = !isS8Raw && !d.definition && d.group.length && !d.split.length ? demoS9(d) : null;
  if (demo) d = { ...d, split: demo.split, blocks: demo.blocks, slaughter_days: demo.slaughter_days };   // eslint-disable-line no-param-reassign
  const isS8 = isS8Raw;
  const title = isS8 ? 'Schedule 8 · Red meat' : 'Schedule 9 · Poultry';
  const kind = isS8 ? 'red meat' : 'poultry';
  const named = d.conditions.filter((c) => c !== 'Other').length;
  function exportCsv() {
    const out = [[title, d.abattoir_name || `all ${kind} abattoirs in this view`, d.month_name], [],
      ['Species', 'Slaughtered (head)', 'Dead on arrival', 'Carcasses condemned', isS8 ? 'Offal condemned (No)' : 'Portions condemned (kg)']];
    d.split.forEach((r) => out.push([r.species, r.head, r.doa, r.carcass, isS8 ? r.offal : (r.kg === null ? NR : r.kg)]));
    d.blocks.forEach((b) => {
      out.push([], [`Condemnations by condition: ${b.species}`]);
      if (isS8) {
        out.push(['Condition', 'Carcass: whole (No)', ...d.offal_items]);
        b.conds.forEach((c) => out.push([c.condition, c.whole, ...d.offal_items.map((i) => c.off[i] || 0)]));
      } else {
        out.push(['Condition', 'Carcasses (No)']);
        b.conds.forEach((c) => out.push([c.condition, c.n]));
      }
    });
    const name = `${isS8 ? 'Schedule 8' : 'Schedule 9'}, ${d.abattoir_name || 'all abattoirs in view'}, ${d.month}`;
    downloadCsv(`${name}.csv`, out);
    setNote(`Saved: ${name} (CSV).`);
  }
  return (
    <div ref={root} data-testid="page-sched">
      <h2>Schedule 8 and 9</h2><p className="sub">The Department&apos;s monthly slaughter statistics. The inspector records every day on the phone; the month is the sum of the days, so nothing is typed again. Schedule 8 and Schedule 9 are separate forms and are never added together.</p>
      <div className="subtabs" role="tablist" data-testid="sched-modes">
        <button role="tab" data-sched-mode="s8" data-testid="sched-s8" className={isS8 ? 'on' : ''} onClick={() => { setMode('s8'); setCode(''); }}>Schedule 8 · Red meat<small>All species other than poultry: cattle, calves, sheep, goats, pigs, horses, game, ostrich, crocodile</small></button>
        <button role="tab" data-sched-mode="s9" data-testid="sched-s9" className={!isS8 ? 'on' : ''} onClick={() => { setMode('s9'); setCode(''); }}>Schedule 9 · Poultry<small>Poultry types, by the Schedule 9 condition groups</small></button>
      </div>
      <div className="toolbar"><ProvFilter provinces={d.provinces} value={prov} onChange={(v) => { setProv(v); setCode(''); }} view={view} />
        <label htmlFor="schedAb">Abattoir</label>
        <select id="schedAb" data-testid="sched-ab" value={d.abattoir} onChange={(e) => setCode(e.target.value)}>
          <option value="">All {kind} abattoirs in this view ({d.group.length})</option>
          {d.group.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}</select>
        <label htmlFor="schedMonth">Month</label>
        <select id="schedMonth" data-testid="sched-month" value={d.month} onChange={(e) => setMonth(e.target.value)}>
          {d.months.map((mo) => <option key={mo.value} value={mo.value}>{mo.label}</option>)}</select>
        {isS8 ? <label><input type="checkbox" id="s8All" data-testid="s8-all" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> Show all {named} conditions on the form</label> : null}
        <button className="btn" data-testid="sched-export" onClick={exportCsv}>Export {isS8 ? 'Schedule 8' : 'Schedule 9'} (CSV)</button></div>
      <div className="card" data-testid={`sched-${isS8 ? 's8' : 's9'}-view`}>
        <div className="row"><h3>{title}: {d.abattoir ? d.abattoir_name : `all ${kind} abattoirs in this view`}, {d.month_name}</h3>
          <span className="pill brand">{d.month_current ? 'Month so far' : 'Month total'} = sum of {d.slaughter_days} slaughter day(s)</span></div>
        {!isS8 && !d.definition && !demo ? <div className="note" data-testid="s9-no-definition">Schedule 9 (poultry) figures are not available yet. Poultry slaughter will be recorded in the IMI Inspector app in a later update.</div> : null}
        {demo ? <div className="small" data-testid="s9-demo"><span className="pill">Demo figures</span> Made-up poultry figures for the demonstration. Poultry slaughter will be recorded in the IMI Inspector app in a later update.</div> : null}
        {!d.group.length ? <div className="note">No {kind} abattoir in this view.</div> : !d.split.length ? <div className="note">No slaughter recorded in this period.</div> : (
          <>
            <div className="lbl2">Per {isS8 ? 'species' : 'poultry type'}: each one on its own row; nothing is added across {isS8 ? 'species' : 'types'}</div>
            <SplitTable rows={d.split} testid={isS8 ? 's8-split' : 's9-split'} />
            {d.blocks.map((b) => (isS8 ? <S8Block key={b.species} b={b} d={d} showAll={showAll} /> : <S9Block key={b.species} b={b} />))}
          </>
        )}
        <div className="small" style={{ marginTop: 12 }}>{isS8
          ? `Layout follows the Department's Schedule 8 (DAFF national form, revised Oct 2014; lairage and offal columns as on the Gauteng form): one form per species; ${named} named conditions plus "Other"; ${d.offal_items.length} offal organs. "Animals affected" here = whole carcasses condemned: partial condemnations (kg) and conditionally passed carcasses are not recorded on the phone yet ('-'). ${DOA_NOTE} Down on arrival, down in pen, destroyed and born in pen are not on the phone yet.`
          : "Layout follows the Department's Schedule 9 (DAFF Gauteng poultry form): total slaughtered, dead on arrival, average mass; condemns as carcasses (number) and portions (kg), in the groups controlled diseases, general, degenerative and inflammatory / septic; remarks."}</div>
        {d.abattoir ? <HistPanel lines={d.history} kind="sched" /> : <div className="small" data-testid="sched-hist-hint">Choose one abattoir to see the history of its monthly form.</div>}
      </div>
    </div>
  );
}

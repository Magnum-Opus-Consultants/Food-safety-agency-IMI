'use client';
// Office website tab "Daily records": Louis's design (renderDaily, startInspectionCard, dailyHist in IMI website mock-up - DEMO COPY for
// Department, 6 Nov 2026), on the real server. Contract: ../OFFICE-BUILD-CONTRACT.md
// Every number comes from GET office/views/daily (officeviews: one abattoir's day records for a month, read from the ledger: Production
// head counts and condemnations per line and species, ante-mortem dead on arrival, the line's checks, the close with the finger
// signature, and each record's history). Scoped to the signed-in person. Species are never added together (Louis, 3 Nov 2026).
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';
import { DOA_NOTE, HistPanel, ProvFilter, SplitTable, downloadCsv, fmt, qs, useDeclutter } from './morning';

function StartCard({ data, view, setNote }) {
  const [pv, setPv] = useState('');
  const [ab, setAb] = useState('');
  const list = (data.all_abattoirs || []).filter((a) => pv && a.province === pv);
  function start() {
    const a = list.find((x) => x.code === ab);
    setNote(a ? `Start: ${a.name}. The daily inspection itself runs on the inspector's phone (or the inspector page in this browser); nothing is started from here.`
      : 'Choose a province and an abattoir first.');
  }
  return (
    <div className="card" data-testid="start-card"><h3>Start an inspection</h3><div className="toolbar" style={{ margin: 0 }}>
      <label htmlFor="startProv">Province</label>
      <select id="startProv" data-testid="start-prov" value={pv} onChange={(e) => { setPv(e.target.value); setAb(''); }}>
        <option value="">Choose a province</option>
        {data.provinces.map((p) => <option key={p.name} value={p.name} disabled={!p.in_view}>{p.name}{p.in_view ? '' : ' (not in your view)'}</option>)}
      </select>
      <label htmlFor="startAb">Abattoir</label>
      <select id="startAb" data-testid="start-ab" value={ab} onChange={(e) => setAb(e.target.value)}>
        <option value="">{pv ? `Choose (${list.length} FSA clients)` : 'Choose a province first'}</option>
        {list.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
      </select>
      <button className="btn" data-start disabled={view.readOnly} data-testid="start-btn" onClick={start}>Start</button></div>
      <div className="small">The daily inspection itself is done on the inspector&apos;s phone. Nothing is saved or sent from here.</div></div>
  );
}

export default function DailyPage({ view, go, params, setNote }) {
  const root = useRef(null);
  const [prov, setProv] = useState(params.prov || '');
  const [code, setCode] = useState(params.code || '');
  const [month, setMonth] = useState(params.month || '');
  const [open, setOpen] = useState(null);
  const [d, setD] = useState(null);
  const [err, setErr] = useState('');

  // the frame keeps every section mounted: a link from another section (go('daily', { code, month })) arrives as new params
  useEffect(() => { if (params.prov !== undefined) setProv(params.prov || ''); }, [params.prov]);
  useEffect(() => { if (params.code !== undefined) { setCode(params.code || ''); setOpen(null); } }, [params.code]);
  useEffect(() => { if (params.month !== undefined) setMonth(params.month || ''); }, [params.month]);

  const load = useCallback(async () => {
    const r = await api('office/views/daily?' + qs({ province: prov, abattoir: code, month }));
    if (r.status === 200) { setD(r.data); setErr(''); } else setErr(r.status === 403 ? 'Not available for this role.' : (r.data.detail || 'The daily records could not be loaded.'));
  }, [prov, code, month]);
  useEffect(() => { load(); }, [load]);
  useDeclutter(root);

  if (err) return <div ref={root}><h2>Daily records</h2><div className="alert" data-testid="daily-error">{err}</div></div>;
  if (!d) return <div ref={root}><h2>Daily records</h2><p className="muted">Loading...</p></div>;
  const toolbarProv = <ProvFilter provinces={d.provinces} value={prov} onChange={(v) => { setProv(v); setCode(''); setOpen(null); }} view={view} />;
  if (!d.abattoir) {
    return (
      <div ref={root} data-testid="page-daily"><h2>Daily records</h2><StartCard data={d} view={view} setNote={setNote} />
        <div className="toolbar">{toolbarProv}</div><div className="note">No FSA client abattoir in this view.</div></div>
    );
  }
  const a = d.abattoir;
  const isP = a.schedule === '9';
  const rows = [];
  const signCell = (rec) => (rec.signed ? <>{rec.signed.by}<div className="small">signed {rec.signed.at}</div></> : <span className="pill amber">Not signed yet</span>);
  d.rows.forEach((rec) => {
    if (rec.lines.length) { rec.lines.forEach((ln) => ln.species.forEach((s, si) => speciesRow(rec, ln, s, si))); return; }
    const k = `${rec.date}|${rec.shift}|none`;      // a day record with no slaughter counted on the phone (yet): shown, never as 0
    rows.push(
      <tr key={k} className="click firstsp" data-day={k} data-testid={`day-${k}`} onClick={() => setOpen(open === k ? null : k)}>
        <td style={{ whiteSpace: 'nowrap' }}>{`${rec.day} ${rec.date_short}`}</td><td></td><td><span className="small">no slaughter recorded</span></td>
        <td className="n"></td><td className="n"></td><td className="n"></td><td className="n"></td><td className="n"></td><td>{signCell(rec)}</td></tr>,
    );
    if (open === k) rows.push(<tr key={k + '|detail'} data-detail><td colSpan={9} style={{ background: 'var(--chip)' }}><HistPanel lines={rec.history} kind="daily" /></td></tr>);
  });
  function speciesRow(rec, ln, s, si) {
    const k = `${rec.date}|${rec.shift}|${ln.line_no}|${s.species}`;
    const first = si === 0;
    const [done, total] = ln.checks;
    rows.push(
      <tr key={k} className={`click${first ? ' firstsp' : ''}`} data-day={k} data-sp={s.species} data-testid={`day-${k}`} onClick={() => setOpen(open === k ? null : k)}>
        <td style={{ whiteSpace: 'nowrap' }}>{first ? `${rec.day} ${rec.date_short}` : ''}</td><td>{first ? ln.line : ''}</td><td><b>{s.species}</b></td>
        <td className="n">{fmt(s.head)}</td><td className="n">{fmt(s.carcass)}</td>
        <td className="n">{isP ? (s.kg === null ? 'not recorded' : `${fmt(s.kg, 2)} kg`) : fmt(s.offal)}</td><td className="n">{s.doa === null ? '' : fmt(s.doa)}</td>
        <td className="n">{!first ? '' : <span className={`pill ${done === total ? 'green' : 'amber'}`}>{done} / {total}</span>}</td>
        <td>{!first ? '' : signCell(rec)}</td></tr>,
    );
    if (open === k) {
      rows.push(
        <tr key={k + '|detail'} data-detail data-sp={s.species}><td colSpan={9} style={{ background: 'var(--chip)' }}><div className="grid g2">
          <div><b>Carcass condemnations: {s.species}</b>{s.carcass_rows.length
            ? <table><tbody>{s.carcass_rows.map((c) => <tr key={c.condition}><td>{c.condition}</td><td className="n">{fmt(c.number)}</td></tr>)}</tbody></table>
            : <div className="small">None</div>}</div>
          <div><b>{isP ? 'Portions condemned (kg)' : 'Offal condemnations'}: {s.species}</b>{s.offal_rows.length
            ? <table><tbody>{s.offal_rows.map((c) => <tr key={c.item + c.condition}><td>{c.item}</td><td>{c.condition}</td><td className="n">{fmt(c.number)}</td></tr>)}</tbody></table>
            : <div className="small">None</div>}</div></div>
          <div className="small">Conditions come from the one shared Schedule 8 list (the same list the phone uses for carcasses and offal).</div>
          <HistPanel lines={rec.history} kind="daily" /></td></tr>,
      );
    }
  }
  function exportCsv() {
    const out = [['Abattoir', 'Province', 'Day', 'Shift', 'Line', 'Species', 'Slaughtered (head)', 'Carcasses condemned', isP ? 'Portions condemned (kg)' : 'Offal condemned', 'Dead on arrival', 'Checks done (line)', 'Signed by', 'Signed at']];
    d.rows.forEach((rec) => rec.lines.forEach((ln) => ln.species.forEach((s) => out.push([a.name, a.province, rec.date, rec.shift, ln.line, s.species, s.head, s.carcass,
      isP ? s.kg : s.offal, s.doa === null ? '' : s.doa, `${ln.checks[0]} / ${ln.checks[1]}`, rec.signed ? rec.signed.by : 'Not signed yet', rec.signed ? rec.signed.at : '']))));
    downloadCsv(`Daily records, ${a.name}, ${d.month}.csv`, out);
    setNote(`Saved: Daily records, ${a.name}, ${d.month} (CSV).`);
  }
  return (
    <div ref={root} data-testid="page-daily">
      <h2>Daily records</h2><StartCard data={d} view={view} setNote={setNote} />
      <p className="sub">One record per abattoir, per line, per day, sent from the inspector&apos;s phone, with every species on its own row (species are never added together). Click a row to see that species&apos; conditions.</p>
      <div className="toolbar">{toolbarProv}
        <label htmlFor="dailyAb">Abattoir</label>
        <select id="dailyAb" data-testid="daily-ab" value={a.code} onChange={(e) => { setCode(e.target.value); setOpen(null); }}>
          {d.abattoirs.map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}</select>
        <label htmlFor="dailyMonth">Month</label>
        <select id="dailyMonth" data-testid="daily-month" value={d.month} onChange={(e) => { setMonth(e.target.value); setOpen(null); }}>
          {d.months.map((mo) => <option key={mo.value} value={mo.value}>{mo.label}</option>)}</select>
        <button className="btn" data-testid="daily-export" onClick={exportCsv}>Export (CSV)</button></div>
      <div className="card scroll" style={{ padding: 0 }}><table className="compact" data-split data-testid="daily-table"><tbody>
        <tr><th>Day</th><th>Line</th><th>Species</th><th className="n">Slaughtered (head)</th><th className="n">Carcasses condemned</th><th className="n">{isP ? 'Portions condemned' : 'Offal condemned'}</th><th className="n">Dead on arrival</th><th className="n">Checks done (line)</th><th>Signature (line)</th></tr>
        {rows.length ? rows : <tr data-empty><td colSpan={9}>No slaughter day recorded in this period.</td></tr>}
      </tbody></table></div>
      {d.missing_day ? <div className="warnbox" data-testid="daily-missing-day">No record for {d.missing_day} (expected).</div> : null}
      <div className="card" data-testid="daily-summary"><div className="row"><h3>{d.month_current ? 'Month so far' : 'Month total'} per species: {a.name}</h3>
        <button className="btn ghost small" data-testid="daily-to-sched" onClick={() => go('sched', { mode: isP ? 's9' : 's8', code: a.code, month: d.month })}>Open Schedule {isP ? 9 : 8} for this abattoir</button></div>
        <p className="small">The sum of {d.slaughter_days} slaughter day(s) above, per species. The full Department layout is on the Schedule 8 and 9 tab.</p>
        <SplitTable rows={d.summary} testid="daily-sched" />
        {d.summary.length ? <div className="small">{DOA_NOTE} Checks done (line): the tier&apos;s scheduled checks (Medium and High) or the post-mortem question (Low). The signature is the day&apos;s close on the phone.</div> : null}</div>
    </div>
  );
}

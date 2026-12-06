'use client';
// Office website tab "National morning view": Louis's design (renderMorning, morningData, nationalPanel, staffCard in IMI website
// mock-up - DEMO COPY for Department, 6 Nov 2026), on the real server. Contract: ../OFFICE-BUILD-CONTRACT.md
// Every number comes from GET office/views/morning (officeviews: the ledger's day records, Production rows, ante-mortem lots, closes and
// non-compliances, scoped to the signed-in person). Staffing, evaluations and HAS come from the other tabs' summary routes
// (office/designations/staffing, office/evaluations/summary, office/has/latest): each part shows when its route answers and says
// "not available yet" while it does not. Species are never added together; Schedule 8 and 9 are never added together (Louis, 5 Nov 2026).
// The design's demo "Time now" box is replaced by the real clock and a Day box (the design's fixed report day).
// This file also exports the helpers the Daily records and Schedule 8 and 9 tabs share (fmt, ProvFilter, SplitTable, HistPanel, ...).
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';

// ---------------- shared helpers (the design's own) ----------------
export function fmt(n, d) {
  if (n === null || n === undefined || n === '') return '';
  return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }).replace(/[  ]/g, ' ');
}
export const S9_SPECIES = ['Broilers', 'Spent hens'];
export const isPoultrySp = (sp) => S9_SPECIES.includes(sp);
const WEEKDAY = { Sun: 'Sunday', Mon: 'Monday', Tue: 'Tuesday', Wed: 'Wednesday', Thu: 'Thursday', Fri: 'Friday', Sat: 'Saturday' };
export const HIST_SERVER = "FSA's server writes each line when the action happens; no user can change or delete it. Kept 5 years with the record.";

// The design's declutter (Louis, 7 Nov 2026: "the pages are too busy"): long explanatory notes are taken off the page (they are listed
// on the Compliance tab). Same rule as the design's isDescriptionNode, run on this page after every render.
function isDescriptionNode(el) {
  if (!el.matches('.sub, .small, .note, .alert')) return false;
  if (el.closest('td, th, label, button, summary, select, .pill, [data-keep]')) return false;
  if (el.querySelector('input, select, button, textarea, a, [data-testid]')) return false;
  const id = el.getAttribute('data-testid'); if (id && id !== 'popia-note') return false;
  const len = (el.textContent || '').trim().length;
  return el.matches('.sub') ? len >= 50 : len >= 100;
}
export function useDeclutter(ref) {
  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return;
    root.querySelectorAll('.sub, .small, .note, .alert').forEach((el) => el.classList.toggle('moved', isDescriptionNode(el)));
  });
}

// The design's provFilter: all provinces always listed; the ones outside this role's view are shown but cannot be chosen.
export function ProvFilter({ provinces, value, onChange, view }) {
  const pv = (provinces || []).filter((p) => p.in_view).map((p) => p.name);
  const one = pv.length === 1;
  const allLabel = view && view.key === 'dept' ? 'All 9 provinces' : 'All' + (view && view.provinces ? ' in my region' : '');
  return (
    <>
      <label htmlFor="provSel">Province</label>
      <select id="provSel" data-testid="prov-filter" value={one ? pv[0] : (value || '')} onChange={(e) => onChange(one ? '' : e.target.value)}>
        {one ? null : <option value="">{allLabel}</option>}
        {(provinces || []).map((p) => (p.in_view
          ? <option key={p.name} value={p.name}>{p.name}</option>
          : <option key={p.name} value={`__out__${p.name}`} disabled>{p.name} (not in your view)</option>))}
      </select>
    </>
  );
}

// The design's splitTable: one row per species; nothing is added across species, so there is no grand total (Louis, 5 Nov 2026).
export function SplitTable({ rows, testid }) {
  if (!rows || !rows.length) return <div className="note">No slaughter recorded.</div>;
  const anyKg = rows.some((r) => isPoultrySp(r.species)); const anyNo = rows.some((r) => !isPoultrySp(r.species));
  return (
    <div className="scroll"><table className="split" data-split data-testid={testid}><tbody>
      <tr><th>Species</th><th className="n">Slaughtered (head)</th><th className="n">Dead on arrival</th><th className="n">Carcasses condemned</th>
        {anyNo ? <th className="n">Offal condemned (No)</th> : null}{anyKg ? <th className="n">Portions condemned (kg)</th> : null}</tr>
      {rows.map((o) => (
        <tr key={o.species} data-sp={o.species}><td>{o.species}</td><td className="n">{fmt(o.head)}</td><td className="n">{fmt(o.doa)}</td><td className="n">{fmt(o.carcass)}</td>
          {anyNo ? <td className="n">{isPoultrySp(o.species) ? '-' : fmt(o.offal)}</td> : null}
          {anyKg ? <td className="n">{isPoultrySp(o.species) ? (o.kg === null || o.kg === undefined ? 'not recorded' : fmt(o.kg, 2)) : '-'}</td> : null}</tr>
      ))}
    </tbody></table></div>
  );
}
export const DOA_NOTE = 'Dead on arrival comes from the ante-mortem lots on the phone, where cattle and calves are one species (Bovine): it is shown on the Cattle line.';

// The design's histPanel: the history of one record, who did what, when (written by the server; nobody can change it).
export function HistPanel({ lines, kind }) {
  return (
    <div className="histpanel" data-testid="hist-panel" data-hist-kind={kind}><h4>History of this record: who did what, when</h4>
      <ul className="hist">{(lines && lines.length ? lines : [{ at: '-', who: '', what: 'Nothing recorded yet.' }]).map((h, i) => (
        <li key={i} data-testid="hist-line"><b>{h.who ? `${h.at} · ${h.who}` : h.at}</b>{h.what}</li>))}</ul>
      <div className="small" data-testid="hist-server">{HIST_SERVER}</div></div>
  );
}

// A table as a CSV file the browser saves (the design's "Export" buttons, made real).
export function downloadCsv(filename, rows) {
  const cell = (v) => { const s = v === null || v === undefined ? '' : String(v); return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const text = rows.map((r) => r.map(cell).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob(['﻿' + text], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a'); a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function qs(params) {
  return new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')).toString();
}

// One of the other tabs' summary routes: { state: 'loading' | 'ok' | 'missing' | 'hidden', data }. 404 = not built yet; 403 = not for this role.
export function useSummary(path, enabled = true) {
  const [s, setS] = useState({ state: enabled ? 'loading' : 'hidden', data: null });
  useEffect(() => {
    if (!enabled) { setS({ state: 'hidden', data: null }); return undefined; }
    let alive = true;
    api(path).then((r) => {
      if (!alive) return;
      if (r.status === 200) setS({ state: 'ok', data: r.data });
      else if (r.status === 403) setS({ state: 'hidden', data: null });
      else setS({ state: 'missing', data: null });
    }).catch(() => { if (alive) setS({ state: 'missing', data: null }); });
    return () => { alive = false; };
  }, [path, enabled]);
  return s;
}

// ---------------- the morning view ----------------
function staffShortText(a) {   // the design's staffing().text, from the designations tab's required and designated numbers
  const r = a.required || {}; const d = a.designated || {};
  const n = (o, k) => Number(o[k] || 0);
  const miShort = Math.max(0, n(r, 'MI') - n(d, 'MI'));
  const allShort = Math.max(0, (n(r, 'MI') + n(r, 'ME') + n(r, 'PME')) - (n(d, 'MI') + n(d, 'ME') + n(d, 'PME')));
  const exWord = n(r, 'PME') ? 'PME Level II' : 'examiner';
  if (miShort > 0) return `Short ${miShort} inspector${miShort > 1 ? 's' : ''}` + (allShort > miShort ? `, ${allShort - miShort} ${exWord}` : '');
  if (allShort > 0) return `Short ${allShort} ${exWord}${allShort > 1 ? 's' : ''}`;
  if (n(r, 'CL') > n(d, 'CL')) return 'Dedicated classifier needed';
  return a.gap ? `Short ${a.gap}` : 'Meets';
}

function staffPill(t) {
  if (t.st === 'done') return <span className="pill green">Completed {t.time}</span>;
  if (t.st === 'no') return <span className="pill red">Missed</span>;
  if (t.st === 'pending') return <span className="pill amber">Not received yet</span>;
  if (t.st === 'leave') return <span className="pill grey">On leave</span>;
  if (t.st === 'nologin') return <span className="pill grey" title="Listed without a sign-in: cannot send the daily record from a phone">No sign-in</span>;
  return <span className="pill grey">No slaughter</span>;
}

function StaffCard({ m, s, go, onAct }) {
  const before = s.before_deadline;
  return (
    <div className="card" data-testid="staff-card" style={{ marginTop: 16 }}><h3>Inspection staff: who completed the daily record</h3>
      <p className="sub" style={{ margin: '0 0 6px' }}>For {m.date_text}. The record is due by 10:00 the next morning. Most staff use their phone: a record is captured on the phone and reaches FSA when the phone finds signal, so this list updates by itself as records arrive. After 10:00 anything still missing is a missed day: the regional manager evaluates each name and records the action. Two missed working days in a row go to head office.</p>
      <div className="small" data-testid="staff-updated" style={{ marginBottom: 8 }}><b>Last updated {s.updated}</b> · refreshes by itself every minute · {s.arrived.length} record(s) reached FSA the next day, after the phone found signal</div>
      <div style={{ marginBottom: 10 }} data-testid="staff-counts"><span className="pill brand">{s.expected} expected</span> <span className="pill green">{s.done} completed</span>{' '}
        {before ? <span className="pill amber">{s.pending} not received yet</span> : <span className={`pill ${s.missed ? 'red' : 'green'}`}>{s.missed} missed</span>}{' '}
        <span className={`pill ${(before ? s.will_escalate : s.escalate) ? 'red' : 'grey'}`} data-testid="staff-escalate">{before ? `${s.will_escalate} will go to head office at 10:00 if still not received` : `${s.escalate} to escalate to head office`}</span>{' '}
        <span className="pill grey">{s.off} not expected (no slaughter or on leave{s.no_login ? `; ${s.no_login} with no sign-in` : ''})</span></div>
      {s.open.length ? (
        <>
          <div className="scroll"><table data-testid="staff-missed"><tbody><tr><th>Name</th><th>Role</th><th>Abattoir</th><th>Province</th><th>Today</th><th className="n">Missed in a row</th><th className="n">Missed in the last 5 working days</th><th>Last completed</th><th>Regional manager&apos;s action</th></tr>
            {s.open.map((x) => (
              <tr key={x.person_id + x.abattoir_code} data-staff={x.person_id} data-st={x.today.st}><td><b>{x.name}</b></td><td>{x.role_name}</td>
                <td><button className="btn ghost small" onClick={() => go('abattoirs', { code: x.abattoir_code })}>{x.abattoir_name}</button></td><td>{x.province}</td>
                <td>{staffPill(x.today)}{x.will_escalate ? <div className="small">Becomes a missed day at 10:00 and goes to head office</div> : null}</td>
                <td className="n"><span className={`pill ${x.streak >= 2 ? 'red' : x.streak ? 'amber' : 'grey'}`} data-streak={x.streak}>{x.streak}{x.streak >= 2 ? ' · escalate to head office' : ''}</span></td>
                <td className="n"><span className="pill grey">{x.missed5} of 5</span></td><td>{x.last_done || 'none in the last 25 working days'}</td>
                <td>{x.today.st !== 'no' ? <span className="small">wait until 10:00</span> : s.can_act
                  ? <><select aria-label="Action taken" data-testid="staff-act" value={x.action ? x.action.action : s.actions[0]} onChange={(e) => onAct(x, e.target.value)}>
                      {s.actions.map((o) => <option key={o}>{o}</option>)}</select>
                    {x.action ? <div className="small" data-testid="staff-act-by">{x.action.by}, {x.action.at.slice(0, 16).replace('T', ' ')}</div> : null}</>
                  : <span className="small">{x.action ? `${x.action.action} (${x.action.by})` : 'Not yet contacted'}</span>}</td></tr>
            ))}</tbody></table></div>
          <div className="small">Possible reasons: no slaughter, leave not yet recorded, no signal (the phone sends when back online), or not done. The action is saved with the date and who recorded it, and appears in the next morning report until closed.</div>
        </>
      ) : <div className="ok">Every expected inspector and examiner completed the daily record.</div>}
      {s.arrived.length ? (
        <details style={{ marginTop: 10 }} data-testid="staff-arrived"><summary>Records that reached FSA the next day ({s.arrived.length})</summary>
          <div className="small" style={{ marginTop: 6 }}>{s.arrived.map((x, i) => <span key={i}>{i ? <br /> : null}{x.name} ({x.abattoir_name}): captured on the phone {x.today.time}, reached FSA {x.today.reached_day} {x.today.reached}</span>)}</div></details>
      ) : null}
      <details style={{ marginTop: 10 }}><summary>By province, and everyone expected ({s.expected})</summary>
        <div className="scroll" style={{ marginTop: 8 }}><table data-testid="staff-prov"><tbody><tr><th>Province</th><th className="n">Expected</th><th className="n">Completed</th><th className="n">{before ? 'Not received yet' : 'Missed'}</th></tr>
          {s.by_province.map((p) => <tr key={p.province} data-prov={p.province}><td>{p.province}</td><td className="n">{p.expected}</td><td className="n">{p.done}</td><td className="n">{p.open}</td></tr>)}</tbody></table></div>
        <div className="scroll" style={{ marginTop: 8 }}><table className="compact" data-testid="staff-all"><tbody><tr><th>Name</th><th>Role</th><th>Abattoir</th><th>Province</th><th>{m.date_short}</th><th className="n">Missed in last 5</th></tr>
          {s.all.map((x) => <tr key={x.person_id + x.abattoir_code}><td>{x.name}</td><td>{x.role_name}</td><td>{x.abattoir_name}</td><td>{x.province}</td><td>{staffPill(x.today)}</td><td className="n">{x.missed5}</td></tr>)}</tbody></table></div></details>
    </div>
  );
}

function NationalPanel({ m, pick }) {
  const cell = (row, sched) => {
    const c = row['s' + sched];
    if (!c.abattoirs) return <span className="small">no abattoir on the register</span>;
    return (
      <>
        <div data-nat-abs={sched}><b>{c.abattoirs}</b> abattoir{c.abattoirs === 1 ? '' : 's'}</div><div className="small">{c.reported} of {c.expected} expected reported</div>
        {c.species.length ? c.species.map((o) => <div key={o.species} data-nat-sp={o.species}>{o.species}: {fmt(o.head)} {isPoultrySp(o.species) ? 'birds' : 'head'} · {fmt(o.carcass)} carcasses condemned</div>)
          : <div className="small">no slaughter reported</div>}
      </>
    );
  };
  return (
    <div className="card" data-testid="national-overview"><h3>National overview: all 9 provinces</h3>
      <div className="scroll"><table data-testid="national-table" style={{ minWidth: 900 }}><tbody><tr><th>Province</th><th className="n">Abattoirs on the register</th><th data-testid="nat-head-s8">Schedule 8 · Red meat<div className="small">per species, {m.date_text}</div></th><th data-testid="nat-head-s9">Schedule 9 · Poultry<div className="small">per type, {m.date_text}</div></th></tr>
        {m.national_overview.map((row) => (
          <tr key={row.province} className="click" data-pick-prov={row.province} data-nat-prov={row.province} onClick={() => pick(row.province)}><td><b>{row.province}</b></td>
            <td className="n" data-nat-total-abs>{row.abattoirs}</td><td data-nat-s8>{cell(row, '8')}</td><td data-nat-s9>{cell(row, '9')}</td></tr>
        ))}</tbody></table></div>
      <div className="small">Schedule 8 and Schedule 9 are never added together; sheep, goats and pigs each have their own line; nothing is added across species, so there is no national total. Click a province, or choose it in the Province box, to see its detail.</div></div>
  );
}

export default function MorningPage({ view, go, params, setNote }) {
  const root = useRef(null);
  const [prov, setProv] = useState(params.prov || '');
  const [day, setDay] = useState(params.date || '');
  const [m, setM] = useState(null);
  const [err, setErr] = useState('');
  const showEv = !(view.hide || []).includes('evals');
  const staffing = useSummary('office/designations/staffing');
  const evals = useSummary('office/evaluations/summary', showEv);
  const has = useSummary('office/has/latest');

  // the frame keeps every section mounted: a link from another section (go('morning', { prov, date })) arrives as new params
  useEffect(() => { if (params.prov !== undefined) setProv(params.prov || ''); }, [params.prov]);
  useEffect(() => { if (params.date !== undefined) setDay(params.date || ''); }, [params.date]);

  const load = useCallback(async (auto = false) => {
    const r = await api('office/views/morning?' + qs({ date: day, province: prov }), { auto });
    if (r.status === 200) { setM(r.data); setErr(''); } else if (!auto) setErr(r.status === 403 ? 'Not available for this role.' : (r.data.detail || 'The morning view could not be loaded.'));
  }, [day, prov]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {   // "refreshes by itself every minute": records reach FSA whenever the phone finds signal (only while this section is shown)
    const t = setInterval(() => {
      const shown = root.current && root.current.getClientRects().length > 0;
      if (shown && document.visibilityState === 'visible') load(true);
    }, 60000);
    return () => clearInterval(t);
  }, [load]);
  useDeclutter(root);

  async function onAct(x, action) {
    const r = await api('office/views/staff-action', { method: 'POST', body: { person_id: x.person_id, abattoir: x.abattoir_code, date: m.date, action } });
    setNote(r.status === 201 ? `Action recorded for ${x.name}: ${action}.` : (r.data.detail || 'The action could not be recorded.'));
    load();
  }

  if (err) return <div ref={root}><h2>National morning view</h2><div className="alert" data-testid="morning-error">{err}</div></div>;
  if (!m) return <div ref={root}><h2>National morning view</h2><p className="muted">Loading...</p></div>;

  const isYesterday = m.date === addDays(m.today, -1);
  const sev = (s) => m.ncs.filter((n) => n.level === s).length;
  const stRows = staffing.state === 'ok' ? (staffing.data.abattoirs || []).filter((a) => !prov || a.province === prov) : [];
  const red = stRows.filter((a) => a.status === 'red'); const amber = stRows.filter((a) => a.status === 'amber');
  const hasRows = has.state === 'ok' ? (has.data.abattoirs || []).filter((a) => !prov || a.province === prov) : [];
  const hasLow = hasRows.filter((a) => a.final !== null && a.final !== undefined && Number(a.final) < 70);
  const notAvail = (what) => <div className="small" data-testid="not-available">{what}: not available yet.</div>;
  const date_short = m.date_text.split(' ').slice(1, 3).join(' ');

  return (
    <div ref={root} data-testid="page-morning">
      <div className="row"><div><h2>National morning view</h2>
        <p className="sub" data-keep>What happened on <b>{m.date_text}</b>{isYesterday ? <> (the last 24 hours), read at {m.now} on {m.read_date_text}</> : null}. This page feeds the morning report.</p></div>
        <div className="toolbar"><ProvFilter provinces={m.provinces} value={prov} onChange={setProv} view={view} />
          <label htmlFor="mDay">Day</label><input type="date" id="mDay" data-testid="morning-day" value={m.date} max={m.today} onChange={(e) => e.target.value && setDay(e.target.value)} />
          <button className="btn ghost" data-testid="to-morning-report" onClick={() => go('reports', { rep: 'morning' })}>Morning report preview</button></div></div>
      {!m.records && m.last_record_day ? (
        <div className="note" data-testid="morning-last-day">No daily record in this view for {m.date_text}. <button className="btn ghost small" data-testid="morning-last-day-go" onClick={() => setDay(m.last_record_day.date)}>Show {m.last_record_day.text}</button></div>
      ) : null}
      {view.key === 'dept' && !prov && m.national_overview ? <NationalPanel m={m} pick={(p) => setProv(p)} /> : null}
      <div className="grid g4" data-testid="morning-tiles">
        <div className={`card tile ${m.missing.length ? 'amber' : 'good'}`} data-testid="tile-reported"><div className="k">Abattoirs reported</div><div className="v">{m.reported.length} of {m.expected.length}</div><div className="c">Expected = FSA clients that slaughter on a {WEEKDAY[m.slaughter_weekday]}. {m.unsigned ? `${m.unsigned} daily record(s) not signed yet.` : ''}{m.not_recordable && m.not_recordable.length ? ` ${m.not_recordable.length} poultry abattoir(s) not expected: poultry slaughter will be recorded in the IMI Inspector app in a later update.` : ''}</div></div>
        <div className="card tile"><div className="k">Species slaughtered</div><div className="v" data-testid="tile-species">{m.species.length}</div><div className="c">Each species has its own figures in the table below; nothing is added across species.</div></div>
        <div className={`card tile ${sev('Critical') ? 'bad' : m.ncs.length ? 'amber' : 'good'}`} data-testid="tile-ncs"><div className="k">New non-compliances</div><div className="v">{m.ncs.length}</div><div className="c">{['Critical', 'Major', 'Minor'].map((s) => `${sev(s)} ${s.toLowerCase()}`).join(', ')}</div></div>
        {staffing.state === 'ok'
          ? <div className={`card tile ${red.length ? 'bad' : amber.length ? 'amber' : 'good'}`} data-testid="tile-staffing"><div className="k">Abattoirs with a staffing gap</div><div className="v">{red.length + amber.length}</div><div className="c">{red.length} short of an inspector, {amber.length} short of an examiner or classifier</div></div>
          : <div className="card tile" data-testid="tile-staffing"><div className="k">Abattoirs with a staffing gap</div><div className="v">{staffing.state === 'loading' ? '...' : 'n/a'}</div><div className="c">{staffing.state === 'loading' ? 'Loading.' : 'Staffing: not available yet.'}</div></div>}
      </div>
      {showEv && m.staff ? <StaffCard m={{ ...m, date_short }} s={m.staff} go={go} onAct={onAct} /> : null}
      <details className="card" data-testid="morning-species" style={{ marginTop: 16 }} open><summary>Slaughter and condemnations per species</summary>
        <div style={{ marginTop: 10 }}><SplitTable rows={m.species} testid="morning-split" /></div>
        <div className="small">One row per species. Nothing is added across species (Louis, 5 Nov 2026).</div>
        {m.species.length ? <div className="small">{DOA_NOTE}</div> : null}</details>
      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card"><h3>New non-compliances, most serious first</h3>
          {m.ncs.length ? (
            <div className="scroll"><table data-testid="morning-ncs"><tbody><tr><th>Severity</th><th>Abattoir</th><th>What · where</th><th>Finding</th></tr>
              {m.ncs.map((n) => (
                <tr key={n.nc_id} className="click" data-nc={n.nc_id} onClick={() => go('nc', { id: n.nc_id })}><td><span className={`pill ${n.level === 'Critical' ? 'red' : n.level === 'Major' ? 'amber' : 'grey'}`}>{n.level}</span></td>
                  <td>{n.abattoir_name}<div className="small">{n.province}</div></td><td>{n.category} · {n.area}</td><td>{n.description}</td></tr>
              ))}</tbody></table></div>
          ) : <div className="ok">No new non-compliance in this view.</div>}
          {m.overdue.length ? <div className="warnbox" data-testid="morning-overdue">{m.overdue.length} corrective action(s) past their due date: {m.overdue.map((n) => n.abattoir_name).join(', ')}.</div> : null}
        </div>
        <div className="card"><h3>Did not report</h3>
          {m.missing.length ? (
            <>
              <table data-testid="morning-missing"><tbody><tr><th>Abattoir</th><th>Province</th><th>Inspector</th></tr>
                {m.missing.map((a) => <tr key={a.code} className="click" data-ab={a.code} onClick={() => go('abattoirs', { code: a.code })}><td>{a.name}</td><td>{a.province}</td><td>{a.inspector || 'none placed'}</td></tr>)}</tbody></table>
              <div className="small">Possible reasons: no slaughter that day, no signal (the phone sends when back online), or not done. The daily record is due by 10:00 the next morning; the regional manager checks after that.</div>
            </>
          ) : <div className="ok">Every expected abattoir reported.</div>}
          {showEv ? (
            <>
              <h3 style={{ marginTop: 16 }}>Evaluations</h3>
              {evals.state === 'ok' ? (
                <div data-testid="morning-evals"><span className={`pill ${evals.data.q3_overdue ? 'red' : 'green'}`} data-testid="ev-q3-over">{evals.data.q3_overdue} overdue</span> Q3 2026 not done (was due 30 Sep 2026; arrears, counted on their own). <span className="pill amber" data-testid="ev-q4-due">{evals.data.q4_due}</span> people due for Q4 by 31 Dec 2026 (everyone evaluated, whether or not Q3 is overdue).</div>
              ) : evals.state === 'loading' ? <div className="small">Loading.</div> : evals.state === 'missing' ? notAvail('Evaluations') : null}
            </>
          ) : null}
          <h3 style={{ marginTop: 16 }}>Staffing gaps against the guideline</h3>
          {staffing.state === 'ok' ? (
            <>
              <div data-testid="morning-staffing"><span className="pill red">{red.length} short of an inspector</span> <span className="pill amber">{amber.length} short of an examiner or classifier</span></div>
              <div className="small" style={{ marginTop: 6 }}>{red.map((a) => `${a.name}: ${staffShortText(a)}`).join('; ') || 'No inspector shortfall.'}</div>
              <div className="small">Guideline applied by the PEO, not a statutory number; based on registered units.</div>
            </>
          ) : staffing.state === 'loading' ? <div className="small">Loading.</div> : notAvail('Staffing')}
          <h3 style={{ marginTop: 16 }}>Hygiene (HAS)</h3>
          {has.state === 'ok' ? (
            <>
              <div data-testid="morning-has"><span className={`pill ${hasLow.length ? 'red' : 'green'}`}>{hasLow.length} below 70 %</span> <span className="pill grey">{hasRows.length} with a HAS result</span></div>
              {hasLow.length ? <div className="small" style={{ marginTop: 6 }}>{hasLow.map((a) => `${a.name}: ${fmt(a.final, 2)} %`).join('; ')}</div> : null}
            </>
          ) : has.state === 'loading' ? <div className="small">Loading.</div> : has.state === 'missing' ? notAvail('Hygiene (HAS)') : null}
        </div>
      </div>
      <div className="card"><h3>By province</h3><div className="scroll"><table data-testid="morning-prov"><tbody><tr><th>Province</th><th className="n">Reported</th><th>Per species: slaughtered (head) · carcasses condemned</th><th className="n">New NCs</th><th className="n">Staffing gaps</th></tr>
        {m.by_province.map((p) => (p.in_view ? (
          <tr key={p.province} data-prov={p.province}><td>{p.province}</td><td className="n">{p.reported} / {p.expected}</td>
            <td>{p.species.length ? p.species.map((o) => <div key={o.species} data-prov-sp={o.species}>{o.species}: {fmt(o.head)} · {fmt(o.carcass)}</div>) : <span className="small">no slaughter</span>}</td>
            <td className="n">{p.ncs}</td><td className="n">{staffing.state === 'ok' ? stRows.filter((a) => a.province === p.province && ['red', 'amber'].includes(a.status)).length : '-'}</td></tr>
        ) : <tr key={p.province} data-prov={p.province}><td>{p.province}</td><td colSpan={9} className="small">not in your view</td></tr>))}
      </tbody></table></div><div className="small">Only FSA client abattoirs report to this platform. Every species is listed on its own line; nothing is added across species, so Schedule 8 (red meat, including game and ostrich) and Schedule 9 (poultry) are never combined either.</div></div>
    </div>
  );
}

export function addDays(iso, n) {
  const d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

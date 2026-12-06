'use client';
// Office website tab "Reports": Louis's design (renderReports, morningCard, renderReportsReal in IMI website mock-up - DEMO COPY for Department,
// 6 Nov 2026) on the real server. Contract: ../OFFICE-BUILD-CONTRACT.md
// - Morning report: GET office/register/reports/morning (one day, default yesterday: day records, Production head counts and condemnations,
//   new and overdue CARs, the register's staffing), the evaluations line from office/evaluations/summary when this role may see it.
// - Monthly report: the real report engine (GET manager/reports/options, /run, /export and its jobs, as frontend/app/manager/reports.js calls
//   it): any finding, species, province or abattoir and period, saved as PDF, Excel or Word (A4). The design's example was McAuley's REAL
//   KwaZulu-Natal report (real abattoir names): not copied; the engine makes the real monthly report instead.
// - Real examples: the design's examples were real forms with real abattoir names (not copied). Here: the platform's own CAR prints of the
//   latest CARs in this view, and the daily records on the Daily records tab. Shown, as in the design, only to the roles that see FSA's
//   internal pages (not the PEO, the NEO or industry).
// - Staffing-gap report and Non-compliance report: from the register and the ledger's CAR register, each with its real file
//   (GET office/register/reports/export: Excel, PDF or Word).
// Every report is limited by the server to the signed-in person's own scope.
import { useEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';
import { NcTable, ProvFilter, STATUS_CLASS, SEV_RANK, categoryOf, dShort, fmt, forViewer, ncStatus, provincesOf, useDeclutter, visibleTo } from './nc';

function pad(n) { return String(n).padStart(2, '0'); }
function ymd(d) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
function fromYmd(s) { const [y, m, d] = String(s).split('-').map(Number); return new Date(y, (m || 1) - 1, d || 1); }
function when(iso) { return iso ? `${iso.slice(0, 10)} ${iso.slice(11, 16)}` : 'not yet'; }

// a real file from the server (PDF, Excel, Word), saved by the browser
async function download(url, setNote, label, got) {
  const res = got || await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
  if (!res.ok) {
    let d = {};
    try { d = await res.json(); } catch { d = {}; }
    setNote(`${label} could not be made: ${d.detail || res.status}.`);
    return null;
  }
  const blob = await res.blob();
  const m = (res.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
  const href = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = href; a.download = m ? m[1] : 'IMI-report';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 15000);
  setNote(`Saved: ${label}.`);
  return true;
}

export default function ReportsPage({ view, go, setNote }) {
  const lockedEvals = (view.hide || []).includes('evals');
  const tabs = [['morning', 'Morning report'], ['monthly', 'Monthly report'],
    ...(lockedEvals ? [] : [['field', 'Real examples: daily records and non-compliances']]), ['staff', 'Staffing-gap report'], ['nc', 'Non-compliance report']];
  const [tab, setTab] = useState('morning');
  const [prov, setProv] = useState('');
  const [abs, setAbs] = useState(null);
  const ref = useRef(null);
  useDeclutter(ref);
  useEffect(() => {
    let alive = true;
    api('office/register/list').then((r) => { if (alive) setAbs(r.status === 200 ? r.data.abattoirs : []); });
    return () => { alive = false; };
  }, []);
  const cur = tabs.some(([k]) => k === tab) ? tab : 'morning';
  const { one } = provincesOf(view, abs || []);
  const pv = one || prov;
  return (
    <div ref={ref} data-testid="page-reports">
      <h2>Reports</h2><p className="sub">From the platform&apos;s records. Files are A4.</p>
      <div className="toolbar"><ProvFilter view={view} abattoirs={abs || []} value={prov} onChange={setProv} /></div>
      <div className="note">Schedule 8 (red meat) and Schedule 9 (poultry) have their own tab. <button className="btn ghost small" data-go="sched" data-testid="rep-to-sched" onClick={() => go('sched')}>Open Schedule 8 and 9</button></div>
      <div className="tabs2">{tabs.map(([k, l]) => <button key={k} data-rep={k} data-testid={`rep-tab-${k}`} className={cur === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
      {cur === 'morning' ? <MorningTab view={view} prov={pv} setNote={setNote} />
        : cur === 'monthly' ? <MonthlyTab prov={pv} setNote={setNote} />
          : cur === 'field' ? <FieldTab view={view} prov={pv} abs={abs || []} go={go} setNote={setNote} />
            : cur === 'staff' ? <StaffTab abs={abs} prov={pv} go={go} setNote={setNote} />
              : <NcReportTab view={view} prov={pv} abs={abs || []} go={go} setNote={setNote} />}
    </div>
  );
}

// ---------------- the morning report (the design's morningCard) ----------------
function MorningTab({ view, prov, setNote }) {
  const [day, setDay] = useState('');            // '' = the server's default: the last day with day records in this view
  const [m, setM] = useState(null);
  const [ev, setEv] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    setM(null);
    api(`office/register/reports/morning?${new URLSearchParams({ ...(day ? { date: day } : {}), ...(prov ? { province: prov } : {}) })}`).then((r) => { if (alive) setM(r.status === 200 ? r.data : { error: r.status, detail: r.data.detail }); });
    return () => { alive = false; };
  }, [day, prov]);
  useEffect(() => {
    let alive = true;
    if ((view.hide || []).includes('evals')) { setEv(null); return undefined; }
    api('office/evaluations/summary').then((r) => { if (alive) setEv(r.status === 200 ? r.data : null); });
    return () => { alive = false; };
  }, [view]);
  const scopeWord = prov || (view.key === 'ind' ? (m && m.label) : view.key === 'peo' ? (view.provinces || []).join(', ') : view.provinces ? 'my region' : 'national');
  async function save() {
    setBusy(true);
    const dd = day || (m && m.date) || '';
    await download(`/api/v1/office/register/reports/export?report=morning&fmt=pdf&date=${dd}${prov ? `&province=${encodeURIComponent(prov)}` : ''}`, setNote, `the morning report of ${dd} (PDF)`);
    setBusy(false);
  }
  return (
    <div className="row" style={{ alignItems: 'flex-start' }}>
      <div>
        {!m ? <p className="muted">Loading...</p> : m.error ? <div className="alert" data-testid="morning-error">The morning report could not be made ({m.detail || m.error}).</div> : (
          <div className="morning" data-testid="morning-card"><div className="small">IMI morning report · {m.day_text} · {scopeWord}</div>
            <h3>{m.day_text}</h3>
            <ul>
              <li><b>{m.reported} of {m.expected}</b> abattoirs reported{m.missing.length ? `; not reported: ${m.missing.join(', ')}` : ''}.</li>
              <li data-testid="card-slaughter">Slaughtered (head): {m.slaughter.length ? m.slaughter.map(([s, n]) => `${s} ${fmt(n)}`).join(' · ') : 'no Production head counts recorded'}.</li>
              <li data-testid="card-condemned">Carcasses condemned: {m.condemned.length ? m.condemned.map(([s, n]) => `${s} ${fmt(n)}`).join(' · ') : 'none recorded'}.</li>
              {m.top ? <li style={{ color: 'var(--no)' }}><b>{m.top.level}:</b> {m.top.abattoir}, {String(m.top.category).toLowerCase()} at {String(m.top.area).toLowerCase()}.</li> : null}
              <li>New non-compliances: {m.new.total} ({m.new.Critical} critical, {m.new.Major} major, {m.new.Minor} minor). Overdue corrective actions: {m.overdue}.</li>
              <li>Staffing: {m.staff.red} short of an inspector, {m.staff.amber} short of an examiner or classifier.</li>
              {ev ? <li data-testid="card-evals">Evaluations: {ev.q3_overdue} Q3 overdue; {ev.q4_due} due for Q4 by 31 Dec 2026.</li> : null}
            </ul>
            <div className="small">One phone screen. The full detail is on the National morning view.</div></div>)}
      </div>
      <div style={{ maxWidth: 420 }}>
        <p>This is what Louis reads at 07:00. It is built from the platform (daily records, non-compliances, staffing, evaluations).</p>
        <p><label htmlFor="repDay">Day</label><br /><input type="date" id="repDay" data-testid="rep-day" value={day || (m && !m.error && m.date) || ''} onChange={(e) => e.target.value && setDay(e.target.value)} /></p>
        <button className="btn" data-testid="rep-dl" disabled={busy || !m || !!m.error} onClick={save}>{busy ? 'Making the PDF...' : 'Download (PDF)'}</button>
      </div>
    </div>
  );
}

// ---------------- the monthly report: the real report engine ----------------
function quick(today, kind) {
  const t = fromYmd(today);
  if (kind === 'yesterday') { t.setDate(t.getDate() - 1); return { period: 'day', date: ymd(t) }; }
  if (kind === 'lastweek') { t.setDate(t.getDate() - ((t.getDay() + 6) % 7) - 7); return { period: 'week', date: ymd(t) }; }
  if (kind === 'lastmonth') return { period: 'month', date: ymd(new Date(t.getFullYear(), t.getMonth() - 1, 1)) };
  if (kind === 'thismonth') return { period: 'month', date: ymd(new Date(t.getFullYear(), t.getMonth(), 1)) };
  return { period: 'year', date: ymd(new Date(t.getFullYear(), 0, 1)) };
}
function cellText(v, notGiven) { return v === null || v === undefined ? (notGiven ? 'not given' : 'no report') : fmt(v); }
function NumberCells({ cols, r }) {
  return cols.map((c) => {
    if (c.key === 'rate' || c.key === 'rate2') return <td key={c.key} className="n">{r[c.key] == null ? '-' : String(r[c.key]).replace('.', ',')}</td>;
    const v = r.values[c.key];
    return <td key={c.key} className="n">{v == null ? <span className="small">{cellText(v, (r.not_given || []).includes(c.key))}</span> : cellText(v)}</td>;
  });
}

function MonthlyTab({ prov, setNote }) {
  const [opt, setOpt] = useState(null);
  const [f, setF] = useState(null);
  const [rep, setRep] = useState(null);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState('');
  const [printing, setPrinting] = useState(false);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => {
    api('manager/reports/options').then((r) => {
      if (!alive.current) return;
      if (r.status !== 200) { setOpt({ error: r.status }); return; }
      setOpt(r.data);
      const all = r.data.topics.flatMap((g) => g.items);
      const first = all.find((t) => t.id === 'PROD|head') || all.find((t) => t.id === 'AM|inspected') || all[0];
      setF({ topic: first ? first.id : 'AM|inspected', species: '', area: 'country', province: r.data.provinces[0] || '', abattoir: (r.data.abattoirs[0] || {}).code || '',
        ...quick(r.data.today, 'lastmonth'), from: '', to: '', breakdown: 'none', detail: 'abattoirs' });
    });
  }, []);
  useEffect(() => {                       // the page's province filter chooses the report's province
    if (!opt || opt.error || !f) return;
    if (prov && opt.provinces.includes(prov)) setF((o) => ({ ...o, area: 'province', province: prov }));
    else if (!prov && f.area === 'province') setF((o) => ({ ...o, area: 'country' }));
  }, [prov, opt]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!opt) return <p className="muted">Loading...</p>;
  if (opt.error) return <div className="alert" data-testid="rep-engine-error">The report engine could not be reached ({opt.error}).</div>;
  if (!f) return null;
  const set = (k, v) => setF((o) => ({ ...o, [k]: v }));
  function params() {
    const i = f.topic.lastIndexOf('|');
    const p = new URLSearchParams({ finding: f.topic.slice(0, i), measure: f.topic.slice(i + 1), period: f.period, area: f.area, breakdown: f.breakdown, detail: f.detail });
    if (f.species) p.set('species', f.species);
    if (f.area === 'province') p.set('province', f.province);
    if (f.area === 'abattoir') p.set('abattoir', f.abattoir);
    if (f.period === 'range') { p.set('from', f.from); p.set('to', f.to); } else p.set('date', f.date);
    return p;
  }
  async function waitFor(job, what) {
    setMsg(`A large report: it is being made in the background (${what}). This page checks every few seconds.`);
    for (let n = 0; n < 200 && alive.current; n += 1) {
      await new Promise((ok) => setTimeout(ok, 3000));
      const r = await api(`manager/reports/jobs/${job}`);
      if (r.status !== 200) return { error: (r.data && r.data.detail) || `Could not check the report (${r.status}).` };
      if (r.data.status === 'done') return r.data;
      if (r.data.status === 'failed') return { error: r.data.error || 'The report could not be made.' };
    }
    return { error: 'The report is taking long. Try again later.' };
  }
  async function run() {
    setBusy('run'); setErr(''); setMsg('');
    const r = await api(`manager/reports/run?${params()}`);
    let out = r.status === 200 ? r.data : null;
    if (r.status === 202) { const j = await waitFor(r.data.job_id, 'on screen'); if (j.error) setErr(j.error); else out = j.result; }
    else if (r.status !== 200) setErr((r.data && r.data.detail) || `The report could not be made (${r.status}).`);
    if (!alive.current) return;
    setMsg(''); if (out) setRep(out); setBusy('');
  }
  async function save(fmtx) {
    setBusy(fmtx); setErr('');
    const names = { pdf: 'PDF', xlsx: 'Excel', docx: 'Word' };
    const url = `/api/v1/manager/reports/export?fmt=${fmtx}&${params()}`;
    const res = await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
    if (res.status === 202) {
      const j = await waitFor((await res.json()).job_id, names[fmtx]);
      if (j.error) setErr(j.error); else await download(`/api/v1/manager/reports/jobs/${j.job_id}/file`, setNote, `the report as ${names[fmtx]} (A4)`);
    } else if (res.ok) {
      await download(url, setNote, `the report as ${names[fmtx]} (A4)`, res);
    } else {
      let d = {}; try { d = await res.json(); } catch { d = {}; }
      setErr(d.detail || `The ${names[fmtx]} file could not be made (${res.status}).`);
    }
    if (alive.current) { setMsg(''); setBusy(''); }
  }
  function printA4() {
    setPrinting(true);
    setTimeout(() => { window.print(); setPrinting(false); }, 50);
  }
  return (
    <div data-testid="rep-monthly">
      <div className="card form noprint">
        <div className="grid g3">
          <div><label htmlFor="repWhat">What</label>
            <select id="repWhat" data-testid="rep-what" value={f.topic} onChange={(e) => set('topic', e.target.value)} style={{ width: '100%' }}>
              {opt.topics.map((g) => <optgroup key={g.label} label={g.label}>{g.items.map((t) => <option key={t.id} value={t.id}>{t.label}{t.has_data ? '' : ' (no data yet)'}</option>)}</optgroup>)}
            </select></div>
          <div><label htmlFor="repSp">Species</label>
            <select id="repSp" data-testid="rep-species" value={f.species} onChange={(e) => set('species', e.target.value)}>
              {opt.species.map((s) => <option key={s.code} value={s.code}>{s.code ? s.label : 'All species (each on its own)'}</option>)}
            </select></div>
          <div><label htmlFor="repWhere">Where</label>
            <select id="repWhere" data-testid="rep-where" value={f.area} onChange={(e) => set('area', e.target.value)}>
              <option value="country">All of my area</option>
              {opt.provinces.length ? <option value="province">One province</option> : null}
              {opt.abattoirs.length ? <option value="abattoir">One abattoir</option> : null}
            </select></div>
          {f.area === 'province' ? <div><label htmlFor="repProv">Province</label><select id="repProv" data-testid="rep-province" value={f.province} onChange={(e) => set('province', e.target.value)}>{opt.provinces.map((p) => <option key={p}>{p}</option>)}</select></div> : null}
          {f.area === 'abattoir' ? <div><label htmlFor="repAb">Abattoir</label><select id="repAb" data-testid="rep-abattoir" value={f.abattoir} onChange={(e) => set('abattoir', e.target.value)}>{opt.abattoirs.map((a) => <option key={a.code} value={a.code}>{a.name} ({a.province})</option>)}</select></div> : null}
          <div><label htmlFor="repPeriod">When</label>
            <select id="repPeriod" data-testid="rep-period" value={f.period} onChange={(e) => set('period', e.target.value)}>
              <option value="day">A day</option><option value="week">A week (Monday to Sunday)</option><option value="month">A month</option>
              <option value="quarter">A quarter</option><option value="year">A year</option><option value="range">From - to dates</option>
            </select></div>
          {f.period === 'range' ? (
            <>
              <div><label htmlFor="repFrom">From</label><input type="date" id="repFrom" data-testid="rep-from" value={f.from} max={opt.today} onChange={(e) => set('from', e.target.value)} /></div>
              <div><label htmlFor="repTo">To</label><input type="date" id="repTo" data-testid="rep-to" value={f.to} onChange={(e) => set('to', e.target.value)} /></div>
            </>) : <div><label htmlFor="repDate">{f.period === 'day' ? 'Date' : 'Any date in the period'}</label><input type="date" id="repDate" data-testid="rep-date" value={f.date} onChange={(e) => set('date', e.target.value)} /></div>}
          <div><label htmlFor="repSplit">Split the period</label>
            <select id="repSplit" data-testid="rep-breakdown" value={f.breakdown} onChange={(e) => set('breakdown', e.target.value)}>
              <option value="none">No</option><option value="day">By day</option><option value="week">By week</option><option value="month">By month</option>
            </select></div>
          <div><label htmlFor="repHow">How much</label>
            <select id="repHow" data-testid="rep-detail" value={f.detail} onChange={(e) => set('detail', e.target.value)}>
              <option value="abattoirs">Provinces and abattoirs</option><option value="provinces">Provinces only</option>
            </select></div>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 12, alignItems: 'center' }}>
          <span className="small">Quick:</span>
          {[['lastmonth', 'Last month'], ['thismonth', 'This month'], ['lastweek', 'Last week'], ['yesterday', 'Yesterday'], ['year', 'This year']].map(([k, l]) => (
            <button key={k} type="button" className="btn ghost small" data-testid={`rep-q-${k}`} onClick={() => setF((o) => ({ ...o, ...quick(opt.today, k) }))}>{l}</button>))}
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 14 }}>
          <button className="btn" data-testid="rep-run" onClick={run} disabled={!!busy}>{busy === 'run' ? 'Making the report...' : 'Show the report'}</button>
          <button className="btn ghost" data-testid="rep-pdf" onClick={() => save('pdf')} disabled={!!busy}>{busy === 'pdf' ? 'Making the PDF...' : 'PDF (A4)'}</button>
          <button className="btn ghost" data-testid="rep-xlsx" onClick={() => save('xlsx')} disabled={!!busy}>{busy === 'xlsx' ? 'Making the Excel file...' : 'Excel'}</button>
          <button className="btn ghost" data-testid="rep-docx" onClick={() => save('docx')} disabled={!!busy}>{busy === 'docx' ? 'Making the Word file...' : 'Word'}</button>
          <button className="btn ghost" data-testid="rep-print" onClick={printA4} disabled={!rep || !!busy}>Print (A4)</button>
        </div>
        {msg ? <div className="note" data-testid="rep-job" role="status">{msg}</div> : null}
        {err ? <div className="alert" data-testid="rep-error" role="alert">{err}</div> : null}
        <p className="small" style={{ margin: '10px 0 0' }} data-keep>From daily totals kept apart from the inspectors&apos; work (last updated {when(opt.data_updated_at)}).</p>
      </div>
      {rep ? (
        <div className={printing ? 'printform' : 'card'} data-testid="rep-result">
          <div className="small" data-keep>{rep.fsa} · {rep.system}</div>
          <h3 data-testid="rep-title">{rep.title}</h3>
          <p data-testid="rep-filters">{rep.filters.map(([k, v]) => <span key={k} className="pill grey" style={{ marginRight: 6 }}>{k}: {v}</span>)}</p>
          <div className="grid g4" data-testid="rep-kpis">
            {rep.kpis.map((k) => <div key={k.key} className={`card tile ${k.tone === 'bad' ? 'bad' : k.tone === 'warn' ? 'amber' : ''}`} data-testid={`rep-kpi-${k.key}`}><div className="k">{k.label}</div><div className="v" style={{ fontSize: 22 }}>{k.value}</div><div className="c">{k.sub}</div></div>)}
          </div>
          <p data-testid="rep-reported"><b>{rep.reported_line}</b> ({rep.days_line})</p>
          <p className="small" data-keep data-testid="rep-updated">Data last updated: {when(rep.data_updated_at)}. Report made: {when(rep.generated_at)}{rep.generated_by ? ` by ${rep.generated_by}` : ''}.</p>
          {rep.sections.map((s, i) => (
            <section key={`${s.species}-${i}`} data-testid={`rep-section-${i}`}>
              {s.label ? <h3 style={{ fontSize: 16, marginTop: 12 }}>{s.label}</h3> : null}
              <div className="scroll"><table className="compact" data-testid="rep-table">
                <thead><tr><th>Province</th><th>{rep.detail === 'abattoirs' ? 'Abattoir' : 'Abattoirs reported'}</th><th className="n">Days reported</th>{s.columns.map((c) => <th key={c.key} className="n" title={c.help || ''}>{c.label}</th>)}</tr></thead>
                <tbody>
                  {s.provinces.map((p) => [
                    ...(rep.detail === 'abattoirs' ? p.abattoirs.map((a) => (
                      <tr key={`${p.province}-${a.code}`}><td>{a.province}</td><td>{a.name}</td><td className="n">{a.status === 'no_report' ? <span className="small">no report</span> : `${a.days_reported} of ${a.days_possible}`}</td><NumberCells cols={s.columns} r={a} /></tr>)) : []),
                    <tr key={`${p.province}-t`} className="band-on"><td>{p.province}</td><td>Total: {p.reported} of {p.of} expected reported</td><td className="n">{p.days_reported} of {p.days_possible}</td><NumberCells cols={s.columns} r={p} /></tr>,
                  ])}
                  <tr className="tot"><td>{s.total.label}</td><td>Total: {s.total.reported} of {s.total.of} reported</td><td className="n">{s.total.days_reported} of {s.total.days_possible}</td><NumberCells cols={s.columns} r={s.total} /></tr>
                </tbody>
              </table></div>
              {s.time ? (
                <div className="scroll" style={{ marginTop: 10 }}><table className="compact">
                  <thead><tr><th>{{ day: 'Day', week: 'Week', month: 'Month' }[s.time.unit] || 'Period'}</th><th className="n">Abattoirs reported</th>{s.columns.map((c) => <th key={c.key} className="n">{c.label}</th>)}</tr></thead>
                  <tbody>{s.time.rows.map((r) => <tr key={r.from}><td>{r.label}</td><td className="n">{r.future ? 'not yet (future)' : `${r.reported} of ${r.of}`}</td><NumberCells cols={s.columns} r={r} /></tr>)}
                    <tr className="tot"><td>{s.time.total.label}</td><td className="n">{s.time.total.reported} of {s.time.total.of}</td><NumberCells cols={s.columns} r={s.time.total} /></tr></tbody>
                </table></div>) : null}
            </section>))}
          <div className="grid g2" style={{ marginTop: 14 }}>
            <div className="card" data-testid="rep-did-not-report"><h3>Did not report ({rep.did_not_report.length})</h3>
              {rep.did_not_report.length ? <ul>{rep.did_not_report.map((x) => <li key={x.code}>{x.name} ({x.province})</li>)}</ul> : <div className="ok">Every expected abattoir reported.</div>}</div>
            <div className="card" data-testid="rep-notes"><h3>Notes</h3><ul>{rep.notes.map((n, i) => <li key={i}>{n}</li>)}</ul></div>
          </div>
        </div>) : null}
    </div>
  );
}

// ---------------- real examples: the platform's own CAR prints ----------------
function FieldTab({ view, prov, abs, go, setNote }) {
  const [rows, setRows] = useState(null);
  const [print, setPrint] = useState(null);
  useEffect(() => {
    let alive = true;
    api('cars/register').then((r) => { if (alive) setRows(r.status === 200 ? r.data.rows : { error: r.status }); });
    return () => { alive = false; };
  }, []);
  const provOf = (code) => (abs.find((a) => a.code === code) || {}).province || '';
  const list = Array.isArray(rows) ? rows.filter((r) => !prov || provOf(r.abattoir_code) === prov).sort((x, y) => String(y.date).localeCompare(String(x.date))).slice(0, 8) : [];
  async function open(r) {
    const res = await api(`records/${r.record_id}/cars/${r.nc_id}/print`);
    if (res.status === 200) setPrint(res.data); else setNote(`The CAR could not be loaded (${res.status}).`);
  }
  return (
    <div data-testid="field-examples">
      <div className="note" data-keep>The design&apos;s examples were real forms with real abattoir names, so they are not shown here. These are the platform&apos;s own prints: the CAR (SOP-MSA-RM-B005 V3) of the latest non-compliances in your view. The daily record of each day is on the Daily records tab. <button className="btn ghost small" data-testid="field-to-daily" onClick={() => go('daily')}>Open Daily records</button></div>
      <div className="card" style={{ padding: 0 }}>
        {!rows ? <p className="muted" style={{ margin: 12 }}>Loading...</p> : rows.error ? <div className="alert" style={{ margin: 12 }}>Could not load ({rows.error}).</div> : !list.length ? <div className="ok" style={{ margin: 12 }}>No non-compliances in this view.</div> : (
          <div className="scroll"><table data-testid="fx-nc-table"><thead><tr><th>Ref</th><th>Abattoir</th><th>Date</th><th>Where</th><th>Finding</th><th>Severity</th><th>Status</th><th /></tr></thead>
            <tbody>{list.map((r) => { const st = ncStatus(r); return (
              <tr key={r.nc_id}><td>{r.N2}</td><td>{r.abattoir_name}</td><td>{dShort(r.date)}</td><td>{r.N3}</td><td>{(r.wording || {}).description}</td>
                <td><span className={`pill ${r.N5 === 'Critical' ? 'red' : r.N5 === 'Major' ? 'amber' : 'grey'}`}>{r.N5}</span></td><td><span className={`pill ${STATUS_CLASS[st]}`}>{st}</span></td>
                <td><button className="btn ghost small" data-testid={`fx-print-${r.N2}`} onClick={() => open(r)}>CAR print</button></td></tr>); })}</tbody></table></div>)}
      </div>
      {print ? (
        <div className="printform" data-testid="fx-printform">
          <h3>Corrective Action Request {print.car_number} ({print.layout})</h3>
          {(print.marks || []).map((m, i) => <p key={i}><b>{m}</b></p>)}
          <table><tbody>{print.lines.map((l) => <tr key={l.no}><td>{l.no}</td><td>{l.label}</td><td>{l.value}</td></tr>)}</tbody></table>
          <div className="noprint" style={{ display: 'flex', gap: 10 }}><button className="btn" onClick={() => window.print()}>Print</button><button className="btn ghost" onClick={() => setPrint(null)}>Close</button></div>
        </div>) : null}
    </div>
  );
}

// ---------------- the staffing-gap report ----------------
function StaffTab({ abs, prov, go, setNote }) {
  const [busy, setBusy] = useState(false);
  const list = (abs || []).filter((a) => a.client && a.staffing.status !== 'green' && (!prov || a.province === prov));
  async function save() {
    setBusy(true);
    await download(`/api/v1/office/register/reports/export?report=staff&fmt=xlsx${prov ? `&province=${encodeURIComponent(prov)}` : ''}`, setNote, 'the staffing-gap report (Excel)');
    setBusy(false);
  }
  return (
    <div>
      <div className="row"><p className="sub" style={{ margin: 0 }}>Abattoirs where FSA&apos;s people are fewer than the guideline baseline plus any Department-required extra. Based on REGISTERED units.</p>
        <button className="btn" data-testid="rep-dl" disabled={busy} onClick={save}>{busy ? 'Making the Excel file...' : 'Download (Excel)'}</button></div>
      <div className="card scroll" style={{ padding: 0, marginTop: 10 }}>
        {!abs ? <p className="muted" style={{ margin: 12 }}>Loading...</p> : (
          <table data-testid="rep-staff"><thead><tr><th>Abattoir</th><th>Province</th><th>Tier</th><th>Registered</th><th>Required total</th><th>Actual</th><th>Gap</th></tr></thead>
            <tbody>{list.map((a) => { const s = a.staffing; return (
              <tr key={a.code} className="click" data-ab={a.code} onClick={() => go('abattoirs', { code: a.code })}><td>{a.name}</td><td>{a.province}</td><td>{a.tier_name}</td><td>{a.reg_text}</td>
                <td>{s.total_text || s.required_text}{s.extra ? <div className="small">incl. Department +{s.extra.n}</div> : null}</td><td>{s.actual_text}</td>
                <td><span className={`dot ${s.status === 'na' ? 'grey' : s.status}`} />{s.text}</td></tr>); })}
              {!list.length ? <tr><td colSpan={7}>No gaps in this view.</td></tr> : null}</tbody></table>)}
      </div>
      <div className="small">Guideline applied by the PEO, not a statutory number. A gap is a pointer to check against the PEO&apos;s written determination first.</div>
    </div>
  );
}

// ---------------- the non-compliance report ----------------
function NcReportTab({ view, prov, abs, go, setNote }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    api('cars/register').then((r) => { if (alive) setData(r.status === 200 ? r.data : { error: r.status }); });
    return () => { alive = false; };
  }, []);
  const provOf = (code) => (abs.find((a) => a.code === code) || {}).province || '';
  const list = data && !data.error ? data.rows.filter(visibleTo(view)).map((r) => forViewer(r, view)).filter((r) => !prov || provOf(r.abattoir_code) === prov) : [];
  const by = (fn) => { const m = {}; list.forEach((r) => { const k = fn(r); m[k] = (m[k] || 0) + 1; }); return m; };
  const st = by(ncStatus);
  const cat = by((r) => categoryOf(r) || r.N3);
  async function save() {
    setBusy(true);
    await download(`/api/v1/office/register/reports/export?report=nc&fmt=pdf${prov ? `&province=${encodeURIComponent(prov)}` : ''}`, setNote, 'the non-compliance report (PDF)');
    setBusy(false);
  }
  return (
    <div>
      <div className="row"><p className="sub" style={{ margin: 0 }}>All non-compliances in this view, by status and category{data && data.window && data.window.from ? ` (since ${dShort(data.window.from)}, and every older one still open)` : ''}.</p>
        <button className="btn" data-testid="rep-dl" disabled={busy} onClick={save}>{busy ? 'Making the PDF...' : 'Download (PDF)'}</button></div>
      {!data ? <p className="muted">Loading...</p> : data.error ? <div className="alert">Could not load the non-compliances ({data.error}).</div> : (
        <>
          <div className="grid g2" style={{ marginTop: 10 }}>
            <div className="card"><h3>By status</h3><table data-testid="rep-nc"><tbody>{Object.entries(st).map(([k, v]) => <tr key={k}><td><span className={`pill ${STATUS_CLASS[k]}`}>{k}</span></td><td className="n">{v}</td></tr>)}<tr className="tot"><td>Total</td><td className="n">{list.length}</td></tr></tbody></table></div>
            <div className="card"><h3>By category</h3><table><tbody>{Object.entries(cat).sort((x, y) => y[1] - x[1]).map(([k, v]) => <tr key={k}><td>{k}</td><td className="n">{v}</td></tr>)}</tbody></table></div>
          </div>
          <div className="card" style={{ padding: 0 }}>{list.length ? <NcTable rows={[...list].sort((x, y) => (SEV_RANK[x.N5] ?? 3) - (SEV_RANK[y.N5] ?? 3))} provOf={provOf} go={go} hours={data.correction_window_hours} /> : <div className="ok" style={{ margin: 12 }}>No non-compliances in this view.</div>}</div>
        </>)}
    </div>
  );
}

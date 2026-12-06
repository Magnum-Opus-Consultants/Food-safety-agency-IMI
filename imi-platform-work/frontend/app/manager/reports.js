'use client';
// Reporting (Louis Visagie, 28 Nov 2026): "What is the measles incidence in South Africa, by province and by abattoir?" for any finding,
// species and period. The person picks WHAT (finding and measure, species), WHERE (all of his area, a province, an abattoir), WHEN (day,
// week, month, quarter, year or from-to dates) and HOW MUCH (provinces only or every abattoir; the period split by day, week or month).
// The report is shown here, saved as PDF, Excel or Word (always A4) and printed on A4. An abattoir that sent nothing shows "no report",
// never 0; every report says "X of Y reported" and when the data was last updated; nothing is added across species (Louis, 5 Nov 2026),
// and Schedule 8 (red meat) and Schedule 9 (poultry) are never added together. The server reads its own daily totals, never the raw
// ledger, and makes a large report in the background, so a report never slows down an inspector entering data.
// Needs 'report.read' (regional and assistant regional managers, the IMI manager, head office, the CEO, vets); the server limits every
// report to the person's own scope. Veritas look (office.css variables); at phone width every button and box is 44 px (page PHONE_CSS).
import { useEffect, useRef, useState } from 'react';
import { api } from '../../lib/web-api';

const R_CSS = `
#imi-reports { container-type: inline-size; }
#imi-reports .imi-r-form { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr)); gap: 12px 14px; align-items: end; }
#imi-reports .imi-r-f { display: flex; flex-direction: column; gap: 4px; min-width: 0; font-size: 12.5px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
#imi-reports .imi-r-f.imi-r-wide { grid-column: span 2; }
@container (max-width: 460px) { #imi-reports .imi-r-f.imi-r-wide { grid-column: auto; } }
#imi-reports .imi-r-f select, #imi-reports .imi-r-f input { width: 100%; margin: 0; }
#imi-reports .imi-r-quick { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; align-items: center; }
#imi-reports .imi-r-quick span { font-size: 12.5px; color: var(--muted, var(--muted, #6D6D6D)); margin-right: 2px; }
#imi-reports .imi-r-acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
#imi-reports .imi-r-msg { background: var(--chip, #F6F6F6); border: 1px solid var(--line, #DCDCDC); border-radius: 8px; padding: 10px 14px; margin: 12px 0 0; }
#imi-reports .imi-r-err { background: var(--red-soft, var(--no-soft, #FDECEC)); border: 1px solid var(--red-hair, #F6C9CB); color: var(--red, var(--no, #C42630)); border-radius: 8px; padding: 10px 14px; margin: 12px 0 0; }
#imi-reports .imi-r-result { margin-top: 16px; }
#imi-reports .imi-r-brand { font-size: 12px; font-weight: 600; color: var(--teal, var(--brand, #007890)); letter-spacing: .2px; margin: 0; }
#imi-reports .imi-r-title { font-size: 17px; font-weight: 700; margin: 2px 0 8px; line-height: 1.35; }
#imi-reports .imi-r-filters { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 10px; padding: 0; list-style: none; }
#imi-reports .imi-r-filters li { background: var(--chip, #F6F6F6); border: 1px solid var(--line, #DCDCDC); border-radius: 8px; padding: 2px 9px; font-size: 12.5px; }
#imi-reports .imi-r-filters b { font-weight: 600; color: var(--muted, var(--muted, #6D6D6D)); margin-right: 4px; }
#imi-reports .imi-r-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr)); gap: 10px; margin: 10px 0 12px; }
#imi-reports .imi-r-kpi { border: 1px solid var(--line, #DCDCDC); border-left: 4px solid var(--teal, var(--brand, #007890)); border-radius: 8px; padding: 10px 14px; background: var(--card, #fff); min-width: 0; }
#imi-reports .imi-r-kpi.warn { border-left-color: var(--amber-line, #E8C88A); }
#imi-reports .imi-r-kpi.bad { border-left-color: var(--red-line, var(--no, #EC343C)); }
#imi-reports .imi-r-kpi small { display: block; font-size: 12.5px; color: var(--muted, var(--muted, #6D6D6D)); }
#imi-reports .imi-r-kpi strong { display: block; font-size: 22px; font-weight: 700; line-height: 1.25; color: var(--ink, var(--ink, #1D1D1D)); font-variant-numeric: tabular-nums; }
#imi-reports .imi-r-kpi.warn strong { color: var(--amber, var(--warn, #8A5A00)); }
#imi-reports .imi-r-kpi.bad strong { color: var(--red, var(--no, #C42630)); }
#imi-reports .imi-r-kpi span { display: block; font-size: 12px; color: var(--muted, var(--muted, #6D6D6D)); margin-top: 2px; }
#imi-reports .imi-r-status { font-size: 13px; margin: 0 0 4px; }
#imi-reports .imi-r-status b { font-weight: 700; }
#imi-reports .imi-r-when { font-size: 12.5px; color: var(--muted, var(--muted, #6D6D6D)); margin: 0 0 12px; }
#imi-reports h3.imi-r-sec { margin: 18px 0 6px; font-size: 15px; color: var(--teal, var(--brand, #007890)); }
#imi-reports .imi-scroll { border: 1px solid var(--line, #DCDCDC); border-radius: 8px; background: var(--card, #fff); }
#imi-reports table.imi-r-table { width: 100%; min-width: 600px; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; }
/* words stay whole (the page breaks long words elsewhere); a narrow screen scrolls the table inside its own box, never the page */
#imi-reports table.imi-r-table th, #imi-reports table.imi-r-table td { overflow-wrap: normal; word-break: normal; }
#imi-reports table.imi-r-table td:first-child, #imi-reports table.imi-r-table th:first-child { white-space: nowrap; }
#imi-reports table.imi-r-table td:nth-child(2) { min-width: 190px; }
#imi-reports table.imi-r-table th { background: var(--chip, #F6F6F6); text-align: left; font-weight: 600; font-size: 12.5px; padding: 8px 10px; border-bottom: 1px solid var(--line, #DCDCDC); vertical-align: bottom; }
#imi-reports table.imi-r-table td { padding: 7px 10px; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); vertical-align: top; }
#imi-reports table.imi-r-table th.n, #imi-reports table.imi-r-table td.n { text-align: right; white-space: nowrap; }
#imi-reports table.imi-r-table td.n, #imi-reports .imi-r-kpi strong { font-family: var(--mono, 'IBM Plex Mono', ui-monospace, Menlo, Consolas, monospace); }
#imi-reports table.imi-r-table td.n.none { font-family: inherit; }
#imi-reports table.imi-r-table tr.prov td { background: var(--wash, #FAFAFA); font-weight: 600; }
#imi-reports table.imi-r-table tr.tot td { background: var(--teal-soft, #E9F4F6); font-weight: 700; border-top: 1.5px solid var(--teal, var(--brand, #007890)); }
#imi-reports table.imi-r-table td.none { color: var(--muted, var(--muted, #6D6D6D)); font-style: italic; }
#imi-reports table.imi-r-table .code { font-weight: 600; color: var(--teal, var(--brand, #007890)); }
#imi-reports .imi-r-two { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 12px; margin-top: 14px; }
#imi-reports .imi-r-box { border: 1px solid var(--line, #DCDCDC); border-radius: 8px; padding: 12px 16px; background: var(--card, #fff); min-width: 0; }
#imi-reports .imi-r-box h3 { margin: 0 0 6px; font-size: 15px; }
#imi-reports .imi-r-box ul { margin: 0; padding-left: 18px; font-size: 13px; }
#imi-reports .imi-r-box li { margin: 3px 0; }
#imi-reports .imi-r-ok { color: var(--teal, var(--brand, #007890)); font-weight: 600; }
#imi-reports .imi-r-printonly { display: none; }
@media (max-width: 699px) {
  #imi-reports .imi-r-acts button, #imi-reports .imi-r-quick button { flex: 1 1 140px; }
}
@media print {
  html.imi-print-report body { background: #fff !important; }
  html.imi-print-report .imi-office main.imi-mgr > *:not(#imi-reports) { display: none !important; }
  html.imi-print-report #imi-reports { display: block !important; }
  html.imi-print-report #imi-reports > h2, html.imi-print-report #imi-reports .imi-r-noprint { display: none !important; }
  html.imi-print-report #imi-reports .imi-r-printonly { display: block !important; }
  html.imi-print-report #imi-reports .imi-r-result { margin: 0; }
  html.imi-print-report #imi-reports .imi-scroll { border: 0 !important; overflow: visible !important; border-radius: 0; }
  html.imi-print-report #imi-reports table.imi-r-table { font-size: 8.5pt; page-break-inside: auto; min-width: 0; }
  html.imi-print-report #imi-reports table.imi-r-table thead { display: table-header-group; }
  html.imi-print-report #imi-reports table.imi-r-table tr { page-break-inside: avoid; }
  html.imi-print-report #imi-reports table.imi-r-table th, html.imi-print-report #imi-reports table.imi-r-table td { padding: 2.5px 5px; }
  html.imi-print-report #imi-reports table.imi-r-table th { background: #fff !important; border-bottom: 1.5px solid #000; }
  html.imi-print-report #imi-reports .imi-r-kpis { grid-template-columns: repeat(4, 1fr); gap: 6px; }
  html.imi-print-report #imi-reports .imi-r-kpi { padding: 4px 8px; border-radius: 6px; }
  html.imi-print-report #imi-reports .imi-r-kpi strong { font-size: 14pt; }
  html.imi-print-report #imi-reports .imi-r-filters li { border: 0; background: none; padding: 0 8px 0 0; }
  html.imi-print-report #imi-reports .imi-r-two { grid-template-columns: 1fr; }
  html.imi-print-report #imi-reports .imi-r-box { border: 0; padding: 0; }
}
`;
const PAGE_A4 = '@page { size: A4 portrait; margin: 12mm 12mm 14mm; }';

function num(v) {
  return typeof v === 'number' ? String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') : v;
}
function when(iso) {
  return iso ? `${iso.slice(0, 10)} ${iso.slice(11, 16)}` : 'not yet';
}
function pad(n) { return String(n).padStart(2, '0'); }
function ymd(d) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; }
function fromYmd(s) { const [y, m, d] = String(s).split('-').map(Number); return new Date(y, (m || 1) - 1, d || 1); }

// the quick choices, counted from the server's South African date
function quick(today, kind) {
  const t = fromYmd(today);
  if (kind === 'yesterday') { t.setDate(t.getDate() - 1); return { period: 'day', date: ymd(t) }; }
  if (kind === 'lastweek') { t.setDate(t.getDate() - ((t.getDay() + 6) % 7) - 7); return { period: 'week', date: ymd(t) }; }
  if (kind === 'lastmonth') { return { period: 'month', date: ymd(new Date(t.getFullYear(), t.getMonth() - 1, 1)) }; }
  if (kind === 'thismonth') { return { period: 'month', date: ymd(new Date(t.getFullYear(), t.getMonth(), 1)) }; }
  return { period: 'year', date: ymd(new Date(t.getFullYear(), 0, 1)) };
}

function cellText(v, notGiven) {
  if (v === null || v === undefined) return notGiven ? 'not given' : 'no report';
  return num(v);
}

function NumberCells({ cols, r }) {
  return cols.map((c) => {
    // the '%' columns: 'rate', and for a condemnation report also 'rate2' (offal next to carcasses)
    if (c.key === 'rate' || c.key === 'rate2') return <td key={c.key} className={`n${r[c.key] == null ? ' none' : ''}`}>{r[c.key] == null ? '-' : String(r[c.key]).replace('.', ',')}</td>;
    const v = r.values[c.key];
    const ng = (r.not_given || []).includes(c.key);
    return <td key={c.key} className={`n${v == null ? ' none' : ''}`}>{cellText(v, ng)}</td>;
  });
}

function PlaceTable({ s, detail, index }) {
  const cols = s.columns;
  const byAb = detail === 'abattoirs';
  return (
    <div className="imi-scroll">
      <table className="imi-r-table" data-testid="rep-table" data-section={index}>
        <thead><tr><th>Province</th><th>{byAb ? 'Abattoir' : 'Abattoirs reported'}</th><th className="n">Days reported</th>{cols.map((c) => <th key={c.key} className="n" title={c.help || ''}>{c.label}</th>)}</tr></thead>
        <tbody>
          {s.provinces.map((p) => [
            ...(byAb ? p.abattoirs.map((a) => (
              <tr key={`${p.province}-${a.code}`} data-testid={`rep-row-${index}-${a.code}`} data-status={a.status}>
                <td>{a.province}</td>
                <td><span className="code">{a.code}</span> {a.name}</td>
                <td className={`n${a.status === 'no_report' ? ' none' : ''}`}>{a.status === 'no_report' ? 'no report' : `${a.days_reported} of ${a.days_possible}`}</td>
                <NumberCells cols={cols} r={a} />
              </tr>
            )) : []),
            <tr key={`${p.province}-total`} className="prov" data-testid={`rep-prov-${index}-${p.province}`}>
              <td>{p.province}</td>
              <td>Total: {p.reported} of {p.of} expected reported</td>
              <td className="n">{p.days_reported} of {p.days_possible}</td>
              <NumberCells cols={cols} r={p} />
            </tr>,
          ])}
          <tr className="tot" data-testid={index === 0 ? 'rep-total' : `rep-total-${index}`}>
            <td>{s.total.label}</td>
            <td>Total: {s.total.reported} of {s.total.of} reported</td>
            <td className="n">{s.total.days_reported} of {s.total.days_possible}</td>
            <NumberCells cols={cols} r={s.total} />
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function TimeTable({ s, index }) {
  const t = s.time;
  const cols = s.columns;
  const unit = { day: 'Day', week: 'Week', month: 'Month' }[t.unit] || 'Period';
  return (
    <>
      <p className="imi-r-status" style={{ marginTop: 12 }}><b>By {t.unit}</b> (the rows add up to the total of the period)</p>
      <div className="imi-scroll">
        <table className="imi-r-table" data-testid={index === 0 ? 'rep-time-table' : `rep-time-table-${index}`}>
          <thead><tr><th>{unit}</th><th className="n">Abattoirs reported</th>{cols.map((c) => <th key={c.key} className="n">{c.label}</th>)}</tr></thead>
          <tbody>
            {t.rows.map((r) => (
              <tr key={r.from}>
                <td>{r.label}</td>
                <td className={`n${r.future ? ' none' : ''}`}>{r.future ? 'not yet (future)' : `${r.reported} of ${r.of}`}</td>
                <NumberCells cols={cols} r={r} />
              </tr>
            ))}
            <tr className="tot"><td>{t.total.label}</td><td className="n">{t.total.reported} of {t.total.of}</td><NumberCells cols={cols} r={t.total} /></tr>
          </tbody>
        </table>
      </div>
    </>
  );
}

function Result({ rep }) {
  return (
    <div className="imi-r-result" data-testid="rep-result">
      <p className="imi-r-brand">{rep.fsa} · {rep.system}</p>
      <h3 className="imi-r-title" data-testid="rep-title">{rep.title}</h3>
      <ul className="imi-r-filters" data-testid="rep-filters">{rep.filters.map(([k, v]) => <li key={k}><b>{k}</b>{v}</li>)}</ul>
      <div className="imi-r-kpis" data-testid="rep-kpis">
        {rep.kpis.map((k) => (
          <div key={k.key} className={`imi-r-kpi ${k.tone || ''}`} data-testid={`rep-kpi-${k.key}`}>
            <small>{k.label}</small><strong>{k.value}</strong><span>{k.sub}</span>
          </div>
        ))}
      </div>
      <p className="imi-r-status" data-testid="rep-reported"><b>{rep.reported_line}</b> ({rep.days_line})</p>
      <p className="imi-r-when" data-testid="rep-updated">
        Data last updated: {when(rep.data_updated_at)}{rep.newest_data_at ? ` (includes everything received up to ${when(rep.newest_data_at)})` : ''}.
        {' '}Report made: {when(rep.generated_at)}{rep.generated_by ? ` by ${rep.generated_by}` : ''}.
        {rep.pending_days ? <b> {rep.pending_days} changed day(s) are still being added.</b> : null}
      </p>
      {rep.sections.map((s, i) => (
        <section key={`${s.species}-${i}`} data-testid={`rep-section-${i}`}>
          {s.label ? <h3 className="imi-r-sec">{s.label}</h3> : null}
          <PlaceTable s={s} detail={rep.detail} index={i} />
          {s.time ? <TimeTable s={s} index={i} /> : null}
        </section>
      ))}
      <div className="imi-r-two">
        <div className="imi-r-box" data-testid="rep-did-not-report">
          <h3>Did not report ({rep.did_not_report.length})</h3>
          {rep.did_not_report.length === 0 ? <p className="imi-r-ok" style={{ margin: 0 }}>Every expected abattoir reported.</p> : (
            <ul>{rep.did_not_report.map((d) => <li key={d.code}><b>{d.code}</b> {d.name} ({d.province})</li>)}</ul>
          )}
        </div>
        <div className="imi-r-box" data-testid="rep-notes">
          <h3>Notes</h3>
          <ul>{rep.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </div>
      </div>
    </div>
  );
}

export default function Reports({ me, setNote }) {
  const may = !!me && (me.permissions || []).includes('report.read');
  const [opt, setOpt] = useState(null);
  const [f, setF] = useState(null);
  const [rep, setRep] = useState(null);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState('');
  const alive = useRef(true);
  // React StrictMode (next dev) runs every effect twice (mount, clean-up, mount): set it again on each mount, or the page stays on 'Loading...'
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  useEffect(() => {
    if (!may) return;
    api('manager/reports/options').then((r) => {
      if (!alive.current) return;
      if (r.status !== 200) { setOpt({ error: r.status }); return; }
      setOpt(r.data);
      const all = r.data.topics.flatMap((g) => g.items);
      const first = all.find((t) => t.id === 'AM|inspected') || all[0];      // a choice that always has data
      setF({ topic: first ? first.id : 'AM|inspected', species: '', area: 'country', province: r.data.provinces[0] || '', abattoir: (r.data.abattoirs[0] || {}).code || '',
        ...quick(r.data.today, 'thismonth'), from: '', to: '', breakdown: 'none', detail: 'abattoirs' });   // opens on this month (28 Nov 2026)
    });
  }, [may]);
  if (!may) return null;

  function set(k, v) { setF((o) => ({ ...o, [k]: v })); }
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
    setMsg(`A large report: it is being made in the background (${what}). This page checks every few seconds; you may keep working.`);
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
    if (r.status === 202) {
      const j = await waitFor(r.data.job_id, 'on screen');
      if (j.error) setErr(j.error); else out = j.result;
    } else if (r.status !== 200) {
      setErr(r.status === 401 ? 'Your sign-in has ended: sign in again.' : (r.data && r.data.detail) || `The report could not be made (${r.status}).`);
    }
    if (!alive.current) return;
    setMsg('');
    if (out) setRep(out);
    setBusy('');
  }
  async function save(fmt) {
    setBusy(fmt); setErr(''); setMsg('');
    const names = { pdf: 'PDF', xlsx: 'Excel', docx: 'Word' };
    try {
      let res = await fetch(`/api/v1/manager/reports/export?fmt=${fmt}&${params()}`, { credentials: 'same-origin', cache: 'no-store' });
      if (res.status === 202) {
        const j = await waitFor((await res.json()).job_id, names[fmt]);
        if (j.error) { setErr(j.error); res = null; } else res = await fetch(`/api/v1/manager/reports/jobs/${j.job_id}/file`, { credentials: 'same-origin', cache: 'no-store' });
      }
      if (res && !res.ok) {
        let d = {};
        try { d = await res.json(); } catch { d = {}; }
        setErr(d.detail || `The ${names[fmt]} file could not be made (${res.status}).`);
      } else if (res) {
        const blob = await res.blob();
        const m = (res.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
        const href = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = href; a.download = m ? m[1] : `IMI-report.${fmt}`;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(href), 15000);
        if (setNote) setNote(`Saved: the report as ${names[fmt]} (A4).`);
      }
    } catch {
      setErr('The server could not be reached. Check the connection and try again.');
    }
    if (alive.current) { setMsg(''); setBusy(''); }
  }
  function printA4() {
    const root = document.documentElement;
    let st = document.getElementById('imi-r-page');
    if (!st) { st = document.createElement('style'); st.id = 'imi-r-page'; st.textContent = PAGE_A4; document.head.appendChild(st); }
    root.classList.add('imi-print-report');
    const done = () => { root.classList.remove('imi-print-report'); const s = document.getElementById('imi-r-page'); if (s) s.remove(); };
    window.addEventListener('afterprint', done, { once: true });
    window.print();
  }

  const topics = opt && opt.topics ? opt.topics : [];
  return (
    <section id="imi-reports" data-testid="reports">
      <style>{R_CSS}</style>
      <h2>Reports (findings by province and abattoir)</h2>
      {!opt ? <p className="imi-r-msg">Loading...</p> : opt.error ? <p className="imi-r-msg">Could not load ({opt.error}).</p> : !f ? null : (
        <div className="imi-card imi-form-card imi-r-noprint">
          <div className="imi-r-form">
            <label className="imi-r-f imi-r-wide">What
              <select data-testid="rep-what" value={f.topic} onChange={(e) => set('topic', e.target.value)}>
                {topics.map((g) => (
                  <optgroup key={g.label} label={g.label}>
                    {g.items.map((t) => <option key={t.id} value={t.id}>{t.label}{t.has_data ? '' : ' (no data yet)'}</option>)}
                  </optgroup>
                ))}
              </select>
            </label>
            <label className="imi-r-f">Species
              <select data-testid="rep-species" value={f.species} onChange={(e) => set('species', e.target.value)}>
                {opt.species.map((s) => <option key={s.code} value={s.code}>{s.code ? s.label : 'All species (each on its own)'}</option>)}
              </select>
            </label>
            <label className="imi-r-f">Where
              <select data-testid="rep-where" value={f.area} onChange={(e) => set('area', e.target.value)}>
                <option value="country">All of my area</option>
                {opt.provinces.length ? <option value="province">One province</option> : null}
                {opt.abattoirs.length ? <option value="abattoir">One abattoir</option> : null}
              </select>
            </label>
            {f.area === 'province' ? (
              <label className="imi-r-f">Province
                <select data-testid="rep-province" value={f.province} onChange={(e) => set('province', e.target.value)}>
                  {opt.provinces.map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </label>
            ) : null}
            {f.area === 'abattoir' ? (
              <label className="imi-r-f imi-r-wide">Abattoir
                <select data-testid="rep-abattoir" value={f.abattoir} onChange={(e) => set('abattoir', e.target.value)}>
                  {opt.abattoirs.map((a) => <option key={a.code} value={a.code}>{a.code} {a.name} ({a.province})</option>)}
                </select>
              </label>
            ) : null}
            <label className="imi-r-f">When
              <select data-testid="rep-period" value={f.period} onChange={(e) => set('period', e.target.value)}>
                <option value="day">A day</option><option value="week">A week (Monday to Sunday)</option><option value="month">A month</option>
                <option value="quarter">A quarter</option><option value="year">A year</option><option value="range">From - to dates</option>
              </select>
            </label>
            {f.period === 'range' ? (
              <>
                <label className="imi-r-f">From<input type="date" data-testid="rep-from" value={f.from} max={opt.today} onChange={(e) => set('from', e.target.value)} /></label>
                <label className="imi-r-f">To<input type="date" data-testid="rep-to" value={f.to} onChange={(e) => set('to', e.target.value)} /></label>
              </>
            ) : (
              <label className="imi-r-f">{f.period === 'day' ? 'Date' : 'Any date in the period'}
                <input type="date" data-testid="rep-date" value={f.date} onChange={(e) => set('date', e.target.value)} /></label>
            )}
            <label className="imi-r-f">Split the period
              <select data-testid="rep-breakdown" value={f.breakdown} onChange={(e) => set('breakdown', e.target.value)}>
                <option value="none">No</option><option value="day">By day</option><option value="week">By week</option><option value="month">By month</option>
              </select>
            </label>
            <label className="imi-r-f">How much
              <select data-testid="rep-detail" value={f.detail} onChange={(e) => set('detail', e.target.value)}>
                <option value="abattoirs">Provinces and abattoirs</option><option value="provinces">Provinces only</option>
              </select>
            </label>
          </div>
          <div className="imi-r-quick">
            <span>Quick:</span>
            <button type="button" data-testid="rep-q-yesterday" onClick={() => setF((o) => ({ ...o, ...quick(opt.today, 'yesterday') }))}>Yesterday</button>
            <button type="button" data-testid="rep-q-lastweek" onClick={() => setF((o) => ({ ...o, ...quick(opt.today, 'lastweek') }))}>Last week</button>
            <button type="button" data-testid="rep-q-thismonth" onClick={() => setF((o) => ({ ...o, ...quick(opt.today, 'thismonth') }))}>This month</button>
            <button type="button" data-testid="rep-q-lastmonth" onClick={() => setF((o) => ({ ...o, ...quick(opt.today, 'lastmonth') }))}>Last month</button>
            <button type="button" data-testid="rep-q-year" onClick={() => setF((o) => ({ ...o, ...quick(opt.today, 'year') }))}>This year</button>
          </div>
          <div className="imi-r-acts">
            <button type="button" className="imi-primary" data-testid="rep-run" onClick={run} disabled={!!busy}>{busy === 'run' ? 'Making the report...' : 'Show the report'}</button>
            <button type="button" data-testid="rep-pdf" onClick={() => save('pdf')} disabled={!!busy}>{busy === 'pdf' ? 'Making the PDF...' : 'PDF (A4)'}</button>
            <button type="button" data-testid="rep-xlsx" onClick={() => save('xlsx')} disabled={!!busy}>{busy === 'xlsx' ? 'Making the Excel file...' : 'Excel'}</button>
            <button type="button" data-testid="rep-docx" onClick={() => save('docx')} disabled={!!busy}>{busy === 'docx' ? 'Making the Word file...' : 'Word'}</button>
            <button type="button" data-testid="rep-print" onClick={printA4} disabled={!rep || !!busy} title={rep ? 'Print the report shown below on A4' : 'Show the report first'}>Print (A4)</button>
          </div>
          {msg ? <p className="imi-r-msg" data-testid="rep-job" role="status">{msg}</p> : null}
          {err ? <p className="imi-r-err" data-testid="rep-error" role="alert">{err}</p> : null}
          <p className="imi-r-when" style={{ margin: '10px 0 0' }}>
            The figures come from daily totals kept apart from the inspectors&apos; work (last updated {when(opt.data_updated_at)}). A large report is made in the background.
          </p>
        </div>
      )}
      {rep ? <Result rep={rep} /> : null}
    </section>
  );
}

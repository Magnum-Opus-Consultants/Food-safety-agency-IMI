'use client';
// Office website tab "Abattoirs": Louis's design (renderAbattoirs + renderAbattoir, and the register words of renderAbattoirsReal /
// renderAbattoirReal, in IMI website mock-up - DEMO COPY for Department, 6 Nov 2026), on the real server. Contract: ../OFFICE-BUILD-CONTRACT.md
// - The list: GET office/register/list (people.Abattoir + its register profile: registration, species, FSA client, legal grade, REGISTERED
//   capacity and actual average, lines, slaughter days, the FSA people placed, a Department extra, the PEO's determination for game). The
//   working tier and the staffing gap are worked out on the server by the design's own rules (register/staffing.py).
// - One abattoir (go('abattoirs', { code })): GET office/register/abattoirs/<code> (lines, people on site from the current assignments, the vet,
//   the last 30 days per species and a 30-day trend from the report engine's daily totals) and its CARs from the ledger's register.
// - Scope is the server's: head office and the NEO every abattoir, a regional manager and a PEO their provinces, industry its own abattoir.
//   Industry is not shown the "FSA client" column (no FSA commercial flags). Nothing is added across species (Louis, 5 Nov 2026).
import { useEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';
import { DAYS, NcTable, ProvFilter, dShort, fmt, provincesOf, useDeclutter, visibleTo } from './nc';

const TIER_CLASS = { high: 'red', medium: 'amber', low: 'green', none: 'grey' };
const LEGAL_SHORT = { rural: 'Rural', low: 'Low', high: 'High' };
const STATUS_ORDER = ['red', 'amber', 'green', 'na'];

function reqText(o) {
  if (!o) return 'not set';
  const p = [];
  if (o.MI) p.push(`${o.MI} MI`);
  if (o.ME) p.push(`${o.ME} ME`);
  if (o.PME) p.push(`${o.PME} PME II`);
  if (!p.length) p.push('0');
  return p.join(' + ');
}
const dotOf = (s) => (s.status === 'na' ? 'grey' : s.status);

// the small number on the tab: the abattoirs in this person's view (the design's count)
export async function count({ api: call }) {
  const r = await call('office/register/abattoirs');
  return r.status === 200 ? r.data.abattoirs.length : null;
}

export default function AbattoirsPage(props) {
  return props.params && props.params.code ? <AbattoirDetail {...props} code={props.params.code} /> : <AbattoirList {...props} />;
}

function AbattoirList({ view, go }) {
  const [data, setData] = useState(null);
  const [prov, setProv] = useState('');
  const [sort, setSort] = useState('prov');
  const [show, setShow] = useState('all');
  const [q, setQ] = useState('');
  const ref = useRef(null);
  useDeclutter(ref);
  useEffect(() => {
    let alive = true;
    api('office/register/list').then((r) => { if (alive) setData(r.status === 200 ? r.data : { error: r.status }); });
    return () => { alive = false; };
  }, []);
  const showClient = view.key !== 'ind';
  const all = data && !data.error ? data.abattoirs : [];
  const { one } = provincesOf(view, all);
  const pv = one || prov;
  const qq = q.trim().toLowerCase();
  const abs = all.filter((a) => (!pv || a.province === pv) && (!showClient || show === 'all' || (show === 'client' ? a.client : !a.client))
    && (!qq || a.name.toLowerCase().includes(qq) || (a.registration || '').toLowerCase().includes(qq)))
    .sort((x, y) => (sort === 'gap' ? STATUS_ORDER.indexOf(x.staffing.status) - STATUS_ORDER.indexOf(y.staffing.status) : 0)
      || x.province.localeCompare(y.province) || x.name.localeCompare(y.name));
  return (
    <div ref={ref} data-testid="page-abattoirs">
      <h2>Abattoirs</h2><p className="sub">Click a row for the abattoir&apos;s lines, people and 30-day trend. {abs.length} abattoir(s) in this view.</p>
      <div className="toolbar">
        <ProvFilter view={view} abattoirs={all} value={prov} onChange={setProv} />
        <label htmlFor="abSort">Sort</label>
        <select id="abSort" data-testid="ab-sort" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="prov">Province, name</option><option value="gap">Biggest staffing gap first</option>
        </select>
        {showClient ? (
          <>
            <label htmlFor="realShow">Show</label>
            <select id="realShow" data-testid="real-show" value={show} onChange={(e) => setShow(e.target.value)}>
              <option value="all">All on the list</option><option value="client">FSA clients only</option><option value="other">Not FSA clients</option>
            </select>
          </>) : null}
        <label htmlFor="realQ">Search</label>
        <input type="text" id="realQ" data-testid="real-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or registration no." />
      </div>
      <div className="law"><b>Legal grade</b> (rural / low / high throughput) is on the registration certificate, set by the PEO. <b>Working tier</b> (Low / Medium / High) is FSA&apos;s own: red meat up to 20, 21 to 150, above 150 units a day; poultry up to 2 000, 2 001 to 100 000, above 100 000 birds a day, from the REGISTERED capacity on the certificate. <b>Required staff</b> is the guideline baseline applied by the PEO, not a statutory number.<br />{data && data.reg5_note}</div>
      <div className="card scroll" style={{ padding: 0 }}>
        {!data ? <p className="muted" style={{ margin: 12 }}>Loading...</p> : data.error ? <div className="alert" style={{ margin: 12 }} data-testid="ab-error">Could not load the register ({data.error}).</div> : (
          <table className="compact" data-testid="ab-table">
            <thead><tr><th>Abattoir</th><th>Province</th><th>Species</th>{showClient ? <th>FSA client</th> : null}<th>Legal grade</th><th>Working tier</th><th className="n">Registered a day (legal unit sum)</th><th className="n">Actual avg kill a day (legal unit sum)</th><th>Required (guideline)</th><th>Dept. extra</th><th>Actual staff</th><th>Gap</th></tr></thead>
            <tbody>
              {abs.map((a) => {
                const s = a.staffing;
                return (
                  <tr key={a.code} className="click" data-ab={a.code} data-testid={`ab-row-${a.code}`} onClick={() => go('abattoirs', { code: a.code })}>
                    <td><b>{a.name}</b></td>
                    <td>{a.province}</td><td>{a.kind_name}</td>
                    {showClient ? <td>{a.client ? <span className="pill green">Yes</span> : <span className="pill grey">No</span>}</td> : null}
                    <td>{LEGAL_SHORT[a.legal] || <span className="small">not captured yet</span>}{a.legal_note ? <> <span className="pill amber" title={a.legal_note}>reg 5(a)</span></> : null}</td>
                    <td><span className={`pill ${TIER_CLASS[a.tier] || 'grey'}`}>{a.tier_name}</span></td>
                    <td className="n">{a.reg_text}</td>
                    <td className="n">{a.kind === 'G' ? <span className="small">no legal unit for game; per species on the detail page</span> : a.average == null ? <span className="small">not captured yet</span> : `${fmt(a.average)} ${a.word}`}</td>
                    <td>{s.unset ? <span className="small">not set: registered capacity not captured yet</span> : <>{reqText(s.base)}{a.kind === 'G' ? <div className="small">PEO determination</div> : <div className="small">{s.base.vet}</div>}</>}</td>
                    <td>{s.extra ? `+${s.extra.n} ${s.extra.role === 'PME' ? 'PME II' : s.extra.role}` : 'None'}</td>
                    <td>{s.actual_text}</td>
                    <td><span className={`dot ${dotOf(s)}`} />{s.text}</td>
                  </tr>
                );
              })}
              {!abs.length ? <tr data-empty><td colSpan={showClient ? 12 : 11}>No abattoir matches.</td></tr> : null}
            </tbody>
          </table>)}
      </div>
      <div className="small">Gap colours: red = fewer meat inspectors than required; amber = enough inspectors but too few examiners (or no dedicated classifier above 150 units); green = meets. A meat inspector may do an examiner&apos;s work (Scheme s 16.2(b)(i)), so inspectors + examiners are also compared. Rotation and relief staff are shown on the detail page and are decided by the PEO. Abattoirs that are not FSA clients are on the register for reference only.</div>
    </div>
  );
}

// the design's trendSvg: one bar a day; "-" = no slaughter or no record that day
function Trend({ vals, labels, unit, color }) {
  const W = 900; const H = 170; const pl = 56; const pb = 24; const pt = 10; const n = vals.length;
  const max = Math.max(1, ...vals.filter((v) => v != null));
  const bw = (W - pl - 10) / n;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${unit} per day`}>
      {[0, 0.5, 1].map((f) => { const y = pt + (H - pt - pb) * (1 - f); return <g key={f}><line x1={pl} x2={W - 10} y1={y} y2={y} stroke="var(--line)" /><text x={pl - 6} y={y + 4} textAnchor="end">{fmt(max * f, max * f < 10 && f ? 1 : 0)}</text></g>; })}
      {vals.map((v, i) => {
        const x = pl + i * bw + 2;
        const h = v == null ? 0 : (H - pt - pb) * v / max;
        return (
          <g key={i}>
            {v == null ? <text x={x + bw / 2 - 2} y={H - pb - 3} textAnchor="middle" style={{ fontSize: 9 }}>-</text>
              : <rect x={x} y={pt + (H - pt - pb) - h} width={Math.max(2, bw - 4)} height={h} rx="2" fill={color}><title>{labels[i]}: {fmt(v, 2)} {unit}</title></rect>}
            {i % 5 === 0 || i === n - 1 ? <text x={x + (bw - 4) / 2} y={H - 6} textAnchor="middle">{labels[i]}</text> : null}
          </g>
        );
      })}
    </svg>
  );
}

function SplitTable({ rows, testid }) {
  if (!rows.length) return <div className="note">No slaughter recorded.</div>;
  return (
    <div className="scroll">
      <table className="split" data-split data-testid={testid}>
        <thead><tr><th>Species</th><th className="n">Slaughtered (head)</th><th className="n">Dead on arrival</th><th className="n">Carcasses condemned</th><th className="n">Offal condemned (No)</th></tr></thead>
        <tbody>{rows.map((o) => <tr key={o.species} data-sp={o.name}><td>{o.name}</td><td className="n">{fmt(o.head)}</td><td className="n">{fmt(o.doa)}</td><td className="n">{fmt(o.carc)}</td><td className="n">{fmt(o.offal)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

function AbattoirDetail({ code, view, go }) {
  const [a, setA] = useState(null);
  const [ncs, setNcs] = useState(null);
  const [tsp, setTsp] = useState('');
  const ref = useRef(null);
  useDeclutter(ref);
  useEffect(() => {
    let alive = true;
    setA(null); setNcs(null);
    api(`office/register/abattoirs/${encodeURIComponent(code)}`).then((r) => {
      if (!alive) return;
      setA(r.status === 200 ? r.data : { error: r.status });
      if (r.status === 200) {
        api(`cars/register?older=1&abattoir_id=${r.data.abattoir_id}`).then((c) => { if (alive) setNcs(c.status === 200 ? c.data : { error: c.status }); });
      }
    });
    return () => { alive = false; };
  }, [code]);
  const back = <button className="back" data-nav="abattoirs" data-testid="back-abattoirs" onClick={() => go('abattoirs')}>&larr; All abattoirs</button>;
  if (!a) return <div ref={ref}>{back}<p className="muted">Loading...</p></div>;
  if (a.error) return <div ref={ref}>{back}<div className="alert" data-testid="ab-unavailable">Not available for this role.</div></div>;
  const s = a.staffing;
  const ex = s.ex;
  const exWord = ex === 'PME' ? 'PME Level II' : 'Meat examiners';
  const extraOf = (role) => (s.extra && s.extra.role === role ? s.extra.n : 0);
  // staffing from ONE place: the People and designations tab (office/designations/staffing, through the register route): the people
  // DESIGNATED and placed on site against the guideline plus the Department extra
  const rowsSt = !s.unset ? [
    ['Meat inspectors', s.base.MI, extraOf('MI'), s.total.MI, a.client ? s.designated.MI : null],
    [exWord, s.base[ex], extraOf(ex), s.total[ex], a.client ? s.designated[ex] : null],
  ] : [];
  const lowRed = a.kind === 'R' && a.legal === 'low';
  const tr = a.trend;
  const spCode = tr.species.some((x) => x.code === tsp) ? tsp : (tr.species[0] || {}).code;
  const spName = (tr.species.find((x) => x.code === spCode) || {}).name || '';
  const series = (tr.series && tr.series[spCode]) || [];
  const labels = tr.days.map(dShort);
  const ncRows = ncs && !ncs.error ? ncs.rows.filter(visibleTo(view)).sort((x, y) => String(y.date).localeCompare(String(x.date)) || String(y.N2).localeCompare(String(x.N2))) : [];
  return (
    <div ref={ref} data-testid="page-abattoir">
      {back}
      <div className="row">
        <div><h2 data-testid="ab-title">{a.name}</h2><p className="sub">{a.province} · {a.kind_name} · {a.client || view.key === 'ind' ? 'FSA client' : 'Not an FSA client (other assignee): register entry only'}{a.registration ? ` · registration no. ${a.registration}` : ''}</p></div>
        {a.client ? <button className="btn ghost" data-go="daily" data-testid="ab-daily" onClick={() => go('daily', { code: a.code })}>Daily records</button> : null}
      </div>
      <div className="grid g4">
        <div className="card tile"><div className="k">Legal grade (certificate, PEO)</div><div className="v" style={{ fontSize: 22 }}>{a.legal_name}</div>{a.legal_note ? <div className="c">{a.legal_note}</div> : null}</div>
        <div className="card tile"><div className="k">Working tier (FSA)</div><div className="v" style={{ fontSize: 22 }}>{a.tier_name}</div><div className="c">{a.kind === 'G' ? 'No unit is defined for game in the texts read: not banded.' : a.registered == null ? 'Needs the registered capacity on the certificate.' : 'From registered capacity, not from the actual kill.'}</div></div>
        <div className="card tile"><div className="k">Registered capacity a day (legal unit sum)</div><div className="v" style={{ fontSize: 22 }}>{a.reg_text}</div><div className="c">From the registration certificate{a.registration && /made-up/.test(a.registration) ? ' (made-up)' : ''}.</div></div>
        <div className="card tile"><div className="k">Actual average kill a day (legal unit sum)</div>
          {a.kind === 'G' ? <><div className="v" style={{ fontSize: 22 }}>n/a</div><div className="c">No legal unit is defined for game, so game categories are not added together; see each species below.</div></>
            : <><div className="v" style={{ fontSize: 22 }}>{a.average == null ? 'not captured yet' : `${fmt(a.average)} ${a.word}`}</div>
              <div className="c">Legal unit sum per day ({a.kind === 'P' ? '1 bird = 1 unit' : '1 cow, 2 calves, 6 sheep or goats, 4 porkers = 1 unit'}), compared with the registered capacity and the tier.{a.client && a.avg30.days ? ` Last 30 days from daily records: ${fmt(a.avg30.value, 1)} ${a.word} a slaughter day (${a.avg30.days} days).` : ''}</div></>}
        </div>
      </div>
      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card"><h3>Staffing: required against actual</h3>
          {!s.unset ? (
            <div className="scroll"><table className="compact" data-testid="ab-staffing">
              <thead><tr><th>Role</th><th className="n">Guideline</th><th className="n">Dept. extra</th><th className="n">Required</th><th className="n">Actual</th></tr></thead>
              <tbody>
                {rowsSt.map((r) => <tr key={r[0]}><td>{r[0]}</td><td className="n">{r[1]}</td><td className="n">{r[2] ? `+${r[2]}` : '0'}</td><td className="n"><b>{r[3]}</b></td><td className="n">{r[4] == null ? 'n/a' : r[4]}</td></tr>)}
                <tr><td>Veterinarian</td><td colSpan={3}>{s.base.vet}</td><td className="n">{a.client ? a.vet : 'n/a'}</td></tr>
                {s.band && s.band.rot ? <tr><td>Rotation / relief</td><td colSpan={3}>1 meat inspector for rotation (from 101 units); PEO decides</td><td className="n" /></tr> : null}
                {s.band && s.band.cl ? <tr><td>Dedicated classifier</td><td colSpan={3}>Yes, not part of the inspection team (above 150 units)</td><td className="n">{a.client ? s.designated.CL : 'n/a'}</td></tr> : null}
              </tbody>
            </table></div>) : <div className="note" data-testid="ab-staffing-unset">Not set: registered capacity not captured yet. The working tier and the required staff need the REGISTERED capacity on the certificate (set by the PEO).</div>}
          <div style={{ marginTop: 8 }}><span className={`dot ${dotOf(s)}`} /><b>{s.text}</b></div>
          {s.extra ? <div className="warnbox">Department-required extra: +{s.extra.n} {s.extra.role === 'PME' ? 'PME Level II' : 'meat examiner'} · {s.extra.ref} · imposed {s.extra.date} by {s.extra.by} · reason: {s.extra.reason} · review {s.extra.review}. It adds to the guideline; it never replaces it.</div> : null}
          <div className="small">{s.basis} Source: {a.guideline_label}. Guideline applied by the PEO, not a statutory number.</div>
        </div>
        <div className="card"><h3>Lines</h3>
          <div className="scroll"><table data-testid="ab-lines"><thead><tr><th>Line</th><th>Species</th>{lowRed ? <th>Low throughput limit (reg 5)</th> : null}</tr></thead>
            <tbody>{a.lines.map((l) => <tr key={l.no}><td>{l.name}</td><td>{l.species.join(', ')}</td>{lowRed ? <td className="small">{a.reg5_lines[l.no] || ''}</td> : null}</tr>)}
              {!a.lines.length ? <tr><td colSpan={lowRed ? 3 : 2}><span className="small">No line on the register yet.</span></td></tr> : null}</tbody></table></div>
          {lowRed ? <div className="note" data-testid="reg5-note">{a.reg5_note}</div> : null}
          <div className="small">Sheep and goats, and pigs, are always on separate lines and separate rows; they are never added into one line.</div>
          <div className="small" style={{ marginTop: 6 }}>Slaughter days: {a.days.map((d) => DAYS[d]).join(', ')}{a.days.length < 3 ? ' (fewer than 3 days a week: "infrequently slaughtering" under the Scheme)' : ''}.</div>
          <h3 style={{ marginTop: 14 }}>People on site</h3>
          {a.people.length ? (
            <div className="scroll"><table data-testid="ab-people"><thead><tr><th>Name</th><th>Role</th><th>Designation</th></tr></thead>
              <tbody>{a.people.map((p) => <tr key={`${p.role_code}-${p.name}`}><td>{p.name}</td><td>{p.role}</td><td>{p.designation === 'Designated' ? <span className="pill green">Designated</span> : p.designation === 'Awaiting PEO' ? <span className="pill amber">Awaiting PEO</span> : <span className="pill grey">{p.designation}</span>}</td></tr>)}</tbody></table></div>
          ) : <div className="note">No FSA people: {a.client ? 'none placed' : 'another assignee inspects here'}.</div>}
        </div>
      </div>
      {a.client ? (
        <>
          <div className="card" data-testid="ab-split30"><h3>Last 30 days, per species</h3><SplitTable rows={a.split30} testid="ab-split" /><div className="small">Carcass and offal condemnations are kept per species. Nothing is added across species.</div></div>
          <div className="card chart" data-testid="ab-trend">
            <div className="row"><h3>30-day trend for one species</h3>
              <span><label htmlFor="trendSp" className="small">Species </label><select id="trendSp" data-testid="trend-sp" value={spCode || ''} onChange={(e) => setTsp(e.target.value)}>{tr.species.map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}</select></span></div>
            {tr.species.length ? (
              <>
                <h3 style={{ marginTop: 8, fontSize: 16 }}>{spName}: slaughtered a day (head)</h3><Trend vals={series.map((x) => x.head)} labels={labels} unit="head" color="var(--brand)" />
                <h3 style={{ marginTop: 14, fontSize: 16 }}>{spName}: carcass condemnation rate a day (% of head slaughtered)</h3><Trend vals={series.map((x) => x.rate)} labels={labels} unit="%" color="var(--warn)" />
              </>) : <div className="note" data-testid="ab-trend-none">No slaughter recorded in the last 30 days.</div>}
            <div className="small">&quot;-&quot; = no slaughter or no record that day. {dShort(tr.from)} to {dShort(tr.to)}, from the daily records (Production head counts and condemnations).</div>
          </div>
        </>) : null}
      <div className="card"><h3>Non-compliances here</h3>
        {!ncs ? <p className="muted">Loading...</p> : ncs.error ? <div className="alert">Could not load the non-compliances ({ncs.error}).</div>
          : ncRows.length ? <NcTable rows={ncRows} provOf={() => a.province} go={go} hours={ncs.correction_window_hours} /> : <div className="ok">None recorded.</div>}
      </div>
    </div>
  );
}

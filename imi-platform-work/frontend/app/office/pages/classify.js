'use client';
// Office website tab "Classification and APS": Louis's design (renderClassify / renderClassifyReal in IMI website mock-up - DEMO COPY for
// Department, 6 Nov 2026), on the real server (backend/classification). Contract: ../OFFICE-BUILD-CONTRACT.md
// What the design shows as made-up figures is stored here as a month's RETURN per abattoir: the cattle classified A, AB, B, C with the
// classifier (and, FSA internal, the classifier's evaluation), and the APS deviations of each poultry FSA client. A change is a new return
// with its reason; the earlier one stays in the history. Who may enter: the server says (classification.write: head office, IMI manager,
// regional manager and assistant); the PEO, the NEO, industry, the vet and the CEO read only.
import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../lib/web-api';

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function fmt(n, d) { return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }).replace(/[\u00a0\u202f]/g, ' '); }
function stamp(iso) { if (!iso) return ''; const m = String(iso).match(/^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/); return m ? `${Number(m[3])} ${MON[Number(m[2]) - 1]} ${m[1]} ${m[4]}` : iso; }
function whole(t) { const s = String(t ?? '').trim().replace(/\s/g, ''); return /^\d{1,7}$/.test(s) ? Number(s) : null; }
function nextMonths(n) {
  const d = new Date(); const out = [];
  for (let i = 0; i < n; i++) { const x = new Date(d.getFullYear(), d.getMonth() + i, 1); out.push([`${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}`, `${MON[x.getMonth()]} ${x.getFullYear()}`]); }
  return out;
}
const CLS_EMPTY = { slaughtered: '', a: '', ab: '', b: '', c: '', classifier: '', due: '', reason: '' };
const APS_EMPTY = { quality: '', brine: '', labelling: '', signed: '', reason: '' };

function EnterReturn({ data, setNote, reload }) {
  const [what, setWhat] = useState('cls');
  const [code, setCode] = useState('');
  const [f, setF] = useState(CLS_EMPTY);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const list = (what === 'cls' ? data.classification.rows.filter((r) => r.has_cattle) : data.aps.rows).filter((r) => r.can_enter);
  const row = list.find((r) => r.code === code) || null;
  const cur = row ? row.current : null;
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  useEffect(() => {   // a chosen abattoir with a return this month: its figures to change; without one: empty (cattle from the daily records)
    setMsg('');
    if (!row) { setF(what === 'cls' ? CLS_EMPTY : APS_EMPTY); return; }
    if (what === 'cls') {
      setF(cur ? { slaughtered: String(cur.slaughtered), a: String(cur.a), ab: String(cur.ab), b: String(cur.b), c: String(cur.c), classifier: cur.classifier, due: cur.evaluation_due || '', reason: '' }
        : { ...CLS_EMPTY, slaughtered: row.daily_records_cattle != null ? String(row.daily_records_cattle) : '' });
    } else {
      setF(cur ? { quality: String(cur.quality), brine: String(cur.brine), labelling: String(cur.labelling), signed: cur.check_sheet_signed ? 'yes' : 'no', reason: '' } : APS_EMPTY);
    }
  }, [what, code, data]);   // eslint-disable-line react-hooks/exhaustive-deps
  const nums = what === 'cls' ? ['slaughtered', 'a', 'ab', 'b', 'c'].map((k) => whole(f[k])) : [];
  const sum = what === 'cls' && nums.slice(1).every((n) => n !== null) ? nums[1] + nums[2] + nums[3] + nums[4] : null;
  async function save() {
    setMsg('');
    if (!row) { setMsg('Choose the abattoir.'); return; }
    let body; let path;
    if (what === 'cls') {
      if (nums.some((n) => n === null)) { setMsg('Type the cattle slaughtered and A, AB, B and C as whole numbers.'); return; }
      body = { abattoir_code: row.code, month: data.month, slaughtered: nums[0], a: nums[1], ab: nums[2], b: nums[3], c: nums[4], classifier: f.classifier.trim() };
      if (data.show_evaluations) body.evaluation_due = f.classifier.trim() ? f.due : '';
      path = 'office/classification/returns/new';
    } else {
      const v = ['quality', 'brine', 'labelling'].map((k) => whole(f[k]));
      if (v.some((n) => n === null)) { setMsg('Type the three deviation counts as whole numbers.'); return; }
      if (!f.signed) { setMsg('Say whether the check sheet is signed.'); return; }
      body = { abattoir_code: row.code, month: data.month, quality: v[0], brine: v[1], labelling: v[2], check_sheet_signed: f.signed === 'yes' };
      path = 'office/classification/aps/new';
    }
    if (cur) { body.replaces = cur.return_id; body.reason = f.reason; }
    setBusy(true);
    const r = await api(path, { method: 'POST', body });
    setBusy(false);
    if (r.status === 201) { setNote(`${cur ? 'Return changed' : 'Return saved'} for ${row.name}, ${data.month_label}.`); setCode(''); reload(); return; }
    setMsg(r.data.detail || (r.status === 403 ? 'You may not enter a return for this abattoir.' : 'The return was not saved.'));
  }
  return (
    <div className="card" data-testid="cls-enter"><h3>Enter or change a return, {data.month_label}</h3>
      <div className="form grid g3">
        <div><label htmlFor="clsWhat">Return</label>
          <select id="clsWhat" data-testid="cls-enter-what" value={what} onChange={(e) => { setWhat(e.target.value); setCode(''); }}>
            <option value="cls">Classification (cattle, red meat)</option><option value="aps">Product standards (APS, poultry)</option></select></div>
        <div><label htmlFor="clsAb">Abattoir</label>
          <select id="clsAb" data-testid="cls-enter-abattoir" value={code} onChange={(e) => setCode(e.target.value)}>
            <option value="">Choose the abattoir</option>
            {list.map((r) => <option key={r.code} value={r.code}>{r.name}{r.current ? ' (on file: change it)' : ''}</option>)}
          </select></div>
      </div>
      {row && cur ? <div className="warnbox" data-testid="cls-enter-change">A return for {data.month_label} is on file (entered by {cur.entered_by}, {stamp(cur.entered_at)}). Saving makes a new return with your reason; the old one stays in the history.</div> : null}
      {row && what === 'cls' ? (
        <>
          <div className="form grid g3">
            <div><label htmlFor="clsN">Cattle slaughtered</label><input type="text" inputMode="numeric" id="clsN" data-testid="cls-enter-n" value={f.slaughtered} onChange={(e) => set('slaughtered', e.target.value)} />
              {row.daily_records_cattle != null ? <div className="small">Daily records: {fmt(row.daily_records_cattle)}</div> : <div className="small">No cattle count in the daily records for the month.</div>}</div>
            {[['a', 'A (no permanent incisors)'], ['ab', 'AB (1 to 2)'], ['b', 'B (3 to 6)'], ['c', 'C (more than 6)']].map(([k, l]) => (
              <div key={k}><label htmlFor={`cls_${k}`}>{l}</label><input type="text" inputMode="numeric" id={`cls_${k}`} data-testid={`cls-enter-${k}`} value={f[k]} onChange={(e) => set(k, e.target.value)} /></div>))}
          </div>
          <div className="calc" data-testid="cls-enter-check">A + AB + B + C = {sum === null ? '…' : fmt(sum)}{nums[0] !== null && sum !== null ? (sum === nums[0] ? ` = cattle slaughtered (${fmt(nums[0])})` : ` ≠ cattle slaughtered (${fmt(nums[0])})`) : ''}</div>
          <div className="form grid g3">
            <div><label htmlFor="clsWho">Classifier (FSA; empty = the abattoir&apos;s own)</label><input type="text" id="clsWho" data-testid="cls-enter-classifier" value={f.classifier} onChange={(e) => set('classifier', e.target.value)} /></div>
            {data.show_evaluations ? (
              <div><label htmlFor="clsDue">Classifier evaluation due (twice a year)</label>
                <select id="clsDue" data-testid="cls-enter-due" value={f.due} disabled={!f.classifier.trim()} onChange={(e) => set('due', e.target.value)}>
                  <option value="">Not set</option>
                  {[...new Set([...(f.due ? [f.due] : []), ...nextMonths(18).map((m) => m[0])])].map((v) => { const [y, m] = v.split('-'); return <option key={v} value={v}>{MON[Number(m) - 1]} {y}</option>; })}
                </select></div>) : null}
          </div>
        </>
      ) : row ? (
        <div className="form grid g3">
          {[['quality', 'Quality deviations'], ['brine', 'Brine injection deviations'], ['labelling', 'Labelling deviations']].map(([k, l]) => (
            <div key={k}><label htmlFor={`aps_${k}`}>{l}</label><input type="text" inputMode="numeric" id={`aps_${k}`} data-testid={`aps-enter-${k}`} value={f[k]} onChange={(e) => set(k, e.target.value)} /></div>))}
          <div><label htmlFor="apsSigned">Check sheet signed</label>
            <select id="apsSigned" data-testid="aps-enter-signed" value={f.signed} onChange={(e) => set('signed', e.target.value)}><option value="">Choose</option><option value="yes">Yes</option><option value="no">Waiting</option></select></div>
        </div>
      ) : null}
      {row && cur ? <div className="form"><label htmlFor="clsWhy">Why it changes</label><textarea id="clsWhy" data-testid="cls-enter-reason" value={f.reason} onChange={(e) => set('reason', e.target.value)} /></div> : null}
      {msg ? <div className="alert" role="alert" data-testid="cls-enter-msg">{msg}</div> : null}
      <div className="row" style={{ justifyContent: 'flex-start', marginTop: 12 }}>
        <button className="btn" data-testid="cls-save" disabled={busy || !row} onClick={save}>{busy ? 'Saving...' : cur ? 'Save the change' : 'Save the return'}</button>
      </div>
    </div>
  );
}

function Changes({ rows, kind }) {
  const changed = rows.filter((r) => r.current && r.history.length);
  if (!changed.length) return null;
  const line = (v) => (kind === 'cls' ? `cattle ${fmt(v.slaughtered)}: A ${fmt(v.a)}, AB ${fmt(v.ab)}, B ${fmt(v.b)}, C ${fmt(v.c)}${v.classifier ? `, classifier ${v.classifier}` : ''}`
    : `quality ${v.quality}, brine injection ${v.brine}, labelling ${v.labelling}, check sheet ${v.check_sheet_signed ? 'signed' : 'waiting'}`);
  return (
    <details data-testid={`${kind}-changes`}><summary>Changes this month ({changed.length})</summary>
      <ul className="hist">{changed.map((r) => (
        <li key={r.code}><b>{r.name}</b>Now: {line(r.current)} (changed by {r.current.entered_by}, {stamp(r.current.entered_at)}: {r.current.change_reason})
          {r.history.map((v) => <div key={v.return_id} className="small">Before: {line(v)} (entered by {v.entered_by}, {stamp(v.entered_at)}{v.change_reason ? `; ${v.change_reason}` : ''})</div>)}</li>))}</ul>
    </details>
  );
}

export default function ClassifyPage({ view, setNote }) {
  const [month, setMonth] = useState('');
  const [data, setData] = useState(null);
  const load = useCallback(async (m) => {
    const r = await api(`office/classification/overview${m ? `?month=${m}` : ''}`);
    setData(r.status === 200 ? r.data : { error: r.status });
  }, []);
  useEffect(() => { load(month); }, [load, month]);

  if (!data) return <p className="small">Loading...</p>;
  if (data.error) {
    return <div className="card" data-testid="page-classify"><h2>Classification and product standards (APS)</h2>{data.error === 403 ? <p>Classification and APS is not shown to {view.name}.</p> : <div className="alert">The classification data could not be read ({data.error}).</div>}</div>;
  }
  const cls = data.classification.rows.filter((r) => r.current && r.current.slaughtered > 0);
  const clsMissing = data.classification.rows.filter((r) => r.has_cattle && !r.current);
  const pol = data.aps.rows;
  const showEv = data.show_evaluations;
  return (
    <div data-testid="page-classify">
      <h2>Classification and product standards (APS)</h2><p className="sub">Both are in scope (Louis). The same FSA staff do both, and the monthly package has an IMI part and an APS part. Field lists are a proposal from the existing report forms, waiting for corrections.</p>
      <div className="toolbar"><label htmlFor="clsMonth">Month</label>
        <select id="clsMonth" data-testid="cls-month" value={data.month} onChange={(e) => setMonth(e.target.value)}>
          {data.months.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
        </select></div>
      <div className="card"><h3>Classification: cattle classified, {data.month_label}</h3>
        {cls.length ? (
          <>
            <div className="scroll"><table data-testid="cls-table"><thead><tr><th>Abattoir</th><th className="n">Cattle slaughtered</th><th className="n">A</th><th className="n">AB</th><th className="n">B</th><th className="n">C</th><th>Classifier</th>{showEv ? <th>Classifier evaluation (twice a year)</th> : null}</tr></thead>
              <tbody>{cls.map((r) => { const c = r.current; const dr = r.daily_records_cattle; return (
                <tr key={r.code} data-ab={r.code}><td>{r.name}</td>
                  <td className="n">{fmt(c.slaughtered)}{dr != null && dr !== c.slaughtered ? <div><span className="pill amber" title="Cattle slaughtered according to the daily records">daily records: {fmt(dr)}</span></div> : null}</td>
                  <td className="n">{fmt(c.a)}</td><td className="n">{fmt(c.ab)}</td><td className="n">{fmt(c.b)}</td><td className="n">{fmt(c.c)}</td>
                  <td>{c.classifier ? c.classifier : <span className="small">abattoir&apos;s own (not FSA)</span>}</td>
                  {showEv ? <td>{c.classifier ? (c.evaluation_due_label ? `Due ${c.evaluation_due_label}` : <span className="small">not set</span>) : '-'}</td> : null}
                </tr>); })}</tbody></table></div>
            {showEv ? null : <div className="small">Classifier evaluations are FSA internal records and are not shown for this role.</div>}
            <div className="calc">Check per row: A + AB + B + C = cattle slaughtered (from the daily records).</div>
          </>
        ) : <div className="note">No red meat FSA client with cattle in this view.</div>}
        {clsMissing.length ? <div className="small" data-testid="cls-missing">No return for {data.month_label} yet: {clsMissing.map((r) => r.name).join(', ')}.</div> : null}
        <Changes rows={data.classification.rows} kind="cls" />
        <div className="small">Age classes by permanent incisors: A none, AB 1 to 2, B 3 to 6, C more than 6. Separate tables would follow for sheep and goats, and for pigs; fat codes and queries are still to add.</div></div>
      <div className="card"><h3>Product standards (APS, poultry): deviations, {data.month_label}</h3>
        {pol.length ? (
          <div className="scroll"><table data-testid="aps-table"><thead><tr><th>Abattoir</th><th className="n">Quality deviations</th><th className="n">Brine injection deviations</th><th className="n">Labelling deviations</th><th>Check sheet signed</th></tr></thead>
            <tbody>{pol.map((r) => { const c = r.current; return (
              <tr key={r.code} data-ab={r.code}><td>{r.name}</td>
                {c ? <><td className="n">{c.quality}</td><td className="n">{c.brine}</td><td className="n">{c.labelling}</td><td>{c.check_sheet_signed ? <span className="pill green">Yes</span> : <span className="pill amber">Waiting</span>}</td></>
                  : <><td className="n">&ndash;</td><td className="n">&ndash;</td><td className="n">&ndash;</td><td><span className="pill grey">No return yet</span></td></>}
              </tr>); })}</tbody></table></div>
        ) : <div className="note">No poultry FSA client in this view.</div>}
        <Changes rows={pol} kind="aps" />
        <div className="small">In the daily inspector report, one extra tick-box asks &quot;classification or APS issue today?&quot;.</div></div>
      {data.can_enter ? <EnterReturn data={data} setNote={setNote} reload={() => load(data.month)} /> : null}
    </div>
  );
}

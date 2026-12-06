'use client';
// Office website tab "Hygiene (HAS)": Louis's design (renderHas / renderHasReal in IMI website mock-up - DEMO COPY for Department, 6 Nov 2026),
// on the real server (backend/has). Contract: ../OFFICE-BUILD-CONTRACT.md
// FSA has no access to the HAS system (foodsafetyaudits.co.za) yet, so an audit is typed here from the HAS report and the platform does the
// arithmetic (the design's calculator, exactly: hasResult). The import from the HAS system has its marked place (backend/has/importer.py and
// the "Where this comes from" card) and is not built. Who may enter: the server says (has.write: head office, IMI manager, regional manager
// and assistant); the PEO, the NEO, industry, the vet and the CEO read only.
// The frame mounts every section at sign-in and keeps it (hidden when not shown): this page reads its data once on mount, never polls,
// and its element ids start with has so they never clash with another section's.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../../../lib/web-api';
import { PROVINCES } from '../views';

// The design's HAS_CATS (red meat form VPH-HAS01): letter, name, weight, example value. The server sends the same form (has/scoring.py).
const HAS_CATS = [['A', 'Transport and ante-mortem', 0.09, 96], ['B', 'Slaughtering and dressing', 0.13, 94], ['C', 'Meat inspection', 0.13, 97], ['D', 'Chilling and dispatch', 0.13, 95], ['E', 'Offal processing', 0.08, 92], ['F', 'Sanitation', 0.09, 96], ['G', 'Personnel', 0.08, 98], ['H', 'Waste management', 0.08, 93], ['I', 'Structural requirements', 0.08, 90], ['J', 'Hygiene management', 0.11, 95]];
const OVERDUE_DAYS = 92;
const EPS = 1e-9;   // the 95 and 70 thresholds: ten categories of 95,00 add up to 94.99999999999999 in floats; the design's words say that is Gold
const SP_NAME = { R: 'Red meat', P: 'Poultry', G: 'Game', O: 'Ostrich' };
const HAS_PILL = { gold: ['green', 'Gold'], below: ['amber', 'Below Gold'], low: ['red', 'Below 70 %'], none: ['grey', 'No HAS received'], form: ['grey', 'Form to confirm'], unrated: ['grey', 'Final score only'] };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const RATES = [['gold', 'Gold'], ['below', 'Below Gold'], ['unrated', 'Final score only (poultry)'], ['low', 'Below 70 %'], ['overdue', 'Overdue'], ['none', 'No HAS received'], ['form', 'Form to confirm']];

// the design's helpers
export function fmt(n, d) { return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }).replace(/[\u00a0\u202f]/g, ' '); }
export function hasResult(sc) { const final = HAS_CATS.reduce((t, c, i) => t + sc[i] * c[2], 0); const gold = final >= 95 - EPS && sc.every((v) => v >= 95 - EPS); return { final, gold }; }
function parseScore(text) { const v = parseFloat(String(text).replace(',', '.')); return Number.isNaN(v) ? 0 : Math.max(0, Math.min(100, v)); }   // the design's calculator
const STRICT = /^\d{1,3}([.,]\d{1,2})?$/;
function strictScore(text) { const t = String(text || '').trim(); if (!STRICT.test(t)) return null; const v = Number(t.replace(',', '.')); return v >= 0 && v <= 100 ? v : null; }
function dateWords(iso) { if (!iso) return ''; const [y, m, d] = iso.split('-').map(Number); return `${d} ${MON[m - 1]} ${y}`; }
function hasCell(v) { if (v == null) return <span className="hc n">&ndash;</span>; const c = v >= 95 ? 'g' : v >= 90 ? 'l' : v >= 70 ? 'a' : 'r'; return <span className={`hc ${c}`}>{fmt(v, 1)}</span>; }
function Pill({ k }) { const p = HAS_PILL[k] || HAS_PILL.none; return <span className={`pill ${p[0]}`}>{p[1]}</span>; }
function hasAvg(list) { return list.length ? fmt(list.reduce((t, r) => t + r.final, 0) / list.length, 2) : 'n/a'; }
function rateKey(x) { return x.st !== 'ok' ? x.st : x.rating; }
function stamp(iso) { if (!iso) return ''; const m = String(iso).match(/^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)/); return m ? `${dateWords(m[1])} ${m[2]}` : iso; }
function todayIso() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }

// the design's row object (hasFeed) from a server row
function feedRow(r) {
  const a = { id: r.code, name: r.name, prov: r.province, sp: r.species };
  if (r.status !== 'ok' || !r.audit) return { a, st: r.status, row: r };
  const au = r.audit;
  return { a, st: 'ok', row: r, final: au.final, gold: au.gold, rating: au.rating, overdue: au.overdue, date: au.audit_date,
    cats: au.categories ? au.categories.map((c) => c.score) : null };
}

function Calculator() {
  const [texts, setTexts] = useState(() => HAS_CATS.map((c) => fmt(c[3], 2)));
  const sc = texts.map(parseScore);
  const r = hasResult(sc);
  return (
    <div className="card" data-testid="has-calc"><h3>Score calculator: red meat form VPH-HAS01 (example values)</h3>
      {HAS_CATS.map((c, i) => (
        <div className="hasrow" key={c[0]}><label htmlFor={`has_${i}`}>{c[0]}. {c[1]}</label>
          <input type="text" inputMode="decimal" id={`has_${i}`} data-testid={`has-calc-${c[0]}`} value={texts[i]}
            onChange={(e) => { const t = [...texts]; t[i] = e.target.value; setTexts(t); }}
            onBlur={() => { const t = [...texts]; t[i] = fmt(parseScore(texts[i]), 2); setTexts(t); }} />
          <span className="small">weight {fmt(c[2], 2)}</span></div>
      ))}
      <div className="tile" style={{ marginTop: 12, paddingLeft: 12 }}><div className="k">Final score (sum of score × weight)</div><div className="v" data-testid="has-final">{fmt(r.final, 2)}</div>
        <div className="c">{r.gold ? <><span className="pill green">Gold</span> final and every category 95 or higher</> : <><span className="pill amber">Not Gold</span> Silver or Bronze: the cut-off between them is not written in the forms (to confirm)</>}</div></div>
      <div className="calc" data-testid="has-calc-line">{HAS_CATS.map((c, i) => `${fmt(sc[i], 2)}×${fmt(c[2], 2)}`).join(' + ')} = {fmt(r.final, 2)}</div>
      <button className="btn ghost small" data-has-reset style={{ marginTop: 8 }} onClick={() => setTexts(HAS_CATS.map((c) => fmt(c[3], 2)))}>Reset example values</button>
      <div className="small">Weights add to 1,00. The form version is stored with every score because the weights changed between the 2018 and later forms. Poultry (11 categories, A to K) works the same way.</div></div>
  );
}

const EMPTY_FORM = { code: '', date: '', assessor: '', verified: '', ref: '', scores: HAS_CATS.map(() => ''), final: '', reason: '', replaces: null, replacesWhat: '' };

function EnterAudit({ rows, form, setForm, onSaved }) {
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const can = rows.filter((r) => r.can_enter);
  const ab = can.find((r) => r.code === form.code) || null;
  const red = ab && ab.species === 'R';
  const vals = form.scores.map(strictScore);
  const allOk = vals.every((v) => v !== null);
  const r = allOk ? hasResult(vals) : null;
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  async function save() {
    setMsg('');
    if (!ab) { setMsg('Choose the abattoir.'); return; }
    if (red && !allOk) { setMsg('Type every category score, A to J: from 0 to 100, with at most two decimals.'); return; }
    if (!red && strictScore(form.final) === null) { setMsg('Type the final score: from 0 to 100, with at most two decimals.'); return; }
    const body = { abattoir_code: ab.code, audit_date: form.date, assessor: form.assessor, verified_by: form.verified, source_reference: form.ref };
    if (red) body.scores = Object.fromEntries(HAS_CATS.map((c, i) => [c[0], String(form.scores[i]).trim().replace(',', '.')]));
    else body.final = String(form.final).trim().replace(',', '.');
    if (form.replaces) { body.replaces = form.replaces; body.reason = form.reason; }
    setBusy(true);
    const res = await api('office/has/audits/new', { method: 'POST', body });
    setBusy(false);
    if (res.status === 201) { onSaved(res.data.audit, ab); return; }
    setMsg(res.data.detail || (res.status === 403 ? 'You may not enter an audit for this abattoir.' : 'The audit was not saved.'));
  }
  return (
    <div className="card" data-testid="has-enter"><h3>{form.replaces ? 'Correct an audit' : 'Enter an audit from the HAS report'}</h3>
      <p className="small">Typed from the signed-off HAS report until the HAS system is connected. The assessor's scores go in as they are on the report; the platform does the arithmetic and stores the form and every weight with the scores.</p>
      {form.replaces ? <div className="warnbox" data-testid="has-correcting">Correcting the audit {form.replacesWhat}. The old entry stays in the history, marked as replaced.</div> : null}
      <div className="form grid g3">
        <div><label htmlFor="hasEAb">Abattoir</label>
          <select id="hasEAb" data-testid="has-enter-ab" value={form.code} disabled={!!form.replaces} onChange={(e) => set('code', e.target.value)}>
            <option value="">Choose the abattoir</option>
            {can.map((x) => <option key={x.code} value={x.code}>{x.name} ({SP_NAME[x.species]})</option>)}
          </select></div>
        <div><label htmlFor="hasEDate">Audit date</label><input type="date" id="hasEDate" data-testid="has-enter-date" max={todayIso()} value={form.date} onChange={(e) => set('date', e.target.value)} /></div>
        <div><label htmlFor="hasERef">HAS report number</label><input type="text" id="hasERef" data-testid="has-enter-ref" value={form.ref} onChange={(e) => set('ref', e.target.value)} /></div>
        <div><label htmlFor="hasEWho">Who audited (assessor)</label><input type="text" id="hasEWho" data-testid="has-enter-assessor" value={form.assessor} onChange={(e) => set('assessor', e.target.value)} /></div>
        <div><label htmlFor="hasEVer">Who verified</label><input type="text" id="hasEVer" data-testid="has-enter-verified" value={form.verified} onChange={(e) => set('verified', e.target.value)} /></div>
      </div>
      {ab && red ? (
        <div data-testid="has-enter-scores">
          <div className="lbl2">Category scores, red meat form VPH-HAS01</div>
          {HAS_CATS.map((c, i) => (
            <div className="hasrow" key={c[0]}><label htmlFor={`hasE_${i}`}>{c[0]}. {c[1]}</label>
              <input type="text" inputMode="decimal" id={`hasE_${i}`} data-testid={`has-enter-${c[0]}`} value={form.scores[i]}
                onChange={(e) => { const s = [...form.scores]; s[i] = e.target.value; set('scores', s); }} />
              <span className="small">weight {fmt(c[2], 2)}</span></div>
          ))}
          <div className="tile" style={{ marginTop: 12, paddingLeft: 12 }}><div className="k">Final score (sum of score × weight)</div>
            <div className="v" data-testid="has-enter-final">{r ? fmt(r.final, 2) : '–'}</div>
            <div className="c">{!r ? 'Type every category score, A to J.' : r.final < 70 - EPS ? <><span className="pill red">Below 70 %</span> flagged in the monthly pack</> : r.gold ? <><span className="pill green">Gold</span> final and every category 95 or higher</> : <><span className="pill amber">Not Gold</span> Silver or Bronze: the cut-off between them is not written in the forms (to confirm)</>}</div></div>
          {r ? <div className="calc">{HAS_CATS.map((c, i) => `${fmt(vals[i], 2)}×${fmt(c[2], 2)}`).join(' + ')} = {fmt(r.final, 2)}</div> : null}
        </div>
      ) : ab ? (
        <div className="form"><label htmlFor="hasEFinal">Final score (poultry: the final score only)</label>
          <input type="text" inputMode="decimal" id="hasEFinal" data-testid="has-enter-final-poultry" value={form.final} onChange={(e) => set('final', e.target.value)} />
          <div className="small">Poultry is not rated Gold or Below Gold until the poultry categories and weights are confirmed.</div></div>
      ) : null}
      {form.replaces ? <div className="form"><label htmlFor="hasEWhy">Why it is corrected</label><textarea id="hasEWhy" data-testid="has-enter-reason" value={form.reason} onChange={(e) => set('reason', e.target.value)} /></div> : null}
      {msg ? <div className="alert" role="alert" data-testid="has-enter-msg">{msg}</div> : null}
      <div className="row" style={{ justifyContent: 'flex-start', marginTop: 12 }}>
        <button className="btn" data-testid="has-save" disabled={busy} onClick={save}>{busy ? 'Saving...' : form.replaces ? 'Save the correction' : 'Save the audit'}</button>
        {form.replaces || form.code ? <button className="btn ghost" data-testid="has-enter-clear" onClick={() => { setMsg(''); setForm(EMPTY_FORM); }}>{form.replaces ? 'Cancel the correction' : 'Clear'}</button> : null}
      </div>
    </div>
  );
}

function History({ rows, code, setCode, onCorrect, reloadKey, onChanged }) {
  const [h, setH] = useState(null);
  const [withdrawFor, setWithdrawFor] = useState(null);
  const [why, setWhy] = useState('');
  const [msg, setMsg] = useState('');
  useEffect(() => {
    let alive = true;
    setH(null); setWithdrawFor(null); setMsg('');
    if (!code) return undefined;
    api(`office/has/abattoirs/${encodeURIComponent(code)}/audits`).then((r) => { if (alive) setH(r.status === 200 ? r.data : { error: r.status }); });
    return () => { alive = false; };
  }, [code, reloadKey]);
  async function withdraw(id) {
    setMsg('');
    const r = await api(`office/has/audits/${id}/withdraw`, { method: 'POST', body: { reason: why } });
    if (r.status === 200) { setWithdrawFor(null); setWhy(''); onChanged('The audit was withdrawn; it stays in the history.'); return; }
    setMsg(r.data.detail || 'The audit was not withdrawn.');
  }
  const can = h && h.abattoir && h.abattoir.can_enter;
  const latestId = h && h.audits ? (h.audits.find((a) => a.status === 'current') || {}).audit_id : null;   // newest audit date first
  return (
    <div className="card" data-testid="has-history"><h3>Audits on file for one abattoir</h3>
      <div className="toolbar"><label htmlFor="hasHistAb">Abattoir</label>
        <select id="hasHistAb" data-testid="has-history-ab" value={code} onChange={(e) => setCode(e.target.value)}>
          <option value="">Choose an abattoir</option>
          {rows.map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}
        </select></div>
      {!code ? <div className="note">Choose an abattoir to see every audit on file for it: date, scores, who audited and verified, the HAS report number, who typed it and when, and any correction or withdrawal.</div>
        : !h ? <p className="small">Loading...</p>
          : h.error ? <div className="alert">The audits could not be read ({h.error}).</div>
            : !h.audits.length ? <div className="note">{h.abattoir.species === 'G' || h.abattoir.species === 'O' ? 'Form to confirm: the HAS form for game and ostrich is not confirmed, so nothing is entered.' : 'No HAS received: no audit is on file for this abattoir.'}</div>
              : (
                <div className="scroll"><table className="compact" data-testid="has-history-table"><thead><tr><th>Audit date</th><th className="n">Final %</th><th>Rating</th>{h.abattoir.species === 'R' ? HAS_CATS.map((c) => <th className="n" key={c[0]} title={c[1]}>{c[0]}</th>) : null}<th>Who audited</th><th>Who verified</th><th>HAS report number</th><th>Typed by</th><th>Status</th></tr></thead>
                  <tbody>{h.audits.map((au) => (
                    <tr key={au.audit_id} data-audit={au.audit_id} data-status={au.status}>
                      <td>{dateWords(au.audit_date)}{au.status === 'current' && au.overdue ? <> <span className="pill red">Overdue</span></> : null}</td>
                      <td className="n">{fmt(au.final, 2)}</td><td><Pill k={au.rating} /></td>
                      {h.abattoir.species === 'R' ? HAS_CATS.map((c, i) => <td className="n" key={c[0]}>{hasCell(au.categories ? au.categories[i].score : null)}</td>) : null}
                      <td>{au.assessor}</td><td>{au.verified_by || <span className="small">not given</span>}</td><td>{au.source_reference}</td>
                      <td className="small">{au.entered_by}<br />{stamp(au.entered_at)}{au.replaces ? <><br />Correction: {au.change_reason}</> : null}</td>
                      <td>{au.status === 'current' ? (au.audit_id === latestId ? <span className="pill green">Latest: the one shown above</span> : <span className="pill grey">Earlier audit</span>) : au.status === 'replaced' ? <span className="pill grey">Replaced by a correction</span> : <><span className="pill red">Withdrawn</span><div className="small">{au.withdrawn_by}, {stamp(au.withdrawn_at)}: {au.withdrawn_reason}</div></>}
                        {can && au.status === 'current' ? (
                          <div className="row" style={{ justifyContent: 'flex-start', marginTop: 6 }}>
                            <button className="btn ghost small" data-testid="has-correct" onClick={() => onCorrect(h.abattoir, au)}>Correct</button>
                            <button className="btn ghost small" data-testid="has-withdraw" onClick={() => { setWithdrawFor(au.audit_id); setWhy(''); setMsg(''); }}>Withdraw</button>
                          </div>) : null}
                        {withdrawFor === au.audit_id ? (
                          <div className="form" data-testid="has-withdraw-form"><label htmlFor="hasWhy">Why it is withdrawn</label><textarea id="hasWhy" data-testid="has-withdraw-reason" value={why} onChange={(e) => setWhy(e.target.value)} />
                            <div className="row" style={{ justifyContent: 'flex-start', marginTop: 6 }}><button className="btn small" data-testid="has-withdraw-go" onClick={() => withdraw(au.audit_id)}>Withdraw the audit</button><button className="btn ghost small" onClick={() => setWithdrawFor(null)}>Keep it</button></div></div>) : null}
                      </td>
                    </tr>))}</tbody></table></div>)}
      {msg ? <div className="alert" role="alert">{msg}</div> : null}
      <div className="small">An audit is never changed or deleted. A correction is a new entry with its reason; the one it replaces stays here. The tables above show the latest audit date that is not replaced or withdrawn.</div>
    </div>
  );
}

export default function HasPage({ view, go, params, setNote }) {
  const [data, setData] = useState(null);
  const [prov, setProv] = useState('');
  const [sp, setSp] = useState('');
  const [rate, setRate] = useState('');
  const [histCode, setHistCode] = useState(params && params.code ? params.code : '');
  const [reloadKey, setReloadKey] = useState(0);
  const [form, setForm] = useState(EMPTY_FORM);

  const load = useCallback(async () => {
    const r = await api('office/has/overview');
    setData(r.status === 200 ? r.data : { error: r.status });
  }, []);
  useEffect(() => { load(); }, [load]);                     // once, when the frame mounts the section (right after sign-in); no polling
  const wantCode = params && params.code;
  useEffect(() => { if (wantCode) setHistCode(wantCode); }, [wantCode]);   // go('has', { code }) opens that abattoir's audits

  const rows = useMemo(() => (data && data.abattoirs) || [], [data]);
  const extraProv = useMemo(() => [...new Set(rows.map((r) => r.province))].filter((p) => !PROVINCES.includes(p)).sort(), [rows]);
  const allProv = [...PROVINCES, ...extraProv];
  // the design's scopeProvinces(): industry and the vet see the provinces of their own abattoirs; the regional manager and the PEO theirs
  const scopeProv = view.own || view.key === 'vet' ? [...new Set(rows.map((r) => r.province))] : view.provinces || allProv;
  const one = scopeProv.length === 1;
  const provSel = one ? scopeProv[0] : prov;

  if (!data) return <p className="small">Loading...</p>;
  if (data.error) {
    return <div className="card" data-testid="page-has"><h2>Hygiene assessment (HAS)</h2>{data.error === 403 ? <p>Hygiene (HAS) is not shown to {view.name}.</p> : <div className="alert">The HAS data could not be read ({data.error}).</div>}</div>;
  }

  const all = rows.map(feedRow);
  const feed = all.filter((x) => !provSel || x.a.prov === provSel);
  const ok = feed.filter((x) => x.st === 'ok'); const red = ok.filter((x) => x.a.sp === 'R' && x.cats); const pou = ok.filter((x) => x.a.sp === 'P');
  const shown = feed.filter((x) => (!sp || x.a.sp === sp) && (!rate || (rate === 'overdue' ? x.st === 'ok' && x.overdue : rateKey(x) === rate)))
    .sort((x, y) => x.a.prov.localeCompare(y.a.prov) || x.a.name.localeCompare(y.a.name));
  const gold = ok.filter((x) => x.gold && x.final >= 70 - EPS).length; const low = ok.filter((x) => x.final < 70 - EPS).length;
  const none = feed.filter((x) => x.st === 'none').length; const over = ok.filter((x) => x.overdue).length; const formN = feed.filter((x) => x.st === 'form').length;
  const redBelow = red.filter((x) => !x.gold && x.final >= 70 - EPS).length;

  function saved(audit, ab) {
    setNote(`Audit saved for ${ab.name}: final ${fmt(audit.final, 2)}, ${audit.rating_label}.`);
    setForm(EMPTY_FORM); setHistCode(ab.code); setReloadKey((k) => k + 1); load();
  }
  function correct(ab, au) {
    setForm({ code: ab.code, date: au.audit_date, assessor: au.assessor, verified: au.verified_by || '', ref: au.source_reference,
      scores: au.categories ? au.categories.map((c) => fmt(c.score, 2)) : HAS_CATS.map(() => ''), final: au.categories ? '' : fmt(au.final, 2),
      reason: '', replaces: au.audit_id, replacesWhat: `of ${dateWords(au.audit_date)} (report ${au.source_reference})` });
    setTimeout(() => { const el = document.querySelector('[data-testid="has-enter"]'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 0);
  }

  return (
    <div data-testid="page-has">
      <h2>Hygiene assessment (HAS)</h2><p className="sub">The assessor enters each category score and the platform does the arithmetic. HAS is done monthly or quarterly (the Department in each province sets the frequency), so IMI reads the latest audit from the HAS system and does not re-enter it.</p>
      <div className="card" data-testid="has-source"><h3>Where this comes from</h3>
        <p>Source: the electronic HAS system (foodsafetyaudits.co.za). <span className="pill amber">Not connected yet</span></p>
        <p className="small">Until IMI can read the HAS system, each audit is typed here from the signed-off HAS report: the audit date, the category scores A to J (poultry: the final score only), who audited, who verified and the HAS system&apos;s report number. A score older than {OVERDUE_DAYS} days is marked Overdue. A missing audit is shown as &quot;No HAS received&quot;, never as zero.</p>
        <div className="note" data-testid="has-import"><b>Import from the HAS system: not built yet.</b> Once FSA has access to foodsafetyaudits.co.za, the latest signed-off audit of each abattoir is read from there into this tab, with its report number. Typed audits stay in the history.</div></div>
      <div className="toolbar">
        <label htmlFor="hasProvSel">Province</label>
        <select id="hasProvSel" data-testid="has-prov-filter" value={provSel} onChange={(e) => setProv(e.target.value)}>
          {one ? null : <option value="">{view.key === 'dept' ? 'All 9 provinces' : 'All' + (view.provinces ? ' in my region' : '')}</option>}
          {allProv.map((p) => (scopeProv.includes(p) ? <option key={p} value={p}>{p}</option> : <option key={p} value={p} disabled>{p} (not in your view)</option>))}
        </select>
        <label htmlFor="hasSp">Species</label>
        <select id="hasSp" data-testid="has-sp" value={sp} onChange={(e) => setSp(e.target.value)}><option value="">Red meat and poultry</option><option value="R">Red meat</option><option value="P">Poultry</option></select>
        <label htmlFor="hasRate">Show</label>
        <select id="hasRate" data-testid="has-rate" value={rate} onChange={(e) => setRate(e.target.value)}><option value="">All ratings</option>{RATES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      </div>
      <div className="grid g4" data-testid="has-tiles">
        <div className="card tile"><div className="k">FSA abattoirs in this view</div><div className="v" data-testid="has-n">{feed.length}</div><div className="c">{ok.length} with a HAS on file</div></div>
        <div className="card tile good"><div className="k">Gold</div><div className="v" data-testid="has-gold">{gold}</div><div className="c">final and every category 95 or higher</div></div>
        <div className={`card tile ${low ? 'bad' : ''}`}><div className="k">Below 70 %</div><div className="v" data-testid="has-low">{low}</div><div className="c">flagged in the monthly pack</div></div>
        <div className={`card tile ${none + over ? 'amber' : ''}`}><div className="k">No HAS received or overdue</div><div className="v" data-testid="has-none-over">{none + over}</div><div className="c">{none} none received, {over} overdue</div></div>
      </div>
      <div className="grid g4" style={{ marginTop: 16 }}>
        <div className="card tile"><div className="k">Average red meat HAS</div><div className="v" data-testid="has-avg-red">{hasAvg(red)}</div><div className="c">{red.length} red meat abattoir(s)</div></div>
        <div className="card tile"><div className="k">Average poultry HAS</div><div className="v" data-testid="has-avg-poultry">{hasAvg(pou)}</div><div className="c">{pou.length} poultry abattoir(s); never mixed with red meat</div></div>
        <div className="card tile"><div className="k">Red meat below Gold, 70 % or more</div><div className="v">{redBelow}</div><div className="c">Silver and Bronze cut-offs to be confirmed. Poultry is not rated yet</div></div>
        <div className="card tile"><div className="k">HAS form to confirm</div><div className="v">{formN}</div><div className="c">game and ostrich: no form in the files</div></div>
      </div>
      <div className="card" style={{ marginTop: 16 }}><h3>By category (red meat, form VPH-HAS01)</h3><div className="scroll"><table className="compact" data-testid="has-cats"><thead><tr><th>Category</th><th className="n">Weight</th><th className="n">Average</th><th>Lowest abattoir</th><th className="n">Abattoirs below 90</th></tr></thead>
        <tbody>{red.length ? HAS_CATS.map((c, i) => {
          const v = red.map((x) => x.cats[i]); const avg = v.reduce((t, n) => t + n, 0) / v.length; const worst = red.slice().sort((x, y) => x.cats[i] - y.cats[i])[0];
          return <tr key={c[0]} data-cat={c[0]}><td>{c[0]}. {c[1]}</td><td className="n">{fmt(c[2], 2)}</td><td className="n">{hasCell(avg)}</td><td>{worst.a.name} ({fmt(worst.cats[i], 1)})</td><td className="n">{v.filter((n) => n < 90).length}</td></tr>;
        }) : <tr><td colSpan={5}>No red meat audit in this view.</td></tr>}</tbody></table></div></div>
      <div className="card"><h3>By province</h3><div className="scroll"><table className="compact" data-testid="has-prov"><thead><tr><th>Province</th><th className="n">FSA abattoirs</th><th className="n">With a HAS</th><th className="n">Gold</th><th className="n">Below Gold</th><th className="n">Below 70 %</th><th className="n">Average red meat</th><th className="n">Average poultry</th><th className="n">None or overdue</th></tr></thead>
        <tbody>{allProv.map((pv) => {
          if (!scopeProv.includes(pv)) return <tr key={pv} data-prov={pv}><td>{pv}</td><td colSpan={8} className="small">not in your view</td></tr>;
          const f = all.filter((x) => x.a.prov === pv); const o = f.filter((x) => x.st === 'ok'); const rd = o.filter((x) => x.a.sp === 'R' && x.cats); const pl = o.filter((x) => x.a.sp === 'P');
          return <tr key={pv} data-prov={pv}><td>{pv}</td><td className="n">{f.length}</td><td className="n">{o.length}</td><td className="n">{o.filter((x) => x.gold && x.final >= 70 - EPS).length}</td><td className="n">{rd.filter((x) => !x.gold && x.final >= 70 - EPS).length}</td><td className="n">{o.filter((x) => x.final < 70 - EPS).length}</td><td className="n">{hasAvg(rd)}</td><td className="n">{hasAvg(pl)}</td><td className="n">{f.filter((x) => x.st === 'none').length + o.filter((x) => x.overdue).length}</td></tr>;
        })}</tbody></table></div></div>
      <div className="card"><h3>Every FSA abattoir ({shown.length} shown)</h3>
        {shown.length ? (
          <div className="scroll"><table className="compact" data-testid="has-table"><thead><tr><th>Abattoir</th><th>Province</th><th>Species</th><th>Audit date</th><th className="n">Final %</th><th>Rating</th>{HAS_CATS.map((c) => <th className="n" key={c[0]} title={c[1]}>{c[0]}</th>)}<th className="n">Lowest category</th></tr></thead>
            <tbody>{shown.map((x) => {
              const okr = x.st === 'ok';
              let lowest = '–';
              if (okr && x.cats) { const lo = Math.min(...x.cats); lowest = `${HAS_CATS[x.cats.indexOf(lo)][0]}: ${fmt(lo, 1)}`; }
              return (
                <tr key={x.a.id} className="click" data-ab={x.a.id} onClick={() => go('abattoirs', { code: x.a.id })}>
                  <td><b>{x.a.name}</b></td><td>{x.a.prov}</td><td>{SP_NAME[x.a.sp] || x.a.sp}</td>
                  <td>{okr ? <>{dateWords(x.date)}{x.overdue ? <> <span className="pill red">Overdue</span></> : null}</> : <span className="small">&ndash;</span>}</td>
                  <td className="n">{okr ? fmt(x.final, 2) : '–'}</td><td><Pill k={rateKey(x)} /></td>
                  {HAS_CATS.map((c, i) => <td className="n" key={c[0]}>{hasCell(okr && x.cats ? x.cats[i] : null)}</td>)}
                  <td className="n">{lowest}</td>
                </tr>);
            })}</tbody></table></div>
        ) : <div className="note">No abattoir matches this selection.</div>}
        <div className="small">Categories: {HAS_CATS.map((c) => `${c[0]} ${c[1]}`).join('; ')}. Colours: 95 and above green, 90 to 94,9 light, 70 to 89,9 amber, below 70 red. Gold needs the final score and every category at 95 or higher. Poultry shows the final score only and is not rated Gold or Below Gold until the poultry categories and weights are confirmed. Click a row for the abattoir.</div>
        <div className="small">Non-conformances found in a HAS audit go to the Non-compliances tab (major and critical must be listed; minor optional).</div></div>
      <History rows={rows} code={histCode} setCode={setHistCode} reloadKey={reloadKey} onCorrect={correct}
        onChanged={(t) => { setNote(t); setReloadKey((k) => k + 1); load(); }} />
      <Calculator />
      {data.can_enter ? <EnterAudit rows={rows} form={form} setForm={setForm} onSaved={saved} /> : null}
    </div>
  );
}

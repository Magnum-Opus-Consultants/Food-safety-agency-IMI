'use client';
// Office website tab "Evaluations": Louis's design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026): renderEvals ->
// renderEvalsMain (score bands, overdue and training needs, questions failed most often, the list of people by quarter) + renderForms
// (the forms register, the form itself: sections, items, scores, reason, the two signatures or "refused to sign", the paper SOP print
// view, the history). Everything comes from and goes to FSA's server (backend/evaluations): routes office/evaluations/...
// FSA-internal: PEO, NEO and industry never reach this tab (the frame hides it; the server answers 403).
// Added to the design because the real system needs it: clicking a person opens that person's evaluations, and the form is filled in
// for a chosen person (the design's form was not tied to anyone). Contract: ../OFFICE-BUILD-CONTRACT.md
// The design's declutter() takes long explanatory notes off the page (class "moved", hidden by louis.css): the same notes carry it here.
// The frame mounts this section right after sign-in (hidden until opened): two reads (overview, forms), no polling; the list shows as
// soon as the overview is in. Colours come from the design's CSS variables only (light and dark); the paper print view stays black on white.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';
import { PROVINCES } from '../views';

// ---------- the design's constants and helpers ----------
const BANDS = [
  { min: 96, label: 'Proficient', action: 'No action needed' },
  { min: 91, label: 'Coaching', action: 'Coaching' },
  { min: 86, label: 'Verbal guidance', action: 'Verbal guidance on the day' },
  { min: 80, label: 'Training', action: 'Training under a qualified inspector' },
  { min: 0, label: 'Retrain', action: 'Remove from the line for mandatory retraining' },
];
const TIER_NAME = { low: 'Low', medium: 'Medium', high: 'High', none: 'Not banded' };
const EVALUATOR_TEXT = 'Who completes it (Louis, 5 Nov 2026): regional managers and the Department. Assignee vets may also use the forms to evaluate IMI personnel (McAuley, 4 Nov 2026).';
const EV_REASONS = ['Routine', 'Complaint investigation', 'New appointment', 'Competency assessment'];
const FORM_TABS = [['croc', 'Crocodile meat inspector (/74)'], ['poul', 'Poultry meat examiner PME I / II (/43)'], ['ost', 'Ostrich meat examiner']];
const MF_KEYS = ['rm', 'poul', 'ost'];
const HIST_SERVER = "FSA's server writes each line when the action happens; no user can change or delete it. Kept 5 years with the record.";
const GRADE_WORD = { MI: 'Meat inspector', ME: 'Meat examiner', PME: 'Poultry meat examiner (PME II / PME I)' };

function fmt(n, d) {
  return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }).replace(/[  ]/g, ' ');
}
function bandOf(p) { return BANDS.find((b) => p >= b.min); }
function bandClass(l) { return l === 'Proficient' ? 'green' : l === 'Coaching' || l === 'Verbal guidance' ? 'amber' : 'red'; }
const latestPct = (r) => (r.latest ? r.latest.pct : null);

// the design's formScore(), for a form with no evaluation open yet (the server's own score is shown once one is open)
function scoreOf(form, answers) {
  const sec = {};
  let n = 0;
  (form.sections || []).forEach((s) => { sec[s.id] = { y: 0, na: 0, answered: 0, max: s.max }; });
  (form.sections || []).forEach((s) => s.groups.forEach((g) => g.items.forEach((it) => {
    n += 1;
    const v = (answers || {})[it.code];
    if (!v) return;
    const o = sec[s.id]; o.answered += 1; if (v === 'y') o.y += 1; if (v === 'na') o.na += 1;
  })));
  const vals = Object.values(sec);
  const y = vals.reduce((t, o) => t + o.y, 0); const na = vals.reduce((t, o) => t + o.na, 0); const answered = vals.reduce((t, o) => t + o.answered, 0);
  const done = n > 0 && answered === n;
  const denominator = done ? form.total - na : null;
  const pct = done && denominator > 0 ? (y / denominator) * 100 : null;
  const b = pct == null ? null : bandOf(pct);
  return { sec, y, na, answered, n, done, total: form.total, denominator, pct, band: b ? b.label : null, action: b ? b.action : null };
}

function scrollToId(id) {
  if (typeof document === 'undefined') return;
  setTimeout(() => { const el = document.querySelector(`[data-testid="${id}"]`); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 60);
}

// ---------- the province filter (the design's provFilter: all provinces listed, the ones outside the role's view not choosable) ----------
function ProvFilter({ view, provinces, prov, setProv }) {
  const all = [...PROVINCES, ...(provinces || []).filter((p) => !PROVINCES.includes(p))];
  const inView = (p) => !view.provinces || view.provinces.includes(p);
  const pv = all.filter(inView);
  const one = pv.length === 1;
  const val = one ? pv[0] : prov;
  return (
    <>
      <label htmlFor="provSel">Province</label>
      <select id="provSel" data-testid="prov-filter" value={val} onChange={(e) => setProv(e.target.value)}>
        {one ? null : <option value="">{view.key === 'dept' ? 'All 9 provinces' : `All${view.provinces ? ' in my region' : ''}`}</option>}
        {all.map((p) => (inView(p) ? <option key={p} value={p}>{p}</option> : <option key={p} value={p} disabled>{`${p} (not in your view)`}</option>))}
      </select>
    </>
  );
}

// ---------- the band table + overdue and training needs (renderEvalsMain, top) ----------
function BandsAndNeeds({ ov, allIn }) {
  const over = allIn.filter((r) => r.prev_overdue);
  const needs = allIn.filter((r) => latestPct(r) != null && latestPct(r) < 91).sort((x, y) => latestPct(x) - latestPct(y));
  return (
    <div className="grid g2">
      <div className="card"><h3>Score bands (one table, agreed &quot;for now&quot;)</h3>
        <div className="scroll"><table data-testid="band-table"><tbody>
          <tr><th>Score</th><th>Band</th><th>Action</th></tr>
          <tr><td>Below 80 %</td><td><span className="pill red">Retrain</span></td><td>Remove from the line for mandatory retraining</td></tr>
          <tr><td>80 to below 86 %</td><td><span className="pill red">Training</span></td><td>Training under a qualified inspector</td></tr>
          <tr><td>86 to below 91 %</td><td><span className="pill amber">Verbal guidance</span></td><td>Verbal guidance on the day</td></tr>
          <tr><td>91 to below 96 %</td><td><span className="pill amber">Coaching</span></td><td>Coaching</td></tr>
          <tr><td>96 % and above</td><td><span className="pill green">Proficient</span></td><td>No action needed</td></tr>
        </tbody></table></div>
        <div className="note" data-testid="who-remark">{EVALUATOR_TEXT}</div></div>
      <div className="card"><h3>Overdue and training needs</h3>
        <div className="grid g2">
          <div className={`tile ${over.length ? 'bad' : 'good'}`}><div className="k">{ov.previous.label} overdue</div><div className="v" data-testid="eval-overdue">{over.length}</div><div className="c">Was due {ov.previous.end_text} (calendar quarter)</div></div>
          <div className={`tile ${needs.length ? 'amber' : 'good'}`}><div className="k">Training needed (below 91 %)</div><div className="v" data-testid="eval-training">{needs.length}</div><div className="c">Latest score in Retrain, Training or Verbal guidance</div></div>
        </div>
        <ul style={{ margin: '10px 0 0', paddingLeft: 20, fontSize: 15 }} data-testid="training-list">
          {needs.length ? needs.slice(0, 6).map((r) => <li key={r.person_id}>{r.name} at {r.abattoir.name}: {fmt(latestPct(r), 1)} % → {bandOf(latestPct(r)).action}</li>) : <li>None</li>}
        </ul>
        <div className="small" data-testid="quarter-rule">Every person is evaluated at least once in each calendar quarter: January to March, April to June, July to September, October to December (not a rolling 3 months).</div></div>
    </div>
  );
}

// ---------- questions failed most often (the design's mostFailedCard), counted from the latest evaluation of each person ----------
function MostFailed({ forms, allIn, mfForm, setMfForm }) {
  const k = MF_KEYS.includes(mfForm) ? mfForm : 'rm';
  const f = forms[k];
  if (!f) return null;
  const qs = f.built ? f.sections.flatMap((s) => s.groups.flatMap((g) => g.items.map((it) => ({ code: it.code, t: it.t })))) : (f.known_questions || []);
  const evs = allIn.filter((r) => r.latest && r.latest.form_code === k);
  const provs = [...new Set(evs.map((r) => r.abattoir.province))].sort();
  const rows = qs.map((q) => {
    const by = {}; provs.forEach((pv) => { by[pv] = 0; });
    evs.forEach((r) => { if (r.latest.no.includes(q.code)) by[r.abattoir.province] += 1; });
    return { q: q.t, by, n: provs.reduce((t, pv) => t + by[pv], 0) };
  }).filter((r) => r.n > 0).sort((x, y) => y.n - x.n || x.q.localeCompare(y.q)).slice(0, 8);
  return (
    <div className="card" data-testid="most-failed" style={{ marginTop: 16 }}>
      <div className="row"><h3>Questions failed most often</h3>
        <span style={{ minWidth: 0, maxWidth: '100%' }}><label htmlFor="mfForm" className="small">Form </label>
          <select id="mfForm" data-testid="mf-form" value={k} onChange={(e) => setMfForm(e.target.value)}>
            {MF_KEYS.filter((x) => forms[x]).map((x) => <option key={x} value={x}>{forms[x].label}</option>)}
          </select></span></div>
      <div className="small" data-testid="mf-rule">One form at a time, per province: red meat and poultry are never added together.</div>
      {evs.length && rows.length ? (
        <div className="scroll"><table className="compact" data-testid="mf-table"><tbody>
          <tr><th>Question</th>{provs.map((pv) => <th key={pv} className="n">{pv}</th>)}<th className="n">All in view (this form)</th></tr>
          {rows.map((r) => <tr key={r.q} data-testid="mf-row"><td>{r.q}</td>{provs.map((pv) => <td key={pv} className="n">{r.by[pv] || ''}</td>)}<td className="n"><b>{r.n}</b></td></tr>)}
          <tr className="tot"><td>Evaluations counted</td>{provs.map((pv) => <td key={pv} className="n">{evs.filter((r) => r.abattoir.province === pv).length}</td>)}<td className="n">{evs.length}</td></tr>
        </tbody></table></div>
      ) : <div className="note" data-testid="mf-none">No evaluations on this form in this view.</div>}
      <div className="small moved">Number of &quot;No&quot; answers to each question in the latest evaluation of each person. It only means something once a full quarter of real evaluations is in.</div>
    </div>
  );
}

// ---------- the list of people by quarter (renderEvalsMain, table) ----------
function EvalTable({ ov, evs, openPerson, selected }) {
  return (
    <div className="card scroll" style={{ padding: 0 }}>
      <table data-testid="eval-table"><tbody>
        <tr><th>Person</th><th>Abattoir</th><th>Tier</th>{ov.quarters.map((q) => <th key={q.key} className="n">{q.label}</th>)}<th>Band (latest)</th><th>Form and version</th><th>Completed by</th><th>{ov.current.label}</th></tr>
        {evs.map((r) => {
          const l = latestPct(r); const b = l == null ? null : bandOf(l);
          return (
            <tr key={r.person_id} className={`click${selected === r.person_id ? ' band-on' : ''}`} data-testid="eval-row" data-person={r.person_id}
              tabIndex={0} onClick={() => openPerson(r.person_id)} onKeyDown={(e) => { if (e.key === 'Enter') openPerson(r.person_id); }}>
              <td>{r.name}<div className="small">{r.role_name}</div></td><td>{r.abattoir.name}</td><td>{TIER_NAME[r.abattoir.tier] || r.abattoir.tier}</td>
              {ov.quarters.map((q) => { const c = r.results[q.key]; return <td key={q.key} className="n">{c == null ? <span className="pill red">Overdue</span> : `${fmt(c.pct, 1)} %`}</td>; })}
              <td>{b ? <span className={`pill ${bandClass(b.label)}`}>{b.label}</span> : <span className="pill grey">No evaluation yet</span>}</td>
              <td className="small" data-testid="eval-form-no">{r.form_no}</td>
              <td>{r.completed_by || '-'}</td>
              <td>{r.current ? `${fmt(r.current.pct, 1)} %` : `Due by ${ov.current.end_text}`}{!r.current && r.drafts.length ? <div className="small">Being filled in</div> : null}</td>
            </tr>
          );
        })}
        {evs.length ? null : <tr><td colSpan={7 + ov.quarters.length} className="small">Nobody in this view.</td></tr>}
      </tbody></table>
    </div>
  );
}

// ---------- one person's evaluations (added: the real system's "open a person") ----------
function PersonCard({ data, ov, close, openEval, startFor }) {
  if (!data) return <div className="card" data-testid="person-evals"><p className="small">Loading...</p></div>;
  const p = data.person;
  const rows = [...data.drafts, ...data.evaluations];
  return (
    <div className="card" data-testid="person-evals">
      <div className="row"><h3 style={{ margin: 0 }}>Evaluations of {p.name}</h3><button className="back" style={{ margin: 0 }} onClick={close} data-testid="person-close">Close</button></div>
      <div className="small" style={{ margin: '4px 0 8px' }}>{p.role_name} · {p.abattoirs.map((a) => `${a.name} (${a.province})`).join(', ')}</div>
      <div className="scroll"><table className="compact" data-testid="person-eval-table"><tbody>
        <tr><th>Quarter</th><th>Date</th><th>Form and version</th><th className="n">Score</th><th>Band</th><th>Reason</th><th>Completed by</th><th>Signatures</th><th></th></tr>
        {rows.map((e) => (
          <tr key={e.evaluation_id} data-testid="person-eval-row">
            <td>{e.status === 'draft' ? <span className="pill brand">Being filled in</span> : e.quarter_label}</td>
            <td>{e.date_text || '-'}</td>
            <td className="small">{e.form_no}{e.entry === 'paper' ? <div>Recorded from the paper form</div> : null}</td>
            <td className="n">{e.result ? `${fmt(e.result.pct, 1)} %` : `${e.answered} answered`}</td>
            <td>{e.result ? <span className={`pill ${bandClass(e.result.band)}`}>{e.result.band}</span> : '-'}</td>
            <td>{e.reason || '-'}</td><td>{e.evaluator || '-'}</td><td className="small">{e.signed}</td>
            <td><button className="btn ghost small" onClick={() => openEval(e.evaluation_id)} data-testid="person-eval-open">Open</button></td>
          </tr>
        ))}
        {rows.length ? null : <tr><td colSpan={9} className="small">No evaluation recorded yet.</td></tr>}
      </tbody></table></div>
      {data.can_write ? (
        <div style={{ marginTop: 10 }}><button className="btn small" onClick={() => startFor(p)} data-testid="person-start">Evaluate now: {ov.current.label}, due by {ov.current.end_text}</button></div>
      ) : null}
    </div>
  );
}

// ---------- the print view laid out like the paper SOP form (the design's printForm) ----------
function PrintForm({ form, ev, sc, onPrint }) {
  const doc = form.doc;
  const denom = (form.total || 0) - sc.na;
  const pct = sc.done && denom ? (sc.y / denom) * 100 : null;
  const b = pct == null ? null : bandOf(pct);
  const m = ev || {};
  const who = ev ? `${ev.person.name} (${GRADE_WORD[ev.grade] || ev.grade})` : '(name and designation)';
  return (
    <div className="printform" data-testid="print-view">
      <div className="row"><h3 style={{ margin: 0 }}>{form.title}</h3><button className="btn small noprint" onClick={onPrint} data-testid="ev-print-go">Print</button></div>
      <table data-testid="print-head"><tbody><tr><th>Document no.</th><td>{doc[0]}</td><th>Revision</th><td>{doc[1]}</td></tr><tr><th>Issue date</th><td>{doc[2]}</td><th>Effective date</th><td>{doc[3]}</td></tr></tbody></table>
      <table><tbody>
        <tr><th>Abattoir</th><td>{ev ? ev.abattoir.name : '(abattoir name)'}</td><th>Date of evaluation</th><td>{ev ? ev.date_text : ''}</td></tr>
        <tr><th>Person evaluated</th><td>{who}</td><th>Reason</th><td>{m.reason || 'not chosen'} <span className="small">(list to be confirmed by McAuley)</span></td></tr>
      </tbody></table>
      <table data-testid="print-sections"><tbody>
        <tr><th>Section</th><th>Marks</th><th>N/A</th></tr>
        {form.sections.map((s) => <tr key={s.id}><td>{s.title}</td><td>{sc.sec[s.id].y} / {s.max}</td><td>{sc.sec[s.id].na || ''}</td></tr>)}
        <tr><th>Total</th><th>{sc.y} / {denom}</th><th>{sc.na || ''}</th></tr>
      </tbody></table>
      <div data-testid="print-result"><b>Result:</b> {pct == null ? `not complete (${sc.answered} of ${sc.n} answered)` : `${fmt(pct, 2)} % · ${b.label}${b.action !== b.label ? `: ${b.action}` : ''}`}</div>
      <div className="small moved" style={{ color: '#333' }}>Performance guide (one band table for all forms): below 80 % retrain; 80 to below 86 % training; 86 to below 91 % verbal guidance; 91 to below 96 % coaching; 96 % and above proficient. Worked on the unrounded percentage.</div>
      <div style={{ marginTop: 10 }} data-testid="print-sigs">
        <span className="sigline">Evaluator: {m.s1 ? `signed (${m.evaluator})` : ''}</span>
        <span className="sigline">Person evaluated: {m.s2 ? 'signed' : m.refused ? `refused to sign: ${m.why || ''}` : ''}</span>
        <span className="sigline">Date: {m.s1 ? ev.date_text : ''}</span>
      </div>
      <div className="small noprint" style={{ color: '#333' }} data-testid="print-server">Printed from this page by the browser; no outside program runs. The evaluation itself is kept on FSA&apos;s server.</div>
    </div>
  );
}

function HistPanel({ lines }) {
  return (
    <div className="histpanel" data-testid="hist-panel" data-hist-kind="eval"><h4>History of this record: who did what, when</h4>
      <ul className="hist">{lines && lines.length ? lines.map((h, i) => <li key={i} data-testid="hist-line"><b>{h[0]} · {h[1]}</b>{h[2]}</li>) : <li data-testid="hist-line"><b>-</b>Nothing recorded yet.</li>}</ul>
      <div className="small" data-testid="hist-server">{HIST_SERVER}</div></div>
  );
}

// ---------- the reason and the two signatures (the design's evMetaBlock) ----------
function EvMeta({ ev, sc, ro, busy, printOpen, togglePrint, act }) {
  const m = ev || {};
  const done = sc.done;
  const [why, setWhy] = useState(m.why || '');
  useEffect(() => { setWhy(m.why || ''); }, [m.evaluation_id, m.why]);
  const signedOk = !!(m.s1 && (m.s2 || (m.refused && (m.why || '').trim())));
  const waiting = [!m.s1 ? "the evaluator's signature" : '', !m.s2 && !m.refused ? 'the signature of the person evaluated (or record a refusal)' : '',
    m.refused && !(m.why || '').trim() ? 'the reason for refusing' : ''].filter(Boolean).join(', ');
  return (
    <div className="spblock" data-testid="ev-meta">
      <div className="toolbar" style={{ margin: 0 }}><label htmlFor="evReason">Reason for this evaluation</label>
        <select id="evReason" data-testid="ev-reason" disabled={ro || busy} value={m.reason || ''} onChange={(e) => act({ action: 'reason', reason: e.target.value })}>
          <option value="">choose</option>{EV_REASONS.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <span className="pill amber" data-testid="ev-reason-tbc">List to be confirmed by McAuley</span></div>
      <div className="small" data-testid="ev-quarter-note">The quarter comes from the date of the evaluation, never from a typed &quot;Round&quot;.</div>
      <div style={{ marginTop: 8 }}><b>Signatures</b> <span className="small">(both sign at the end, on the same device)</span></div>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 6 }}>
        <button className={`btn small ${m.s1 ? '' : 'ghost'}`} data-testid="ev-sig1" disabled={ro || busy || !done} onClick={() => act({ action: 'sign', key: 's1' })}>{m.s1 ? 'Signed' : 'Sign'}: evaluator</button>
        <button className={`btn small ${m.s2 ? '' : 'ghost'}`} data-testid="ev-sig2" disabled={ro || busy || !done || m.refused} onClick={() => act({ action: 'sign', key: 's2' })}>{m.s2 ? 'Signed' : 'Sign'}: person evaluated</button>
        <button className={`btn small ${m.refused ? '' : 'ghost'}`} data-testid="ev-refused" disabled={ro || busy || !done || m.s2} onClick={() => act({ action: 'sign', key: 'refused' })}>{m.refused ? 'Refused to sign (recorded)' : 'Person refused to sign'}</button>
        <button className="btn ghost small" data-testid="ev-print-open" onClick={togglePrint}>{printOpen ? 'Close the print view' : 'Print view (paper SOP layout)'}</button>
      </div>
      {m.refused ? <input type="text" id="evRefuseWhy" data-testid="ev-refuse-why" value={why} disabled={ro} placeholder="Reason given for refusing (required)" style={{ marginTop: 6, width: '100%' }}
        onChange={(e) => setWhy(e.target.value)} onBlur={() => { if (why !== (m.why || '')) act({ action: 'why', why }); }}
        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} /> : null}
      <div className="small" data-testid="ev-sign-state">
        {!done ? 'The signatures open when every item is answered.' : signedOk ? (m.s2 ? 'Signed by the evaluator and by the person evaluated.' : 'Signed by the evaluator; the person evaluated refused to sign (reason recorded).') : `Waiting for: ${waiting}.`}
        {m.reason ? '' : ' Choose the reason.'}
        {m.s1 && m.s1_at ? ` Evaluator ${m.evaluator}, ${m.s1_at}.` : ''}
      </div>
    </div>
  );
}

// ---------- the form itself (the design's renderForms, form-view card) ----------
function FormView({ forms, tab, setTab, ov, formPerson, choosePerson, ev, act, busy, printOpen, togglePrint, onPrint }) {
  const paper = ev && (ev.entry === 'paper' || !(forms[ev.form_code] || {}).built);
  const id = ev && !paper ? ev.form_code : tab;
  const f = forms[paper ? ev.form_code : id];
  const canWrite = !!(ov && ov.can_write);
  const signed = !!(ev && (ev.s1 || ev.s2 || ev.refused));
  const ro = !canWrite || !formPerson || (ev ? !ev.can_edit : false);
  const lockAnswers = ro || signed;
  const sc = ev && ev.score ? ev.score : scoreOf(f && f.built ? f : { sections: [], total: 0 }, {});
  const ans = (ev && ev.answers) || {};
  const person = ov ? ov.people.find((r) => r.person_id === formPerson) : null;
  const dForm = person ? forms[person.designated_form] : null;

  const personBar = (
    <div className="toolbar" data-testid="ev-person-bar" style={{ marginBottom: 8 }}>
      <label htmlFor="evPerson">Person evaluated</label>
      <select id="evPerson" data-testid="ev-person" value={formPerson || ''} disabled={!canWrite && !ev} onChange={(e) => choosePerson(e.target.value)}>
        <option value="">{canWrite ? 'choose the person' : '-'}</option>
        {(ov ? ov.people : []).map((r) => <option key={r.person_id} value={r.person_id}>{`${r.name} · ${r.abattoir.name}`}</option>)}
        {ev && !(ov ? ov.people : []).some((r) => r.person_id === ev.person.person_id) ? <option value={ev.person.person_id}>{ev.person.name}</option> : null}
      </select>
      <span className="small" data-testid="ev-status">
        {!formPerson ? (canWrite ? "Choose the person evaluated: the answers are saved on FSA's server as you go." : 'Read-only: open an evaluation from the list to see it.')
          : !ev ? `Not started on this form yet: the first answer starts it (${ov ? ov.current.label : ''}, from today's date).`
            : ev.status === 'complete' ? `Complete · ${ev.quarter_label} · ${ev.date_text}: FSA's record, it is not changed any more.`
              : `Being filled in · started ${ev.created_at}${ev.created_by ? ` by ${ev.created_by}` : ''} · ${ev.abattoir.name}${signed ? ' · answers locked while signed (withdraw the signatures to change them)' : ''}`}
      </span>
      {dForm && !dForm.built && !paper ? <span className="small" data-testid="ev-form-not-built">This person&apos;s form ({dForm.form_no}) is received but not built yet.</span> : null}
    </div>
  );

  if (paper) {
    const r = ev.result;
    return (
      <div className="card" data-testid="form-view">
        <div className="tabs2">{FORM_TABS.map(([k, l]) => <button key={k} data-form={k} data-testid={`form-tab-${k}`} onClick={() => setTab(k)}>{l}</button>)}</div>
        {personBar}
        <div className="row"><h3 data-testid="form-title">{f ? f.title : ev.form_no}</h3></div>
        {f ? <div className="note" data-testid="form-docno">Form <b>{f.doc[0]}</b> · version <b>{f.doc[1]}</b>{f.doc[2] ? ` · issued ${f.doc[2]}` : ''}{f.doc[3] ? ` · effective ${f.doc[3]}` : ''} <span className="small">({f.built ? "from McAuley's app, 8 Nov 2026" : 'received 2 Nov 2026; not built into the platform yet'})</span></div> : null}
        <div className="spblock" data-testid="paper-result">
          <h4>Recorded from the paper form <span className="pill brand">{ev.marks} / {ev.total}</span></h4>
          {r ? <div className="card tile" style={{ margin: '8px 0' }}><div className="k">Total</div><div className="v" data-testid="form-pct">{fmt(r.pct, 2)} %</div>
            <div><span className={`pill ${bandClass(r.band)}`} data-testid="form-band">{r.band}</span> {r.action}</div>
            <div className="calc">{fmt(ev.marks)} marks ÷ ({ev.total} − {ev.na_count} N/A) × 100 = {fmt(ev.marks)} ÷ {ev.denominator} × 100 = {fmt(r.pct, 2)} %</div></div> : null}
          {f && (f.known_questions || []).length ? (
            <div className="scroll"><table className="compact" data-testid="paper-answers"><tbody><tr><th>Question (as named in McAuley&apos;s app)</th><th>Answer</th></tr>
              {f.known_questions.map((q) => <tr key={q.code}><td>{q.t}</td><td>{ans[q.code] === 'n' ? <span className="pill red">No (0)</span> : ans[q.code] === 'y' ? <span className="pill green">Yes (1)</span> : '-'}</td></tr>)}
            </tbody></table></div>) : null}
          <div className="small">Reason: {ev.reason || '-'} · {ev.s2 ? 'Signed by the evaluator and by the person evaluated.' : ev.refused ? `Signed by the evaluator; the person evaluated refused to sign: ${ev.why}` : 'Signed by the evaluator.'} Completed by {ev.evaluator || '-'}.</div>
        </div>
        <HistPanel lines={ev.history} />
      </div>
    );
  }

  if (!f) return null;
  const items = (s, g) => g.items;
  const ynBtns = (it) => ['y', 'n'].concat(it.na ? ['na'] : []).map((v, i) => (
    <span key={v}>{i ? ' ' : ''}<button className={`btn small ${ans[it.code] === v ? '' : 'ghost'}`} data-ans={it.code} data-v={v} disabled={lockAnswers || busy} aria-pressed={ans[it.code] === v}
      onClick={() => act({ action: 'answer', code: it.code, value: ans[it.code] === v ? '' : v })}>{v === 'y' ? 'Yes (1)' : v === 'n' ? 'No (0)' : 'N/A'}</button></span>
  ));
  let result;
  if (sc.done && sc.pct != null) {
    const b = bandOf(sc.pct);
    result = (<>
      <div className="v" data-testid="form-pct">{fmt(sc.pct, 2)} %</div><div><span className={`pill ${bandClass(b.label)}`} data-testid="form-band">{b.label}</span> {b.action}</div>
      <div className="calc">{fmt(sc.y)} marks ÷ ({f.total} − {sc.na} N/A) × 100 = {fmt(sc.y)} ÷ {f.total - sc.na} × 100 = {fmt(sc.pct, 2)} %</div>
      {f.naNote ? <div className={`small${f.naNote.length >= 100 ? ' moved' : ''}`}>{f.naNote}</div> : null}
    </>);
  } else {
    result = <><div className="v" data-testid="form-pct">-</div><div className="small">Answered {sc.answered} of {sc.n}. The score and band show when every item is answered.</div></>;
  }
  return (
    <div className="card" data-testid="form-view">
      <div className="tabs2">{FORM_TABS.map(([k, l]) => <button key={k} data-form={k} data-testid={`form-tab-${k}`} className={id === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}</div>
      {personBar}
      <div className="row"><h3 data-testid="form-title">{f.title}</h3><span>{ro ? null : <>
        <button className="btn ghost small" data-form-example data-testid="form-example" disabled={busy || signed} onClick={() => act({ action: 'example' })}>Fill with example answers (demo)</button>{' '}
        <button className="btn ghost small" data-form-clear data-testid="form-clear" disabled={busy || !ev} onClick={() => act({ action: 'clear' })}>Clear</button></>}</span></div>
      <div className="note" data-testid="form-docno">Form <b>{f.doc[0]}</b> · version <b>{f.doc[1]}</b> · issued {f.doc[2]} · effective {f.doc[3]} <span className="small">(from McAuley&apos;s app, 8 Nov 2026)</span></div>
      <EvMeta ev={ev} sc={sc} ro={ro} busy={busy} printOpen={printOpen} togglePrint={togglePrint} act={act} />
      <div className="small moved">Header on the form: {f.header} The paper form prints &quot;supervisory inspector / technical manager&quot; as signatory; in the platform it is completed by the regional manager or the Department (Louis, 5 Nov 2026), and assignee vets may also use it. Item wording shortened from the form (research note 23).</div>
      <div className="grid g2" style={{ marginTop: 12, alignItems: 'start' }}>
        <div>
          {f.sections.map((s) => (
            <div key={s.id} className="spblock" data-testid={`form-sec-${s.id}`}>
              <h4>{s.title} <span className="pill brand" data-testid={`sec-score-${s.id}`}>{sc.sec[s.id].y} / {s.max}{s.na ? ` · N/A ${sc.sec[s.id].na}` : ''}</span></h4>
              {s.groups.map((g, gi) => (
                <div key={gi}>
                  {g.h ? <div className="lbl2">{g.h}</div> : null}
                  {items(s, g).map((it) => <div key={it.code} className="hasrow" style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}><span>{it.t}</span><span>{ynBtns(it)}</span></div>)}
                </div>
              ))}
              {s.control ? <details style={{ marginTop: 8 }}><summary>Control list (O = observation, P = palpation, I = incision{id === 'croc' ? ', I* = incision if necessary' : ''}): reference, not scored</summary><ul>{s.control.map((c) => <li key={c}>{c}</li>)}</ul></details> : null}
            </div>
          ))}
        </div>
        <div style={{ position: 'sticky', top: 60 }}>
          <div className="card tile"><div className="k">Total {f.total ? `(sections ${f.sections.map((s) => s.max).join(' + ')} = ${f.total})` : ''}</div>{result}</div>
          <div className={`small${f.bandNote.length >= 100 ? ' moved' : ''}`}>{f.bandNote}</div>
          <div className="small" style={{ marginTop: 6 }}>The answers are saved on FSA&apos;s server as you go.</div>
        </div>
      </div>
      {printOpen ? <PrintForm form={f} ev={ev} sc={sc} onPrint={onPrint} /> : null}
      <HistPanel lines={ev ? ev.history : []} />
    </div>
  );
}

function FormsRegister({ register, noForm }) {
  return (
    <div className="card" data-testid="forms-card"><h3>Evaluation forms by species</h3>
      <div className="scroll"><table className="compact" data-testid="form-register"><tbody>
        <tr><th>Species</th><th>Person evaluated</th><th>Form</th></tr>
        {register.map((r) => (
          <tr key={r[0] + '|' + r[1]} data-form-row={r[0] + '|' + r[1]}><td>{r[0]}</td><td>{r[1]}</td>
            <td>{r[3] === 'none' ? <span className="pill grey" data-testid="no-form">{noForm}</span> : r[3] === 'new' ? <><span className="pill green">New</span> {r[2]}</> : <>{r[2]} <span className="small">(received 2 Nov 2026; not built into the platform yet)</span></>}</td></tr>
        ))}
      </tbody></table></div>
      <div className="small moved">Where no form exists, nothing is invented: the platform shows &quot;{noForm}&quot; until the Department or FSA provides one.</div>
    </div>
  );
}

// ---------- the tab ----------
export default function EvalsPage({ view, go, params, setNote }) {
  const [ov, setOv] = useState(null);
  const [fd, setFd] = useState(null);
  const [err, setErr] = useState('');
  const [prov, setProv] = useState('');
  const [evalFilter, setEvalFilter] = useState('');
  const [mfForm, setMfForm] = useState('rm');
  const [tab, setTabState] = useState('croc');
  const [formPerson, setFormPerson] = useState('');
  const [ev, setEv] = useState(null);
  const [printOpen, setPrintOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [personData, setPersonData] = useState(null);
  const loadedEv = useRef(null);
  const personId = params.person || '';
  const evParam = params.ev || '';

  const loadOverview = useCallback(async () => {
    const r = await api('office/evaluations/overview');
    if (r.status === 200) setOv(r.data); else setErr(r.status === 403 ? 'not-shown' : (r.data.detail || `The server answered ${r.status}.`));
  }, []);
  const loadPerson = useCallback(async (pid) => {
    if (!pid) { setPersonData(null); return; }
    const r = await api(`office/evaluations/people/${pid}`);
    if (r.status === 200) setPersonData(r.data); else { setPersonData(null); setNote(r.data.detail || `The server answered ${r.status}.`); }
  }, [setNote]);

  useEffect(() => {
    loadOverview();
    api('office/evaluations/forms').then((r) => { if (r.status === 200) setFd(r.data); else setErr(r.status === 403 ? 'not-shown' : (r.data.detail || `The server answered ${r.status}.`)); });
  }, [loadOverview]);
  useEffect(() => { setPersonData(null); loadPerson(personId); if (personId) scrollToId('person-evals'); }, [personId, loadPerson]);

  // one evaluation into the form view (from the address ?ev=..., or "Open" in a person's list)
  const loadEval = useCallback((eid) => {
    loadedEv.current = eid;
    api(`office/evaluations/e/${eid}`).then((r) => {
      if (r.status !== 200) { setNote(r.data.detail || `The server answered ${r.status}.`); return; }
      setEv(r.data); setFormPerson(r.data.person.person_id); setPrintOpen(false);
      if (r.data.entry === 'screen') setTabState(r.data.form_code);
      scrollToId('form-view');
    });
  }, [setNote]);
  useEffect(() => { if (evParam && loadedEv.current !== evParam) loadEval(evParam); }, [evParam, loadEval]);

  // the open evaluation of (person, form), if one is being filled in
  const openDraft = useCallback(async (pid, form) => {
    const row = ov ? ov.people.find((r) => r.person_id === pid) : null;
    const d = row ? row.drafts.find((x) => x.form_code === form) : null;
    if (!d) { setEv(null); return; }
    const r = await api(`office/evaluations/e/${d.evaluation_id}`);
    setEv(r.status === 200 ? r.data : null);
  }, [ov]);

  const setTab = (k) => { setTabState(k); setPrintOpen(false); loadedEv.current = null; if (formPerson) openDraft(formPerson, k); else setEv(null); };
  const choosePerson = (pid) => { setFormPerson(pid); setPrintOpen(false); loadedEv.current = null; if (pid) openDraft(pid, tab); else setEv(null); };

  async function act(body) {
    if (busy) return;
    setBusy(true);
    try {
      let cur = ev;
      if (!cur) {
        if (!formPerson) { setNote('Choose the person evaluated first.'); return; }
        const r0 = await api('office/evaluations/draft', { method: 'POST', body: { person_id: formPerson, form_code: tab } });
        if (r0.status !== 200 && r0.status !== 201) { setNote(r0.data.detail || `The server answered ${r0.status}.`); return; }
        cur = r0.data; setEv(cur);
        if (r0.status === 201) loadOverview();
        if (body.action === 'clear') return;
      }
      const r = await api(`office/evaluations/e/${cur.evaluation_id}/act`, { method: 'POST', body });
      if (r.status !== 200) { setNote(r.data.detail || `The server answered ${r.status}.`); return; }
      setEv(r.data);
      if (r.data.status === 'complete') {
        setNote(`Evaluation complete: ${fmt(r.data.result.pct, 2)} % · ${r.data.result.band} (${r.data.quarter_label}). Saved on FSA's server.`);
        loadOverview(); if (personId) loadPerson(personId);
      }
    } finally { setBusy(false); }
  }

  async function onPrint() {
    if (ev) { const r = await api(`office/evaluations/e/${ev.evaluation_id}/printed`, { method: 'POST', body: {} }); if (r.status === 200) setEv(r.data); }
    try { window.print(); } catch (e) { /* no printer */ }
  }

  const allIn = useMemo(() => (ov ? ov.people.filter((r) => !prov || r.abattoir.province === prov) : []), [ov, prov]);
  const evs = useMemo(() => {
    let x = allIn;
    if (evalFilter === 'overdue') x = x.filter((r) => r.prev_overdue);
    if (evalFilter === 'training') x = x.filter((r) => latestPct(r) != null && latestPct(r) < 96);
    return x;
  }, [allIn, evalFilter]);

  if (err === 'not-shown') return <div className="locked-page"><h2>Evaluations</h2><div className="note" data-testid="locked">Not shown for <b>{view.name}</b>. Quarterly evaluations of FSA inspectors are FSA&apos;s internal quality records (and personal information). Only FSA head office, the regional manager, the evaluator (regional manager, the Department, or an assignee vet) and the person see them.</div></div>;
  if (err) return <div className="card" data-testid="page-evals"><h2>Evaluations</h2><div className="alert">{err}</div></div>;
  if (!ov) return <div data-testid="page-evals"><h2>Evaluations</h2><p className="small">Loading...</p></div>;

  const openPerson = (pid) => go('evals', { person: pid });
  const openEval = (eid) => { if (eid === evParam) loadEval(eid); else go('evals', { person: personId || undefined, ev: eid }); };
  const startFor = (p) => {
    const k = fd && fd.forms[p.designated_form] && fd.forms[p.designated_form].built ? p.designated_form : tab;
    setTabState(k); setFormPerson(p.person_id); setPrintOpen(false); loadedEv.current = null;
    openDraft(p.person_id, k);
    scrollToId('form-view');
  };

  return (
    <div data-testid="page-evals">
      <h2>Evaluations</h2><p className="sub moved">Quarterly competence evaluation of each meat inspector and examiner (the supervisor&apos;s checklist). One score band table for every form.</p>
      <BandsAndNeeds ov={ov} allIn={allIn} />
      {fd ? <MostFailed forms={fd.forms} allIn={allIn} mfForm={mfForm} setMfForm={setMfForm} /> : null}
      <div className="toolbar"><ProvFilter view={view} provinces={ov.provinces} prov={prov} setProv={setProv} />
        <label htmlFor="evFilter">Show</label>
        <select id="evFilter" data-testid="eval-filter" value={evalFilter} onChange={(e) => setEvalFilter(e.target.value)}>
          <option value="">Everyone</option><option value="overdue">Overdue only</option><option value="training">Not yet proficient</option>
        </select></div>
      <EvalTable ov={ov} evs={evs} openPerson={openPerson} selected={personId} />
      {personId ? <PersonCard data={personData} ov={ov} close={() => go('evals', {})} openEval={openEval} startFor={startFor} /> : null}
      {fd ? <>
        <FormsRegister register={fd.register} noForm={fd.no_form} />
        <FormView forms={fd.forms} tab={tab} setTab={setTab} ov={ov} formPerson={formPerson} choosePerson={choosePerson}
          ev={ev} act={act} busy={busy} printOpen={printOpen} togglePrint={() => setPrintOpen((o) => !o)} onPrint={onPrint} />
      </> : <p className="small">Loading the forms...</p>}
    </div>
  );
}

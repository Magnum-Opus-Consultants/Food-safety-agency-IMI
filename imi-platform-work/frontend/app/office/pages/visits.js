'use client';
// Office website tab "My visits": Louis's design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: renderVisits, visAttention,
// visPlan, visChecklist, visScore, visLocked, visDutyCard, visAct), on the real server: GET office/visits/plan, office/visits/duty,
// office/visits/<id>, and the writes (start, save, sign, submit, close without saving, request / approve a change, remove / put back a
// stop, raise a staffing finding). Louis's rules: a formal visit at least once a quarter, or sooner when operations require it; only
// DESIGNATED and PRESENT people count toward the number the staffing guideline requires; the visit score is not an evaluation band;
// the visit-risk cut-offs are not set yet. Two rows of the attention card come from the morning view and the evaluations summary.
import { useCallback, useEffect, useState } from 'react';
import { api } from '../../../lib/web-api';

function fmt(n, d) { return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }); }
const HIST_SERVER = "FSA's server writes each line when the action happens; no user can change or delete it. Kept 5 years with the record.";
const ANS = [['y', 'Yes'], ['p', 'Partial'], ['n', 'No'], ['na', 'N/A']];
// a read that failed on the server's side (it restarts now and then while the office is being built) is tried once more, never polled
async function read(path) {
  let r;
  try { r = await api(path); } catch { r = { status: 0, data: {} }; }
  if (r.status >= 500 || r.status === 0) {
    await new Promise((ok) => setTimeout(ok, 2500));
    try { r = await api(path); } catch { r = { status: 0, data: {} }; }
  }
  return r;
}

function HistPanel({ list }) {
  return (
    <div className="histpanel" data-testid="hist-panel" data-hist-kind="visit">
      <h4>History of this record: who did what, when</h4>
      <ul className="hist">
        {list && list.length ? list.map((h, i) => <li key={i} data-testid="hist-line"><b>{h.at} · {h.who}</b>{h.what}</li>)
          : <li data-testid="hist-line"><b>-</b>Nothing recorded yet.</li>}
      </ul>
      <div className="small" data-testid="hist-server">{HIST_SERVER}</div>
    </div>
  );
}

export default function VisitsPage({ go, setNote }) {
  const [plan, setPlan] = useState(null);
  const [err, setErr] = useState('');
  const [extra, setExtra] = useState({ miss: null, ev: null });
  const [visit, setVisit] = useState(null);
  const [dutyAb, setDutyAb] = useState('');
  const [duty, setDuty] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const r = await read('office/visits/plan');
    if (r.status !== 200) { setErr(r.status === 403 ? 'My visits and the on-duty card are the working tools of FSA head office and the regional managers.' : `The server answered ${r.status}.`); return null; }
    setPlan(r.data); setErr('');
    return r.data;
  }, []);
  const openVisit = useCallback(async (id) => {
    if (!id) { setVisit(null); return; }
    const r = await read(`office/visits/${id}`);
    if (r.status === 200) { setVisit(r.data); setDutyAb(r.data.code); }
  }, []);
  useEffect(() => {
    (async () => {
      const p = await load();
      if (p && p.open_visit) openVisit(p.open_visit);
      if (p && p.abattoirs.length) setDutyAb((x) => x || p.abattoirs[0].code);
      // the two rows this app does not hold: missed daily records (the morning view's staff card) and evaluations (their summary)
      const [m, e] = await Promise.all([read('office/views/morning'), read('office/evaluations/summary')]);
      setExtra({ miss: m.status === 200 && m.data && m.data.staff ? m.data.staff.escalate : null, ev: e.status === 200 && e.data ? e.data.q4_due : null });
    })();
  }, [load, openVisit]);
  useEffect(() => {
    if (!dutyAb) return;
    let alive = true;
    setDuty(undefined);
    read(`office/visits/duty?abattoir=${encodeURIComponent(dutyAb)}`).then((r) => { if (alive) setDuty(r.status === 200 ? r.data : null); });
    return () => { alive = false; };
  }, [dutyAb, visit && visit.status]);

  if (err) return <div className="locked-page" data-testid="page-visits"><h2>My visits</h2><div className="note" data-testid="locked">{err}</div></div>;
  if (!plan) return <div data-testid="page-visits"><h2>My visits and who was on duty</h2><p className="sub">Loading...</p></div>;

  async function post(path, body, okNote) {
    if (busy) return null;
    setBusy(true);
    const r = await api(path, { method: 'POST', body: body || {} });
    setBusy(false);
    if (r.status !== 200) { setNote((r.data && r.data.text) || `Not saved: the server answered ${r.status}.`); return null; }
    if (okNote) setNote(okNote);
    return r.data;
  }
  async function act(a, arg, val) {
    const v = visit;
    if (a === 'start') { const r = await post('office/visits/start', { abattoir: arg }); if (r) { setVisit(r); setDutyAb(r.code); await load(); } }
    else if (a === 'remove' || a === 'restore') { if (await post(`office/visits/plan/${a}`, { abattoir: arg })) await load(); }
    else if (a === 'save') { const r = await post(`office/visits/${v.id}/save`, arg); if (r) setVisit(r); }
    else if (a === 'sign') { const r = await post(`office/visits/${v.id}/sign`, { who: arg }); if (r) setVisit(r); }
    else if (a === 'submit') { const r = await post(`office/visits/${v.id}/submit`, {}, 'Visit submitted and locked.'); if (r) { setVisit(r); await load(); } }
    else if (a === 'cancel') { const r = await post(`office/visits/${v.id}/discard`, {}, 'Closed without saving.'); if (r) { setVisit(null); await load(); } }
    else if (a === 'reqchange') { const r = await post(`office/visits/${v.id}/request-change`, {}, 'Change requested: the regional manager approves it.'); if (r) { setVisit(r); await load(); } }
    else if (a === 'approve') { const r = await post(`office/visits/${v.id}/approve-change`, {}, 'Change approved: the visit is open for the change.'); if (r) { setVisit(r); await load(); } }
    else if (a === 'newvisit') setVisit(null);
    else if (a === 'open') openVisit(arg);
    else if (a === 'staffing') {
      const r = await post('office/visits/staffing-finding', { abattoir: arg });
      if (r) setNote(r.made ? `Staffing finding recorded for ${r.day}: gap ${r.gap}. The regional manager sees it the same day.` : `A staffing finding for ${r.day} was already recorded by ${r.raised_by}.`);
    }
    void val;
  }

  const kept = plan.stops.filter((r) => !r.removed);
  const att = plan.attention;
  const row = (n, text, nav, id) => (
    <tr key={id}><td className="n"><b>{n == null ? '-' : n}</b></td><td>{text}</td>
      <td>{n ? <button className="btn ghost small" data-testid={`vis-att-${id}`} onClick={() => go(nav)}>Open</button> : n === 0 ? <span className="pill green">Clear</span> : <span className="small">not available</span>}</td></tr>
  );
  return (
    <div data-testid="page-visits">
      <h2>My visits and who was on duty</h2>
      <p className="sub">Regional manager and assistant regional manager. An abattoir is visited formally at least once a quarter, or sooner when operations require it (Louis, 8 Nov 2026). The list below is suggested from the platform&apos;s own records; accept it or remove a stop. No distances are shown: they are not calculated yet.</p>
      <div className="toolbar"><label htmlFor="visActing">Working as</label><select id="visActing" data-testid="vis-acting" value={plan.acting} disabled><option value={plan.acting}>{plan.acting_word}</option></select>{plan.can_write ? null : <span className="small">Read-only: you see the visits but do not record them.</span>}</div>

      <div className="card" data-testid="vis-attention">
        <h3>Needs the regional manager&apos;s attention</h3>
        <div className="scroll"><table><tbody>
          {row(att.nc_overdue, 'Non-conformances past their due date', 'nc', 'nc')}
          {row(att.awaiting_designation, 'People awaiting PEO designation', 'people', 'desig')}
          {row(extra.miss, 'Inspectors who missed the daily record 2 working days in a row (goes to head office)', 'daily', 'missed')}
          {row(extra.ev, 'Evaluations not done this quarter', 'evals', 'evals')}
          {row(att.vets_short, 'Veterinarians below the hours required', 'people', 'vets')}
        </tbody></table></div>
      </div>

      <div className="card" style={{ marginTop: 16 }} data-testid="vis-plan">
        <h3>Planned stops ({kept.length})</h3>
        <div className="small">{plan.acting_word}. Stops are grouped by province and shown in the order of urgency; the time of each stop is a proposal.</div>
        {plan.stops.length ? (
          <div className="scroll"><table data-testid="vis-plan-table"><tbody>
            <tr><th>Day</th><th>Time</th><th>Abattoir</th><th>Visit type</th><th>Why this stop</th><th></th></tr>
            {plan.stops.map((r) => (r.removed ? (
              <tr key={r.code} data-removed="1" style={{ opacity: 0.55 }}><td colSpan={5}>{r.name}: removed from the list</td>
                <td>{plan.can_write ? <button className="btn ghost small" data-testid={`vis-restore-${r.code}`} disabled={busy} onClick={() => act('restore', r.code)}>Put back</button> : null}</td></tr>
            ) : (
              <tr key={r.code} data-stop={r.code}><td>{r.day_text}</td><td>{r.time}</td><td><b>{r.name}</b><div className="small">{r.province}</div></td><td>{r.type}</td><td>{r.why}</td>
                <td style={{ whiteSpace: 'nowrap' }}>{plan.can_write ? <><button className="btn small" data-testid={`vis-start-${r.code}`} disabled={busy} onClick={() => act('start', r.code)}>Start visit</button> <button className="btn ghost small" data-testid={`vis-remove-${r.code}`} disabled={busy} onClick={() => act('remove', r.code)}>Remove</button></> : null}</td></tr>
            )))}
          </tbody></table></div>
        ) : <div className="ok">No stops suggested.</div>}
        <div className="small">Suggested because: an overdue or critical non-conformance, staffing below the guideline, or no formal visit for 90 days. The earlier visits in this practice database are made-up.</div>
      </div>

      {visit ? <Checklist v={visit} plan={plan} act={act} busy={busy} /> : null}

      {plan.recent.length ? (
        <div className="card" style={{ marginTop: 16 }} data-testid="vis-recent">
          <h3>Visits submitted (last 120 days)</h3>
          <div className="scroll"><table className="compact"><tbody>
            <tr><th>Date</th><th>Abattoir</th><th>Visit type</th><th>By</th><th className="n">Visit score</th><th className="n">Findings</th><th></th></tr>
            {plan.recent.map((x) => (
              <tr key={x.id}><td>{x.done_on}</td><td>{x.name}<div className="small">{x.province}</div></td><td>{x.type}</td><td>{x.by}</td>
                <td className="n">{x.score == null ? '-' : `${fmt(x.score, 2)} %`}</td><td className="n">{x.findings}</td>
                <td>{x.change_requested ? <span className="pill amber">Change requested</span> : null} <button className="btn ghost small" onClick={() => act('open', x.id)}>Open</button></td></tr>
            ))}
          </tbody></table></div>
        </div>
      ) : null}

      <div className="toolbar" style={{ marginTop: 16 }}>
        <label htmlFor="visDuty">Who was on duty at</label>
        <select id="visDuty" data-testid="vis-duty-sel" value={dutyAb} onChange={(e) => setDutyAb(e.target.value)}>
          {plan.abattoirs.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
        </select>
      </div>
      {duty ? <DutyCard d={duty} canWrite={plan.can_write} act={act} busy={busy} />
        : !plan.abattoirs.length ? <div className="note">No FSA-client abattoir in your view.</div>
          : duty === undefined ? <p className="sub">Loading...</p> : <div className="note">The on-duty card could not be read just now. Choose the abattoir again.</div>}
    </div>
  );
}

function DutyCard({ d, canWrite, act, busy }) {
  return (
    <div className="card" data-testid="vis-duty" style={{ marginTop: 16 }}>
      <h3>Who was on duty: {d.name}</h3>
      <p className="sub" style={{ margin: '0 0 6px' }}>For {d.day_text} (the last slaughter day). Only people the PEO has designated count toward the number required; everyone else is shown as &quot;not counting&quot;.</p>
      <div style={{ marginBottom: 8 }}>
        <span className="pill brand">Required: {d.required.MI} MI + {d.required[d.ex]} {d.ex_name}</span>{' '}
        <span className={`pill ${d.gap ? 'red' : 'green'}`} data-testid="vis-gap">On duty and counting: {d.counting.MI} MI + {d.counting[d.ex]} {d.ex_name}{d.gap ? ` · gap ${d.gap}` : ' · meets'}</span>
      </div>
      <div className="scroll"><table data-testid="vis-duty-table"><tbody>
        <tr><th>Name</th><th>Role</th><th>Designation</th><th>Attendance</th><th>Counts toward required</th></tr>
        {d.rows.length ? d.rows.map((r, i) => (
          <tr key={i}><td>{r.name}</td><td>{r.role_name}</td>
            <td>{r.designated ? <span className="pill green">Designated</span> : <span className="pill amber">Awaiting PEO designation</span>}</td>
            <td>{r.attendance}{r.source ? <div className="small">from the {r.source}</div> : null}</td>
            <td>{r.counts ? 'Yes' : <span className="pill grey">Not counting</span>}</td></tr>
        )) : <tr data-empty><td colSpan={5}>Nobody placed here.</td></tr>}
      </tbody></table></div>
      <div className="small" style={{ marginTop: 6 }}>Veterinarian: {d.vet ? `${d.vet.name}, ${fmt(d.vet.delivered, 1)} of ${fmt(d.vet.required, 1)} hours a week delivered (last 4 weeks)` : 'none recorded'} · Relief cover and the split between shifts are set by the regional manager.</div>
      {d.gap ? (
        <div className="alert" data-testid="vis-gap-alert">Below the number required. This raises a staffing finding for the regional manager the same day; the inspector sets the severity (Major or Minor).{' '}
          {canWrite ? <button className="btn small" data-testid="vis-raise-staffing" disabled={busy} onClick={() => act('staffing', d.code)}>Raise staffing finding</button> : null}</div>
      ) : null}
      <div className="small">Attendance comes from the attendance register, or from the daily records where the register holds no line for the person. This card also builds the monthly Attendance Register and the Overtime / Night Shift Record (documents 1 and 2 of the 8 monthly documents).</div>
    </div>
  );
}

function NoteBox({ v, q, act, lock }) {
  const [t, setT] = useState(v.notes[q] || '');
  useEffect(() => { setT(v.notes[q] || ''); }, [v.id, q]);   // eslint-disable-line react-hooks/exhaustive-deps
  return <input type="text" value={t} onChange={(e) => setT(e.target.value)} onBlur={() => { if (t !== (v.notes[q] || '')) act('save', { note: [q, t] }); }} placeholder="Note (required)" data-testid={`vis-note-${q}`} disabled={lock} style={{ marginTop: 4, width: '100%' }} />;
}

function Checklist({ v, plan, act, busy }) {
  const lock = !v.can_edit;
  const secs = [...new Set(plan.questions.map((q) => q.sec))];
  const sc = v.score;
  const d = v.duty;
  const ex = d.ex || 'ME';
  const btn = (q) => ANS.map(([k, l]) => (
    <span key={k}><button className={`btn small ${v.answers[q.id] === k ? '' : 'ghost'}`} data-testid={`vis-ans-${q.id}-${k}`} disabled={lock || busy}
      onClick={() => act('save', { answer: [q.id, v.answers[q.id] === k ? '' : k] })}>{l}</button> </span>
  ));
  return (
    <div className="card" data-testid="vis-checklist" style={{ marginTop: 16 }}>
      <div className="row"><h3>Visit: {v.name} ({v.province})</h3>{v.status === 'submitted' ? <span className="pill green">Submitted and locked</span> : v.status === 'discarded' ? <span className="pill grey">Closed without saving</span> : <span className="pill amber">In progress</span>}</div>
      <div className="note" data-testid="vis-docno">Form: Abattoir Visit Report, form number and version <b>to confirm</b> (McAuley&apos;s app carries ADM-091 V-002, dated 01/08/2025; asked on the Questions page whether it is final).</div>
      <div className="toolbar" style={{ margin: '6px 0' }}>
        <label htmlFor="visType">Visit type</label>
        <select id="visType" data-testid="vis-type" value={v.type} disabled={lock || busy} onChange={(e) => act('save', { type: e.target.value })}>{plan.types.map((x) => <option key={x}>{x}</option>)}</select>
        <span className="small" data-testid="vis-type-note">One list for all visits. Only approved visits count towards the 4 a year.</span>
      </div>
      <div className="small">Questions are drafts written by FSA from the inspection procedure; the Operations Manager&apos;s final Abattoir Visit Report template is not confirmed. N/A is left out of the score. {v.by ? `Visitor: ${v.by}.` : ''}</div>
      <div className="spblock"><h4>Who was on duty <span className={`pill ${d.gap ? 'red' : 'green'}`}>{d.gap ? 'No' : 'Yes'} (from the on-duty card)</span></h4>
        <div className="small">{d.required ? `Required number of designated inspectors and examiners on duty: ${d.required.MI} + ${d.required[ex]}; counting: ${d.counting.MI} + ${d.counting[ex]}${d.day_text ? ` (${d.day_text})` : ''}.` : `On duty when the visit was recorded: ${d.day_text || ''}.`} Filled in automatically, not typed again.</div></div>
      {secs.map((s) => (
        <div className="spblock" key={s}><h4>{s}</h4>
          {plan.questions.filter((q) => q.sec === s).map((q) => (
            <div key={q.id} style={{ padding: '6px 0', borderTop: '1px solid var(--line)' }}>
              <div>{q.q}{q.legal ? <> <span className="pill grey">legal requirement</span></> : null}</div>
              <div style={{ marginTop: 4 }}>{btn(q)}</div>
              {['p', 'na'].includes(v.answers[q.id]) ? <NoteBox v={v} q={q.id} act={act} lock={lock} /> : null}
              {v.answers[q.id] === 'n' ? (
                <div style={{ marginTop: 4 }}><label className="small">Finding severity </label>
                  <select data-testid={`vis-find-${q.id}`} value={v.findings[q.id] || ''} disabled={lock || busy} onChange={(e) => act('save', { finding: [q.id, e.target.value] })}>
                    <option value="">choose</option>{['Critical', 'Major', 'Minor'].map((x) => <option key={x}>{x}</option>)}
                  </select>
                  <span className="small"> Critical: same day, the regional manager is told at once. Major and Minor: the inspector sets the due date. State the evidence, not the person; name the clause and the measurement.</span></div>
              ) : null}
            </div>
          ))}
        </div>
      ))}
      <div className="spblock"><h4>Previous findings at this abattoir ({v.cars.length})</h4>
        {v.cars.length ? v.cars.map((n) => (
          <div key={n.id} style={{ padding: '6px 0', borderTop: '1px solid var(--line)' }}><b>{n.car}</b> {n.level}: {n.what}
            <div style={{ marginTop: 4 }}><select data-testid={`vis-prev-${n.car}`} value={v.previous[n.id] || ''} disabled={lock || busy} onChange={(e) => act('save', { previous: [n.id, e.target.value] })}>
              <option value="">choose</option>{plan.previous_options.map((o) => <option key={o} value={o}>{o}</option>)}</select></div></div>
        )) : <div className="small">No open findings.</div>}
        <div className="small">The visit cannot be submitted while a previous finding is unanswered.</div></div>
      <div className="card tile">
        <div className="k">Visit score</div>
        <div className="v" data-testid="vis-score">{sc.pct == null ? '-' : `${fmt(sc.pct, 2)} %`}</div>
        <div className="c" data-testid="vis-calc">{sc.pct == null ? 'Answer the questions.' : `${fmt(sc.points, 1)} points (Yes = 1, Partial = 0,5) ÷ ${sc.answered} answered, N/A (${sc.na}) left out`}</div>
        <div className="c" data-testid="vis-risk">Risk level: {sc.critical ? <><b>Critical</b> (a critical finding was raised)</> : 'the Low, Medium and High cut-offs are not set yet (to be set by Louis)'}.</div>
      </div>
      <div className="spblock"><h4>Sign-off</h4>
        <div className="small">Both parties sign. After submitting, the record is locked. The assistant regional manager may submit a visit alone (Louis, 8 Nov 2026); only the regional manager approves a change afterwards.</div>
        <div className="warnbox" data-testid="vis-sign-sentence">{plan.sign_text}</div>
        <button className={`btn small ${v.signed_official ? '' : 'ghost'}`} data-testid="vis-sig1" disabled={lock || busy} onClick={() => act('sign', 'official')}>{v.signed_official ? 'Signed' : 'Sign'}: FSA official</button>{' '}
        <button className={`btn small ${v.signed_manager ? '' : 'ghost'}`} data-testid="vis-sig2" disabled={lock || busy} onClick={() => act('sign', 'manager')}>{v.signed_manager ? 'Signed' : 'Sign'}: abattoir manager</button>
      </div>
      <div className="actions" style={{ marginTop: 10 }}>
        {v.can_edit ? <>
          <button className="btn" data-testid="vis-submit" disabled={!!v.problems.length || busy} onClick={() => act('submit')}>Submit visit</button>{' '}
          <button className="btn ghost" data-testid="vis-cancel" disabled={busy} onClick={() => act('cancel')}>Close without saving</button>{' '}
          {v.problems.length ? <span className="small" data-testid="vis-missing">Still to do: {v.problems.join(', ')}.</span> : null}
        </> : v.status === 'in_progress' ? <span className="small">This visit is being recorded by {v.by}; only that person changes it.</span> : null}
      </div>
      {v.status === 'submitted' ? (
        <>
          <div className="ok" data-testid="vis-locked">Visit submitted and locked on {v.done_on}. Abattoir Visit Report (draft layout): {v.name}, score {sc.pct == null ? '-' : `${fmt(sc.pct, 2)} %`}, {Object.keys(v.findings).length} finding(s), both signatures.</div>
          <div style={{ marginTop: 8 }}>
            {v.can_approve ? <button className="btn" data-testid="vis-approve" disabled={busy} onClick={() => act('approve')}>Approve the change request</button>
              : v.change_requested ? <span className="pill amber" data-testid="vis-reqsent">Change requested: waiting for the regional manager</span>
                : v.can_request_change ? <button className="btn ghost" data-testid="vis-reqchange" disabled={busy} onClick={() => act('reqchange')}>Request a change (the regional manager approves)</button>
                  : <span className="small">The regional manager can amend a locked visit after a change request; every change is logged.</span>}{' '}
            <button className="btn ghost" data-testid="vis-new" onClick={() => act('newvisit')}>Back to my visits</button>
          </div>
        </>
      ) : v.status === 'discarded' ? <div style={{ marginTop: 8 }}><button className="btn ghost" data-testid="vis-new" onClick={() => act('newvisit')}>Back to my visits</button></div> : null}
      <HistPanel list={v.history} />
    </div>
  );
}

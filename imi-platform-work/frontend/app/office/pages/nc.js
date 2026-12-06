'use client';
// Office website tab "Non-compliances": Louis's design (renderNc, ncTable, renderNcDetail, renderNcReal in IMI website mock-up - DEMO COPY for
// Department, 6 Nov 2026) on the REAL corrective actions (CARs) of the ledger. Contract: ../OFFICE-BUILD-CONTRACT.md
// - One CAR store: the list is the ledger's register (GET cars/register, the viewer's scope, the last 90 days plus every older CAR still open;
//   "Show older CARs" lists every CAR). Louis's CAR rules (19 Nov 2026, "I like c"): the three lists Needs me / Waiting on others / Closed,
//   decided by the server for THIS person (bucket); for the industry user a CAR to his abattoir waiting for its answer is in "Needs me".
// - One CAR (go('nc', { id })): GET office/register/cars/<id>: the register line, who did what when (history), the recorded reply, the
//   abattoir's own answers and what this person may do now. Every action is the ledger's own route with its own rules: office review
//   (verify and close, return, close without reply; finger signature), new due date, withdraw, the regional manager's correction within the
//   correction window (72 hours, the server's number), the vet's check on site. The industry user answers its own CAR (POST
//   office/register/records/<rid>/cars/<id>/answer): stored with the CAR's history, the inspector records it as the recipient's reply.
// - Read-only roles (PEO, NEO) see everything and change nothing (the server refuses them anyway).
// This file also exports the helpers the Abattoirs and Reports tabs share (fmt, dates, ProvFilter, NcTable, ncStatus, useDeclutter).
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';

// ---------------- shared helpers (the design's own) ----------------
export const PROVINCES = ['Eastern Cape', 'Free State', 'Gauteng', 'KwaZulu-Natal', 'Limpopo', 'Mpumalanga', 'North West', 'Northern Cape', 'Western Cape'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
export function fmt(n, d) {
  if (n === null || n === undefined || n === '') return '';
  return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }).replace(/[  ]/g, ' ');
}
function dObj(s) { return new Date(`${String(s).slice(0, 10)}T12:00:00Z`); }
export function dShort(s) { if (!s) return '-'; const d = dObj(s); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`; }
export function dNice(s) { if (!s) return '-'; const d = dObj(s); return `${DAYS[d.getUTCDay()]} ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`; }
export const SEV_RANK = { Critical: 0, Major: 1, Minor: 2 };
export const SEV_CLASS = { Critical: 'red', Major: 'amber', Minor: 'grey' };
export const STATUS_CLASS = { Open: 'amber', 'Action submitted': 'brand', Overdue: 'red', Closed: 'green', Withdrawn: 'grey' };

// The design's declutter (Louis, 7 Nov 2026: "the pages are too busy"): long explanatory notes are taken off the page (the Compliance tab
// lists them). The design's own rule (isDescriptionNode), run on this page after every render.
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
    if (!ref.current) return;
    ref.current.querySelectorAll('.sub, .small, .note, .alert').forEach((el) => {
      if (isDescriptionNode(el)) el.classList.add('moved'); else el.classList.remove('moved');
    });
  });
}

// The design's province filter: all nine provinces always listed; the ones outside this role's view are shown but cannot be chosen.
export function provincesOf(view, abattoirs) {
  const fromAbs = [...new Set((abattoirs || []).map((a) => a.province).filter(Boolean))];
  const national = view.key === 'ho' || view.key === 'dept';
  const inView = national ? [...new Set([...PROVINCES, ...fromAbs])] : [...new Set([...(view.provinces || []), ...fromAbs])];
  const all = [...PROVINCES, ...fromAbs.filter((p) => !PROVINCES.includes(p)).sort()];
  return { all, inView, one: inView.length === 1 ? inView[0] : null };
}
export function ProvFilter({ view, abattoirs, value, onChange }) {
  const { all, inView, one } = provincesOf(view, abattoirs);
  return (
    <>
      <label htmlFor="provSel">Province</label>
      <select id="provSel" data-testid="prov-filter" value={one || value || ''} onChange={(e) => onChange(e.target.value)}>
        {one ? null : <option value="">{view.key === 'dept' ? 'All 9 provinces' : `All${view.provinces ? ' in my region' : ''}`}</option>}
        {all.map((p) => (inView.includes(p) ? <option key={p} value={p}>{p}</option> : <option key={p} value={p} disabled>{p} (not in your view)</option>))}
      </select>
    </>
  );
}

// ---------------- the CAR words (the ledger's, as the office CAR page says them: frontend/app/manager/cars.js) ----------------
export const CAR_REFUSAL = {
  check_required: 'a Major or Critical CAR needs an effective check on site in this round before it can be accepted',
  reply_required: 'the recipient\'s reply of this round is not recorded yet (the inspector records it on the CAR)',
  reasons_required: 'a written reason is required',
  due_date_required: 'a new due date is required',
  car_not_issued: 'the CAR is not issued yet',
  car_withdrawn: 'the CAR is withdrawn',
  car_closed: 'the CAR is already closed',
  already_withdrawn: 'the CAR is already withdrawn',
  own_car: 'you raised this CAR or it is directed at you: someone else must do this',
  not_permitted: 'your role or area does not allow this on this CAR (a CAR to FSA staff: only the regional manager or the IMI manager)',
  review_not_applicable: 'this CAR is not in a state for this review',
  review_conditions_not_met: 'the conditions for this review are not met (reply and check of this round)',
  malformed: 'the form was not complete or not in the right form',
  nothing_changed: 'nothing was changed',
  immediate_action_required: 'a Major or Critical needs the immediate action: type it in the same correction',
  not_to_the_abattoir: 'this CAR is not directed at the abattoir: the abattoir does not answer it',
  refused_by_database: 'the database refused it',
};
export function windowWords(hours) { return hours ? `${hours} hours` : 'hours of the correction window'; }
export function refusalWords(status, code, hours) {
  if (status === 403) return 'your role or area does not allow this on this CAR';
  if (code === 'correction_window_closed') return `the ${windowWords(hours)} for a correction are over (counted from when FSA received the CAR). Withdraw this CAR and the inspector raises a new one`;
  return CAR_REFUSAL[code] || `refused (${code || status})`;
}
function reasonWords(r, reason, hours) {
  const d = r.days_overdue || 0;
  return {
    critical_open: '! CRITICAL OPEN',
    overdue: `! OVERDUE ${d} day${d === 1 ? '' : 's'}: no reply yet`,
    not_issued: '! NOT ISSUED yet',
    to_review: 'TO REVIEW: the reply is in',
    check_on_site: 'CHECK ON SITE: the reply is in',
    new_today: `NEW TODAY: check the wording (${windowWords(hours)})`,
    correction_open: `Wording may still be corrected (${windowWords(hours)})`,
    your_answer: `YOUR ANSWER: corrective action${r.due_on ? ` due ${dShort(r.due_on)}` : ''}`,
  }[reason] || reason;
}
const REASON_ORDER = ['critical_open', 'overdue', 'your_answer', 'not_issued', 'to_review', 'check_on_site', 'new_today', 'correction_open'];
export function statusLine(r, hours) {
  if (r.needs_reasons && r.needs_reasons.length) return reasonWords(r, r.needs_reasons[0], hours);
  if (r.status === 'issued' && (r.flags || []).includes('overdue')) return `! OVERDUE ${r.days_overdue || 0} day${r.days_overdue === 1 ? '' : 's'}: waiting for the reply`;
  if (r.status === 'withdrawn') return (r.flags || []).includes('awaiting_replacement') ? 'withdrawn: waiting for the new CAR' : 'withdrawn';
  if (r.status === 'closed') return r.N6 === 'Yes (closed without reply)' ? 'closed without reply' : 'closed';
  if (r.status === 'issued' && r.abattoir_answered) return 'the abattoir answered: the inspector records the reply';
  return {
    raised: 'waiting: the inspector issues it',
    issued: `waiting for the reply${r.due_on ? ` (due ${dShort(r.due_on)})` : ''}`,
    awaiting_check: 'waiting for the check on site',
    awaiting_review: 'waiting for the office review',
  }[r.status] || r.status_text;
}
// The industry user: a CAR to its abattoir, issued, with no answer of the abattoir in the current round, needs it (its own answer).
export function forViewer(r, view) {
  if (view && view.key === 'ind' && r.status === 'issued' && r.recipient_type === 'abattoir' && !r.abattoir_answered) {
    return { ...r, bucket: 'needs_me', needs_reasons: [...(r.needs_reasons || []).filter((x) => x === 'overdue'), 'your_answer'] };
  }
  return r;
}
// The design's status words for a ledger CAR: Open, Action submitted, Overdue, Closed (and Withdrawn, which the design has no word for).
export function ncStatus(r) {
  if (r.status === 'closed') return 'Closed';
  if (r.status === 'withdrawn') return 'Withdrawn';
  if ((r.flags || []).includes('overdue')) return 'Overdue';
  if (r.status === 'awaiting_check' || r.status === 'awaiting_review' || (r.status === 'issued' && r.abattoir_answered)) return 'Action submitted';
  return 'Open';
}
export function ownerOf(r) {
  if (r.recipient_type === 'abattoir') return r.recipient || r.abattoir_name;
  return !r.recipient || r.recipient === r.recipient_type ? r.recipient_type : `${r.recipient_type}: ${r.recipient}`;
}
// A CAR to FSA staff is internal: never handed to the abattoir (Louis, addendum 11 2.3.1), so the industry user never lists it.
export function visibleTo(view) { return (r) => !(view && view.key === 'ind' && r.recipient_type === 'FSA staff'); }
export function categoryOf(r) { return (r.wording && r.wording.category) || ''; }
export function Evidence() {
  // Louis, D7: no photos in the pilot (the paper CAR's images box), so the design's evidence column says "none".
  return <span className="ev"><span className="small">none</span></span>;
}
function rank(r) { const i = REASON_ORDER.indexOf((r.needs_reasons || [])[0]); return i < 0 ? 99 : i; }
export function sortNc(list, bucket) {
  return [...list].sort((x, y) => (bucket === 'needs_me' ? rank(x) - rank(y) : 0) || (SEV_RANK[x.N5] ?? 3) - (SEV_RANK[y.N5] ?? 3)
    || String(y.date).localeCompare(String(x.date)) || String(y.N2).localeCompare(String(x.N2)));
}

export function NcTable({ rows, provOf, go, hours }) {
  return (
    <div className="scroll">
      <table data-testid="nc-table" style={{ minWidth: 760 }}>
        <thead><tr><th>Ref</th><th>Severity</th><th>Category</th><th>Abattoir · location</th><th>Evidence</th><th>Owner</th><th>Due</th><th>Status</th></tr></thead>
        <tbody>
          {rows.map((r) => {
            const st = ncStatus(r);
            const line = statusLine(r, hours);
            return (
              <tr key={r.nc_id} className="click" data-nc={r.nc_id} data-testid={`nc-row-${r.N2}`} onClick={() => go('nc', { id: r.nc_id })}>
                <td>{r.N2}<div className="small">{dShort(r.date)}</div></td>
                <td><span className={`pill ${SEV_CLASS[r.N5] || 'grey'}`}>{r.N5}</span></td>
                <td>{categoryOf(r)}</td>
                <td>{r.abattoir_name || r.abattoir_code}<div className="small">{r.N3}{provOf && provOf(r.abattoir_code) ? ` · ${provOf(r.abattoir_code)}` : ''}</div></td>
                <td><Evidence /></td>
                <td>{ownerOf(r)}</td>
                <td>{r.due_on ? dShort(r.due_on) : '-'}</td>
                <td><span className={`pill ${STATUS_CLASS[st]}`}>{st}</span>{line && line.toLowerCase() !== st.toLowerCase() ? <div className="small" data-testid="nc-line">{line}</div> : null}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function HistPanel({ lines, testid }) {
  return (
    <div className="histpanel" data-testid="hist-panel" data-hist-kind="nc"><h4>History of this record: who did what, when</h4>
      <ul className="hist" data-testid={testid}>
        {(lines || []).length ? lines.map((h, i) => <li key={i} data-testid="hist-line"><b>{h.at} · {h.who}</b>{h.what}</li>)
          : <li data-testid="hist-line"><b>-</b>Nothing recorded yet.</li>}
      </ul>
      <div className="small" data-testid="hist-server">FSA&apos;s server writes each line when the action happens; no user can change or delete it (append-only, chained in the day&apos;s ledger). Kept 5 years with the record.</div>
    </div>
  );
}

// the small number on the tab: the non-compliances still open in this person's view (the design's count)
export async function count({ api: call, view }) {
  const r = await call('cars/register');
  if (r.status !== 200) return null;
  return r.data.rows.filter(visibleTo(view)).filter((x) => x.status !== 'closed' && x.status !== 'withdrawn').length;
}

export default function NcPage(props) {
  return props.params && props.params.id ? <NcDetail {...props} id={props.params.id} /> : <NcList {...props} />;
}

const BUCKETS = [['needs_me', 'Needs me'], ['waiting', 'Waiting on others'], ['closed', 'Closed']];

function NcList({ view, go }) {
  const [data, setData] = useState(null);
  const [abs, setAbs] = useState([]);
  const [prov, setProv] = useState('');
  const [ab, setAb] = useState('');
  const [sev, setSev] = useState('');
  const [older, setOlder] = useState(false);
  const [bucket, setBucket] = useState(null);
  const ref = useRef(null);
  useDeclutter(ref);
  useEffect(() => {
    let alive = true;
    setData(null);
    api(`cars/register${older ? '?older=1' : ''}`).then((r) => { if (alive) setData(r.status === 200 ? r.data : { error: r.status }); });
    return () => { alive = false; };
  }, [older]);
  useEffect(() => {
    let alive = true;
    api('office/register/abattoirs').then((r) => { if (alive && r.status === 200) setAbs(r.data.abattoirs); });
    return () => { alive = false; };
  }, []);
  const provOf = (code) => (abs.find((a) => a.code === code) || {}).province || '';
  const { one } = provincesOf(view, abs);
  const pv = one || prov;
  const choice = data && !data.error ? (data.abattoirs || []).filter((a) => !pv || provOf(a.code) === pv) : [];
  const abNow = choice.some((a) => a.code === ab) ? ab : '';
  const rows = data && !data.error ? data.rows.filter(visibleTo(view)).map((r) => forViewer(r, view)).filter((r) => (!pv || provOf(r.abattoir_code) === pv) && (!abNow || r.abattoir_code === abNow) && (!sev || r.N5 === sev)) : [];
  const n = { needs_me: 0, waiting: 0, closed: 0 };
  rows.forEach((r) => { n[r.bucket] = (n[r.bucket] || 0) + 1; });
  const cur = bucket || (n.needs_me ? 'needs_me' : n.waiting ? 'waiting' : n.closed ? 'closed' : 'needs_me');
  const list = sortNc(rows.filter((r) => r.bucket === cur), cur);
  const hours = data && data.correction_window_hours;
  return (
    <div ref={ref} data-testid="page-nc">
      <h2>Non-compliances</h2><p className="sub">Raised on the phone (what, where, how serious, photo, voice note). The full corrective action is done here on the website.</p>
      <div className="toolbar">
        <ProvFilter view={view} abattoirs={abs} value={prov} onChange={(v) => { setProv(v); setAb(''); }} />
        <label htmlFor="ncAb">Abattoir</label>
        <select id="ncAb" data-testid="nc-ab" value={abNow} onChange={(e) => setAb(e.target.value)}>
          <option value="">All</option>
          {choice.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
        </select>{' '}
        <label htmlFor="ncSev">Severity</label>
        <select id="ncSev" data-testid="nc-sev" value={sev} onChange={(e) => setSev(e.target.value)}>
          <option value="">All</option>{['Critical', 'Major', 'Minor'].map((s) => <option key={s}>{s}</option>)}
        </select>
        <label><input type="checkbox" id="ncOlder" data-testid="nc-older" checked={older} onChange={(e) => setOlder(e.target.checked)} /> Show older CARs</label>
      </div>
      <div className="tabs2" role="group" aria-label="Which non-compliances to list">
        {BUCKETS.map(([k, w]) => <button key={k} type="button" data-testid={`nc-bucket-${k}`} className={cur === k ? 'on' : ''} aria-pressed={cur === k} onClick={() => setBucket(k)}>{w} ({n[k] || 0})</button>)}
      </div>
      <div className="card" style={{ padding: 0 }}>
        {!data ? <p className="muted" style={{ margin: 12 }}>Loading...</p>
          : data.error ? <div className="alert" style={{ margin: 12 }} data-testid="nc-error">Could not load the non-compliances ({data.error}).</div>
            : list.length ? <NcTable rows={list} provOf={provOf} go={go} hours={hours} />
              : <div className="ok" style={{ margin: 12 }} data-testid="nc-empty">{cur === 'needs_me' ? 'Nothing needs you in this view.' : cur === 'waiting' ? 'Nothing open in this view.' : 'Nothing closed in this view.'}</div>}
      </div>
      {data && !data.error && data.window && !data.window.older_shown && data.window.from
        ? <div className="small" data-testid="nc-window">Showing the CARs raised in the last {data.window.days} days (from {dShort(data.window.from)}) and every older CAR that is still open.</div> : null}
      <div className="small">Critical = slaughter stopped or an immediate risk; alerts the regional manager and the technical manager at once. Major = told the same day. Minor = weekly summary.</div>
    </div>
  );
}

// ---------------- one non-compliance (renderNcDetail) ----------------
function Signature({ sigRef, onDrawn }) {
  const drawing = useRef(false);
  return (
    <canvas ref={sigRef} data-testid="car-review-sig" width={300} height={110} style={{ touchAction: 'none', border: '1px solid var(--line)', borderRadius: 6, background: 'var(--card)', color: 'var(--ink)', maxWidth: '100%' }}
      onPointerDown={(e) => { drawing.current = true; const c = e.currentTarget; const x = c.getContext('2d'); const b = c.getBoundingClientRect(); x.lineWidth = 3; x.strokeStyle = getComputedStyle(c).color; x.beginPath(); x.moveTo((e.clientX - b.left) * (c.width / b.width), (e.clientY - b.top) * (c.height / b.height)); }}
      onPointerMove={(e) => { if (!drawing.current) return; const c = e.currentTarget; const x = c.getContext('2d'); const b = c.getBoundingClientRect(); x.lineTo((e.clientX - b.left) * (c.width / b.width), (e.clientY - b.top) * (c.height / b.height)); x.stroke(); onDrawn(); }}
      onPointerUp={() => { drawing.current = false; }} />
  );
}

const ACT_TITLE = {
  accepted: 'Verify and close', returned: 'Return to the recipient (a new round)', closed_no_reply: 'Close without the recipient\'s reply',
  due: 'New due date', withdraw: 'Withdraw', correct: 'Correct the wording', check: 'Check on site (vet)',
};

function NcDetail({ id, view, go, setNote }) {
  const [d, setD] = useState(null);
  const [reload, setReload] = useState(0);
  const [form, setForm] = useState(null);           // the industry answer
  const [act, setAct] = useState(null);             // a manager's or the vet's action
  const [drawn, setDrawn] = useState(false);
  const [sending, setSending] = useState(false);
  const [print, setPrint] = useState(null);
  const [external, setExternal] = useState(false);
  const sigRef = useRef(null);
  const busy = useRef(false);
  const ref = useRef(null);
  useDeclutter(ref);
  useEffect(() => {
    let alive = true;
    api(`office/register/cars/${encodeURIComponent(id)}`).then((r) => { if (alive) setD(r.status === 200 ? r.data : { error: r.status }); });
    return () => { alive = false; };
  }, [id, reload]);
  useEffect(() => {
    if (!d || d.error || form) return;
    const last = (d.answers || []).filter((a) => a.round_no === d.round_no).slice(-1)[0];
    setForm({ root: last ? last.root_cause : '', prev: last ? last.corrective_action : '', who: last ? last.responsible : '', due: (last && last.completion_on) || d.row.due_on || '' });
  }, [d]);   // eslint-disable-line react-hooks/exhaustive-deps
  const back = <button className="back" data-back-nc data-testid="back-nc" onClick={() => go('nc')}>&larr; All non-compliances</button>;
  if (!d) return <div ref={ref}>{back}<p className="muted">Loading...</p></div>;
  if (d.error) return <div ref={ref}>{back}<div className="alert" data-testid="nc-unavailable">Not available for this role.</div></div>;
  const r = forViewer(d.row, view);
  const w = r.wording || {};
  const st = ncStatus(r);
  const can = d.can || {};
  const hours = d.correction_window_hours;
  const lvl = r.N5;
  const answers = d.answers || [];
  const lastAnswer = answers.slice(-1)[0];
  const rootCause = d.reply ? d.reply.root_cause : lastAnswer ? lastAnswer.root_cause : '';
  const prevAction = d.reply ? d.reply.corrective_action : lastAnswer ? lastAnswer.corrective_action : '';
  const fromWhere = d.reply ? ` (${d.reply.mark})` : lastAnswer ? ' (the abattoir\'s answer on the website; the inspector records it as the reply)' : '';
  const closed = r.status === 'closed';
  const withdrawn = r.status === 'withdrawn';
  const outside = view.readOnly || view.key === 'ind';

  async function once(fn) {
    if (busy.current) return;
    busy.current = true; setSending(true);
    try { await fn(); } finally { busy.current = false; setSending(false); }
  }
  function answer() {
    return once(async () => {
      const res = await api(`office/register/records/${r.record_id}/cars/${r.nc_id}/answer`, { method: 'POST',
        body: { root_cause: form.root, corrective_action: form.prev, responsible: form.who, completion_on: form.due || null } });
      if (res.status === 200) {
        setNote(`Corrective action for ${r.N2} sent to FSA. It is kept with the CAR's history; the inspector records it as the reply and the regional manager verifies and closes.`);
        setForm(null); setReload((x) => x + 1);
      } else setNote(`Not sent: ${refusalWords(res.status, res.data.reason_code, hours)}.`);
    });
  }
  function doAct() {
    return once(async () => {
      const base = `records/${r.record_id}/cars/${r.nc_id}`;
      let res;
      if (['accepted', 'returned', 'closed_no_reply'].includes(act.kind)) {
        res = await api(`${base}/review`, { method: 'POST', body: { outcome: act.kind, text: act.reason,
          new_due_on: act.kind === 'returned' ? act.due : undefined, accepted_without_check: !!act.without,
          signature_png: sigRef.current ? sigRef.current.toDataURL('image/png') : '' } });
      } else if (act.kind === 'due') {
        res = await api(`${base}/due-change`, { method: 'POST', body: { due_on: act.due, reason: act.reason } });
      } else if (act.kind === 'withdraw') {
        res = await api(`${base}/withdraw`, { method: 'POST', body: { kind: act.wkind, reason: act.reason } });
      } else if (act.kind === 'correct') {
        const x = act.w;
        res = await api(`${base}/correct`, { method: 'POST', body: { level: x.level, area: x.area, category: x.category, description: x.description,
          immediate_action: x.immediate_action || '', clause: x.clause || '', reason: act.reason } });
      } else if (act.kind === 'check') {
        res = await api(`vet/${base}/check`, { method: 'POST', body: { effective: act.effective, note: act.reason, new_due_on: act.effective ? undefined : act.due, round_no: d.round_no } });
      }
      if (res.status === 200) {
        const words = { accepted: `${r.N2} verified and closed.`, returned: `${r.N2} returned: a new round with the new due date.`, closed_no_reply: `${r.N2} closed without the recipient's reply.`,
          due: `New due date for ${r.N2}.`, withdraw: `${r.N2} withdrawn. Its text and history stay as evidence.`,
          correct: `${r.N2} corrected by the regional manager${res.data.revision ? `: re-print it as Revision ${res.data.revision}` : ''}. The inspector is told on the phone.`,
          check: `Check on site recorded for ${r.N2}.` };
        setNote(words[act.kind]); setAct(null); setReload((x) => x + 1);
      } else {
        setNote(`Not done: ${refusalWords(res.status, res.data.reason_code, hours)}.`);
        if (res.data.reason_code === 'correction_window_closed') setAct({ ...act, closedWindow: true });
      }
    });
  }
  async function openPrint() {
    setPrint(null);
    const ext = outside || external;
    const res = await api(`records/${r.record_id}/cars/${r.nc_id}/print${ext ? '?for=external' : ''}`);
    if (res.status === 200) setPrint(res.data); else setNote(`The CAR could not be loaded (${res.status}).`);
  }
  const startAct = (kind) => { setDrawn(false); setAct({ kind, reason: '', due: '', wkind: 'to_be_replaced', without: false, effective: true, w: { ...w } }); };
  const actReady = !act ? false : ['accepted', 'returned', 'closed_no_reply'].includes(act.kind)
    ? drawn && ((act.kind === 'accepted' && !act.without) || act.reason.trim()) && (act.kind !== 'returned' || act.due)
    : act.kind === 'correct' ? act.reason.trim() && (act.w.description || '').trim() && (act.w.category || '').trim() && (act.w.level === 'Minor' || (act.w.immediate_action || '').trim())
      : act.kind === 'check' ? (act.effective || act.due) : act.reason.trim() && (act.kind !== 'due' || act.due);
  const anyAction = can.answer || can.review || can.due_change || can.withdraw || can.correct || can.check;

  return (
    <div ref={ref} data-testid="page-nc-detail">
      {back}
      <div className="row">
        <div><h2 data-testid="nc-title">{r.N2}: {w.category} at {r.N3}</h2><p className="sub">{d.abattoir.name} · {d.province} · raised {dNice(r.date)} by {r.N4}</p></div>
        <div><span className={`pill ${SEV_CLASS[lvl] || 'grey'}`}>{lvl}</span> <span className={`pill ${STATUS_CLASS[st]}`} data-testid="nc-status">{st}</span></div>
      </div>
      <div className="grid g2">
        <div className="card"><h3>Finding</h3><p data-testid="nc-what">{w.description}</p><div>Evidence: <Evidence /></div>
          <table style={{ marginTop: 10 }}><tbody>
            <tr><th>Immediate action taken (on the spot)</th><td data-testid="nc-imm">{w.immediate_action ? w.immediate_action : <span className="small">{lvl === 'Minor' ? 'Not recorded (optional for Minor)' : `Missing: required for ${lvl}`}</span>}</td></tr>
            <tr><th>Owner</th><td data-testid="nc-owner">{ownerOf(r)}</td></tr>
            <tr><th>Due date</th><td data-testid="nc-due">{r.due_on ? dNice(r.due_on) : <span className="small">not set</span>}</td></tr>
            <tr><th>Root cause</th><td data-testid="nc-root">{rootCause ? <>{rootCause}<div className="small">{fromWhere}</div></> : <span className="small">Not yet given</span>}</td></tr>
            <tr><th>Preventive action</th><td data-testid="nc-prev">{prevAction || <span className="small">Not yet given</span>}</td></tr>
            <tr><th>Status</th><td data-testid="nc-status-text">{statusLine(r, hours)}{(r.flag_texts || []).filter((t) => !/^OVERDUE/.test(t)).length ? <div className="small">{r.flag_texts.filter((t) => !/^OVERDUE/.test(t)).join('; ')}</div> : null}{r.N5_note ? <div className="small">{r.N5_note}</div> : null}</td></tr>
          </tbody></table>
          <div className="small" data-testid="nc-imm-rule">Immediate action is recorded on the phone when the finding is raised: required for Critical and Major, optional for Minor.</div>
          <HistPanel lines={d.history} testid="nc-hist" />
        </div>
        <div className="card form" data-testid="car-form"><h3>Corrective action</h3>
          {view.readOnly ? <div className="note" data-testid="ro-note">Read-only view: the PEO / Department sees the corrective action but cannot change it.</div>
            : closed ? <div className="ok" data-testid="car-closed">Closed and verified. Nothing more to do.</div>
              : withdrawn ? <div className="note" data-testid="car-withdrawn">Withdrawn: {statusLine(r, hours)}. Its text and history stay as evidence.</div>
                : (
                  <>
                    {can.answer && form ? (
                      <div data-testid="car-answer">
                        {answers.some((a) => a.round_no === d.round_no) ? <div className="ok" data-testid="car-answered">Your answer of {answers.filter((a) => a.round_no === d.round_no).slice(-1)[0].at_text} is with FSA. You may send a corrected one.</div> : null}
                        <label htmlFor="carRoot">Root cause (why it happened)</label><textarea id="carRoot" data-testid="car-root" value={form.root} onChange={(e) => setForm({ ...form, root: e.target.value })} />
                        <label htmlFor="carPrev">Corrective and preventive action (what was done so it does not happen again)</label><textarea id="carPrev" data-testid="car-prev" value={form.prev} onChange={(e) => setForm({ ...form, prev: e.target.value })} />
                        <label htmlFor="carWho">Responsible person</label><input type="text" id="carWho" data-testid="car-who" value={form.who} onChange={(e) => setForm({ ...form, who: e.target.value })} />
                        <label htmlFor="carDue">Completion date</label><input type="date" id="carDue" data-testid="car-due" value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} />
                        <label>Attachment</label><span className="small">No photos or files in the pilot (Louis, D7): the paper CAR has the images box.</span>
                        <div style={{ marginTop: 14, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                          <button className="btn" data-testid="car-submit" disabled={sending || !form.root.trim() || !form.prev.trim()} onClick={answer}>{sending ? 'Sending...' : 'Submit corrective action'}</button>
                        </div>
                        <div className="small" style={{ marginTop: 8 }}>Saved on FSA&apos;s server with the CAR&apos;s history (append-only). The inspector records it as the recipient&apos;s reply; the regional manager then verifies and closes.</div>
                      </div>
                    ) : null}
                    {view.key === 'ind' && !can.answer ? <div className="note" data-testid="car-not-yours">{r.status === 'raised' ? 'Not issued yet: the inspector issues the CAR first.' : r.recipient_type !== 'abattoir' ? `This CAR is directed at the ${r.recipient_type}: the abattoir does not answer it.` : 'Nothing to answer now.'}</div> : null}
                    {!view.readOnly && view.key !== 'ind' ? (
                      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 4 }}>
                        {(can.outcomes || []).includes('accepted') ? <button className="btn" data-car-verify data-testid="car-verify" onClick={() => startAct('accepted')}>Verify and close</button> : null}
                        {(can.outcomes || []).includes('returned') ? <button className="btn ghost" data-testid="car-return" onClick={() => startAct('returned')}>Return (new round)</button> : null}
                        {(can.outcomes || []).includes('closed_no_reply') ? <button className="btn ghost" data-testid="car-close-no-reply" onClick={() => startAct('closed_no_reply')}>Close without reply</button> : null}
                        {can.due_change ? <button className="btn ghost" data-testid="car-due-change" onClick={() => startAct('due')}>New due date</button> : null}
                        {can.correct ? <button className="btn ghost" data-testid="car-correct" onClick={() => startAct('correct')}>Correct ({windowWords(hours)})</button> : null}
                        {can.withdraw ? <button className="btn ghost" data-testid="car-withdraw" onClick={() => startAct('withdraw')}>Withdraw</button> : null}
                        {can.check ? <button className="btn" data-testid="car-check" onClick={() => startAct('check')}>Check on site</button> : null}
                      </div>) : null}
                    {!anyAction && view.key !== 'ind' ? <div className="note" data-testid="car-nothing">{statusLine(r, hours)}. Nothing for you to do on this CAR now.</div> : null}
                    {act ? (
                      <div data-testid="car-act" style={{ marginTop: 12, borderTop: '1px solid var(--line)', paddingTop: 8 }}>
                        <h3 style={{ fontSize: 16 }}>{ACT_TITLE[act.kind]}: {r.N2}</h3>
                        {act.kind === 'accepted' ? <div className="small">Needs the recipient&apos;s reply of this round{lvl !== 'Minor' ? ' and an effective check on site' : ''} (the ledger&apos;s rule). Never the person who raised it.</div> : null}
                        {act.kind === 'accepted' && r.recipient_type === 'FSA staff' ? <label><input type="checkbox" checked={act.without} onChange={(e) => setAct({ ...act, without: e.target.checked })} /> Accept without on-site check (nobody else can check: written reason required)</label> : null}
                        {act.kind === 'returned' || act.kind === 'due' ? <><label htmlFor="actDue">New due date</label><input type="date" id="actDue" data-testid="car-act-due" value={act.due} onChange={(e) => setAct({ ...act, due: e.target.value })} /></> : null}
                        {act.kind === 'withdraw' ? (
                          <div>
                            <label><input type="radio" checked={act.wkind === 'to_be_replaced'} onChange={() => setAct({ ...act, wkind: 'to_be_replaced' })} /> To be replaced (the inspector raises a new CAR that names this one)</label>
                            <label><input type="radio" checked={act.wkind === 'raised_in_error'} onChange={() => setAct({ ...act, wkind: 'raised_in_error' })} /> Raised in error</label>
                          </div>) : null}
                        {act.kind === 'check' ? (
                          <div>
                            <label><input type="radio" data-testid="car-check-yes" checked={act.effective} onChange={() => setAct({ ...act, effective: true })} /> Effective</label>
                            <label><input type="radio" data-testid="car-check-no" checked={!act.effective} onChange={() => setAct({ ...act, effective: false })} /> Not effective (a new due date: a new round)</label>
                            {!act.effective ? <><label htmlFor="chkDue">New due date</label><input type="date" id="chkDue" value={act.due} onChange={(e) => setAct({ ...act, due: e.target.value })} /></> : null}
                          </div>) : null}
                        {act.kind === 'correct' ? (act.closedWindow ? (
                          <div className="alert" data-testid="car-correct-closed">The {windowWords(hours)} for a correction of {r.N2} are over. Withdraw this CAR (it stays as evidence) and the inspector raises a new CAR that names it.</div>
                        ) : (
                          <div data-testid="car-correct-form">
                            <label>Level</label>
                            <div>{['Minor', 'Major', 'Critical'].map((l) => <label key={l} style={{ display: 'inline-block', marginRight: 14 }}><input type="radio" checked={act.w.level === l} onChange={() => setAct({ ...act, w: { ...act.w, level: l } })} /> {l}</label>)}</div>
                            <label htmlFor="corArea">Area</label>
                            <select id="corArea" value={act.w.area} onChange={(e) => setAct({ ...act, w: { ...act.w, area: e.target.value } })}>
                              {['Lairage', 'Slaughter floor', 'Stunning', 'Bleeding', 'Evisceration', 'Carcass wash', 'Chiller', 'Cut-up', 'Dispatch', 'Other'].map((a) => <option key={a}>{a}</option>)}</select>
                            <label htmlFor="corCat">Category</label><input type="text" id="corCat" maxLength={60} value={act.w.category || ''} onChange={(e) => setAct({ ...act, w: { ...act.w, category: e.target.value } })} />
                            <label htmlFor="corDesc">Description</label><textarea id="corDesc" value={act.w.description || ''} onChange={(e) => setAct({ ...act, w: { ...act.w, description: e.target.value } })} />
                            <label htmlFor="corImm">Immediate action {act.w.level !== 'Minor' ? '(required for a Major or Critical)' : '(optional for a Minor)'}</label><textarea id="corImm" value={act.w.immediate_action || ''} onChange={(e) => setAct({ ...act, w: { ...act.w, immediate_action: e.target.value } })} />
                            <label htmlFor="corClause">Regulation quoted (optional)</label><input type="text" id="corClause" maxLength={120} value={act.w.clause || ''} onChange={(e) => setAct({ ...act, w: { ...act.w, clause: e.target.value } })} />
                          </div>)) : null}
                        {act.kind === 'correct' && act.closedWindow ? null : (
                          <><label htmlFor="actReason">{act.kind === 'accepted' && !act.without ? 'Review text (optional)' : act.kind === 'check' ? 'Note (optional)' : act.kind === 'correct' ? 'Reason for the correction (required)' : 'Reason (required)'}</label>
                            <textarea id="actReason" data-testid="car-act-reason" value={act.reason} onChange={(e) => setAct({ ...act, reason: e.target.value })} /></>)}
                        {['accepted', 'returned', 'closed_no_reply'].includes(act.kind) ? <><label>Sign with the mouse or a finger</label><Signature sigRef={sigRef} onDrawn={() => setDrawn(true)} /></> : null}
                        <div style={{ marginTop: 12, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                          {act.kind === 'correct' && act.closedWindow
                            ? (can.withdraw ? <button className="btn" onClick={() => startAct('withdraw')}>Withdraw and raise a new CAR</button> : null)
                            : <button className="btn" data-testid="car-act-go" disabled={sending || !actReady} onClick={doAct}>{sending ? 'Sending...' : 'Confirm'}</button>}
                          <button className="btn ghost" onClick={() => setAct(null)}>Cancel</button>
                        </div>
                      </div>) : null}
                  </>
                )}
          <div className="noprint" style={{ marginTop: 14, display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <button className="btn ghost small" data-testid="car-print" onClick={openPrint}>Print the CAR</button>
            {!outside ? <label style={{ margin: 0 }}><input type="checkbox" data-testid="car-print-external" checked={external} onChange={(e) => { setExternal(e.target.checked); setPrint(null); }} /> For outside FSA (FSA staff names hidden)</label> : null}
          </div>
        </div>
      </div>
      {print ? (
        <div className="printform" data-testid="car-printform">
          <h3>Corrective Action Request {print.car_number} ({print.layout})</h3>
          {print.internal_text ? <p><b>{print.internal_text}. Not handed to the abattoir.</b></p> : null}
          {(print.marks || []).map((m, i) => <p key={i}><b>{m}</b></p>)}
          <table><tbody>{print.lines.map((l) => <tr key={l.no}><td>{l.no}</td><td>{l.label}</td><td data-testid={`car-print-${l.no}`}>{l.value}</td></tr>)}</tbody></table>
          <p>Observed on {print.observed_on}. Regulation quoted: {print.regulation_quoted || '-'}. Immediate action: {print.immediate_action || '-'}.{print.paper_car_no ? ` Paper CAR number: ${print.paper_car_no}.` : ''}</p>
          <div className="noprint" style={{ display: 'flex', gap: 10 }}><button className="btn" onClick={() => window.print()}>Print</button><button className="btn ghost" onClick={() => setPrint(null)}>Close</button></div>
        </div>
      ) : null}
    </div>
  );
}

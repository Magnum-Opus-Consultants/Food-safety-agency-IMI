'use client';
// Office website tab "People and designations": Louis's design (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: renderPeople,
// desigSection, desigPack, desigMailBox, desigFileCard, desigAct, staffing(); renderPeopleReal for the empty states), on the real server:
// GET office/designations/people (the caller's scope and role), the designation file GET office/designations/<id>, and the writes
// (documents, submit, received, remind, copy, province contacts) for head office and the regional managers only (Louis, 7 Nov 2026).
// The PEO, the NEO and industry see the received list and the certificate only: the server never sends them submission dates or
// document counts. People are DESIGNATED by the Department, not registered.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../lib/web-api';

function fmt(n, d) { return Number(n).toLocaleString('en-ZA', { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 }); }
const HIST_SERVER = "FSA's server writes each line when the action happens; no user can change or delete it. Kept 5 years with the record.";
const COPY_TO = ['abm', 'rm', 'peo', 'self'];

function ProvFilter({ all, inView, value, onChange, view }) {
  const one = inView.length === 1;
  const allWord = view.key === 'dept' ? 'All 9 provinces' : 'All' + (view.provinces ? ' in my region' : '');
  return (
    <>
      <label htmlFor="provSel">Province</label>
      <select id="provSel" data-testid="prov-filter" value={one ? inView[0] : value} onChange={(e) => onChange(e.target.value)}>
        {one ? null : <option value="">{allWord}</option>}
        {all.map((p) => (inView.includes(p) ? <option key={p} value={p}>{p}</option> : <option key={p} value={`x-${p}`} disabled>{p} (not in your view)</option>))}
      </select>
    </>
  );
}

function HistPanel({ list }) {
  return (
    <div className="histpanel" data-testid="hist-panel" data-hist-kind="desig">
      <h4>History of this record: who did what, when</h4>
      <ul className="hist">
        {list && list.length ? list.map((h, i) => <li key={i} data-testid="hist-line"><b>{h.at} · {h.who}</b>{h.what}</li>)
          : <li data-testid="hist-line"><b>-</b>Nothing recorded yet.</li>}
      </ul>
      <div className="small" data-testid="hist-server">{HIST_SERVER}</div>
    </div>
  );
}

function desigPill(st) {
  const cls = st === 'Designated' ? 'green' : st === 'Submitted' ? 'brand' : st === 'Pack incomplete' ? 'amber' : 'grey';
  return <span className={`pill ${cls}`}>{st}</span>;
}

function SitePill({ p }) {
  const k = p.pill.k;
  if (k === 'na') return <span className="pill grey">n/a</span>;
  if (k === 'designated') return <><span className="pill green">Designated</span> <span className="small">{p.pill.ref} · certificate on file</span></>;
  if (k === 'submitted') return <><span className="pill brand">Submitted {p.pill.on}</span> <span className="small">awaiting the designation certificate</span></>;
  if (k === 'awaiting') return <span className="pill grey">Awaiting designation</span>;
  if (k === 'pack_incomplete') return <span className="pill amber">Documents incomplete</span>;
  return <span className="pill amber">Not yet submitted</span>;
}

// the submitted date and the document count: head office and the regional managers only (the server sends them to no one else)
function DesigCols({ r, act }) {
  if (!act) return null;
  if (r.ok) return <><td>{r.submitted || '-'}</td><td className="n">{r.docs_have} of {r.docs_total}</td></>;
  return (
    <>
      <td>{r.pill.k === 'submitted' ? r.submitted : <span className="pill amber">Not yet submitted</span>}</td>
      <td className="n">{r.docs_have} of {r.docs_total}</td>
    </>
  );
}

function extraLine(e) {
  if (!e) return null;
  const role = e.role === 'PME' ? 'PME II' : e.role;
  return <div className="small" data-testid="dept-extra">incl. Department +{e.n} {role}: {e.ref}, imposed {e.date} by {e.by}; reason: {e.reason}{e.review ? `; review ${e.review}` : ''}</div>;
}

export default function PeoplePage({ view, setNote }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const [prov, setProv] = useState('');
  const [q, setQ] = useState('');
  const [sel, setSel] = useState(null);          // the application pack open
  const [mailPrev, setMailPrev] = useState(null);
  const [fileFor, setFileFor] = useState(null);
  const [file, setFile] = useState(null);
  const [copyFor, setCopyFor] = useState(null);
  const [copyTo, setCopyTo] = useState({});
  const [dsRef, setDsRef] = useState('');
  const [dsDate, setDsDate] = useState('');
  const [busy, setBusy] = useState(false);
  const typed = useRef({});                      // province contacts as typed, so two quick saves never undo each other

  const load = useCallback(async () => {
    let r = await api('office/designations/people');
    if (r.status >= 500) { await new Promise((ok) => setTimeout(ok, 2500)); r = await api('office/designations/people'); }   // once more, never polled
    if (r.status === 200) { setData(r.data); setErr(''); } else setErr(r.status === 403 ? 'Not shown for this role.' : `The server answered ${r.status}.`);
  }, []);
  const loadFile = useCallback(async (id) => {
    if (!id) { setFile(null); return; }
    const r = await api(`office/designations/${id}`);
    setFile(r.status === 200 ? r.data : null);
  }, []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadFile(fileFor); }, [fileFor, loadFile]);

  if (err) return <div className="card" data-testid="page-people"><h2>People and designations</h2><div className="note">{err}</div></div>;
  if (!data) return <div data-testid="page-people"><h2>People and designations</h2><p className="sub">Loading...</p></div>;

  const act = data.can_act;
  const one = data.provinces_in_view.length === 1;
  const inProv = (pv) => one || !prov || pv === prov;
  const abs = data.abattoirs.filter((a) => inProv(a.province) && a.client);
  const apps = act ? (data.applications || []).filter((p) => inProv(p.province)) : [];
  const got = data.received.filter((x) => inProv(x.province));
  const ql = q.toLowerCase();
  const gotShown = got.filter((x) => !ql || `${x.name} ${x.abattoir} ${x.reference} ${x.province}`.toLowerCase().includes(ql));
  const vets = data.vets.filter((v) => inProv(v.province));
  const register = data.register.filter((r) => inProv(r.province));
  const selApp = apps.find((p) => p.id === sel) || null;
  const cp = act && copyFor ? got.find((x) => x.id === copyFor) : null;
  const contact = (pv) => (data.contacts || []).find((c) => c.province === pv) || { name: '', email: '' };

  async function post(path, body, okNote) {
    if (busy) return null;
    setBusy(true);
    const r = await api(path, { method: 'POST', body: body || {} });
    setBusy(false);
    if (r.status !== 200) { setNote((r.data && r.data.text) || `Not saved: the server answered ${r.status}.`); return null; }
    if (okNote) setNote(okNote);
    await load();
    return r.data;
  }

  async function onAct(a, id, extra) {
    if (!act) return;    // the file, mail, copies and reminders belong to head office and regional managers
    if (a === 'open') { setSel(id); setMailPrev(null); const p = apps.find((x) => x.id === id); setDsRef(p ? p.reference : ''); setDsDate(''); }
    else if (a === 'close') { setSel(null); setMailPrev(null); }
    else if (a === 'remove') await post(`office/designations/${id}/documents/remove`, { item: extra });
    else if (a === 'demofile') await post(`office/designations/${id}/documents`, { item: extra, demo: true });
    else if (a === 'prep') setMailPrev(id);
    else if (a === 'back') setMailPrev(null);
    else if (a === 'send') {
      const r = await post(`office/designations/${id}/submit`, {}, "Submitted: the mail and the documents are saved on the person's file. No mail leaves this development server.");
      if (r) { setMailPrev(null); setSel(null); setFileFor(id); setFile(r); }
    } else if (a === 'got') {
      if (!dsRef.trim()) { setNote('Type the reference from the letter first.'); return; }
      const r = await post(`office/designations/${id}/received`, { reference: dsRef.trim(), letter_date: dsDate.trim() }, 'Recorded: it now shows under Designations received.');
      if (r) { setSel(null); setMailPrev(null); setFileFor(id); setFile(r); }
    } else if (a === 'file') setFileFor(id);
    else if (a === 'closefile') { setFileFor(null); setFile(null); }
    else if (a === 'chase') {
      const r = await post(`office/designations/${id}/remind`, {}, 'Reminder recorded on the file. No mail leaves this development server; the real platform sends it from FSA\'s Outlook after a manager approves it.');
      if (r) setFile(r);
    } else if (a === 'copy') { setCopyFor(id); setCopyTo({}); }
    else if (a === 'copyclose') setCopyFor(null);
    else if (a === 'copysend') {
      const to = COPY_TO.filter((k) => copyTo[k]);
      if (!to.length) { setNote('Choose who gets a copy.'); return; }
      const r = await post(`office/designations/${id}/copy`, { to }, 'Copy approved and recorded on the file. No mail leaves this development server.');
      if (r) { setCopyFor(null); if (fileFor === id) setFile(r); }
    }
  }

  async function onFile(id, item, input) {
    const f = input.files && input.files[0];
    if (!f) return;
    await post(`office/designations/${id}/documents`, { item, file_name: f.name });
    input.value = '';
  }

  async function saveContact(pv, field, value) {
    const c = { ...contact(pv), ...(typed.current[pv] || {}) };
    if ((c[field] || '') === value) return;
    const next = { name: c.name || '', email: c.email || '', [field]: value };
    typed.current[pv] = next;
    // its own call (not held back while another save is on its way): a typed contact is never dropped
    const r = await api('office/designations/contacts', { method: 'POST', body: { province: pv, ...next } });
    if (r.status !== 200) { setNote((r.data && r.data.text) || `Not saved: the server answered ${r.status}.`); return; }
    setNote(`Saved: the designations contact for ${pv}.`);
    await load();
  }

  const waiting = apps;
  return (
    <div data-testid="page-people">
      <h2>People and designations</h2>
      <p className="sub">Inspectors, examiners, classifiers and vets by abattoir, the designation register, and gaps against the guideline. The Department designates each inspector, meat examiner and veterinarian; an inspection by someone without a valid designation is a legal problem.</p>
      <div className="alert" data-testid="popia-note">Privacy: every name here is made up. In the real platform, personal information about inspectors stays private and the Protection of Personal Information Act (POPIA) applies: access is by role (a person sees their own record; supervisors and managers their team; the PEO the designations in its province; industry only who is on its own site). No ID numbers, pay or home details are kept here.</div>
      <div className="toolbar"><ProvFilter all={data.provinces_all} inView={data.provinces_in_view} value={prov} onChange={setProv} view={view} /></div>

      <div className="card" data-testid="desig-apps-card">
        <h3>Designation applications {act ? `(${waiting.length} waiting)` : ''}</h3>
        <p className="sub" style={{ margin: '0 0 8px' }}>Each inspector, examiner and veterinarian needs the Department&apos;s designation. FSA submits the documents and the proof of payment to the province, mails them to the person there who handles designations, and records the designation when it arrives.</p>
        {act ? (waiting.length ? (
          <div className="scroll"><table data-testid="desig-apps"><tbody>
            <tr><th>Person</th><th>Role</th><th>Abattoir</th><th>Province</th><th>Documents</th><th>Status</th><th></th></tr>
            {waiting.map((p) => (
              <tr key={p.id} data-pid={p.id}>
                <td><b>{p.name}</b></td><td>{p.role_name}</td><td>{p.abattoir}</td><td>{p.province}</td>
                <td className="n">{p.docs.filter((d) => d.file_name).length} of {p.docs.length}</td>
                <td>{desigPill(p.status_word)}{p.sent_on ? <div className="small">submitted {p.sent_on}{p.sent_to ? ` to ${p.sent_to}` : ''}</div> : null}</td>
                <td>
                  <button className="btn ghost small" data-testid="desig-open" onClick={() => onAct('open', p.id)}>Open the pack</button>
                  {p.status === 'submitted' ? <> <button className="btn ghost small" data-testid="desig-file-btn" onClick={() => onAct('file', p.id)}>File</button></> : null}
                </td>
              </tr>
            ))}
          </tbody></table></div>
        ) : <div className="ok">No designation application waiting in this view.</div>)
          : <div className="note">Applications are handled by FSA head office and the regional managers. You see the designations received below.</div>}
      </div>

      {selApp ? (mailPrev === selApp.id ? <MailBox p={selApp} c={contact(selApp.province)} onAct={onAct} busy={busy} />
        : <Pack p={selApp} onAct={onAct} onFile={onFile} dsRef={dsRef} setDsRef={setDsRef} dsDate={dsDate} setDsDate={setDsDate} busy={busy} />) : null}

      {act && fileFor && file ? <FileCard f={file} onAct={onAct} busy={busy} /> : null}

      <div className="card" data-testid="desig-got-card">
        <div className="row">
          <h3>Designations received: quick access ({gotShown.length}{gotShown.length !== got.length ? ` of ${got.length}` : ''})</h3>
          <span><label htmlFor="desigQ" className="small">Find </label><input type="text" id="desigQ" data-testid="desig-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, abattoir, reference" /></span>
        </div>
        <div className="scroll"><table className="compact" data-testid="desig-got"><tbody>
          <tr><th>Person</th><th>Role</th><th>Abattoir</th><th>Province</th><th>Reference</th><th>Date</th>{act ? <><th>Application submitted</th><th>Supporting documents</th></> : null}<th>Designation certificate</th><th></th></tr>
          {gotShown.length ? gotShown.map((x) => (
            <tr key={x.id} data-pid={x.id}>
              <td><b>{x.name}</b></td><td>{x.role_name}</td><td>{x.abattoir}</td><td>{x.province}</td><td>{x.reference}</td><td>{x.date}</td>
              <DesigCols r={x} act={act} />
              <td><span className="pill green">On file</span> <span className="small">{x.certificate}</span></td>
              <td style={{ whiteSpace: 'nowrap' }}>
                <button className="btn ghost small" onClick={() => setNote(`${x.certificate}: only the file's name is kept on this server; the file itself is not stored here yet.`)}>Open</button>
                {act ? <> <button className="btn ghost small" data-testid="desig-file-open" onClick={() => onAct('file', x.id)}>File</button> <button className="btn ghost small" data-testid="desig-copy-open" onClick={() => onAct('copy', x.id)}>Send a copy</button></> : null}
              </td>
            </tr>
          )) : <tr data-empty><td colSpan={10}>No designation matches.</td></tr>}
        </tbody></table></div>
      </div>

      {cp ? (
        <div className="card" data-testid="desig-copy">
          <h3>Send a copy of the designation: {cp.name}</h3>
          <p className="sub" style={{ margin: '0 0 8px' }}>Choose who gets a copy of the letter ({cp.certificate}). Managers can pass it on at once, for example to the abattoir when an inspector&apos;s designation is needed on site.</p>
          {[['abm', `The abattoir manager of ${cp.abattoir}`], ['rm', `The regional manager for ${cp.province}`], ['peo', `The PEO office, ${cp.province}${contact(cp.province).email ? ` (${contact(cp.province).email})` : ''}`], ['self', 'The person concerned']].map(([k, l]) => (
            <div key={k}><label><input type="checkbox" data-copy-to={k} checked={!!copyTo[k]} onChange={(e) => setCopyTo((c) => ({ ...c, [k]: e.target.checked }))} /> {l}</label></div>
          ))}
          <div style={{ marginTop: 10, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button className="btn" data-testid="desig-copy-send" disabled={busy} onClick={() => onAct('copysend', cp.id)}>Approve and send</button>
            <button className="btn ghost" onClick={() => onAct('copyclose')}>Cancel</button>
          </div>
          <div className="small">Each copy is recorded on the person&apos;s file. No mail leaves this development server; in the real platform each copy goes from FSA&apos;s Outlook after a manager approves it.</div>
        </div>
      ) : null}

      {act ? (
        <div className="card" data-testid="desig-contacts-card">
          <h3>Province contacts: who handles designations</h3>
          <div className="scroll"><table className="compact" data-testid="desig-contacts"><tbody>
            <tr><th>Province</th><th>Name</th><th>E-mail</th></tr>
            {data.provinces_all.filter((pv) => data.provinces_in_view.includes(pv)).map((pv) => {
              const c = contact(pv);
              return (
                <tr key={pv}>
                  <td>{pv}</td>
                  <td><input type="text" defaultValue={c.name} key={`n-${pv}-${c.name}`} aria-label={`Contact name for ${pv}`} onBlur={(e) => saveContact(pv, 'name', e.target.value.trim())} /></td>
                  <td><input type="text" defaultValue={c.email} key={`e-${pv}-${c.email}`} aria-label={`Contact e-mail for ${pv}`} onBlur={(e) => saveContact(pv, 'email', e.target.value.trim())} /></td>
                </tr>
              );
            })}
          </tbody></table></div>
          <div className="small">Made-up contacts (example.invalid addresses). FSA enters the real officer once per province and can change them; a change is saved when you leave the box.</div>
        </div>
      ) : null}

      <div className="card scroll" style={{ padding: 0 }}>
        <table data-testid="people-table"><tbody>
          <tr><th>Abattoir</th><th>Working tier</th><th>People on site</th><th>Designation (by the PEO)</th><th>Required (guideline + Department)</th><th>Gap</th></tr>
          {abs.length ? abs.map((a) => (
            <tr key={a.code} data-ab={a.code}>
              <td><b>{a.name}</b><div className="small">{a.province}</div></td>
              <td>{a.tier_name}</td>
              <td>{a.people.length ? a.people.map((p, i) => <span key={i}>{i ? <br /> : null}{p.name} <span className="small">{p.role_name}</span></span>) : <span className="small">none placed</span>}</td>
              <td>{a.people.map((p, i) => <span key={i}>{i ? <br /> : null}<SitePill p={p} /></span>)}</td>
              <td>{a.required_text}{extraLine(a.extra)}{a.status === 'na' ? <div className="small">{a.basis}</div> : null}</td>
              <td><span className={`dot ${a.status === 'na' ? 'grey' : a.status}`} />{a.text}</td>
            </tr>
          )) : <tr data-empty><td colSpan={6}>Nobody in this view.</td></tr>}
        </tbody></table>
      </div>

      {vets.length ? (
        <div className="card">
          <h3>Veterinarians: hours a week</h3>
          <div className="scroll"><table data-testid="vet-table"><tbody>
            <tr><th>Vet</th><th>Abattoir</th><th>Guideline vet time</th><th className="n">Required h/week</th><th className="n">Delivered h/week (last 4 weeks)</th><th>Status</th></tr>
            {vets.map((v) => {
              const ok = v.delivered >= v.req_h;
              return (
                <tr key={v.id}>
                  <td>{v.name}</td><td>{v.abattoir}</td><td>{v.vet_text}</td>
                  <td className="n">{v.req_h ? fmt(v.req_h, 1) : 'on call / state vet'}{v.per_day ? <div className="calc">{fmt(v.req_h / v.days, 0)} h/day × {v.days} slaughter days</div> : null}</td>
                  <td className="n">{v.req_h ? fmt(v.delivered, 1) : '-'}</td>
                  <td>{!v.req_h ? <span className="pill grey">On call</span> : ok ? <span className="pill green">Meets</span> : <span className="pill amber">Short {fmt(v.req_h - v.delivered, 1)} h</span>}</td>
                </tr>
              );
            })}
          </tbody></table></div>
          <div className="small">Vets are contracted. Delivered hours come from the vet&apos;s weekly visit log (made-up here). Guideline vet time is applied by the PEO; the Scheme says the PEO sets the vet&apos;s time on slaughter days.</div>
        </div>
      ) : null}

      <div className="card">
        <h3>Designation register (one record per person, per role)</h3>
        <div className="scroll"><table className="compact" data-testid="desig-table"><tbody>
          <tr><th>Person</th><th>Role</th><th>Abattoir</th><th>Designated by</th><th>Date</th><th>Reference</th>{act ? <><th>Application submitted</th><th>Supporting documents</th></> : null}<th>Designation certificate</th><th>Species</th><th>Vet contract version</th><th>Competency checked</th></tr>
          {register.length ? register.map((r) => (
            <tr key={r.id}>
              <td>{r.name}</td><td>{r.role_name}</td><td>{r.abattoir}</td>
              <td>{r.ok ? r.designated_by : '-'}</td><td>{r.ok ? r.date : '-'}</td>
              <td>{r.ok ? r.reference : <span className="pill amber">Awaiting PEO</span>}</td>
              <DesigCols r={r} act={act} />
              <td>{r.ok ? <><span className="pill green">On file</span> <span className="small">{r.certificate}</span></> : <span className="pill grey">Not received</span>}</td>
              <td>{r.species || <span className="small">no line set up</span>}</td>
              <td>{r.is_vet ? (r.contract || '-') : 'not a vet contract'}</td>
              <td>{/^yes/i.test(r.competency) ? r.competency : <span className="pill amber">Due</span>}</td>
            </tr>
          )) : <tr data-empty><td colSpan={12}>Nobody in this view.</td></tr>}
        </tbody></table></div>
        <div className="small">Vet contracts exist in two revisions (V-003 and V-004) under the same issue date, so each vet&apos;s record keeps the version signed. References and dates are made up.</div>
      </div>
    </div>
  );
}

function Pack({ p, onAct, onFile, dsRef, setDsRef, dsDate, setDsDate, busy }) {
  const have = p.docs.filter((d) => d.file_name).length;
  return (
    <div className="card" data-testid="desig-pack">
      <div className="row"><h3>Application pack: {p.name} <span className="small">{p.role_name} · {p.abattoir} · {p.province}</span></h3><button className="btn ghost small" onClick={() => onAct('close')}>Close</button></div>
      <p className="sub" style={{ margin: '0 0 8px' }}><b data-testid="desig-have">{have} of {p.docs.length}</b> documents attached. {desigPill(p.status_word)}</p>
      <div className="scroll"><table data-testid="desig-docs"><tbody>
        <tr><th>Document</th><th>On the list because</th><th>File</th></tr>
        {p.docs.map((d) => (
          <tr key={d.item}>
            <td>{d.item}</td>
            <td>{d.sure ? <span className="pill green">in the audit annex list</span> : <span className="pill amber">to confirm with the province office</span>}</td>
            <td>{d.file_name ? <>{d.file_name} <button className="btn ghost small" disabled={busy} onClick={() => onAct('remove', p.id, d.item)}>Remove</button></>
              : <><input type="file" aria-label={`Upload ${d.item}`} onChange={(e) => onFile(p.id, d.item, e.target)} /> <button className="btn ghost small" disabled={busy} onClick={() => onAct('demofile', p.id, d.item)}>Attach a demo file</button></>}</td>
          </tr>
        ))}
      </tbody></table></div>
      <div className="small">Photos and scans taken on the phone can be uploaded here too. Only the file&apos;s name is recorded, as a reference; the file itself is not stored on this server yet.</div>
      <div style={{ marginTop: 10, display: 'flex', gap: 10, flexWrap: 'wrap' }}><button className="btn" data-testid="desig-prep" onClick={() => onAct('prep', p.id)}>Prepare the mail to {p.province}</button></div>
      <h3 style={{ marginTop: 16 }}>When the designation arrives</h3>
      <div className="grid g3 form">
        <div><label htmlFor="dsRef">Reference on the letter</label><input type="text" id="dsRef" data-testid="ds-ref" value={dsRef} onChange={(e) => setDsRef(e.target.value)} /></div>
        <div><label htmlFor="dsDate">Date of the letter</label><input type="text" id="dsDate" value={dsDate} onChange={(e) => setDsDate(e.target.value)} placeholder="e.g. 12 Nov 2026" /></div>
        <div><label>The letter</label>{p.letter ? p.letter : <><input type="file" aria-label="Upload the designation letter" onChange={(e) => onFile(p.id, '__letter__', e.target)} /> <button className="btn ghost small" disabled={busy} onClick={() => onAct('demofile', p.id, '__letter__')}>Attach a demo file</button></>}</div>
      </div>
      <button className="btn" data-testid="desig-got-btn" style={{ marginTop: 10 }} disabled={busy} onClick={() => onAct('got', p.id)}>Record the designation received</button>
    </div>
  );
}

function MailBox({ p, c, onAct, busy }) {
  const files = p.docs.filter((d) => d.file_name).map((d) => d.file_name);
  const missing = p.docs.filter((d) => !d.file_name).map((d) => d.item);
  return (
    <div className="card" data-testid="desig-mail">
      <h3>Mail to the province (preview)</h3>
      <table><tbody>
        <tr><th>To</th><td>{c.email ? `${c.name} <${c.email}>` : <span className="pill red">No contact set for {p.province} yet: add it under &quot;Province contacts&quot; below</span>}</td></tr>
        <tr><th>Subject</th><td>Designation application: {p.name} ({p.role_name}), {p.abattoir}, {p.province}</td></tr>
        <tr><th>Attachments</th><td>{files.length ? files.map((f, i) => <span key={i}>{i ? <br /> : null}{f}</span>) : 'none yet'}</td></tr>
      </tbody></table>
      <p style={{ margin: '10px 0' }} data-testid="desig-mail-body">Dear {c.name || 'colleague'},<br /><br />FSA applies for the designation of {p.name} as {p.role_name} at {p.abattoir} ({p.province}), because meat inspection under the Meat Safety Act 40 of 2000 must be done by a designated person. The application, the supporting documents and the proof of payment are attached.<br /><br />Please designate {p.name} and send FSA the designation certificate, or tell us what is missing. Please also confirm that you received this application and when we can expect the decision.<br /><br />Kind regards,<br />FSA (name of the manager who approves this mail)</p>
      {missing.length ? <div className="warnbox">Not yet attached: {missing.join('; ')}.</div> : null}
      <div className="small">The mail and the documents are kept as the submission record (what, to whom, when) on the person&apos;s file. No mail leaves this development server; in the real platform the mail goes from FSA&apos;s Outlook after a manager approves this exact mail and address.</div>
      <div style={{ marginTop: 10, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        <button className="btn" data-testid="desig-send" disabled={!c.email || busy} onClick={() => onAct('send', p.id)}>Approve and send</button>
        <button className="btn ghost" onClick={() => onAct('back', p.id)}>Back to the pack</button>
      </div>
    </div>
  );
}

function FileCard({ f, onAct, busy }) {
  return (
    <div className="card" data-testid="desig-file">
      <div className="row"><h3>File: {f.name} <span className="small">{f.role_name} · {f.abattoir} · {f.province}</span></h3><button className="btn ghost small" onClick={() => onAct('closefile')}>Close</button></div>
      <div className="grid g2">
        <div>
          <h3 style={{ fontSize: 15 }}>1. Application and mail</h3>
          {f.mail ? (
            <>
              <table data-testid="desig-file-mail"><tbody>
                <tr><th>Submitted</th><td>{f.mail.on}</td></tr><tr><th>To</th><td>{f.mail.to}</td></tr><tr><th>Subject</th><td>{f.mail.subject}</td></tr>
                <tr><th>Attached</th><td>{f.mail.files && f.mail.files.length ? f.mail.files.map((x, i) => <span key={i}>{i ? <br /> : null}{x}</span>) : 'nothing'}</td></tr>
              </tbody></table>
              <div className="small">The mail asked the province to designate the person and to send the designation certificate. It is kept here as the record of what was sent, to whom and when.</div>
            </>
          ) : <div className="note">Not submitted yet. Open the pack, attach the documents and the proof of payment, and prepare the mail.</div>}
          {f.reminders && f.reminders.length ? <div data-testid="desig-file-chases" className="small" style={{ marginTop: 6 }}>Reminders sent: {f.reminders.join(', ')}</div> : null}
        </div>
        <div>
          <h3 style={{ fontSize: 15 }}>2. Documents on file</h3>
          <table className="compact" data-testid="desig-file-docs"><tbody>
            {f.docs.map((d) => <tr key={d.item}><td>{d.item}</td><td>{d.file_name ? <><span className="pill green">on file</span> <span className="small">{d.file_name}</span></> : <span className="pill amber">missing</span>}</td></tr>)}
          </tbody></table>
        </div>
      </div>
      <h3 style={{ fontSize: 15, marginTop: 12 }}>3. Designation</h3>
      {f.designated ? (
        <div data-testid="desig-file-cert">
          <span className="pill green">Designated</span> reference <b>{f.reference}</b>, dated {f.date}<br /><span className="pill green">Certificate on file</span> <span className="small">{f.certificate}</span>
          <div style={{ marginTop: 8, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button className="btn ghost small" onClick={() => onAct('copy', f.id)}>Send a copy</button>
          </div>
        </div>
      ) : (
        <div data-testid="desig-file-wait">
          {f.status === 'submitted' ? <><span className="pill brand">Submitted</span> waiting for the designation{f.waiting_days != null ? <>: <b>{f.waiting_days} days</b> since {f.sent_on}</> : null}.</> : <span className="pill grey">Not submitted</span>}
          {f.status === 'submitted' ? (
            <div style={{ marginTop: 8, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <button className="btn ghost small" data-testid="desig-chase" disabled={busy} onClick={() => onAct('chase', f.id)}>Remind the province</button>
              <button className="btn ghost small" onClick={() => onAct('open', f.id)}>Record the designation received</button>
            </div>
          ) : null}
        </div>
      )}
      <HistPanel list={f.history} />
    </div>
  );
}

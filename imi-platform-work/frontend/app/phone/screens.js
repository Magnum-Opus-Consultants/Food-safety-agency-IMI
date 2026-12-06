'use client';
// The phone's Morning, Production and non-conformance screens. Big buttons (at least 48 px) for gloved hands.
// Every rule shown here comes from the shared rules module; the server repeats every one of them.
import { cloneElement, useEffect, useId, useRef, useState } from 'react';
import * as R from '../../lib/rules/morning.mjs';
import { REASON_TEXT } from '../../lib/phone/outbox.mjs';
import { answerName, answerText, refusalSentence } from '../../lib/phone/words.mjs';
import { LIMITS, clip, cutMessage, messageOverBy, textLength, tooBigWords, tooLong } from '../../lib/phone/limits.mjs';
import { RECIPIENT_TYPES, dateWarnings, issueNeedsName, issuePayload, issueTypeChoices, proposeDue, raisePayload, saveThenClose } from '../../lib/phone/car.mjs';
import { StaffPick } from './staffpick';

// Louis's phone design (28 Nov 2026, look only): the colours are the page's tokens (phone.css, .imi-ph); a button's look is its classes.
export const BIG = {
  input: { display: 'block', width: '100%', boxSizing: 'border-box', minHeight: 48, margin: '4px 0' },
  red: { background: 'var(--no-solid)', color: '#fff', padding: 12, borderRadius: 12 },
  card: { border: '1px solid var(--line)', borderRadius: 14, padding: 12, margin: '0 0 10px', background: 'var(--phone)' },
};
export const INSTR_TEXT = 'Slaughter may NOT commence. This is an instruction, not a warning. Resolve the problem first.';
const AREAS = ['Lairage', 'Slaughter floor', 'Stunning', 'Bleeding', 'Evisceration', 'Carcass wash', 'Chiller', 'Cut-up', 'Dispatch', 'Other'];
const CATEGORIES = ['Hygiene', 'Temperature', 'Animal welfare', 'Records', 'Equipment', 'Other'];

// QA defect 7 (14 Nov 2026): every box has a VISIBLE label joined to it (htmlFor), not only a name for a screen reader.
const LABEL = { display: 'block', fontSize: 14, fontWeight: 600, marginTop: 8 };
export function Field({ label, children }) {
  const id = useId();
  return <div><label htmlFor={id} style={LABEL}>{label}</label>{cloneElement(children, { id })}</div>;
}

// QA P3 17 (14 Nov 2026): a chosen button (on = true) is not shown by colour alone: it carries a tick and aria-pressed.
export function Btn({ testid, on, big, children, style, className, ...rest }) {
  const toggle = typeof on === 'boolean';
  const cls = ['ph-btn', on ? 'is-on' : '', big ? 'is-big' : '', className || ''].filter(Boolean).join(' ');
  return <button type="button" data-testid={testid} aria-pressed={toggle ? on : undefined} className={cls} style={style} {...rest}>{on ? <span aria-hidden="true">✓ </span> : null}{children}</button>;
}

function YesNo({ k, value, onPick, testid }) {
  return (
    <span data-testid={testid} className="ph-yn">
      <Btn testid={`${testid}-yes`} className="ph-yes" on={value === 'yes'} aria-label={`${k}: Yes`} onClick={() => onPick('yes')}>Yes</Btn>
      <Btn testid={`${testid}-no`} className="ph-no" on={value === 'no'} aria-label={`${k}: No`} onClick={() => onPick('no')}>No</Btn>
    </span>
  );
}

// A typed box that keeps its own draft and saves on leaving the box (not on every key).
// Codex round 2, finding E: the capture boundary on the phone. A NEW reading with more than 2 decimals (D7) is not saved and not sent;
// the field says so. (Readings already saved are read with the older cap of 4 decimals by the rules, so an upgrade changes no record.)
// QA defect 6 (14 Nov 2026): `max` is the server's limit for this box (lib/phone/limits.mjs): what is typed or pasted beyond it is cut,
// and the box says so, so nothing is recorded on the phone that the server will refuse.
function Typed({ testid, label, value, onSave, inputMode = 'decimal', max = LIMITS.value }) {
  const [v, setV] = useState(value || '');
  const [err, setErr] = useState('');
  const [cut, setCut] = useState('');
  useEffect(() => { setV(value || ''); setErr(''); }, [value]);
  const change = (x) => { if (tooLong(x, max)) { setV(clip(x, max)); setCut(cutMessage(label, max)); } else { setV(x); setCut(''); } };
  const blur = () => {
    if ((v || '') === (value || '')) return;
    if (inputMode === 'decimal' && R.parseReading(v)[1] === 'too_many_decimals') { setErr('At most 2 decimals: NOT saved. Type it again.'); return; }
    setErr('');
    onSave(v);
  };
  return (<>
    <Field label={label}><input data-testid={testid} style={BIG.input} inputMode={inputMode} value={v} onChange={(e) => change(e.target.value)} onBlur={blur} /></Field>
    {err ? <span data-testid={`${testid}-err`} style={{ color: 'var(--no)', fontWeight: 700 }}>{err}</span> : null}
    {cut ? <span data-testid={`${testid}-cut`} style={{ color: 'var(--no)', fontWeight: 700, display: 'block' }}>{cut}</span> : null}
  </>);
}

// A free-text box with a VISIBLE label joined to it (QA defect 7) that takes no more than the server takes (QA defect 6): used for the
// boxes form v2 added (corrective action, who was told, case numbers). It says so when it cuts.
function TextBox({ testid, label, value, onChange, max, area = false, ...rest }) {
  const [cut, setCut] = useState('');
  const change = (x) => { if (tooLong(x, max)) { onChange(clip(x, max)); setCut(cutMessage(label, max)); } else { onChange(x); setCut(''); } };
  const box = area
    ? <textarea data-testid={testid} style={{ ...BIG.input, minHeight: 50 }} value={value} onChange={(e) => change(e.target.value)} {...rest} />
    : <input data-testid={testid} style={BIG.input} value={value} onChange={(e) => change(e.target.value)} {...rest} />;
  return (<>
    <Field label={label}>{box}</Field>
    {cut ? <span data-testid={`${testid}-cut`} style={{ color: 'var(--no)', fontWeight: 700, display: 'block' }}>{cut}</span> : null}
  </>);
}

function readingText(raw, direction, limit, unit) {
  if (raw === undefined || raw === null || String(raw).trim() === '') return null;
  const [num, err] = R.parseReading(raw);
  if (err) return { bad: true, text: err === 'too_many_decimals' ? 'At most 2 decimals' : 'Not a number' };
  const res = R.judge(num, direction, limit);
  const lim = `${String(limit).replace('.', ',')} ${unit} ${direction === 'max' ? 'or below' : 'or more'}`;
  const shown = num.replace('.', ',');
  return res === 'ok' ? { ok: true, text: `OK: ${shown} ${unit} against the limit of ${lim}` } : { bad: true, text: `${direction === 'max' ? 'OVER THE LIMIT' : 'NOT OK: below the limit'}: ${shown} ${unit} against ${lim}` };
}

function Res({ r, testid }) {
  if (!r) return null;
  return <span data-testid={testid} style={{ color: r.ok ? 'var(--yes)' : 'var(--no)', fontWeight: 700, fontSize: 15 }}>{r.text}</span>;
}

// QA defect 6: an answer the server REFUSED is marked where it stands, in plain words (never shown as recorded or "OK").
const SHORT_NAME = { 'pre.ster': 'Sterilizer', 'pre.hw': 'Hand-wash basin' };
export const refusedOf = (day, k) => (day.refusedEntries && day.refusedEntries[k]) || null;
export function Refused({ day, k }) {
  const r = refusedOf(day, k);
  if (!r) return null;
  return <p data-testid={`refused-${k}`} role="alert" style={{ ...BIG.red, fontWeight: 700, margin: '4px 0' }}>NOT ACCEPTED: {refusalSentence('entry.set', r.reason_code, undefined, String(k).split('#')[0])}</p>;
}

// A long text box: at most the server's 4 000 characters (QA P3 9: a longer stop reason was refused); it says so at the limit.
const capText = (x) => clip(x, LIMITS.text);
function Cap({ v, testid }) {
  return textLength(v) >= LIMITS.text ? <span data-testid={testid} style={{ color: 'var(--no)', fontWeight: 700 }}>At most {LIMITS.text} characters: the rest was cut.</span> : null;
}

function PreOp({ day, form, act }) {
  const items = form.items.filter((i) => i.item_key.startsWith('pre.'));
  const by = Object.fromEntries(items.map((i) => [i.item_key, i]));
  const val = (k, s = 1) => day.values[`${k}#${s}`] || null;
  const temp = by['pre.chiller.temp'];
  const chillers = Array.from({ length: day.chillers }, (_, i) => i + 1);
  const readingItems = items.filter((i) => i.kind === 'reading' && i.group_key !== 'per_chiller');
  const yn = items.filter((i) => i.kind === 'yes_no' && i.group_key !== 'per_chiller');
  return (
    <section data-testid="preop">
      <h3>Chillers</h3>
      {chillers.map((n) => {
        const prod = (val('pre.chiller.product', n) || {}).answer;
        const t = (val('pre.chiller.temp', n) || {}).value;
        const lim = prod ? temp.limit_variants.limits[prod] : null;
        const r = refusedOf(day, `pre.chiller.temp#${n}`) ? null : t && !prod ? { bad: true, text: 'Pick Fresh or Frozen first' } : prod ? readingText(t, 'max', lim, temp.unit) : null;
        return (
          <div key={n} style={BIG.card} data-testid={`chiller-${n}`}>
            <b>Chiller {n}</b>
            <div className="ph-q">Clean? <YesNo k={`Chiller ${n} clean`} testid={`ch-clean-${n}`} value={(val('pre.chiller.clean', n) || {}).answer} onPick={(a) => act.setVal('pre.chiller.clean', n, { answer: a })} /></div>
            <div className="ph-q">Empty and ready? <YesNo k={`Chiller ${n} empty`} testid={`ch-empty-${n}`} value={(val('pre.chiller.empty', n) || {}).answer} onPick={(a) => act.setVal('pre.chiller.empty', n, { answer: a })} /></div>
            <div className="ph-pick">{['Fresh', 'Frozen'].map((p) => <Btn key={p} testid={`ch-prod-${n}-${p}`} on={prod === p} onClick={() => act.setVal('pre.chiller.product', n, { answer: p })}>{p}</Btn>)}</div>
            <Typed testid={`ch-temp-${n}`} label={`Chiller ${n} product temperature`} value={t} onSave={(v) => act.setVal('pre.chiller.temp', n, v.trim() === '' ? null : { value: v })} />
            <Res r={r} testid={`ch-res-${n}`} />
            {['clean', 'empty', 'product', 'temp'].map((x) => <Refused key={x} day={day} k={`pre.chiller.${x}#${n}`} />)}
          </div>
        );
      })}
      {readingItems.map((it) => {
        const slots = Object.keys(day.values).filter((k) => k.startsWith(it.item_key + '#')).map((k) => Number(k.split('#')[1]));
        const need = form.settings && it.item_key in form.settings ? Number(form.settings[it.item_key]) : (it.repeat_min || 1);   // form v2: the day's pinned number
        const n = Math.max(need, ...slots, 0);
        const name = it.label.replace(/ reading$/, '');
        return (
          <div key={it.item_key} style={BIG.card} data-testid={`rows-${it.item_key}`}>
            <h3>{name} readings ({it.limit_num} {it.unit} or more, at least <span data-testid={`need-${it.item_key}`}>{need}</span>)</h3>
            {Array.from({ length: n }, (_, i) => i + 1).map((s) => {
              const cur = val(it.item_key, s) || {};
              const save = (field) => (v) => {
                const next = { number: cur.number || '', value: cur.value || '', [field]: v };
                act.setVal(it.item_key, s, next.number.trim() === '' && next.value.trim() === '' ? null : next);
              };
              const r = refusedOf(day, `${it.item_key}#${s}`) ? null : cur.value && cur.number ? readingText(cur.value, it.direction, it.limit_num, it.unit) : cur.value || cur.number ? { bad: true, text: 'Needs the number and the reading' } : null;
              return (
                <div key={s} data-testid={`${it.item_key}-row-${s}`} className="ph-reading">
                  <Typed testid={`${it.item_key}-no-${s}`} label={`${name} ${s}: its number`} value={cur.number} inputMode="text" max={LIMITS.number} onSave={save('number')} />
                  <Typed testid={`${it.item_key}-t-${s}`} label={`${name} ${s}: reading`} value={cur.value} onSave={save('value')} />
                  <Res r={r} testid={`${it.item_key}-res-${s}`} />
                  <Refused day={day} k={`${it.item_key}#${s}`} />
                  {it.corrective_action && r && r.bad && cur.value && cur.number ? <CorrectiveAction day={day} it={it} slot={s} act={act} /> : null}
                </div>
              );
            })}
            {n < it.repeat_max ? <Btn testid={`${it.item_key}-add`} className="ph-mid ph-wide" onClick={() => act.setVal(it.item_key, n + 1, { number: '', value: '' })}>Add a reading</Btn> : null}
          </div>
        );
      })}
      {yn.map((it) => {
        const a = (val(it.item_key) || {}).answer;
        return (
          <div key={it.item_key} style={BIG.card} data-testid={`yn-${it.item_key}`} className="ph-q">
            {it.label} <YesNo k={it.label} testid={`yn-${it.item_key}`} value={a} onPick={(x) => act.setVal(it.item_key, 1, { answer: x })} />
            {it.photo_if_no && a === 'no' ? <div data-testid={`photo-${it.item_key}`}>Photo wanted (photos come in a later slice).</div> : null}
            <Refused day={day} k={`${it.item_key}#1`} />
          </div>
        );
      })}
    </section>
  );
}

// Form v2 (addendum 08 3.3, B002 V3): under a reading that is NOT OK: "Corrective action taken" and "Person responsible" (asked, not
// forced: the decision never waits for them), then "Corrective action completed: sign" with an optional re-check. The morning reading
// stays as it was found; the re-check sits beside it. Allowed after the close and under "may NOT commence".
function CorrectiveAction({ day, it, slot, act }) {
  const k = `${it.item_key}#${slot}`;
  const server = ((day.server || {}).corrective_actions || {})[k];
  const local = (day.cas || {})[k];
  const ca = server ? { ...server, signed: server.signed || (local && local.signed && local.message_id === server.message_id ? local.signed : null) } : local;
  const [a, setA] = useState('');
  const [who, setWho] = useState('');
  const [re, setRe] = useState('');
  const [busy, setBusy] = useState(false);
  const once = async (fn) => { if (busy) return; setBusy(true); try { await fn(); } finally { setBusy(false); } };
  return (
    <div data-testid={`ca-${k}`} style={{ border: '2px solid var(--warn)', background: 'var(--warn-soft)', borderRadius: 12, padding: '6px 10px', margin: '6px 0' }}>
      {!ca ? (<>
        <b>Corrective action (asked, not required for the decision)</b>
        <TextBox area testid={`ca-action-${k}`} label="Corrective action taken" value={a} onChange={setA} max={LIMITS.caAction} />
        <TextBox testid={`ca-person-${k}`} label="Person responsible (a role or short name only)" value={who} onChange={setWho} max={LIMITS.caPerson} />
        <Btn testid={`ca-record-${k}`} className="ph-mid ph-wide" disabled={busy || !a.trim() || !who.trim()} onClick={() => once(() => act.recordCa(it.item_key, slot, a.trim(), who.trim()))}>Record the corrective action</Btn>
      </>) : (<>
        <div data-testid={`ca-line-${k}`}>Corrective action: {ca.action} (responsible: {ca.person_responsible}){server ? '' : ' - not yet received by FSA'}</div>
        {ca.signed ? <div data-testid={`ca-signed-${k}`} style={{ fontWeight: 700 }}>Corrective action completed and signed{ca.signed.recheck_value ? `; re-check ${String(ca.signed.recheck_value).replace('.', ',')} ${it.unit}${ca.signed.recheck_result ? (ca.signed.recheck_result === 'ok' ? ' OK' : ' NOT OK') : ''}` : ''}{ca.signed.local ? ' - not yet received by FSA' : ''}. The morning reading stays as it was found.</div> : (<>
          <TextBox testid={`ca-recheck-${k}`} label={`Re-check reading of ${it.label.replace(/ reading$/, '')} ${slot} (optional)`} inputMode="decimal" value={re} onChange={setRe} max={LIMITS.value} />
          {re.trim() && R.parseReading(re)[1] ? <span data-testid={`ca-recheck-err-${k}`} style={{ color: 'var(--no)', fontWeight: 700 }}>{R.parseReading(re)[1] === 'too_many_decimals' ? 'At most 2 decimals.' : 'Not a number.'}</span> : null}
          <Btn testid={`ca-sign-${k}`} className="ph-mid ph-wide" disabled={busy || (re.trim() !== '' && !!R.parseReading(re)[1])} onClick={() => once(() => act.signCa(k, ca, re))}>Corrective action completed: sign</Btn>
        </>)}
      </>)}
    </div>
  );
}

const SPECIES_LABEL = { Bovine: 'Bovine', Sheep: 'Sheep', Pig: 'Pig', Goat: 'Goat', Other: 'Other' };

// Form v2 (addendum 08 3.5, C015 V1): who was told about the suspected or confirmed disease, and the case numbers. Never needed for the
// Morning decision; never sends an e-mail to the State vet (the system does not mail outside FSA).
function DiseaseSteps({ day, act }) {
  const ds = (day.server || {}).disease_steps || {};
  const local = day.diseaseSteps || {};
  const sv = ds.state_vet || (local.state_vet ? { ...local.state_vet, local: true } : null);
  const rm = ds.rm_phoned || (local.rm_phoned ? { ...local.rm_phoned, local: true } : null);
  const [rmT, setRmT] = useState('');
  const [svT, setSvT] = useState('');
  const [how, setHow] = useState('phone');
  const [c, setC] = useState({ species: '', lot: '', batch_size: '', cases: '', deaths: '', destroyed: '', slaughtered: '', clinical_signs: '', action_taken: '' });
  const [msg, setMsg] = useState('');
  const today = day.date;
  const iso = (hm) => (/^\d{1,2}:\d{2}$/.test(hm) ? `${today}T${hm.padStart(5, '0')}:00+02:00` : null);
  const nums = ['batch_size', 'cases', 'deaths', 'destroyed', 'slaughtered'];
  const reports = [...(day.server && day.server.disease_reports ? day.server.disease_reports : []), ...((day.diseaseReports || []).filter(() => !(day.server && day.server.disease_reports && day.server.disease_reports.length)))];
  const pending = !(sv && sv.notified);
  return (
    <div data-testid="disease-steps" style={BIG.card}>
      <b>Who was told (C015)</b>
      {ds.alert_queued_at ? <p data-testid="ds-alert">The e-mail alert to the regional managers and the IMI manager was queued at {ds.alert_queued_at.slice(11, 16)}.</p> : null}
      <div>Regional manager phoned at (hh:mm, optional): {rm ? <b data-testid="ds-rm-done">{String(rm.notified_at || '').slice(11, 16)}{rm.local ? ' - not yet received by FSA' : ''}</b> : (<>
        <TextBox testid="ds-rm-time" label="Regional manager phoned at (hh:mm)" value={rmT} onChange={setRmT} max={5} placeholder="hh:mm" />
        <Btn testid="ds-rm-go" className="ph-mid" disabled={!iso(rmT)} onClick={() => act.notifyDisease({ step: 'rm_phoned', notified_at: iso(rmT) })}>Record</Btn></>)}
      </div>
      {pending ? <p data-testid="ds-state-vet-pending" className="ph-warnbox">State vet not yet notified (a reminder, not a block). The system does not e-mail the State vet.</p> : null}
      {sv && sv.notified ? <p data-testid="ds-state-vet-done"><b>State vet / office notified at {String(sv.notified_at || '').slice(11, 16)} ({sv.how}){sv.local ? ' - not yet received by FSA' : ''}.</b></p> : (
        <div className="ph-pick">
          State vet / office notified at (hh:mm):
          <TextBox testid="ds-sv-time" label="State vet notified at (hh:mm)" value={svT} onChange={setSvT} max={5} placeholder="hh:mm" />
          {['phone', 'email', 'in_person'].map((h) => <Btn key={h} testid={`ds-sv-how-${h}`} on={how === h} onClick={() => setHow(h)}>{h === 'in_person' ? 'In person' : h === 'email' ? 'E-mail' : 'Phone'}</Btn>)}
          <Btn testid="ds-sv-go" className="ph-mid" disabled={!iso(svT)} onClick={() => act.notifyDisease({ step: 'state_vet', notified: true, notified_at: iso(svT), how })}>Record: State vet notified</Btn>
        </div>
      )}
      <b>Case numbers (optional; can be added later)</b>
      {[['species', 'Species'], ['lot', 'Lot']].map(([f, l]) => <TextBox key={f} testid={`ds-c-${f}`} label={l} value={c[f]} max={LIMITS.caseShort} onChange={(x) => setC({ ...c, [f]: x })} />)}
      {nums.map((f) => <TextBox key={f} testid={`ds-c-${f}`} label={f[0].toUpperCase() + f.slice(1).replace('_', ' ')} inputMode="numeric" value={c[f]} max={10} onChange={(x) => setC({ ...c, [f]: x })} />)}
      {[['clinical_signs', 'Clinical signs'], ['action_taken', 'Action taken']].map(([f, l]) => <TextBox area key={f} testid={`ds-c-${f}`} label={l} value={c[f]} max={LIMITS.caseLong} onChange={(x) => setC({ ...c, [f]: x })} />)}
      <Btn testid="ds-c-go" className="ph-mid ph-wide" onClick={() => {
        const bad = nums.some((f) => c[f].trim() !== '' && !/^\d+$/.test(c[f].trim()));
        if (bad) { setMsg('Whole numbers only (0 or more).'); return; }
        const p = { species: c.species.trim(), lot: c.lot.trim(), clinical_signs: c.clinical_signs.trim(), action_taken: c.action_taken.trim() };
        for (const f of nums) if (c[f].trim() !== '') p[f] = Number(c[f].trim());
        if (p.cases !== undefined && p.batch_size !== undefined && p.cases > p.batch_size) { setMsg('The cases are more than the batch size.'); return; }
        setMsg(''); act.reportCases(p);
      }}>Record the case numbers</Btn>
      {msg ? <p data-testid="ds-c-msg" style={{ color: 'var(--no)' }}>{msg}</p> : null}
      {reports.map((r, i) => <p key={i} data-testid="ds-report-line">Cases {r.cases ?? '-'} of batch {r.batch_size ?? '-'}{r.note ? ` (${r.note})` : ''}{r.local ? ' - not yet received by FSA' : ''}</p>)}
    </div>
  );
}

function AnteMortem({ day, form, act }) {
  const am = form.items.filter((i) => i.item_key.startsWith('am.'));
  const val = (k, s = 1) => day.values[`${k}#${s}`] || null;
  const lotSlots = Object.keys(day.values).filter((k) => k.startsWith('am.lot#')).map((k) => Number(k.split('#')[1])).sort((a, b) => a - b);
  const lots = lotSlots.length ? lotSlots : [1];
  const notif = am.find((i) => i.kind === 'notifiable');
  const nv = val('am.notifiable') || {};
  const raised = nv.status === 'suspected' || nv.status === 'confirmed';
  const [other, setOther] = useState('');
  const [otherCut, setOtherCut] = useState('');
  const typeOther = (x) => { if (tooLong(x, LIMITS.disease)) { setOther(clip(x, LIMITS.disease)); setOtherCut(cutMessage('Disease name', LIMITS.disease)); } else { setOther(x); setOtherCut(''); } };
  const notifRefused = refusedOf(day, 'am.notifiable#1');
  return (
    <section data-testid="am">
      {am.filter((i) => i.kind === 'yes_no').map((it) => (
        <div key={it.item_key} style={BIG.card} className="ph-q">{it.label} <YesNo k={it.label} testid={`am-${it.item_key}`} value={(val(it.item_key) || {}).answer} onPick={(x) => act.setVal(it.item_key, 1, { answer: x })} /><Refused day={day} k={`${it.item_key}#1`} /></div>
      ))}
      <h3>Lots</h3>
      {lots.map((s) => {
        const li = am.find((i) => i.kind === 'lot');
        const lf = (li && li.lot_fields) || [];
        const blankLot = { lot: `Lot ${s}`, insp: '', doa: '', dip: '', em: '', fit: '' };
        for (const f of lf) blankLot[f] = '';
        const lot = val('am.lot', s) || blankLot;
        const e = R.lotEval(lot, li);
        const save = (f) => (v) => act.setVal('am.lot', s, { ...lot, [f]: v });
        return (
          <div key={s} style={BIG.card} data-testid={`lot-${s}`} className="ph-lot">
            {[['lot', lf.length ? 'Lot / range number' : 'Lot'], ['insp', 'Number inspected'], ['doa', 'Dead on arrival'], ['dip', 'Dead in pen'], ['em', 'Emergency slaughter'],
              ...(lf.includes('lk') ? [['lk', 'Last kill']] : []), ['fit', 'Number fit for slaughter']].map(([f, l]) => (
              <div key={f} className={f === 'lot' ? undefined : 'ph-half'}><Typed testid={`lot-${f}-${s}`} label={`${l}, lot ${s}`} value={lot[f]} inputMode={f === 'lot' ? 'text' : 'numeric'} max={LIMITS.lot} onSave={save(f)} /></div>
            ))}
            {lf.includes('species') ? <div data-testid={`lot-species-${s}`} className="ph-pick">Species: {(li.species_options || []).map((o) => <Btn key={o} testid={`lot-sp-${o}-${s}`} on={lot.species === o} onClick={() => act.setVal('am.lot', s, { ...lot, species: o })}>{SPECIES_LABEL[o] || o}</Btn>)}</div> : null}
            {lf.includes('species_other') && lot.species === 'Other' ? <div><Typed testid={`lot-species_other-${s}`} label={`Which species? (Other), lot ${s}`} value={lot.species_other} inputMode="text" max={LIMITS.lotSpeciesOther} onSave={save('species_other')} /></div> : null}
            {lf.includes('permits') ? <div className="ph-q">Permits / removal certificates present? <YesNo k={`Permits, lot ${s}`} testid={`lot-permits-${s}`} value={lot.permits} onPick={(x) => act.setVal('am.lot', s, { ...lot, permits: x })} /></div> : null}
            {lf.includes('procedures') ? <div className="ph-q">Ante-mortem procedures followed correctly? <YesNo k={`Procedures, lot ${s}`} testid={`lot-procedures-${s}`} value={lot.procedures} onPick={(x) => act.setVal('am.lot', s, { ...lot, procedures: x })} /></div> : null}
            {lf.includes('defects') ? <div><Typed testid={`lot-defects-${s}`} label={`Description of defects, lot ${s}`} value={lot.defects} inputMode="text" max={LIMITS.lotDefects} onSave={save('defects')} /><div data-testid={`lot-defects-note-${s}`} style={{ fontSize: 14, color: 'var(--muted)' }}>C, T and F branded animals: note them in this description, with the letter and the number.</div></div> : null}
            {lf.includes('action') ? <div>{lf.length && R.lotProblem(lot) ? <div data-testid={`lot-action-needed-${s}`} style={{ color: 'var(--no)' }}>Action taken is required before MAY: this lot has a problem.</div> : null}<Typed testid={`lot-action-${s}`} label={`Action taken, lot ${s}`} value={lot.action} inputMode="text" max={LIMITS.lotAction} onSave={save('action')} /></div> : null}
            {e.msg && !refusedOf(day, `am.lot#${s}`) ? <div data-testid={`lot-msg-${s}`} style={{ color: e.ok ? 'var(--warn)' : 'var(--no)', fontWeight: 600, fontSize: 15 }}>{e.msg}</div> : null}
            <Refused day={day} k={`am.lot#${s}`} />
            {lots.length > 1 ? <Btn testid={`lot-del-${s}`} className="ph-back" onClick={() => act.setVal('am.lot', s, null)}>Remove this lot</Btn> : null}
          </div>
        );
      })}
      <Btn testid="lot-add" className="ph-mid ph-wide" onClick={() => { const n = Math.max(...lots) + 1; const nl = { lot: `Lot ${n}`, insp: '', doa: '', dip: '', em: '', fit: '' }; for (const f of ((am.find((i) => i.kind === 'lot') || {}).lot_fields || [])) nl[f] = ''; act.setVal('am.lot', n, nl); }}>Add a lot</Btn>
      <h3>Notifiable disease</h3>
      <div data-testid="notif" className="ph-pick">
        {notif.options.filter((o) => !(raised && o === 'none')).map((o) => (
          <Btn key={o} testid={`notif-${o}`} on={nv.status === o} onClick={() => act.setVal('am.notifiable', 1, { status: o, disease: o === 'none' ? '' : nv.disease || '' })}>{o === 'none' ? 'None' : o[0].toUpperCase() + o.slice(1)}</Btn>
        ))}
        {nv.status && nv.status !== 'none' ? (
          <div className="ph-pick">
            {notif.disease_list_note ? <p data-testid="disease-list-note">The names below are {notif.disease_list_note}.</p> : null}
            {notif.disease_list.filter((x) => x !== 'Other').map((dname) => <Btn key={dname} testid={`disease-${dname}`} on={nv.disease === dname} onClick={() => act.setVal('am.notifiable', 1, { status: nv.status, disease: dname })}>{dname}</Btn>)}
            {/* 28 Nov 2026: the typed "Other" box only while the form's list has "Other" (forms v1 and v2). The official list (form v3)
                has none: the disease is picked from the menu, never typed (Louis: "the official list, picked from a menu, never typed"). */}
            {notif.disease_list.includes('Other') ? <>
            <Field label="Other disease"><input aria-label="Other disease" data-testid="disease-other" style={BIG.input} value={other} onChange={(e) => typeOther(e.target.value)} placeholder="Other: type the name" /></Field>
            {otherCut ? <span data-testid="disease-other-cut" style={{ color: 'var(--no)', fontWeight: 700 }}>{otherCut}</span> : null}
            <Btn testid="disease-other-go" disabled={!other.trim()} onClick={() => act.setVal('am.notifiable', 1, { status: nv.status, disease: other.trim() })}>Use this name</Btn>
            </> : null}
            {notifRefused ? <Refused day={day} k="am.notifiable#1" /> : <p data-testid="notif-alert" style={BIG.red}>NOTIFIABLE DISEASE: {nv.status === 'confirmed' ? 'Confirmed' : 'Suspected'} {nv.disease || '(name it)'}. The regional managers and the IMI manager are alerted on the office website.</p>}
            {form.version_no >= 2 ? <DiseaseSteps day={day} act={act} /> : null}
          </div>
        ) : null}
      </div>
    </section>
  );
}

function Result({ day, form, g, act, hhmm }) {
  const [v, setV] = useState(null);
  const [text, setText] = useState('');
  const [res, setRes] = useState('');
  const [busy, setBusy] = useState(false);
  const [rel, setRel] = useState({});
  const ev = g.ev;
  const missing = [...ev.missing, ...ev.am_missing];
  async function once(fn) { if (busy) return; setBusy(true); try { await fn(); } finally { setBusy(false); } }
  return (
    <section data-testid="result">
      {missing.length ? <div data-testid="pre-missing" className="ph-warnbox"><b>Still missing:</b><ul>{missing.map((m, i) => <li key={i}>{m}</li>)}</ul></div> : <p data-testid="complete" className="ph-ok">Pre-operational inspection and ante-mortem are complete.</p>}
      {ev.fails.length ? <div data-testid="pre-fails" className="ph-alert"><b>Not in order:</b><ul>{ev.fails.map((f, i) => <li key={i}>{f}</li>)}</ul></div> : null}
      {ev.am_problems.length ? <div data-testid="am-findings" className="ph-warnbox"><b>Ante-mortem findings (the regional manager is shown these; you decide whether slaughter may start):</b><ul>{ev.am_problems.map((k) => { const it = form.items.find((i) => i.item_key === k.split('#')[0]); const lab = it.label.replace(' (Yes = problem)', '').replace(/\?$/, ''); return <li key={k}>{lab}: {it.problem_value === 'yes' ? 'Yes' : 'No'}</li>; })}</ul></div> : null}
      {ev.lot_findings && ev.lot_findings.length ? <div data-testid="lot-findings" className="ph-warnbox"><b>Lot findings (not a stop; you decide):</b><ul>{ev.lot_findings.map((f, i) => <li key={i}>{f.text}</li>)}</ul></div> : null}
      {g.holds.map((h) => (
        <div key={h.message_id} style={BIG.red} data-testid="line-stopped">
          <b>{h.fromServer ? 'CRITICAL recorded and received by FSA' : 'CRITICAL recorded on this phone, NOT yet received by FSA'}</b> ({h.area}: {h.description}). It locks nothing and nothing waits for it: the call to stop the line is yours and the vet's.{h.byCorrection ? ' The regional manager raised its level to Critical.' : ' When it has been dealt with, you may record what was done (optional):'}
          {h.byCorrection ? null : <><Field label="Release reasons"><input aria-label="Release reasons" data-testid={`rel-text-${h.message_id}`} style={BIG.input} value={rel[h.message_id] || ''} onChange={(e) => setRel({ ...rel, [h.message_id]: capText(e.target.value) })} /></Field>
          <Btn testid={`rel-go-${h.message_id}`} disabled={!(rel[h.message_id] || '').trim()} onClick={() => once(() => act.release(h, rel[h.message_id].trim()))}>Record what was done</Btn></>}
        </div>
      ))}
      {g.latest && !g.stale ? <p data-testid="decision-now" className={g.latest.verdict === 'not' ? 'ph-bad' : 'ph-ok'}>{g.latest.verdict === 'may' ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} ({hhmm(g.latest.at)}){g.latest.reasons ? `: ${g.latest.reasons}` : ''}</p> : null}
      {g.waiting && g.waiting.length ? <p data-testid="decision-waiting" style={BIG.red}>WAITING, not received by FSA: your &quot;Slaughter MAY commence&quot; of {hhmm(g.waiting[0].at)}. The server holds &quot;may NOT commence&quot; (by another inspector): resolve it, then record the decision again.</p> : null}
      {g.latest && g.stale ? <p data-testid="decision-stale" style={BIG.red}>OUT OF DATE: the inspection changed after the decision of {hhmm(g.latest.at)}. Record the decision again.</p> : null}
      {g.needsRes ? (
        <div data-testid="resolve-card" style={BIG.card}>
          <b>Resolved: what was fixed?</b>
          <Field label="What was resolved"><textarea aria-label="What was resolved" data-testid="res-text" style={{ ...BIG.input, minHeight: 80 }} value={res} onChange={(e) => setRes(capText(e.target.value))} /></Field>
          <Btn testid="res-record" className="ph-primary" disabled={busy || !res.trim()} onClick={() => once(async () => { await act.resolve(res.trim()); setRes(''); })}>Record: resolved</Btn>
        </div>
      ) : null}
      {g.latest && g.latest.resolution ? <p data-testid="res-done" className="ph-live">Resolved at {hhmm(g.latest.resolution.at)}: {g.latest.resolution.text}</p> : null}
      <div className="ph-card">
        <h3>Decision</h3>
        {ev.hints && ev.hints.length ? (
          <div data-testid="commence-hints" className="ph-warnbox">
            <b>McAuley&apos;s list: this usually means slaughter may NOT commence. The decision is yours.</b>
            <ul>{ev.hints.map((h, i) => <li key={i} data-testid="commence-hint">{h}</li>)}</ul>
          </div>
        ) : null}
        {ev.short_readings && ev.short_readings.length ? (
          // Louis, 14 Nov 2026: fewer complete readings than the abattoir's own number (its own document) is a DEVIATION. It tells; it refuses nothing.
          <div data-testid="deviation-note" className="ph-alert">
            <b>DEVIATION from the abattoir&apos;s own number of readings:</b>
            <ul>{ev.short_readings.map((x) => <li key={x.item_key} data-testid={`deviation-${x.item_key}`}>{SHORT_NAME[x.item_key] || x.item_key}: {x.complete} complete readings, the abattoir&apos;s number is {x.required}</li>)}</ul>
            If the Morning is recorded like this, the regional manager is alerted. The system does not change the inspection frequency.
          </div>
        ) : null}
        <Btn testid="dec-may" className="ph-dec ph-yes" on={v === 'may'} disabled={!ev.complete} onClick={() => setV('may')}>Slaughter MAY commence</Btn>
        <Btn testid="dec-not" className="ph-dec ph-no" on={v === 'not'} onClick={() => setV('not')}>Slaughter may NOT commence</Btn>
        {!ev.complete ? <p data-testid="dec-not-anytime" className="ph-small">A stop (may NOT commence, with reasons) can be recorded at any time, also before everything is answered. MAY needs everything answered.</p> : null}
        {v === 'may' && g.needsRes ? <p data-testid="dec-needres" className="ph-alert">Record what was resolved first.</p> : null}
        <Field label="Reasons"><textarea aria-label="Reasons" data-testid="dec-text" style={{ ...BIG.input, minHeight: 80 }} value={text} onChange={(e) => setText(capText(e.target.value))} placeholder="Reasons" /></Field>
        <Cap v={text} testid="dec-text-cap" />
        <Btn testid="dec-fill" className="ph-mid ph-wide" disabled={!ev.fails.length} onClick={() => setText(ev.fails.join('; '))}>Use the items not in order</Btn>
        <Btn testid="dec-record" className="ph-primary" disabled={busy || !v || !g.canDecide(v, text)} onClick={() => once(async () => { await act.decide(v, text.trim()); setV(null); setText(''); })}>Record the decision</Btn>
        {g.decisions.length > 1 ? <div data-testid="dec-history" className="ph-small"><b>Earlier decisions:</b><ul>{g.decisions.slice(0, -1).map((d, i) => <li key={i}>{d.verdict === 'may' ? 'MAY' : 'may NOT'} at {hhmm(d.at)}{d.resolution ? `; resolved at ${hhmm(d.resolution.at)}: ${d.resolution.text}` : ''}</li>)}</ul></div> : null}
      </div>
      {/* 29 Nov 2026 (orchestrator, as the app): the Morning ends with the decision. The day is signed and closed in END OF DAY (./endofday.js). */}
      {day.server ? <p data-testid="server-state" className="ph-small">The server says: {day.server.morning_state.replace(/_/g, ' ')}{day.server.out_of_date ? ' (out of date)' : ''}.</p> : null}
    </section>
  );
}

// The finger (or mouse) signature. `clear`: offer "Clear the signature" (End of day, as the app). onDone(png) returning false gives the
// button back (not saved, or the person said "Not yet").
export function SignaturePad({ onDone, title = 'Sign with your finger or the mouse', button = 'Submit and close the day', buttonId = 'close-go', note = '', cardId = 'close-card', clear = false, disabled = false }) {
  const [drawn, setDrawn] = useState(false);
  const [busy, setBusy] = useState(false);
  const drawing = useRef(false);
  const pad = useRef(null);
  const pos = (c, e) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  return (
    <div data-testid={cardId} style={BIG.card}>
      <b>{title}</b>
      <canvas ref={pad} data-testid="sig-pad" width={320} height={140} style={{ border: '2px dashed var(--line)', borderRadius: 12, background: '#fff', touchAction: 'none', width: '100%', maxWidth: 320, display: 'block' }}
        onPointerDown={(e) => { drawing.current = true; const c = e.currentTarget; const x = c.getContext('2d'); x.lineWidth = 3; x.beginPath(); x.moveTo(...pos(c, e)); }}
        onPointerMove={(e) => { if (!drawing.current) return; const c = e.currentTarget; const x = c.getContext('2d'); x.lineTo(...pos(c, e)); x.stroke(); setDrawn(true); }}
        onPointerUp={() => { drawing.current = false; }} />
      {clear ? <Btn testid="sig-clear" disabled={!drawn || busy} onClick={() => { const c = pad.current; if (c) c.getContext('2d').clearRect(0, 0, c.width, c.height); setDrawn(false); }}>Clear the signature</Btn> : null}
      {note ? <p className="ph-small">{note}</p> : null}
      <Btn testid={buttonId} className="ph-primary" disabled={!drawn || busy || disabled} onClick={async () => { setBusy(true); const c = pad.current || document.querySelector('[data-testid="sig-pad"]');
        if ((await onDone(c.toDataURL('image/png'))) === false) setBusy(false); }}>{button}</Btn>
    </div>
  );
}

// Louis, 13 Nov 2026: after an approved correction put the closed Morning's decision out of date, the inspector records the decision
// ONE more time and signs again. Everything else on the closed Morning stays closed.
function Redecision({ day, g, act, hhmm }) {
  const [v, setV] = useState(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const ev = g.ev;
  const sv = day.server || {};
  const allowed = !!sv.redecision_allowed && !day.redecided;
  const signNeeded = (!!day.redecided || !!sv.resign_due) && !day.resigned && !sv.resigned_at;
  const signed = day.resigned || sv.resigned_at;
  return (
    <div data-testid="redecision">
      {allowed ? (
        <div data-testid="redec-card" style={BIG.red}>
          <b>OUT OF DATE after the correction.</b> You may record the decision ONE more time (and then sign again). Nothing else on the closed Morning can change.
          {ev && ev.fails.length ? <div data-testid="redec-fails"><b>Not in order now:</b><ul>{ev.fails.map((f, i) => <li key={i}>{f}</li>)}</ul></div> : null}
          <Btn testid="redec-may" className="ph-dec ph-yes" on={v === 'may'} disabled={!ev || !ev.complete} onClick={() => setV('may')}>Slaughter MAY commence</Btn>
          <Btn testid="redec-not" className="ph-dec ph-no" on={v === 'not'} disabled={!ev} onClick={() => setV('not')}>Slaughter may NOT commence</Btn>
          <Field label="Reasons"><textarea aria-label="Reasons" data-testid="redec-text" style={{ ...BIG.input, minHeight: 60 }} value={text} onChange={(e) => setText(capText(e.target.value))} placeholder="Reasons" /></Field>
          <Btn testid="redec-record" className="ph-primary" disabled={busy || !v || !g.canDecide(v, text)} onClick={async () => { setBusy(true); try { await act.decide(v, text.trim()); setV(null); setText(''); } finally { setBusy(false); } }}>Record the decision (the one more time)</Btn>
        </div>
      ) : null}
      {signNeeded ? <SignaturePad onDone={act.resign} title="Decision recorded again: sign again with your finger or the mouse" button="Sign again" buttonId="resign-go" cardId="resign-card"
                                  note="This is the one more signature. After it the Morning stays closed." /> : null}
      {signed ? <p data-testid="resigned-line" style={{ ...BIG.card, fontWeight: 700 }}>Decision recorded again and signed again{day.resigned ? ` at ${hhmm(day.resigned.at)}` : ''}. The Morning stays closed.</p> : null}
      {sv.out_of_date && !allowed && !signNeeded && !day.redecided ? <p data-testid="redec-none" style={BIG.red}>OUT OF DATE, but the one more decision was already used. Ask the regional manager.</p> : null}
    </div>
  );
}

// Codex round 2, finding D (14 Nov 2026; Louis, 13 Nov 2026: "a stop is never refused, information always flows in"): a stop can be
// recorded on a closed Morning at any time. It is a new decision after the close; nothing already recorded changes and the Morning stays
// closed. (A MAY on a closed Morning still needs an approved correction: the Redecision card above.)
function ClosedStop({ g, act }) {
  const [text, setText] = useState('');
  const [res, setRes] = useState('');
  const [busy, setBusy] = useState(false);
  const stopAfter = g.latest && g.latest.verdict === 'not' && (g.latest.afterClose || !g.latest.fromServer) && g.closed;
  return (
    <div data-testid="closed-stop" style={BIG.card}>
      {stopAfter && !g.latest.resolution ? (
        <div data-testid="closed-stop-resolve" style={BIG.red}>
          <b>The stop after the close is in force.</b> When it is resolved, write the ACTION TAKEN (required). The Morning stays closed and no
          MAY can be recorded on it; the regional manager is told.
          <textarea aria-label="Action taken" data-testid="closed-stop-res-text" style={{ ...BIG.input, minHeight: 60 }} value={res} onChange={(e) => setRes(e.target.value)} placeholder="Action taken (required)" />
          <Btn testid="closed-stop-res-record" className="ph-wide" disabled={busy || !res.trim()} onClick={async () => { setBusy(true); try { await act.resolve(res.trim()); setRes(''); } finally { setBusy(false); } }}>Record: resolved, action taken</Btn>
        </div>
      ) : null}
      {stopAfter && g.latest.resolution ? <p data-testid="closed-stop-resolved" style={{ fontWeight: 700 }}>Stop after the close resolved{g.latest.resolution.at ? ` at ${String(g.latest.resolution.at).slice(11, 16)}` : ''}. Action taken: {g.latest.resolution.text}</p> : null}
      <b>Stop the line after the close: Slaughter may NOT commence</b> (reasons required). The closed Morning itself does not change.
      <Field label="Stop reasons"><textarea aria-label="Stop reasons" data-testid="closed-stop-text" style={{ ...BIG.input, minHeight: 60 }} value={text} onChange={(e) => setText(capText(e.target.value))} placeholder="Reasons" /></Field>
      <Cap v={text} testid="closed-stop-text-cap" />
      <Btn testid="closed-stop-record" className="ph-primary" disabled={busy || !g.canDecide('not', text)} onClick={async () => { setBusy(true); try { await act.decide('not', text.trim()); setText(''); } finally { setBusy(false); } }}>Record the stop</Btn>
    </div>
  );
}

// Recording what was done about a Critical (the release) stays possible on a closed Morning. It is optional: a Critical gates nothing.
function ClosedHolds({ g, act }) {
  const [rel, setRel] = useState({});
  const [busy, setBusy] = useState(false);
  if (!g.holds.length) return null;
  return (
    <div data-testid="closed-holds">
      {g.holds.map((h) => (
        <div key={h.message_id} style={BIG.red} data-testid="line-stopped">
          <b>CRITICAL non-conformance open</b> ({h.area || h.car_number}: {h.description}). It locks nothing and nothing waits for it.{h.byCorrection ? ' The regional manager raised its level to Critical.' : ' When it has been dealt with, you may record what was done (optional):'}
          {h.byCorrection ? null : <><Field label="Release reasons"><input aria-label="Release reasons" data-testid={`rel-text-${h.message_id}`} style={BIG.input} value={rel[h.message_id] || ''} onChange={(e) => setRel({ ...rel, [h.message_id]: capText(e.target.value) })} /></Field>
          <Btn testid={`rel-go-${h.message_id}`} disabled={busy || !(rel[h.message_id] || '').trim()} onClick={async () => { setBusy(true); try { await act.release(h, rel[h.message_id].trim()); } finally { setBusy(false); } }}>Record what was done</Btn></>}
        </div>
      ))}
    </div>
  );
}

function CorrectionForm({ day, form, act, g }) {
  const keys = Object.keys(day.values).filter((k) => { const it = form.items.find((i) => i.item_key === k.split('#')[0]); return it && (it.kind === 'yes_no' || it.kind === 'reading'); });
  const [k, setK] = useState(keys[0] || '');
  const [ans, setAns] = useState(null);
  const [num, setNum] = useState('');
  const [val, setVal] = useState('');
  const [reason, setReason] = useState('');
  const [sent, setSent] = useState(false);
  const [item_key, slotS] = k.split('#');
  const it = form.items.find((i) => i.item_key === item_key);
  // QA defect 3: the same capture rule as the reading box (at most 2 decimals): refused HERE, in plain words, never sent to be refused
  const badReading = it && it.kind === 'reading' && val.trim() !== '' ? R.parseReading(val)[1] : null;
  const proposed = !it || badReading ? null : it.kind === 'yes_no' ? (ans ? { answer: ans } : null) : (val.trim() ? (it.number_required ? { number: num.trim(), value: val.trim() } : { value: val.trim() }) : null);
  return (
    <div data-testid="corr-card" style={BIG.card}>
      <b>Ask for a correction</b> (the assistant regional manager or the regional manager approves it)
      <Field label="Which answer"><select data-testid="corr-item" style={BIG.input} value={k} onChange={(e) => { setK(e.target.value); setAns(null); setNum(''); setVal(''); }}>
        {keys.map((x) => <option key={x} value={x}>{answerName(form, x)}</option>)}
      </select></Field>
      {it && it.kind === 'yes_no' ? <span className="ph-yn">{['yes', 'no'].map((a) => <Btn key={a} testid={`corr-${a}`} className={a === 'yes' ? 'ph-yes' : 'ph-no'} on={ans === a} onClick={() => setAns(a)}>{a === 'yes' ? 'Yes' : 'No'}</Btn>)}</span> : null}
      {it && it.kind === 'reading' ? (<>
        {it.number_required ? <Field label="Number"><input aria-label="Number" data-testid="corr-number" style={BIG.input} value={num} onChange={(e) => setNum(clip(e.target.value, LIMITS.number))} placeholder="Its number" /></Field> : null}
        <Field label="New reading"><input aria-label="New reading" data-testid="corr-value" style={BIG.input} inputMode="decimal" value={val} onChange={(e) => setVal(clip(e.target.value, LIMITS.value))} placeholder="The right reading" /></Field>
        {badReading ? <p data-testid="corr-value-err" style={{ color: 'var(--no)', fontWeight: 700 }}>{badReading === 'too_many_decimals' ? 'At most 2 decimals. Type the reading again; nothing is sent like this.' : 'This is not a number. Type the reading again; nothing is sent like this.'}</p> : null}
      </>) : null}
      <Field label="Why"><textarea aria-label="Why" data-testid="corr-reason" style={{ ...BIG.input, minHeight: 60 }} value={reason} onChange={(e) => setReason(capText(e.target.value))} placeholder="Why (required)" /></Field>
      <Btn testid="corr-send" className="ph-primary" disabled={sent || !proposed || !reason.trim()} onClick={async () => { setSent(true); const m = await act.requestCorrection(item_key, Number(slotS), proposed, reason.trim()); if (!m) setSent(false); }}>Send the correction request</Btn>
      {sent ? (<>
        <p data-testid="corr-sent" className="ph-live">Saved on this phone. What happened to it is in the line below: waiting to be sent, received by FSA, or NOT ACCEPTED.</p>
        <Btn testid="corr-again" onClick={() => { setSent(false); setAns(null); setNum(''); setVal(''); setReason(''); }}>Ask for another correction</Btn>
      </>) : null}
    </div>
  );
}

// QA defect 3 (14 Nov 2026): a correction request is shown as it really stands: NOT ACCEPTED (with the reason), waiting to be sent, or
// received by FSA. Never "Sent" for a request the server refused.
function CorrectionLine({ c, form, g, hhmm }) {
  const what = `${answerName(form, `${c.item_key}#${c.slot}`)} to ${answerText(c.proposed)}`;
  if (c.refused) {
    return <p data-testid="corr-refused" style={{ ...BIG.red, fontWeight: 700 }}>NOT ACCEPTED: your correction request of {hhmm(c.at)} ({what}). {REASON_TEXT[c.refused] || 'The server refused it.'} Nothing went to the regional manager: ask again.</p>;
  }
  if (g.waitingToSend(c.message_id)) return <p data-testid="corr-waiting" className="ph-note">Waiting to be sent: your correction request of {hhmm(c.at)} ({what}).</p>;
  return <p data-testid="corr-asked" className="ph-live">Received by FSA: your correction request of {hhmm(c.at)} ({what}). You will see a line when it is decided.</p>;
}

export function MorningView({ day, form, g, act, hhmm }) {
  const sec = act.sec || 'preop';                 // the section lives in the page, so the Back button can step through it (QA defect 5)
  const setSec = act.setSec;
  if (g.closed) {
    return (
      <section data-testid="morning">
        <Btn testid="back-home" className="ph-back" onClick={() => act.go('home')}>← The three parts</Btn>
        <p data-testid="closed-line" className="ph-ok">This day is submitted{day.closed && day.closed.at ? ` (at ${hhmm(day.closed.at)})` : ''}. Shown read-only. A correction goes through the regional manager.</p>
        {g.latest ? <p data-testid="decision-now" className={g.latest.verdict === 'may' && !g.stale ? 'ph-live' : 'ph-alert'}>{g.latest.verdict === 'may' ? 'Slaughter MAY commence' : 'Slaughter may NOT commence'} ({hhmm(g.latest.at)}){g.stale ? ' OUT OF DATE' : ''}</p> : null}
        <ClosedHolds g={g} act={act} />
        <Redecision day={day} g={g} act={act} hhmm={hhmm} />
        <ClosedStop g={g} act={act} />
        <CorrectionForm day={day} form={form} act={act} g={g} />
        {(day.corrections || []).map((c, i) => <CorrectionLine key={i} c={c} form={form} g={g} hhmm={hhmm} />)}
      </section>
    );
  }
  return (
    <section data-testid="morning" className="ph-screen">
      <Btn testid="back-home" className="ph-back" onClick={() => act.go('home')}>← The three parts</Btn>
      <Btn testid="raise-nc" className="ph-nc" onClick={() => act.openNc('morning')}>Raise non-conformance</Btn>
      <h2 className="ph-h2">Morning</h2>
      <div data-testid="m-tabs" className="ph-steps">
        {[['preop', 'Pre-operational'], ['am', 'Ante-mortem'], ['result', 'Result']].map(([k, l]) => <Btn key={k} testid={`msec-${k}`} on={sec === k} onClick={() => setSec(k)}>{l}</Btn>)}
      </div>
      {sec === 'preop' ? <PreOp day={day} form={form} act={act} /> : sec === 'am' ? <AnteMortem day={day} form={form} act={act} /> : <Result day={day} form={form} g={g} act={act} hhmm={hhmm} />}
    </section>
  );
}

// Production (build spec 29 Nov 2026): the Production part is in ./production.js (ProductionView); the slice 1 test count is gone.

export function NcView({ act, back, recordDate, prefill, staff }) {
  const today = recordDate || '';
  // A15 walk fix (17 Nov 2026; brief 12 A1, R5-D2b): a replacement is raised FROM the withdrawn CAR: it names the CAR it replaces,
  // proposes the old CAR's due date and its original "observed on" date. The inspector may change both; the server flags, never refuses.
  const rep = prefill && prefill.replaces_car_ref ? prefill : null;
  // Production (29 Nov 2026): a red flag (stun-to-bleed over the limit, bleeding time below it) opens this screen pre-filled as in the
  // design: where, what and the description. The inspector picks the level and may change everything.
  const pre = prefill && !prefill.replaces_car_ref ? prefill : null;
  const [d, setD] = useState({ level: null, area: (pre && AREAS.includes(pre.area) && pre.area) || null, category: (pre && CATEGORIES.includes(pre.category) && pre.category) || null,
                               description: pre && pre.description ? capText(pre.description) : '', immediate_action: '',
                               observed_on: (rep && rep.observed_on) || today, due_on: (rep && rep.due_on) || '', clause: '', recipient_type: 'abattoir',
                               recipient: '', dueTouched: !!(rep && rep.due_on), replaces_car_ref: rep ? rep.replaces_car_ref : '' });
  const [busy, setBusy] = useState(false);
  const ok = d.level && d.area && d.category && d.description.trim() && (d.level === 'Minor' || d.immediate_action.trim());
  const pickLevel = (l) => setD({ ...d, level: l, due_on: d.dueTouched ? d.due_on : proposeDue(l, today) });   // A1: Critical proposes the record date
  const warns = dateWarnings(d.observed_on, d.due_on, today);
  const raiseOver = messageOverBy('nc.raise', raisePayload(d));     // fix batch 4, item 5c: never a message the server refuses as too big
  return (
    <section data-testid="nc">
      <Btn testid="nc-back" className="ph-back" onClick={back}>← Back</Btn>
      <h2>Raise non-conformance</h2>
      {rep ? <p data-testid="nc-replaces" className="ph-live">Replaces CAR {rep.replaces_car_ref} (withdrawn, to be replaced). Its due date{rep.due_on ? ` (${rep.due_on})` : ''} is proposed.</p> : null}      <div data-testid="nc-sev" className="ph-pick ph-pickcard">{['Minor', 'Major', 'Critical'].map((l) => <Btn key={l} testid={`sev-${l}`} on={d.level === l} onClick={() => pickLevel(l)}>{l}</Btn>)}</div>
      <p className="ph-small">{d.level === 'Critical' ? 'Critical: it is recorded and the regional manager is told when you save. It does not stop the line by itself: that is the inspector\'s and the vet\'s decision.' : d.level ? 'Minor and Major are recorded; they do not stop the line.' : ''}</p>
      <div data-testid="nc-where" className="ph-pick ph-pickcard">{AREAS.map((a) => <Btn key={a} testid={`area-${a}`} on={d.area === a} onClick={() => setD({ ...d, area: a })}>{a}</Btn>)}</div>
      <div data-testid="nc-what" className="ph-pick ph-pickcard">{CATEGORIES.map((c) => <Btn key={c} testid={`cat-${c}`} on={d.category === c} onClick={() => setD({ ...d, category: c })}>{c}</Btn>)}</div>
      <Field label="Description"><textarea aria-label="Description" data-testid="nc-desc" style={{ ...BIG.input, minHeight: 80 }} placeholder="What was found" value={d.description} onChange={(e) => setD({ ...d, description: capText(e.target.value) })} /></Field>
      <Field label="Immediate action"><textarea aria-label="Immediate action" data-testid="nc-imm" style={{ ...BIG.input, minHeight: 60 }} placeholder={d.level && d.level !== 'Minor' ? `Immediate action (required for ${d.level})` : 'Immediate action'} value={d.immediate_action} onChange={(e) => setD({ ...d, immediate_action: capText(e.target.value) })} /></Field>
      <h3>The CAR</h3>
      <div data-testid="nc-recipient-type" className="ph-pick">{RECIPIENT_TYPES.map(([k, w]) => <Btn key={k} testid={`rtype-${k}`} on={d.recipient_type === k} onClick={() => setD({ ...d, recipient_type: k })}>{w}</Btn>)}</div>
      {d.recipient_type === 'fsa_staff' ? <StaffPick staff={staff} d={d} setD={setD} /> : (
      <Field label={d.recipient_type === 'abattoir' ? 'Recipient (role or short name, optional)' : 'Recipient: organisation and role or short name'}><input aria-label="Recipient" data-testid="nc-recipient" style={BIG.input} maxLength={200} value={d.recipient} onChange={(e) => setD({ ...d, recipient: e.target.value })} /></Field>)}
      <Field label="Observed on"><input type="date" aria-label="Observed on" data-testid="nc-observed" style={BIG.input} value={d.observed_on} onChange={(e) => setD({ ...d, observed_on: e.target.value })} /></Field>
      <Field label="Date the CA must be corrected"><input type="date" aria-label="Due date" data-testid="nc-due" style={BIG.input} value={d.due_on} onChange={(e) => setD({ ...d, due_on: e.target.value, dueTouched: true })} /></Field>
      <Field label="Regulation quoted (optional)"><input aria-label="Regulation quoted" data-testid="nc-clause" style={BIG.input} maxLength={120} value={d.clause} onChange={(e) => setD({ ...d, clause: e.target.value })} /></Field>
      {warns.length ? <p data-testid="nc-date-warn" style={BIG.red}>{warns.join(' ')} It will be saved as typed and shown to the regional manager.</p> : null}
      {raiseOver > 0 ? <p data-testid="nc-too-big" style={BIG.red}>{tooBigWords('The description and the immediate action', raiseOver)}</p> : null}
      <Btn testid="nc-save" className="ph-primary" disabled={!ok || busy || raiseOver > 0} onClick={() => saveThenClose(() => act.raiseNc(raisePayload(d)), () => {}, setBusy)}>Save</Btn>
    </section>
  );
}

// ---------------- Batch A part 1 (addendum 11 v2.5): the CARs of this day; issue needs a connection (A3) ----------------
export function CarsView({ day, act, online, back }) {
  const cars = (day.server && day.server.cars) || [];
  const earlier = (day.server && day.server.follow_up && day.server.follow_up.cars) || [];      // A5: earlier days, not part of the signed Morning
  const [pick, setPick] = useState(null);
  const [replyTo, setReplyTo] = useState(null);
  const [checkOf, setCheckOf] = useState(null);
  const [small, setSmall] = useState(null);          // {car, kind: 'due' | 'receipt'}
  const dayClosed = !!(day.closed || (day.server && day.server.closed));
  if (pick) return <CarIssueView car={pick} act={act} online={online} back={() => setPick(null)} />;
  if (replyTo) return <CarReplyView car={replyTo} act={act} back={() => setReplyTo(null)} />;
  if (checkOf) return <CarCheckView car={checkOf} act={act} back={() => setCheckOf(null)} />;
  if (small) return <CarSmallView {...small} act={act} back={() => setSmall(null)} />;
  return (
    <section data-testid="cars">
      <Btn testid="cars-back" className="ph-back" onClick={back}>← Back</Btn>
      <h2>CARs of this day</h2>
      {cars.length === 0 ? <p data-testid="cars-empty">No CAR on this day yet (a CAR shows here once FSA has received the non-conformance).</p> : null}
      {cars.map((c) => (
        <div key={c.nc_id} data-testid={`car-${c.car_number}`} style={BIG.card}>
          <b>{c.car_number}</b> {c.level}, {c.area}: {c.description}<br />
          {c.corrected ? <p data-testid="car-corrected" style={{ fontWeight: 700 }}>{c.corrected.text} The wording above is the corrected one.</p> : null}
          {c.critical_open ? <p data-testid="car-critical-open" style={BIG.red}>Critical open. It locks nothing and nothing waits for it.</p> : null}
          <small data-testid="car-line" className="ph-carline">To the {c.recipient_type_label}{c.recipient_type !== 'fsa_staff' && c.recipient ? ` (${c.recipient})` : ''}. Due {c.round_due_on || c.due_on || 'not set'}. Status: {c.status_text || c.status}.</small>
          {(c.flag_texts || []).length ? <p data-testid="car-flags" style={BIG.red}>{c.flag_texts.join('; ')}</p> : null}
          {(c.raise_flags || []).filter((f) => f !== 'due date not set').length ? <p data-testid="car-raise-flags">To check: {c.raise_flags.filter((f) => f !== 'due date not set').join('; ')}</p> : null}
          {(c.replies || []).map((r) => (
            <p key={r.reply_id} data-testid="car-reply-line" style={{ borderLeft: '4px solid var(--line)', paddingLeft: 8 }}>
              Round {r.round_no}: {r.corrective_action}{r.corrected_on ? `, corrected ${r.corrected_on}` : ''}{r.corrected_by ? ` by ${r.corrected_by}` : ''}.{' '}
              <i data-testid="car-reply-mark-line">{r.mark}</i>{r.not_signed ? <b data-testid="car-reply-not-signed-line" style={{ color: 'var(--no)' }}> {r.not_signed}</b> : null}
              {r.flag_texts && r.flag_texts.length ? <span style={{ background: 'var(--warn-soft)', color: 'var(--warn)' }}> ({r.flag_texts.join('; ')})</span> : null}
            </p>))}
          {c.status === 'raised' ? <Btn testid={`car-issue-${c.car_number}`} className="ph-mid ph-wide" onClick={() => setPick(c)}>Issue this CAR</Btn> : null}
          {c.status === 'raised' && !dayClosed ? <Btn testid={`car-due-${c.car_number}`} className="ph-wide" onClick={() => setSmall({ car: c, kind: 'due' })}>Change the due date</Btn> : null}
          {c.status !== 'raised' && c.status !== 'withdrawn' && !c.closed ? <Btn testid={`car-receipt-${c.car_number}`} className="ph-wide" onClick={() => setSmall({ car: c, kind: 'receipt' })}>The recipient took note</Btn> : null}
          {!c.closed && c.status !== 'withdrawn' ? <Btn testid={`car-reply-${c.car_number}`} className="ph-wide" onClick={() => setReplyTo(c)}>Type the recipient&apos;s reply</Btn> : null}
          {c.status === 'awaiting_check' ? <Btn testid={`car-check-${c.car_number}`} className="ph-mid ph-wide" onClick={() => setCheckOf(c)}>Check the fix on site</Btn> : null}
          <ReplaceBtn c={c} act={act} />
        </div>
      ))}
      {earlier.length ? <h3 data-testid="cars-earlier-title">Follow up: CARs of earlier days (not part of the signed Morning)</h3> : null}
      {earlier.map((c) => (
        <div key={c.nc_id} data-testid={`car-earlier-${c.car_number}`} style={{ ...BIG.card, borderColor: (c.flags || []).some((f) => f === 'overdue' || f === 'not_issued_reminder') ? 'var(--no)' : undefined }}>
          <b>{c.car_number}</b> ({c.record_date}) {c.level}, {c.area}: {c.description}<br />
          <small className="ph-carline">To the {c.recipient_type_label}. Due {c.due_on || 'not set'}. Status: {c.status_text}.</small>
          {(c.flag_texts || []).length ? <p data-testid="car-earlier-flags" style={BIG.red}>{c.flag_texts.join('; ')}</p> : null}
          {c.status === 'raised' ? <Btn testid={`car-issue-${c.car_number}`} className="ph-mid ph-wide" onClick={() => setPick(c)}>Issue this CAR</Btn> : null}
          {c.status !== 'withdrawn' ? <Btn testid={`car-reply-${c.car_number}`} className="ph-wide" onClick={() => setReplyTo(c)}>Type the recipient&apos;s reply</Btn> : null}
          {c.status === 'awaiting_check' ? <Btn testid={`car-check-${c.car_number}`} className="ph-mid ph-wide" onClick={() => setCheckOf(c)}>Check the fix on site</Btn> : null}
          <ReplaceBtn c={c} act={act} />
        </div>
      ))}
    </section>
  );
}

// A withdrawn CAR "to be replaced" with no replacement yet (flag awaiting_replacement) offers the replacement, raised on THIS day.
function ReplaceBtn({ c, act }) {
  if (!(c.flags || []).includes('awaiting_replacement')) return null;
  return <Btn testid={`car-replace-${c.car_number}`} className="ph-mid ph-wide" onClick={() => act.openNc('cars', { replaces_car_ref: c.car_number, due_on: c.round_due_on || c.due_on || '',
                                                                                      observed_on: c.observed_on || c.record_date || '' })}>Raise the replacement CAR</Btn>;
}

function CarIssueView({ car, act, online, back }) {
  const [rt, setRt] = useState(car.recipient_type || 'abattoir');
  const [name, setName] = useState(car.recipient_type === 'fsa_staff' ? '' : (car.recipient || ''));
  const [due, setDue] = useState(car.due_on || '');
  const [paper, setPaper] = useState('');
  const fixedDue = !!car.due_on;
  const needName = issueNeedsName(car, rt, name);
  const linked = rt === 'fsa_staff' && car.recipient_type === 'fsa_staff' && car.recipient_linked === true;
  return (
    <section data-testid="car-issue">
      <Btn testid="car-issue-back" className="ph-back" onClick={back}>← Back</Btn>
      <h2>Issue CAR {car.car_number}</h2>
      <div data-testid="car-shown" style={BIG.card}>
        <div>Department: {car.area}</div><div>Priority: {car.level}</div><div>Description: {car.description}</div>
        {car.immediate_action ? <div>Immediate action: {car.immediate_action}</div> : null}
        {car.clause ? <div>Regulation quoted: {car.clause}</div> : null}
        <div>Observed on: {car.observed_on || 'the record date'}</div>
      </div>
      <div data-testid="car-issue-rtype" className="ph-pick">{issueTypeChoices(car).map(([k, w]) => <Btn key={k} testid={`issue-rtype-${k}`} on={rt === k} onClick={() => setRt(k)}>{w}</Btn>)}</div>
      {rt === 'fsa_staff' ? <p data-testid="car-internal">Internal: directed at FSA staff. It is not handed to the abattoir.</p> : null}
      {linked
        ? <p data-testid="car-issue-linked">The CAR is linked to the FSA staff member picked when it was raised. No name to type.</p>
        : <Field label={rt === 'abattoir' ? 'Recipient (the abattoir; add a role or short name if you want)' : 'Recipient: organisation and role or short name (required)'}><input aria-label="Recipient at issue" data-testid="car-issue-name" style={BIG.input} maxLength={200} value={name} onChange={(e) => setName(e.target.value)} /></Field>}
      <Field label="Date the CA must be corrected"><input type="date" aria-label="Due date at issue" data-testid="car-issue-due" style={BIG.input} value={due} disabled={fixedDue} onChange={(e) => setDue(e.target.value)} /></Field>
      {fixedDue ? <p><small>Set at raise; only the regional manager can change it after the issue.</small></p> : null}
      <Field label="Paper CAR number (optional)"><input aria-label="Paper CAR number" data-testid="car-issue-paper" style={BIG.input} maxLength={40} value={paper} onChange={(e) => setPaper(e.target.value)} /></Field>
      {!online ? <p data-testid="car-issue-offline" style={BIG.red}>Issue when connected: the CAR number and the issue need a signal.</p>
        : !due ? <p data-testid="car-issue-nodue" style={BIG.red}>A CAR cannot be issued without the date it must be corrected.</p>
        : needName ? <p data-testid="car-issue-noname" style={BIG.red}>Type the recipient's organisation and role or short name.</p>
        : <SignaturePad title="Sign the CAR with your finger or the mouse" button="Issue the CAR" buttonId="car-issue-go" cardId="car-issue-card" note="You sign exactly the CAR shown above."
            onDone={async (png) => !!(await saveThenClose(() => act.issueCar(issuePayload(car, { rt, name, due, paper, png })), () => back(), () => {}))} />}
    </section>
  );
}

// Batch A, A4: the recipient's reply typed by the inspector, marked; works offline (it waits in the outbox and is never refused for its date).
function CarReplyView({ car, act, back }) {
  const [d, setD] = useState({ root_cause: '', corrective_action: '', corrected_on: '', corrected_by: '', signed: null });
  const [busy, setBusy] = useState(false);
  const payload = { nc_id: car.nc_id, root_cause: d.root_cause.trim(), corrective_action: d.corrective_action.trim(), corrected_on: d.corrected_on || undefined,
                    corrected_by: d.corrected_by.trim() || undefined, signed_on_paper: d.signed, round_no: car.round_no || 1 };
  const over = messageOverBy('nc.reply', payload);          // fix batch 4, item 5c (Fable P3-8): never a message the server refuses as too big
  const ok = d.root_cause.trim() && d.corrective_action.trim() && d.signed !== null && over <= 0;
  return (
    <section data-testid="car-reply">
      <Btn testid="car-reply-back" className="ph-back" onClick={back}>← Back</Btn>
      <h2>Reply to CAR {car.car_number}</h2>
      <p data-testid="car-reply-mark"><b>{car.mark || `entered by the inspector for the recipient (${(car.recipient_type_label || 'abattoir')})`}</b>: type what the recipient wrote on the paper CAR.</p>
      <Field label="Root cause investigation"><textarea aria-label="Root cause" data-testid="car-reply-rc" style={{ ...BIG.input, minHeight: 60 }} value={d.root_cause} onChange={(e) => setD({ ...d, root_cause: capText(e.target.value) })} /></Field>
      <Field label="Corrective action"><textarea aria-label="Corrective action" data-testid="car-reply-ca" style={{ ...BIG.input, minHeight: 60 }} value={d.corrective_action} onChange={(e) => setD({ ...d, corrective_action: capText(e.target.value) })} /></Field>
      <Field label="Date CA was corrected"><input type="date" aria-label="Corrected on" data-testid="car-reply-on" style={BIG.input} value={d.corrected_on} onChange={(e) => setD({ ...d, corrected_on: e.target.value })} /></Field>
      <Field label="Corrected by (role or short name)"><input aria-label="Corrected by" data-testid="car-reply-by" style={BIG.input} maxLength={200} value={d.corrected_by} onChange={(e) => setD({ ...d, corrected_by: e.target.value })} /></Field>
      <p>Signed on the paper CAR?</p>
      <div className="ph-yn"><Btn testid="car-reply-signed-yes" className="ph-yes" on={d.signed === true} onClick={() => setD({ ...d, signed: true })}>Yes</Btn><Btn testid="car-reply-signed-no" className="ph-no" on={d.signed === false} onClick={() => setD({ ...d, signed: false })}>No</Btn></div>
      {d.signed === false ? <p data-testid="car-reply-not-signed" style={BIG.red}>NOT signed by the recipient: it shows on the CAR and the register.</p> : null}
      {over > 0 ? <p data-testid="car-reply-too-big" style={BIG.red}>{tooBigWords('The root cause and the corrective action', over)}</p> : null}
      <Btn testid="car-reply-save" className="ph-primary" disabled={!ok || busy} onClick={() => saveThenClose(() => act.replyCar(payload, car.record_id), () => back(), setBusy)}>Save the reply</Btn>
    </section>
  );
}

// Batch A, A7: the inspector's check of the fix on site (Major and Critical). 'Not effective' cannot be sent without a new due date (N6d).
function CarCheckView({ car, act, back }) {
  const [eff, setEff] = useState(null);
  const [note, setNote] = useState('');
  const [due, setDue] = useState('');
  const [busy, setBusy] = useState(false);
  const ok = eff === true || (eff === false && !!due);
  return (
    <section data-testid="car-check">
      <Btn testid="car-check-back" className="ph-back" onClick={back}>← Back</Btn>
      <h2>Check on site: CAR {car.car_number}</h2>
      <p>Is the corrective action effective?</p>
      <div className="ph-yn"><Btn testid="car-check-yes" className="ph-yes" on={eff === true} onClick={() => setEff(true)}>Effective</Btn><Btn testid="car-check-no" className="ph-no" on={eff === false} onClick={() => setEff(false)}>NOT effective</Btn></div>
      {eff === false ? <Field label="New date the CA must be corrected (required: a new round starts)"><input type="date" aria-label="New due date" data-testid="car-check-due" style={BIG.input} value={due} onChange={(e) => setDue(e.target.value)} /></Field> : null}
      <Field label="Note"><textarea aria-label="Check note" data-testid="car-check-note" style={{ ...BIG.input, minHeight: 60 }} value={note} onChange={(e) => setNote(capText(e.target.value))} /></Field>
      <Btn testid="car-check-save" className="ph-primary" disabled={!ok || busy} onClick={() => saveThenClose(() => act.checkCar({ nc_id: car.nc_id, effective: eff, note: note.trim() || undefined,
        new_due_on: eff === false ? due : undefined, round_no: car.round_no || 1 }, car.record_id), () => back(), setBusy)}>Save the check</Btn>
    </section>
  );
}

// Batch A, A4 and A6: the recipient took note (optional), and the inspector's due date change (only while the day is open and the CAR not issued).
function CarSmallView({ car, kind, act, back }) {
  const [a, setA] = useState('');
  const [b, setB] = useState('');
  const [signed, setSigned] = useState(null);
  const [busy, setBusy] = useState(false);
  const ok = kind === 'due' ? !!a && !!b.trim() : signed !== null;
  return (
    <section data-testid={`car-${kind}`}>
      <Btn testid={`car-${kind}-back`} className="ph-back" onClick={back}>← Back</Btn>
      <h2>{kind === 'due' ? 'Change the due date' : 'The recipient took note'}: CAR {car.car_number}</h2>
      {kind === 'due' ? (<>
        <Field label="New date the CA must be corrected"><input type="date" aria-label="New due date (before issue)" data-testid="car-due-date" style={BIG.input} value={a} onChange={(e) => setA(e.target.value)} /></Field>
        <Field label="Reason (required)"><input aria-label="Reason for the new due date" data-testid="car-due-reason" style={BIG.input} maxLength={4000} value={b} onChange={(e) => setB(e.target.value)} /></Field>
      </>) : (<>
        <Field label="Who (role or short name)"><input aria-label="Received by" data-testid="car-receipt-by" style={BIG.input} maxLength={200} value={b} onChange={(e) => setB(e.target.value)} /></Field>
        <Field label="Date"><input type="date" aria-label="Received on" data-testid="car-receipt-on" style={BIG.input} value={a} onChange={(e) => setA(e.target.value)} /></Field>
        <p>Signed on the paper CAR?</p>
        <div className="ph-yn"><Btn testid="car-receipt-yes" className="ph-yes" on={signed === true} onClick={() => setSigned(true)}>Yes</Btn><Btn testid="car-receipt-no" className="ph-no" on={signed === false} onClick={() => setSigned(false)}>No</Btn></div>
      </>)}
      <Btn testid={`car-${kind}-save`} className="ph-primary" disabled={!ok || busy} onClick={() => saveThenClose(() => (kind === 'due'
        ? act.carStep('nc.due_change', { nc_id: car.nc_id, due_on: a, reason: b.trim() }, car.record_id)
        : act.carStep('nc.receipt', { nc_id: car.nc_id, received_by: b.trim() || undefined, received_on: a || undefined, signed_on_paper: signed, round_no: car.round_no || 1 }, car.record_id)),
        () => back(), setBusy)}>Save</Btn>
    </section>
  );
}

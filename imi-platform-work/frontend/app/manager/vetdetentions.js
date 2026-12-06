'use client';
// The vet's screen for detained carcasses (29 Nov 2026; vet slice 2, design addendum 08 sections 4.3 to 4.6, Louis's answers C2 and C3).
// The server had the work list (GET vet/detentions), the vet's own decision (POST vet/records/<id>/decide) and the confirmation of the
// inspector's marked entry (POST vet/records/<id>/confirm), each with a finger signature; no screen used them, so an entry the inspector
// made "for the vet" stayed "waiting for the vet's own confirmation". Here a signed-in vet of the abattoir:
//   - confirms the inspector's entry that names him or her (only the named vet confirms: C3), with a signature; or
//   - records his or her own decision (any vet of the abattoir: C3), which then counts over the marked entry; when it differs from the
//     decision that counts now, the vet writes why (C2). The marked entry stays in the history (nothing is hidden).
// The server holds every rule (who, which abattoir, never the person who made the marked entry); this page only shows and sends.
import { useEffect, useRef, useState } from 'react';
import { api, hhmm } from '../../lib/web-api';

const OUTCOMES = [
  ['passed', 'Passed'],
  ['conditionally_passed_freezing', 'Conditionally passed subject to freezing'],
  ['partially_condemned', 'Partially condemned'],
  ['condemned', 'Condemned'],
];
const REFUSAL = {
  own_entry: 'you made the inspector\'s entry for this carcass yourself: another vet of the abattoir confirms or decides',
  not_a_vet: 'only the vet named on the inspector\'s entry can confirm it; you can record your own decision instead',
  already_confirmed: 'this entry is already confirmed',
  vet_decision_changed: 'the decision on this carcass changed meanwhile: look at the list again',
  why_required: 'write why your decision differs from the one that counts now',
  portion_required: 'write which portion was condemned',
  signature_required: 'sign in the box first',
  not_a_detention: 'this carcass is no longer on the detained list',
  bad_answer: 'choose the decision first',
  malformed: 'the form was not complete or not in the right form',
};
function words(status, code) {
  if (status === 403) return 'your role or abattoir does not allow this (only a signed-in vet of this abattoir)';
  if (status === 404) return 'this day was not found';
  return REFUSAL[code] || `refused (${code || status})`;
}

const D_CSS = `
.imi-d-card { padding: 14px 16px; line-height: 1.5; }
.imi-d-top { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; }
.imi-office main.imi-mgr .imi-d-top b { font-size: 15px; font-weight: 700; }
.imi-d-sub { font-size: 13px; color: var(--muted, var(--muted, #6D6D6D)); }
.imi-d-badge { margin-left: auto; display: inline-block; padding: 1px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 700;
  background: var(--chip, #F6F6F6); color: var(--muted, var(--muted, #6D6D6D)); }
.imi-d-badge.is-wait { background: var(--amber-soft, var(--warn-soft, #FFF4E0)); color: var(--amber, var(--warn, #8A5A00)); }
.imi-d-badge.is-done { background: var(--teal-soft, #E9F4F6); color: var(--teal, var(--brand, #007890)); }
.imi-d-now { margin-top: 6px; font-size: 14px; }
.imi-office main.imi-mgr .imi-d-line { margin-top: 6px; padding: 4px 10px; border-left: 3px solid var(--teal-line, #CFE6EB); font-size: 13px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-d-acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--hair, var(--line, #ECECEC)); }
.imi-d-empty { background: var(--card, #fff); border: 1px solid var(--line, #DCDCDC); border-radius: 6px; padding: 10px 14px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-office .imi-d-form { padding: 0; margin: 12px 0 0; background: var(--card, #fff); overflow: hidden; box-shadow: inset 0 3px 0 var(--teal, var(--brand, #007890)); }
.imi-d-form-head { padding: 14px 16px 10px; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); font-size: 15.5px; line-height: 1.4; }
.imi-d-body { padding: 14px 16px 2px; }
.imi-office main.imi-mgr .imi-d-body p { margin: 0 0 12px; }
.imi-office main.imi-mgr .imi-d-body p.imi-d-q { margin-bottom: 8px; font-weight: 600; }
.imi-d-choices { display: flex; flex-direction: column; gap: 8px; margin: 0 0 14px; max-width: 640px; }
.imi-d-choice { display: flex; align-items: center; gap: 4px; min-height: 44px; padding: 8px 12px; border: 1.5px solid var(--line, #DCDCDC); border-radius: 6px; background: var(--card, #fff);
  font-size: 14px; font-weight: 500; line-height: 1.35; cursor: pointer; }
.imi-d-choice:has(input:checked) { border-color: var(--teal, var(--brand, #007890)); background: var(--teal-soft, #E9F4F6); font-weight: 600; }
.imi-office .imi-d-choice input { flex: none; margin: 0 8px 0 0; }
.imi-d-field { display: flex; flex-direction: column; gap: 5px; font-size: 13px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); max-width: 640px; }
.imi-office main.imi-mgr .imi-d-field textarea, .imi-office main.imi-mgr .imi-d-field input { width: 100%; max-width: 100%; margin: 0; font-weight: 400; }
.imi-office main.imi-mgr .imi-d-field textarea { min-height: 64px; resize: vertical; }
.imi-office main.imi-mgr p.imi-d-need { padding: 8px 12px; border-left: 4px solid var(--red-line, var(--no, #EC343C)); border-radius: 8px; background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); font-weight: 600; font-size: 13.5px; }
.imi-d-pad { display: block; width: 100%; max-width: 360px; height: 150px; border: 2px dashed var(--line, #DCDCDC); border-radius: 10px; background: var(--card, #fff); touch-action: none; }
.imi-d-form-acts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 12px 16px; border-top: 1px solid var(--hair, var(--line, #ECECEC)); background: var(--wash, var(--wash, #FAFAFA)); }
@media (max-width: 699px) {
  .imi-d-card { padding: 12px; }
  .imi-office .imi-d-acts button, .imi-office .imi-d-form-acts button { flex: 1 1 140px; }
  .imi-d-form-head, .imi-d-body, .imi-d-form-acts { padding-left: 12px; padding-right: 12px; }
}
`;

// A finger (or mouse) signature: the server takes it as a PNG.
function SigPad({ onChange }) {
  const ref = useRef(null);
  const drawing = useRef(false);
  const inked = useRef(false);               // a line was drawn (a tap alone is not a signature)
  const [drawn, setDrawn] = useState(false);
  function pos(e) {
    const c = ref.current;
    const r = c.getBoundingClientRect();
    return [(e.clientX - r.left) * (c.width / r.width), (e.clientY - r.top) * (c.height / r.height)];
  }
  function down(e) {
    const c = ref.current;
    if (!c) return;
    c.setPointerCapture && c.setPointerCapture(e.pointerId);
    drawing.current = true;
    const g = c.getContext('2d');
    g.lineWidth = 2.5; g.lineCap = 'round'; g.strokeStyle = '#1D1D1D';
    const [x, y] = pos(e);
    g.beginPath(); g.moveTo(x, y);
  }
  function move(e) {
    if (!drawing.current) return;
    const g = ref.current.getContext('2d');
    const [x, y] = pos(e);
    g.lineTo(x, y); g.stroke();
    if (!inked.current) { inked.current = true; setDrawn(true); }
  }
  function up() {
    if (!drawing.current) return;
    drawing.current = false;
    if (inked.current) onChange(ref.current.toDataURL('image/png'));
  }
  function clear() {
    const c = ref.current;
    c.getContext('2d').clearRect(0, 0, c.width, c.height);
    inked.current = false; setDrawn(false); onChange(null);
  }
  return (
    <div>
      <canvas ref={ref} data-testid="vet-det-sig" className="imi-d-pad" width={360} height={150}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up} />
      <button type="button" data-testid="vet-det-sig-clear" disabled={!drawn} onClick={clear} style={{ marginTop: 6 }}>Clear the signature</button>
    </div>
  );
}

function decisionText(d) {
  if (!d) return 'No decision yet';
  return `${d.outcome_label}${d.portion ? ` (${d.portion})` : ''}`;
}

export default function VetDetentions({ me, tick, auto, setNote }) {
  const can = me.permissions.includes('vet.confirm') || me.permissions.includes('vet.decide');
  const [list, setList] = useState(null);
  const [reload, setReload] = useState(0);
  const [form, setForm] = useState(null);   // {kind: 'confirm'|'own', det, outcome, portion, reason, why, sig}
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!can) return;
    api('vet/detentions', { auto }).then((r) => setList(r.status === 200 ? r.data.detentions : { error: r.status }));
  }, [can, tick, auto, reload]);
  if (!can) return null;

  const cur = form && form.det.current;
  const differs = form && form.kind === 'own' && cur && form.outcome && form.outcome !== cur.outcome;
  const needPortion = form && form.kind === 'own' && form.outcome === 'partially_condemned' && !form.portion.trim();
  const needWhy = differs && !form.why.trim();
  const ready = form && !!form.sig && (form.kind === 'confirm' || (form.outcome && !needPortion && !needWhy));

  async function save() {
    if (!ready || busy) return;
    setBusy(true);
    const d = form.det;
    let r;
    if (form.kind === 'confirm') {
      r = await api(`vet/records/${d.record_id}/confirm`, { method: 'POST', body: { decision_id: d.current.decision_id, signature_png: form.sig } });
    } else {
      r = await api(`vet/records/${d.record_id}/decide`, {
        method: 'POST',
        body: {
          detention_entry_id: d.entry_id, replaces_decision_id: d.current ? d.current.decision_id : null, outcome: form.outcome,
          portion: form.portion.trim(), reason: form.reason.trim(), why: form.why.trim(), signature_png: form.sig,
        },
      });
    }
    setBusy(false);
    if (r.status === 200) {
      setNote(form.kind === 'confirm'
        ? `Carcass ${d.carcass} (${d.abattoir_code}): you confirmed the inspector's entry (${decisionText(d.current)}).`
        : `Carcass ${d.carcass} (${d.abattoir_code}): your own decision is recorded (${OUTCOMES.find(([k]) => k === form.outcome)[1]}). It counts from now on.`);
      setForm(null);
    } else {
      setNote(`Not recorded: ${words(r.status, r.data.reason_code)}.`);
    }
    setReload((x) => x + 1);
  }

  return (
    <section data-testid="vet-dets">
      <style>{D_CSS}</style>
      <h2>Detained carcasses (vet)</h2>
      <p>Carcasses detained for the vet at your abattoirs, today and yesterday. Confirm an entry the inspector made for you, or record your own decision: yours counts over the inspector&apos;s entry, which stays in the history.</p>
      {list && list.error ? <p className="imi-d-empty">Could not load ({list.error}).</p> : !list ? <p className="imi-d-empty">Loading...</p>
        : list.length === 0 ? <p data-testid="vet-dets-empty" className="imi-d-empty">No detained carcasses today or yesterday.</p> : (
          <ul>{list.map((d) => {
            const c = d.current;
            const confirmed = c && c.confirmed;
            return (
              <li key={d.entry_id} data-testid={`vet-det-${d.carcass}`} className="imi-d-card">
                <div className="imi-d-top">
                  <b>Carcass {d.carcass} · {d.species}</b>
                  <span className="imi-d-sub">({d.abattoir_code}, {d.record_date}, {d.shift})</span>
                  <span data-testid="vet-det-badge" className={`imi-d-badge${d.waits_for_me ? ' is-wait' : c ? ' is-done' : ''}`}>
                    {d.waits_for_me ? 'Waiting for your confirmation' : !c ? 'Waiting for the vet' : d.awaiting_vet_confirmation ? 'Waiting for the named vet' : 'Decided'}
                  </span>
                </div>
                <div className="imi-d-sub">{d.reason} · detained by {d.detained_by}{d.detained_at ? ` at ${hhmm(d.detained_at)}` : ''}</div>
                <div className="imi-d-now" data-testid="vet-det-now">
                  Decision that counts now: <b>{decisionText(c)}</b>{c ? ` · ${c.mark}` : ''}
                  {c && c.mode === 'inspector_for_vet' ? ` · paper certificate signed: ${c.paper_signed ? 'yes' : 'no'}` : ''}
                  {confirmed ? <span data-testid="vet-det-confirmed"> · confirmed by {confirmed.by} at {hhmm(confirmed.at)}</span> : null}
                </div>
                {(d.history || []).filter((h) => !c || h.decision_id !== c.decision_id).map((h) => (
                  <div key={h.decision_id} className="imi-d-line" data-testid="vet-det-history">Earlier: {decisionText(h)} · {h.mark} · {hhmm(h.at)}{h.why ? ` · why changed: ${h.why}` : ''}</div>
                ))}
                {c && c.why ? <div className="imi-d-line">Why it changed: {c.why}</div> : null}
                <div className="imi-d-acts">
                  {d.waits_for_me ? <button data-testid={`vet-det-confirm-${d.carcass}`} className="imi-primary" onClick={() => setForm({ kind: 'confirm', det: d, sig: null })}>Confirm the inspector&apos;s entry</button> : null}
                  {me.permissions.includes('vet.decide') ? <button data-testid={`vet-det-own-${d.carcass}`} onClick={() => setForm({ kind: 'own', det: d, outcome: null, portion: '', reason: '', why: '', sig: null })}>Record my own decision</button> : null}
                </div>
              </li>
            );
          })}</ul>
        )}
      {form ? (
        <div data-testid="vet-det-form" className="imi-card imi-form-card imi-d-form">
          <div className="imi-d-form-head"><b>{form.kind === 'confirm' ? 'Confirm the inspector\'s entry' : 'My own decision'}: carcass {form.det.carcass} · {form.det.species}</b>
            <div className="imi-d-sub">{form.det.abattoir_code}, {form.det.record_date}, {form.det.shift} · {form.det.reason}</div></div>
          <div className="imi-d-body">
            {form.kind === 'confirm' ? (
              <p data-testid="vet-det-confirm-what">You confirm: <b>{decisionText(cur)}</b>, {cur.mark}, recorded at {hhmm(cur.at)} by {cur.recorded_by}. Your signature is kept with exactly this decision.</p>
            ) : (<>
              {cur ? <p className="imi-d-sub">Counts now: {decisionText(cur)} ({cur.mark}).</p> : null}
              <p className="imi-d-q">Your decision</p>
              <div className="imi-d-choices">
                {OUTCOMES.map(([k, w]) => (
                  <label key={k} className="imi-d-choice"><input type="radio" name="vet-det-outcome" data-testid={`vet-det-outcome-${k}`} checked={form.outcome === k} onChange={() => setForm({ ...form, outcome: k })} /> {w}</label>
                ))}
              </div>
              {form.outcome === 'partially_condemned' ? <p><label className="imi-d-field">Which portion was condemned (required)<input data-testid="vet-det-portion" maxLength={200} value={form.portion} onChange={(e) => setForm({ ...form, portion: e.target.value })} /></label></p> : null}
              <p><label className="imi-d-field">Reason (optional)<textarea data-testid="vet-det-reason" maxLength={500} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} /></label></p>
              {differs ? <p><label className="imi-d-field">Why your decision differs from the one that counts now (required)<textarea data-testid="vet-det-why" maxLength={1000} value={form.why} onChange={(e) => setForm({ ...form, why: e.target.value })} /></label></p> : null}
              {needPortion ? <p className="imi-d-need" data-testid="vet-det-need-portion">Write which portion was condemned.</p> : null}
              {needWhy ? <p className="imi-d-need" data-testid="vet-det-need-why">Write why your decision differs: the inspector is told, and the earlier entry stays in the history.</p> : null}
            </>)}
            <p className="imi-d-q">Sign with your finger or the mouse</p>
            <SigPad onChange={(sig) => setForm((f) => (f ? { ...f, sig } : f))} />
            <p />
          </div>
          <div className="imi-d-form-acts">
            <button data-testid="vet-det-save" className="imi-primary" disabled={busy || !ready} onClick={save}>{form.kind === 'confirm' ? 'Confirm with my signature' : 'Record my decision'}</button>
            <button onClick={() => setForm(null)}>Cancel</button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

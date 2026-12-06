'use client';
// END OF DAY on the web inspector page (orchestrator's decision of 29 Nov 2026: the day closes at End of day, on the app and the website).
// Louis's design (renderEod) and the app's screen (imi-flutter lib/ui/screens/end_of_day_screen.dart) give the words and the order: the
// summary (abattoir, date, the Morning's decision, the Morning, not in order, ante-mortem, Production with its totals per line and species,
// the samples and their flags, the detained carcasses, notifiable disease, non-conformances), other issues, sign and submit. "Submit and
// close the day" asks once ("Submit and close the day?") and sends the EXISTING signed `morning.close` (signature_png, facts_hash); the
// other issues are kept on this phone only, as the app keeps them. After it the day is read-only: a correction goes through the regional
// manager. The words of the summary's lines are lib/phone/eod.mjs (tested there).
import { useState } from 'react';
import { eodSummary } from '../../lib/phone/eod.mjs';
import { LIMITS, clip, cutMessage, tooLong } from '../../lib/phone/limits.mjs';
import { BIG, Btn, Field, SignaturePad } from './screens';

const COLOR = { yes: 'var(--yes)', no: 'var(--no)', warn: 'var(--warn)' };

export function EndOfDayView({ day, form, g, act, hhmm, def, abattoir, closePending, closeRefusal }) {
  const [other, setOther] = useState('');
  const [cut, setCut] = useState('');
  const [confirm, setConfirm] = useState(null);       // { png, answer }: the app's "Submit and close the day?" question
  const [busy, setBusy] = useState(false);
  const closed = !!g.closed;
  const lines = eodSummary({ day, form, g, def, abattoir, hhmm });
  const ev = g.ev;
  const missing = ev ? [...ev.missing, ...ev.am_missing] : [];
  // the app's closeBlocker: a decision, not out of date, everything answered
  const blocker = !ev ? 'The form for this day is not on this phone yet. It is fetched as soon as there is signal.'
    : !g.latest ? 'Record the decision first.'
      : g.stale ? 'Answers changed after the decision — record it again.'
        : !ev.complete ? (missing.length ? `${missing.length} item${missing.length === 1 ? '' : 's'} still missing.` : 'The Morning can be closed only when everything is answered.')
          : null;
  const typeOther = (x) => { if (tooLong(x, LIMITS.text)) { setOther(clip(x, LIMITS.text)); setCut(cutMessage('Other issues', LIMITS.text)); } else { setOther(x); setCut(''); } };
  const closedAt = (day.closed && day.closed.at) || (day.server && day.server.closed_at) || null;
  const otherKept = day.closed && day.closed.other_issues ? day.closed.other_issues : '';
  async function submit(yes) {
    const c = confirm;
    setConfirm(null);
    if (!c) return;
    if (!yes) { c.answer(false); return; }
    setBusy(true);
    try {
      const m = await act.close(c.png, other.trim() || null);
      c.answer(!!m);
    } finally { setBusy(false); }
  }
  return (
    <section data-testid="eod" className="ph-screen">
      <Btn testid="back-home" className="ph-back" onClick={() => act.go('home')}>← The three parts</Btn>
      <Btn testid="raise-nc" className="ph-nc" onClick={() => act.openNc('eod')}>Raise non-conformance</Btn>
      <h2 className="ph-h2">End of day</h2>
      <p className="ph-small">{closed ? 'This day is submitted.' : 'Check the summary, add other issues, then sign and submit.'}</p>
      <h3>Summary</h3>
      <div className="ph-card ph-sumcard" data-testid="eod-summary">
        {lines.map((l) => (
          <div key={l.key} className="ph-sumline" data-testid={`eod-${l.key}`}>
            <span className="ph-sumk">{l.label}</span>
            <b style={l.tone ? { color: COLOR[l.tone] } : undefined}>{l.value.split('\n').map((x, i) => <span key={i} style={{ display: 'block' }}>{x}</span>)}</b>
          </div>
        ))}
      </div>
      {closed ? (<>
        {closePending
          ? <p data-testid="eod-pending" className="ph-warnbox">Saved, waiting to send{closedAt ? ` (signed at ${hhmm(closedAt)})` : ''}. The day is submitted once FSA accepts it.</p>
          : <p data-testid="eod-submitted" className="ph-ok">Submitted{closedAt ? ` at ${hhmm(closedAt)}` : ''}. A correction goes through the regional manager.</p>}
        {otherKept ? <div className="ph-card" data-testid="eod-other-kept"><b>Other issues</b><p style={{ whiteSpace: 'pre-wrap' }}>{otherKept}</p></div> : null}
      </>) : (<>
        {closeRefusal ? <p data-testid="eod-refused" role="alert" style={BIG.red}>FSA did not accept the submit: {closeRefusal} The day is open again.</p> : null}
        <h3>Other issues</h3>
        <Field label="Other issues of the day (optional)">
          <textarea data-testid="eod-other" style={{ ...BIG.input, minHeight: 80 }} value={other} onChange={(e) => typeOther(e.target.value)} placeholder="Anything else that came up today" />
        </Field>
        {cut ? <span data-testid="eod-other-cut" style={{ color: 'var(--no)', fontWeight: 700, display: 'block' }}>{cut}</span> : null}
        <h3>Sign and submit</h3>
        {blocker ? (<>
          <p data-testid="eod-blocked" className="ph-warnbox">{blocker}</p>
          <Btn testid="close-go" className="ph-primary" disabled>Submit and close the day</Btn>
        </>) : (
          <SignaturePad clear disabled={busy || !!confirm} note="Sign with your finger (or the mouse) first."
            onDone={(png) => new Promise((answer) => setConfirm({ png, answer }))} />
        )}
        {confirm ? (
          <div data-testid="eod-confirm-card" role="alertdialog" aria-labelledby="eod-confirm-t" className="ph-card" style={{ borderColor: 'var(--brand)', borderWidth: 2 }}>
            <b id="eod-confirm-t">Submit and close the day?</b>
            <p>After you submit, this day cannot be changed on this device. A correction goes through the regional manager.</p>
            <div className="ph-yn">
              <Btn testid="eod-not-yet" onClick={() => submit(false)}>Not yet</Btn>
              <Btn testid="eod-confirm" className="ph-mid" disabled={busy} onClick={() => submit(true)}>Submit</Btn>
            </div>
          </div>
        ) : null}
      </>)}
    </section>
  );
}

'use client';
// Batch A part 2, A14 (addendum 11 2.3 step 5; D3, P2-1, N3): the vet's check on site, on the vet's page. A signed-in vet of the abattoir
// marks the fix effective or not; "not effective" cannot be sent without a new due date (it starts a new round). The page sends the round
// it showed. Louis: in the same round the vet's check counts over the inspector's. A vet never sees an FSA staff member's name.
// Veritas look (27 Nov 2026): each CAR is a card as in the app's CAR list (number, level badge, what was found, then round, due date and
// status); the check is a form card with the two answers as big choices (teal when effective, red when not) and the buttons in a footer.
// Look only: the words, boxes, conditions and data-testids are unchanged.
import { useEffect, useState } from 'react';
import { api } from '../../lib/web-api';

const REFUSAL = {
  due_date_required: '"not effective" needs a new due date',
  car_not_issued: 'the CAR is not issued yet',
  check_before_reply: 'there is no reply in this round yet: check on site after the reply has been typed',
  malformed: 'the form was not complete or not in the right form',
  refused_by_database: 'the database refused it (the CAR may have changed: look at the list again)',
  not_permitted: 'your role or abattoir does not allow this',
};
function words(status, code) {
  if (status === 403) return 'your role or abattoir does not allow this (only a signed-in vet of this abattoir)';
  if (status === 404) return 'this CAR was not found';
  return REFUSAL[code] || `refused (${code || status})`;
}

const V_CSS = `
.imi-office main.imi-mgr [data-testid=vet-cars] > ul > li.imi-v-card { padding: 14px 16px; line-height: 1.5; }
.imi-v-top { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; }
.imi-office main.imi-mgr .imi-v-top b { font-size: 15px; font-weight: 700; }
.imi-v-sub { font-size: 13px; color: var(--muted, var(--muted, #6D6D6D)); }
.imi-v-p { display: none; }
/* the level as Louis's severity pills (28 Nov 2026): Minor grey, Major amber, Critical red */
.imi-v-lvl { margin-left: auto; display: inline-block; padding: 1px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 700; border: 0;
  background: var(--chip, #F6F6F6); color: var(--muted, var(--muted, #6D6D6D)); }
.imi-v-lvl.lvl-major { background: var(--amber-soft, var(--warn-soft, #FFF4E0)); color: var(--amber, var(--warn, #8A5A00)); }
.imi-v-lvl.lvl-critical { background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); }
.imi-v-what { margin: 6px 0 2px; color: var(--ink, var(--ink, #1D1D1D)); }
.imi-v-meta { font-size: 13px; color: var(--muted, var(--muted, #6D6D6D)); }
.imi-v-status { margin-top: 6px; font-size: 13.5px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-office main.imi-mgr .imi-v-line { margin-top: 6px; padding: 4px 10px; border-left: 3px solid var(--teal-line, #CFE6EB); font-size: 13px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-v-acts { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--hair, var(--line, #ECECEC)); }
.imi-v-wait { margin-top: 10px; padding: 8px 12px; border-radius: 6px; background: var(--chip, #F6F6F6); border: 1px solid var(--line, #DCDCDC); font-size: 13.5px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-v-empty { background: var(--card, #fff); border: 1px solid var(--line, #DCDCDC); border-radius: 6px; padding: 10px 14px; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); }
.imi-office .imi-v-form { padding: 0; margin: 12px 0 0; background: var(--card, #fff); overflow: hidden; box-shadow: inset 0 3px 0 var(--teal, var(--brand, #007890)); }
.imi-v-form-head { padding: 14px 16px 10px; border-bottom: 1px solid var(--hair, var(--line, #ECECEC)); font-size: 15.5px; line-height: 1.4; }
.imi-office main.imi-mgr .imi-v-form-head b { font-weight: 700; }
.imi-v-body { padding: 14px 16px 2px; }
.imi-office main.imi-mgr .imi-v-body p { margin: 0 0 12px; }
.imi-office main.imi-mgr .imi-v-body p.imi-v-q { margin-bottom: 8px; font-weight: 600; }
.imi-v-choices { display: flex; flex-direction: column; gap: 8px; margin: 0 0 14px; max-width: 640px; }
.imi-v-choice { display: flex; align-items: center; gap: 4px; min-height: 44px; padding: 8px 12px; border: 1.5px solid var(--line, #DCDCDC); border-radius: 6px; background: var(--card, #fff);
  font-size: 14px; font-weight: 500; color: var(--ink, var(--ink, #1D1D1D)); line-height: 1.35; cursor: pointer; }
.imi-v-choice:hover { background: var(--chip, #F6F6F6); }
.imi-v-choice:has(input:checked) { border-color: var(--teal, var(--brand, #007890)); background: var(--teal-soft, #E9F4F6); font-weight: 600; }
.imi-v-choice.is-not:has(input:checked) { border-color: var(--red-line, var(--no, #EC343C)); background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); }
.imi-office .imi-v-choice input { flex: none; margin: 0 8px 0 0; }
.imi-office .imi-v-choice.is-not input { accent-color: var(--red, var(--no, #C42630)); }
.imi-v-field { display: flex; flex-direction: column; gap: 5px; font-size: 13px; font-weight: 600; color: var(--ink-soft, var(--ink-soft, #3C3C3C)); max-width: 640px; }
.imi-office main.imi-mgr .imi-v-field textarea { width: 100%; max-width: 100%; margin: 0; font-weight: 400; min-height: 76px; resize: vertical; }
.imi-office main.imi-mgr .imi-v-field input[type=date]:not([type=checkbox]):not([type=radio]) { width: auto; min-width: 200px; align-self: flex-start; margin: 0; font-weight: 400; }
.imi-office main.imi-mgr p.imi-v-need { padding: 8px 12px; border-left: 4px solid var(--red-line, var(--no, #EC343C)); border-radius: 8px; background: var(--red-soft, var(--no-soft, #FDECEC)); color: var(--red, var(--no, #C42630)); font-weight: 600; font-size: 13.5px; }
.imi-v-form-acts { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 12px 16px; border-top: 1px solid var(--hair, var(--line, #ECECEC)); background: var(--wash, var(--wash, #FAFAFA)); }
.imi-office .imi-v-form-acts button { min-width: 104px; }
@media (max-width: 699px) {
  .imi-office main.imi-mgr [data-testid=vet-cars] > ul > li.imi-v-card { padding: 12px; }
  .imi-office .imi-v-acts button { width: 100%; }
  .imi-v-form-head { padding: 12px 12px 10px; }
  .imi-v-body { padding: 12px 12px 2px; }
  .imi-v-form-acts { padding: 12px; }
  .imi-office .imi-v-form-acts button { flex: 1 1 120px; }
  .imi-office main.imi-mgr .imi-v-field input[type=date]:not([type=checkbox]):not([type=radio]) { width: 100%; align-self: stretch; }
}
`;

export default function VetChecks({ me, tick, auto, setNote }) {
  const can = me.permissions.includes('vet.nc_check');
  const [cars, setCars] = useState(null);
  const [reload, setReload] = useState(0);
  const [form, setForm] = useState(null);            // {car, effective: null|true|false, due, note}
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!can) return;
    api('vet/cars', { auto }).then((r) => setCars(r.status === 200 ? r.data.cars : { error: r.status }));
  }, [can, tick, auto, reload]);
  if (!can) return null;
  async function save() {
    setBusy(true);
    const c = form.car;
    const body = { effective: form.effective, note: form.note.trim(), round_no: c.round_no };
    if (form.effective === false) body.new_due_on = form.due;
    const r = await api(`vet/records/${c.record_id}/cars/${c.nc_id}/check`, { method: 'POST', body });
    setBusy(false);
    if (r.status === 200) {
      setNote(r.data.counts
        ? `CAR ${c.car_number}: your check on site is recorded (${form.effective ? 'effective' : 'not effective: a new round starts'}).`
        : `CAR ${c.car_number}: your check is recorded but does NOT count: ${(r.data.flag_texts || []).join('; ')}.`);
      setForm(null);
    } else setNote(`Not recorded: ${words(r.status, r.data.reason_code)}.`);
    setReload((x) => x + 1);
  }
  const notEffBlocked = form && form.effective === false && !form.due;
  return (
    <section data-testid="vet-cars">
      <style>{V_CSS}</style>
      <h2>CARs to check on site (vet)</h2>
      <p>Major and Critical CARs of your abattoirs. Your check counts over the inspector&apos;s in the same round.</p>
      {cars && cars.error ? <p className="imi-v-empty">Could not load ({cars.error}).</p> : !cars ? <p className="imi-v-empty">Loading...</p> : cars.length === 0 ? <p data-testid="vet-cars-empty" className="imi-v-empty">No CARs to check.</p> : (
        <ul>{cars.map((c) => (
          <li key={c.nc_id} data-testid={`vet-car-${c.car_number}`} className="imi-v-card">
            <div className="imi-v-top"><b>CAR {c.car_number}</b> <span className="imi-v-sub">({c.abattoir_code}, {c.record_date})</span><span className="imi-v-p">,</span>
              {' '}<span className={`imi-v-lvl lvl-${String(c.level || '').toLowerCase()}`}>{c.level}</span><span className="imi-v-p">,</span></div>
            <div className="imi-v-what">{c.area}: {c.description}.</div>
            <div className="imi-v-meta">To the {c.recipient_type_label}. Round {c.round_no}, due {c.due_on}.</div>
            <div className="imi-v-status"><span data-testid="vet-car-status">Status: {c.status_text}{(c.flag_texts || []).length ? ` (${c.flag_texts.join('; ')})` : ''}</span>.</div>
            {(c.vet_checks || []).map((v) => <div key={v.check_id} data-testid="vet-car-line" className="imi-v-line">Round {v.round_no}: {v.mark} ({v.vet}, {v.date}), effective: {v.effective ? 'Yes' : 'No'}{v.counts ? '' : ` - does not count (${v.flag_texts.join('; ')})`}</div>)}
            {/* Fable part 2 P2-1: the check is offered only when the round has a reply to check (the server says so: may_check) */}
            {c.may_check
              ? <div className="imi-v-acts"><button data-testid={`vet-check-${c.car_number}`} onClick={() => setForm({ car: c, effective: null, due: '', note: '' })}>Check on site</button></div>
              : <div data-testid={`vet-check-wait-${c.car_number}`} className="imi-v-wait">No reply in this round yet: the check on site comes after the reply.</div>}
          </li>))}</ul>
      )}
      {form ? (
        <div data-testid="vet-check-form" className="imi-card imi-form-card imi-v-form">
          <div className="imi-v-form-head"><b>Check on site of CAR {form.car.car_number} (round {form.car.round_no})</b></div>
          <div className="imi-v-body">
            <p className="imi-v-q">Was the corrective action effective?</p>
            <div className="imi-v-choices">
              <label className="imi-v-choice"><input type="radio" name="vet-eff" data-testid="vet-check-yes" checked={form.effective === true} onChange={() => setForm({ ...form, effective: true })} /> Effective</label>
              <label className="imi-v-choice is-not"><input type="radio" name="vet-eff" data-testid="vet-check-no" checked={form.effective === false} onChange={() => setForm({ ...form, effective: false })} /> Not effective (a new round starts with a new due date)</label>
            </div>
            {form.effective === false ? <p><label className="imi-v-field">New due date (required when not effective)<input type="date" data-testid="vet-check-due" value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} /></label></p> : null}
            {notEffBlocked ? <p data-testid="vet-check-need-due" className="imi-v-need">Choose the new due date first: &quot;not effective&quot; cannot be saved without it.</p> : null}
            <p><label className="imi-v-field">Note (optional)<textarea data-testid="vet-check-note" maxLength={4000} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></label></p>
          </div>
          <div className="imi-v-form-acts">
            <button data-testid="vet-check-save" disabled={busy || form.effective === null || notEffBlocked} onClick={save}>Save my check</button>{' '}
            <button onClick={() => setForm(null)}>Cancel</button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
